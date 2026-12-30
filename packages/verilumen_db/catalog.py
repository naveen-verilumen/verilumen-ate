"""Content-addressed source files. No pickle loading, archive extraction or path API."""
import asyncio
import csv
import hashlib
import io
import json
import re
import tempfile
import zlib
from collections import Counter
from contextlib import contextmanager, nullcontext
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .ledger_models import Artifact, Chunk, Dataset
from .session import AsyncSessionLocal, ROOT_DIR, init_db

AGENTS = ("dc_parametric", "mbist_optimizer", "scan_chain_diagnosis", "iddq_opt", "load_board", "dtl",
          "log_analyzer", "stil_prioritization", "shmoo", "ra_advisor", "retest", "stil", "test_time", "yield")
LOG = "log analyzer/log analyzer"
ROOTS = (
    ("dc_parametric", "tools/dc_parametric/artifacts", "demo"),
    ("mbist_optimizer", "tools/MBIST-OPTIMIZER/data", "demo"),
    ("scan_chain_diagnosis", "tools/scan_chain_diagnosis/data", "demo"),
    ("iddq_opt", "tools/iddq_opt/demo", "demo"),
    ("dtl", "demo_datasets/dtl", "demo"),
    ("dtl", "tools/dtl/artifacts", "reference"),
    ("retest", "demo_datasets/retest", "demo"),
    ("retest", "tools/retest_reduction", "demo"),
    ("shmoo", "demo_datasets/shmoo", "demo"),
    ("shmoo", "tools/shmoo_ml/shmoo_dataset", "demo"),
    ("shmoo", "tools/shmoo_ml/uploads", "upload"),
    ("test_time", "demo_datasets/test_time", "demo"),
    ("stil", "still/still", "demo"),
    ("log_analyzer", LOG + "/new logs 1k", "bundled"),
    ("log_analyzer", LOG + "/adaptive_scan_agent/data", "bundled"),
    ("log_analyzer", LOG + "/adaptive_scan_agent/reports", "bundled"),
    ("yield", "Yeild-Adivisor/Yeild-Adivisor-main/data", "demo"),
    ("stil_prioritization", "tools/stil_prioritization/dataset", "demo"),
    ("load_board", "tools/load_board_configurator/app/data", "reference"),
    ("load_board", "tools/load_board_configurator/reference", "reference"),
    ("load_board", "tools/load_board_configurator/reports", "reference"),
)
TYPES = {".csv", ".xlsx", ".log", ".stil", ".wgl", ".json", ".jsonl", ".parquet", ".zip", ".npz"}
BLOCK = 2 * 1024 * 1024


def discover(root):
    for agent, folder, origin in ROOTS:
        base = root / folder
        if not base.is_dir():
            continue
        files = base.glob("*.xlsx") if folder == "tools/retest_reduction" else base.rglob("*")
        for path in sorted(files):
            suffix = path.suffix.lower()
            if suffix not in TYPES or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                continue
            if agent == "stil" and suffix not in {".stil", ".wgl", ".jsonl"}:
                continue
            source = path.relative_to(root).as_posix()
            output = (any(f"/{name}/" in source for name in ("reports", "artifacts", "processed", "features"))
                      or path.name.startswith(("execution_", "ranking_", "evaluation_", "demo_response"))
                      or path.name == "Tester_Results.xlsx")
            yield agent, path, source, origin, "output" if output else "input"


