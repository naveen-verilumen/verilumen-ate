"""Bounded, checksum-verified inspection of stored ATE files. Never expand includes."""
import asyncio
from collections import Counter
import csv
import io
import math
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, Optional
from sqlalchemy import select
from .catalog import stream_file
from .ledger_models import Artifact, Dataset
from .session import AsyncSessionLocal

MAX_INSPECT_BYTES = 8 * 1024 * 1024
PRIVATE = re.compile(r"token|secret|passw|credential|api.?key|authorization|cookie|prompt|instruction", re.I)


def _csv(lines):
    reader = csv.reader(lines, strict=True)
    header = next(reader, [])
    columns = [c.strip() for c in header[:100]]
    visible = {i: c for i, c in enumerate(columns)
               if re.fullmatch(r"[\w .%()/+-]{1,96}", c) and not PRIVATE.search(c) and columns.count(c) == 1}
    idx = next((i for i, c in visible.items() if c.lower() in
                ("test_result", "pass_fail", "overall_result", "actual_result", "result", "status")), None)
    counts, stats = Counter(), {}
    total = malformed = 0
    for row in reader:
        if not row:
            continue
        total += 1
        if len(row) != len(header):
            malformed += 1
            continue
        if idx is not None:
            result = row[idx].strip().upper()
            if result in ("PASS", "FAIL", "1", "0"):
                counts[result] += 1
        for i, name in visible.items():
            if name not in stats and len(stats) >= 32:
                continue
            try:
                num = float(row[i])
            except ValueError:
                continue
            if not math.isfinite(num) or abs(num) > 1e100:
                continue
            lo, hi, acc, n = stats.get(name, (num, num, 0, 0))
            stats[name] = min(lo, num), max(hi, num), acc+num, n+1
    denominator = counts["PASS"] + counts["FAIL"]
    return dict(format="csv", rows_parsed=total, malformed_rows=malformed, column_count=len(header),
                columns=list(visible.values()), pass_fail_counts=dict(counts),
                pass_rate_pct=round(100*counts["PASS"]/denominator, 4) if denominator else None,
                numeric_columns={k: dict(min=a, max=b, mean=round(t/n, 8), count=n)
                                 for k, (a,b,t,n) in stats.items()})


def _patterns(lines, fmt):
    counts, directions = Counter(), Counter()
    samples = {"signals": [], "scan_chains": [], "patterns": [], "periods": [], "waveform_tables": [], "timeplates": []}
    in_comment = in_signals = False
    labels = 0
    version = None
    total = 0
    declarations = re.compile(r"\b(ScanChain|Pattern|Period|WaveformTable|Timeplate)\s+['\"]?([\w.$-]+)", re.I)
    aliases = dict(scanchain="scan_chains", pattern="patterns", period="periods",
                   waveformtable="waveform_tables", timeplate="timeplates")
    for total, line in enumerate(lines, 1):
        if in_comment:
            if "*/" not in line:
                continue
            line = line.split("*/", 1)[1]
            in_comment = False
        line = re.sub(r"/\*.*?\*/|//.*", "", line)
        if "/*" in line:
            line = line.split("/*", 1)[0]
            in_comment = True
        if fmt == "stil":
            labels += len(re.findall(r'(?i)^\s*"pattern\s+[^"]+"\s*:', line))
            line = re.sub(r"Ann\s*\{\*.*?\*\}", "", line)
        if fmt == "wgl":
            line = re.sub(r"\{[^}]*\}|#.*", "", line)
            counts["vectors"] += len(re.findall(r"(?i)\bvector\s*\(", line))
        else:
            if not version:
                match = re.search(r"\bSTIL\s+(\d+(?:\.\d+)?)\s*;", line)
                if match:
                    version = match[1]
            counts["vectors"] += len(re.findall(r"\b(?:V|Vector)\s*\{", line))
        if in_signals or "signal" in line.lower():
            for token in re.split(r"(?<=[;{}])", line):
                if re.match(r"(?i)^\s*signals?\b", token):
                    in_signals = True
                if token.strip() == "}" or re.match(r"(?i)^\s*end\b", token):
                    in_signals = False
                if in_signals:
                    for name, direction in re.findall(r'(?i)"?([\w$.\[\]-]+)"?\s*[: ]\s*(InOut|Input|Output|In|Out|Supply|Pseudo|Bidir)\b', token):
                        counts["signals"] += 1
                        directions[direction.lower()] += 1
                        if len(samples["signals"]) < 16:
                            samples["signals"].append(name[:80])
        for match in declarations.finditer(line):
            keyword, name = match.groups()
            if fmt == "stil" and keyword.lower() == "pattern":
                if not re.search(r"(?:^|[};])\s*$", line[:match.start()]):
                    continue
                if not re.match(r"""["']?\s*(?:\{|$)""", line[match.end():]):
                    continue
            key = aliases[keyword.lower()]
            counts[key] += 1
            if len(samples[key]) < 10:
                samples[key].append(name[:64])
    return dict(format=fmt, line_count=total, stil_version=version,
                **{k+"_count": counts[k] for k in samples}, **samples,
                signal_directions=dict(directions), vector_statements=counts["vectors"], pattern_labels=labels,
                interpretation="Recognized declarations and vector statements. Loops and includes are not expanded.")