def profile(path):
    ext = path.suffix.lower()
    info = {"format": ext[1:]}
    try:
        if ext == ".csv":
            with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
                rows = csv.reader(stream)
                header = next(rows, [])
                info["columns"] = [x[:96] for x in header[:100]]
                result = next((i for i, x in enumerate(header) if x.lower() in
                               ("test_result", "pass_fail", "overall_result", "actual_result")), None)
                counts = Counter()
                count = 0
                for row in rows:
                    if not row:
                        continue
                    count += 1
                    if result is not None and result < len(row):
                        val = row[result].strip().upper()
                        if val in ("PASS", "FAIL"):
                            counts[val] += 1
                info.update(rows=count, **counts)
        elif ext in (".xlsx", ".zip"):
            with ZipFile(path) as archive:
                info["members"] = len(archive.infolist())
                if ext == ".xlsx":
                    # Count nonempty sheet rows, including headers. No formula evaluation.
                    info["sheet_rows"] = [archive.read(m).count(b"<row") for m in archive.infolist()
                                          if re.fullmatch(r"xl/worksheets/sheet\d+.xml", m.filename)
                                          and m.file_size < 16_000_000]
        elif ext == ".log":
            with path.open("rb") as f:
                header = f.read(4096).decode("utf8", "replace")
            info.update(dict(re.findall(r"(?m)^(LOT_ID|TEST_PROGRAM|DIE_LABEL|TESTER_NAME)\s*:\s*([\w.-]+)", header)))
        elif ext == ".json" and path.stat().st_size < 4_000_000:
            doc = json.loads(path.read_bytes())
            if isinstance(doc, dict):
                info["metrics"] = {k: v for k, v in doc.items() if re.fullmatch(r"[a-zA-Z_]\w{0,60}", k)
                                   and type(v) in (int, float) and abs(v) < 1e20}
        elif ext == ".stil":
            with path.open("rb") as f:
                info["lines"] = sum(buf.count(b"\n") for buf in iter(lambda: f.read(BLOCK), b""))
    except Exception as exc:
        info["profile_error"] = type(exc).__name__
    return info


def identity(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, allow_nan=False).encode()).hexdigest()


@contextmanager
def prepared(path):
    before = path.stat()
    sha = hashlib.sha256()
    with tempfile.TemporaryFile() as compressed:
        sizes = []
        with path.open("rb") as stream:
            while buf := stream.read(BLOCK):
                sha.update(buf)
                sizes.append(compressed.write(zlib.compress(buf, 1)))
        info = profile(path)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Source changed during import")
        compressed.seek(0)
        yield sha.hexdigest(), info, compressed, sizes, before


async def insert_once(db, model, **values):
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    statement = insert(model).values(**values).on_conflict_do_nothing()
    result = await db.execute(statement)
    return result.rowcount == 1


async def ingest(agent, path, source, origin, role="input", verify=False, transaction=None):
    if agent not in (*AGENTS, "copilot") or len(source) > 512:
        raise ValueError("Unknown agent or invalid source")
    if not verify:
        stat = path.stat()
        async with AsyncSessionLocal() as db:
            known = await db.scalar(select(Dataset.id).join(Artifact).where(
                Dataset.agent == agent, Dataset.source == source, Dataset.mtime_ns == stat.st_mtime_ns,
                Artifact.size_bytes == stat.st_size))
            if known:
                return known
    # Keep compression and disk reads outside the SQLite write transaction.
    manager = prepared(path)
    sha, info, compressed, sizes, stat = await asyncio.to_thread(manager.__enter__)
    try:
        key = identity(agent, source, sha)
        context = AsyncSessionLocal.begin() if transaction is None else nullcontext(transaction)
        async with context as db:
            if await insert_once(db, Artifact, sha256=sha, size_bytes=stat.st_size, profile=info):
                for i, length in enumerate(sizes):
                    await db.execute(Chunk.__table__.insert().values(
                        sha256=sha, ordinal=i, zlib_data=compressed.read(length)))
            await insert_once(db, Dataset, id=key, agent=agent, source=source, sha256=sha,
                              origin=origin, role=role, mtime_ns=stat.st_mtime_ns)
            return key
    finally:
        manager.__exit__(None, None, None)


async def stream_file(dataset_id):
    async with AsyncSessionLocal() as db:
        data = await db.get(Dataset, dataset_id)
        if data is None:
            raise LookupError(dataset_id)
        digest = hashlib.sha256()
        chunks = await db.stream_scalars(select(Chunk.zlib_data).where(
            Chunk.sha256 == data.sha256).order_by(Chunk.ordinal).execution_options(yield_per=1))
        async for chunk in chunks:
            buf = zlib.decompress(chunk)
            digest.update(buf)
            yield buf
        if digest.hexdigest() != data.sha256:
            raise ValueError("Stored content checksum mismatch")


async def sync(root=ROOT_DIR, verify=False):
    counts = Counter()
    failures = []
    for agent, path, source, origin, role in discover(root):
        try:
            await ingest(agent, path, source, origin, role, verify)
            counts[agent] += 1
        except Exception as exc:
            failures.append((source, type(exc).__name__))
    if failures:
        raise RuntimeError(f"{len(failures)} imports failed: {failures[:5]}")
    return counts


async def main():
    await init_db()
    print(dict(await sync(verify=True)))


if __name__ == "__main__":
    asyncio.run(main())