def _log(lines):
    counts, patterns = Counter(), Counter()
    status = re.compile(r"\bStatus\s*[\[=:]\s*(PASS|FAIL|ERROR|ABORT)\b", re.I)
    marker = re.compile(r"\b(FAIL(?:ED)?|ERROR|FATAL|ABORT|VIOLATION|WARN(?:ING)?|PASS(?:ED)?)\b", re.I)
    pattern = re.compile(r"\b(?:pattern(?: name)?|pat|chain)\s*[\[=:#]?\s*([\w.-]{1,80})", re.I)
    total = 0
    for total, line in enumerate(lines, 1):
        st = status.search(line)
        labels = [st[1].upper()] if st else [s.upper() for s in marker.findall(line)]
        if not labels:
            continue
        if any(x.startswith(("FAIL", "ERROR", "FATAL", "ABORT", "VIOLATION")) for x in labels):
            counts["fail_or_error_lines"] += 1
            match = pattern.search(line)
            if match and (len(patterns) < 4096 or match[1] in patterns) and not PRIVATE.search(line):
                patterns[match[1]] += 1
        elif any(x.startswith("WARN") for x in labels):
            counts["warning_lines"] += 1
        else:
            counts["pass_lines"] += 1
    return dict(format="log", line_count=total,
                summary_counts={k: counts[k] for k in ("fail_or_error_lines", "warning_lines", "pass_lines")},
                top_failing_patterns=dict(patterns.most_common(10)), pattern_limit_reached=len(patterns) >= 4096)


def _parse_stream(file, name):
    file.seek(0)
    ext = Path(name).suffix.lower()[1:]
    with io.TextIOWrapper(file, encoding="utf-8-sig", errors="replace", newline="") as text:
        def bounded():
            while line := text.readline(2**20 + 1):
                if len(line) > 2**20:
                    raise ValueError("Line too long")
                yield line
        try:
            if ext == "csv":
                return _csv(bounded())
            if ext == "log":
                return _log(bounded())
            if ext in {"stil", "wgl"}:
                return _patterns(bounded(), ext)
        except (csv.Error, ValueError):
            return {"format": ext, "inspection": "Malformed file or oversized record"}
    return {"format": ext, "inspection": "metadata only"}


def inspect_raw_bytes(filename, raw):
    return _parse_stream(io.BytesIO(raw), filename)


def parse_csv_bytes(raw, filename=""):
    return inspect_raw_bytes(filename or "input.csv", raw)


def parse_stil_bytes(raw, filename=""):
    return inspect_raw_bytes(filename or "input.stil", raw)


def parse_log_bytes(raw, filename=""):
    return inspect_raw_bytes(filename or "input.log", raw)


async def inspect_dataset(
    *,
    dataset_id: Optional[str] = None,
    filename: Optional[str] = None,
    agent: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Locate a stored file by dataset_id or filename (deduped by sha256) and extract structured contents."""
    async with AsyncSessionLocal() as db:
        if dataset_id:
            row = (
                await db.execute(
                    select(Dataset, Artifact)
                    .join(Artifact)
                    .where(Dataset.id == dataset_id)
                )
            ).one_or_none()
            matches = [row] if row else []
        elif filename:
            clean_name = Path(filename.replace("\\", "/")).name.lower()
            stmt = select(Dataset, Artifact).join(Artifact).where(
                Dataset.source.ilike("%/" + clean_name.replace("!", "!!").replace("%", "!%").replace("_", "!_"), escape="!")
            )
            if agent:
                canonical = "yield" if agent == "yield_advisor" else agent
                stmt = stmt.where(Dataset.agent == canonical)
            rows = (await db.execute(stmt.order_by(Dataset.imported_at.desc()))).all()
            seen_sha = set()
            matches = []
            for d, a in rows:
                if Path(d.source).name.lower() == clean_name and d.sha256 not in seen_sha:
                    seen_sha.add(d.sha256)
                    matches.append((d, a))
        else:
            return None

    if len(matches) != 1:
        return None
    dataset, artifact = matches[0]
    name = Path(dataset.source).name
    if filename and name.lower() != Path(filename.replace("\\\\", "/")).name.lower():
        return None
    if agent and dataset.agent != ("yield" if agent == "yield_advisor" else agent):
        return None
    if Path(name).suffix.lower() not in {".csv", ".log", ".wgl", ".stil"}:
        parsed = {"format": Path(name).suffix.lower()[1:], "inspection": "metadata only"}
    else:
        parsed = await _read_supported(dataset.id, name)

    return {
        "dataset_id": dataset.id,
        "agent": dataset.agent,
        "source": name,
        "origin": dataset.origin,
        "role": dataset.role,
        "size_bytes": artifact.size_bytes,
        "truncated_for_inspection": False,
        "profile": {k:v for k,v in artifact.profile.items() if type(v) in (int,float)},
        "alternate_versions_count": len(matches),
        "parsed": parsed,
    }

async def _read_supported(dataset_id, name):
    with tempfile.SpooledTemporaryFile(max_size=MAX_INSPECT_BYTES) as buf:
        async for chunk in stream_file(dataset_id):
            await asyncio.to_thread(buf.write, chunk)
        return await asyncio.to_thread(_parse_stream, buf, name)
