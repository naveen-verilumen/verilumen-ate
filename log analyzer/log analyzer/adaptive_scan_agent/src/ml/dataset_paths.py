"""Raw-dataset paths for the renamed ``new logs 1k`` directory.

``data/raw/logs_by_sv`` is an obsolete junction whose target directory no
longer exists. Callers must not list or resolve that junction. The canonical
raw root is the sibling directory ``new logs 1k``, which is the same dataset
under its current name. Override it with ``ADAPTIVE_SCAN_RAW_ROOT``.
"""

from __future__ import annotations

import csv
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path

from specification.phase2_contract import structured_target_from_record

RENAMED_RAW_ROOT = Path("..") / "new logs 1k"
OBSOLETE_JUNCTION_PARTS = ("data", "raw", "logs_by_sv")
RAW_ROOT_ENV = "ADAPTIVE_SCAN_RAW_ROOT"
GROUND_TRUTH_ENV = "ADAPTIVE_SCAN_GROUND_TRUTH"

FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FSCTL_GET_REPARSE_POINT = 0x000900A8
ERROR_NOT_A_REPARSE_POINT = 4390
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003
IO_REPARSE_TAG_SYMLINK = 0xA000000C
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class DatasetPairingError(ValueError):
    """The ground-truth sidecar does not belong to this pattern table."""


def _is_obsolete_junction(path: Path) -> bool:
    parts = tuple(part.lower() for part in Path(path).parts)
    return len(parts) >= 3 and parts[-3:] == OBSOLETE_JUNCTION_PARTS


def reject_obsolete_junction(path: Path) -> None:
    """Refuse the old junction by its path parts, without opening or listing it."""
    if _is_obsolete_junction(path):
        raise FileNotFoundError(
            f"{path} is the obsolete logs_by_sv junction and is not a dataset root. "
            "The renamed dataset directory is 'new logs 1k'. "
            "Set ADAPTIVE_SCAN_RAW_ROOT to that directory."
        )


def raw_dataset_root(project: Path, env: str | None = None) -> Path:
    """Directory that contains the raw logs and ``ground_truth.json``.

    ``env=""`` ignores ``ADAPTIVE_SCAN_RAW_ROOT``. Any other omitted ``env``
    reads that variable. This function does not look at ``data/raw``.
    """
    if env is None:
        env = os.environ.get(RAW_ROOT_ENV) or None
    if env == "":
        env = None
    if env:
        candidate = Path(env)
        if not candidate.is_absolute():
            candidate = Path(project) / candidate
    else:
        candidate = Path(project) / RENAMED_RAW_ROOT
    reject_obsolete_junction(candidate)
    return candidate


def canonical_ground_truth(root: Path) -> Path:
    return raw_dataset_root(root) / "ground_truth.json"


def resolve_ground_truth(root: Path, explicit: Path | None = None, env: str | None = None) -> Path:
    """Explicit file, then ``ADAPTIVE_SCAN_GROUND_TRUTH``, then the canonical root.

    An empty ``env`` skips the ground-truth environment variable. This function
    does not search the filesystem and does not accept the obsolete junction.
    """
    if explicit is not None:
        reject_obsolete_junction(explicit if explicit.name != "ground_truth.json" else explicit.parent)
        return Path(explicit)
    use_builtin_root = env == ""
    if env is None:
        env = os.environ.get(GROUND_TRUTH_ENV) or None
    if env == "":
        env = None
    if env and not use_builtin_root:
        chosen = Path(env)
        reject_obsolete_junction(chosen if chosen.name != "ground_truth.json" else chosen.parent)
        return chosen
    return raw_dataset_root(root, env="" if use_builtin_root else None) / "ground_truth.json"


def protected_raw_files(project: Path) -> list[tuple[str, Path]]:
    """Sidecar tracked by audits. The key is stable even though the file lives outside the project."""
    return [("raw-dataset/ground_truth.json", canonical_ground_truth(project))]


def hash_raw_sidecar(project: Path) -> dict[str, str]:
    import hashlib

    digest = {}
    for key, path in protected_raw_files(project):
        if path.is_file():
            digest[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def classify_path(path: Path) -> dict[str, object]:
    """Say what ``path`` is without following a junction or symlink."""
    if os.name != "nt":
        target = Path(path)
        if target.is_symlink():
            return {"kind": "symlink", "target": os.readlink(target)}
        if target.is_dir():
            return {"kind": "directory", "target": None}
        if target.is_file():
            return {"kind": "file", "target": None}
        return {"kind": "missing", "target": None}
    return _classify_windows(Path(path))


def _kernel32():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.DeviceIoControl.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


def listing_blocked(path: Path) -> str | None:
    """Return why ``path`` must not be listed, without following a reparse point.

    ``Path.exists``, ``iterdir``, and ``rglob`` follow a junction. A junction
    whose target does not answer blocks the caller. A plain directory returns
    ``None`` and may be listed.
    """
    info = classify_path(path)
    kind = str(info["kind"])
    if kind == "directory":
        return None
    target = info.get("target")
    if target:
        return f"{path} is a {kind} to {target} and was not listed"
    return f"{path} is {kind} and was not listed"


def iter_unfollowed(root: Path):
    """Yield real directories and files under ``root`` without entering a junction."""
    if listing_blocked(root) is not None:
        return
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        kept = []
        for name in dirnames:
            child = Path(directory) / name
            if classify_path(child)["kind"] == "directory":
                kept.append(name)
                yield child
        dirnames[:] = kept
        for name in filenames:
            child = Path(directory) / name
            if classify_path(child)["kind"] == "file":
                yield child


def _classify_windows(path: Path) -> dict[str, object]:
    kernel = _kernel32()
    handle = kernel.CreateFileW(
        str(path),
        0x80000000,
        0x00000001 | 0x00000002 | 0x00000004,
        None,
        3,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        kind = "missing" if error in {2, 3} else "unavailable"
        return {"kind": kind, "target": None, "winerror": int(error)}
    try:
        buffer = ctypes.create_string_buffer(16 * 1024)
        returned = wintypes.DWORD(0)
        ok = kernel.DeviceIoControl(
            handle,
            FSCTL_GET_REPARSE_POINT,
            None,
            0,
            buffer,
            len(buffer),
            ctypes.byref(returned),
            None,
        )
        if not ok:
            error = ctypes.get_last_error()
            if error == ERROR_NOT_A_REPARSE_POINT:
                return {"kind": "directory", "target": None, "winerror": None}
            return {"kind": "unavailable", "target": None, "winerror": int(error)}
        tag = int.from_bytes(buffer.raw[:4], "little")
        name = _reparse_target(buffer.raw, tag)
        if tag == IO_REPARSE_TAG_MOUNT_POINT:
            kind = "junction"
        elif tag == IO_REPARSE_TAG_SYMLINK:
            kind = "symlink"
        else:
            kind = f"reparse:{tag:#x}"
        return {"kind": kind, "target": name, "winerror": None}
    finally:
        kernel.CloseHandle(handle)


def _reparse_target(raw: bytes, tag: int) -> str | None:
    # Mount-point and symlink buffers both store UTF-16 names after a 8-byte header
    # plus four length fields. Symlinks have one extra flags field.
    start = 16 if tag == IO_REPARSE_TAG_MOUNT_POINT else 20
    if len(raw) < start + 8:
        return None
    substitute_offset = int.from_bytes(raw[8:10], "little")
    substitute_length = int.from_bytes(raw[10:12], "little")
    print_offset = int.from_bytes(raw[12:14], "little")
    print_length = int.from_bytes(raw[14:16], "little")
    names = raw[start:]
    chunk = names[print_offset : print_offset + print_length]
    if not chunk:
        chunk = names[substitute_offset : substitute_offset + substitute_length]
    if not chunk:
        return None
    return chunk.decode("utf-16le", errors="replace").replace("\\??\\", "")


def verify_ground_truth(
    ground_truth: Path,
    pattern_table: Path,
    expected_report: Path,
    manifest: Path | None = None,
) -> dict[str, object]:
    """Reject a sidecar that does not reproduce the published pattern-table signature.

    The published Phase 2 report is the record of which labels belong to
    ``pattern_level.csv``. Filename similarity is not accepted as proof.
    """
    truth = json.loads(Path(ground_truth).read_text(encoding="utf-8"))
    expected = json.loads(Path(expected_report).read_text(encoding="utf-8"))
    if not isinstance(truth, dict):
        raise DatasetPairingError(f"{ground_truth} is not a ground-truth object")
    summary = _summarize(truth, Path(pattern_table))
    mismatches = _signature_mismatches(summary, expected)
    if mismatches:
        detail = "; ".join(mismatches)
        raise DatasetPairingError(
            f"{ground_truth} does not match {pattern_table} under {expected_report}: {detail}"
        )
    manifest_note = None
    if manifest is not None:
        manifest_note = _check_manifest(json.loads(Path(manifest).read_text(encoding="utf-8")), summary)
    summary["manifest"] = manifest_note
    summary["ground_truth"] = str(ground_truth)
    summary["pattern_table"] = str(pattern_table)
    return summary


def _summarize(truth: dict, pattern_table: Path) -> dict[str, object]:
    rows = []
    with pattern_table.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise DatasetPairingError(f"{pattern_table} has no rows")

    seen: dict[tuple[str, str], dict[str, object]] = {}
    buckets: dict[str, list[int]] = {"good_background": [], "fail_structured": [], "fail_unlisted": []}
    positives = 0
    for row in rows:
        lot_id = row["lot_id"]
        die_id = row["die_id"]
        pattern_id = int(row["pattern_id"])
        fail_records = int(row["fail_records"])
        try:
            body = truth[lot_id][f"DIE_{die_id.split('_')[1]}"]
        except KeyError as exc:
            raise DatasetPairingError(
                f"{pattern_table} die {lot_id}/{die_id} is missing from the ground-truth sidecar"
            ) from exc
        filename_class = "GOOD" if die_id.endswith("_GOOD") else "FAIL" if die_id.endswith("_FAIL") else ""
        if filename_class not in {"GOOD", "FAIL"}:
            raise DatasetPairingError(f"die id has no GOOD/FAIL suffix: {die_id}")
        if body.get("quality") != filename_class:
            raise DatasetPairingError(
                "sidecar quality does not match the pattern-table filename for "
                f"{lot_id}/{die_id}: sidecar says {body.get('quality')}"
            )
        try:
            label = structured_target_from_record(body, pattern_id)
        except (KeyError, ValueError) as exc:
            raise DatasetPairingError(
                f"sidecar record for {lot_id}/{die_id} cannot supply a structured label: {exc}"
            ) from exc
        positives += label
        key = (lot_id, die_id)
        slot = seen.setdefault(key, {"patterns": set(), "structured": 0, "quality": filename_class, "gt_die": f"DIE_{die_id.split('_')[1]}"})
        slot["patterns"].add(pattern_id)
        slot["structured"] = int(slot["structured"]) + label
        if filename_class == "GOOD":
            buckets["good_background"].append(fail_records)
        elif label == 1:
            buckets["fail_structured"].append(fail_records)
        else:
            buckets["fail_unlisted"].append(fail_records)

    truth_keys = {
        (lot_id, f"{die_id}_{body.get('quality')}")
        for lot_id, dies in truth.items()
        if isinstance(dies, dict)
        for die_id, body in dies.items()
        if isinstance(body, dict)
    }
    table_keys = {(lot_id, die_id) for lot_id, die_id in seen}
    # Truth dies are DIE_01 plus a quality field. Table dies are DIE_01_GOOD.
    truth_as_filenames = set()
    for lot_id, dies in truth.items():
        if not isinstance(dies, dict):
            continue
        for die_id, body in dies.items():
            if not isinstance(body, dict):
                continue
            quality = body.get("quality")
            truth_as_filenames.add((lot_id, f"{die_id}_{quality}"))
    missing = sorted(set(truth_as_filenames) - table_keys)
    extra = sorted(set(table_keys) - set(truth_as_filenames))
    if missing or extra:
        raise DatasetPairingError(
            "ground-truth dies and pattern-table dies differ. "
            f"Missing from the table: {missing[:5]}. Missing from the sidecar: {extra[:5]}."
        )
    for (lot_id, die_id), slot in seen.items():
        if slot["patterns"] != set(range(1, 201)):
            raise DatasetPairingError(f"{lot_id}/{die_id} does not have pattern ids 1..200")

    good = [slot for slot in seen.values() if slot["quality"] == "GOOD"]
    fail = [slot for slot in seen.values() if slot["quality"] == "FAIL"]
    if not buckets["fail_structured"] or not buckets["good_background"]:
        raise DatasetPairingError("the paired tables have no structured failures or no good-die rows")
    structured_min = min(buckets["fail_structured"])
    good_max = max(buckets["good_background"])
    unlisted_max = max(buckets["fail_unlisted"]) if buckets["fail_unlisted"] else -1
    disagree = 0
    for row in rows:
        body = truth[row["lot_id"]][f"DIE_{row['die_id'].split('_')[1]}"]
        label = structured_target_from_record(body, int(row["pattern_id"]))
        by_gap = int(int(row["fail_records"]) >= structured_min)
        disagree += int(label != by_gap)
    return {
        "rows": len(rows),
        "positives": positives,
        "negatives": len(rows) - positives,
        "good_dies": len(good),
        "fail_dies": len(fail),
        "positives_per_fail_die": sorted({int(slot["structured"]) for slot in fail}),
        "positives_per_good_die": sorted({int(slot["structured"]) for slot in good}),
        "filename_quality_mismatches": [],
        "separation": {
            "good_background_fail_records_max": good_max,
            "fail_unlisted_fail_records_max": unlisted_max,
            "structured_fail_records_min": structured_min,
            "gap_holds": structured_min > good_max and structured_min > unlisted_max,
            "rows_where_sidecar_label_differs_from_fail_records_gap": disagree,
        },
        "per_die": seen,
        "unused_truth_keys": sorted(truth_keys),
    }


def _signature_mismatches(summary: dict[str, object], expected: dict) -> list[str]:
    mismatches = []
    for key in ("rows", "positives", "negatives", "good_dies", "fail_dies"):
        if summary[key] != expected.get(key):
            mismatches.append(f"{key} is {summary[key]}, published signature is {expected.get(key)}")
    for key in ("positives_per_fail_die", "positives_per_good_die"):
        if summary[key] != expected.get(key):
            mismatches.append(f"{key} is {summary[key]}, published signature is {expected.get(key)}")
    if summary["filename_quality_mismatches"] != expected.get("filename_quality_mismatches"):
        mismatches.append("filename quality does not match the sidecar quality")
    actual = summary["separation"]
    published = expected.get("separation") or {}
    for key in (
        "structured_fail_records_min",
        "gap_holds",
        "rows_where_sidecar_label_differs_from_fail_records_gap",
        "good_background_fail_records_max",
        "fail_unlisted_fail_records_max",
    ):
        if actual[key] != published.get(key):
            mismatches.append(f"separation.{key} is {actual[key]}, published signature is {published.get(key)}")
    return mismatches


def _check_manifest(manifest: dict, summary: dict[str, object]) -> dict[str, object]:
    logs = manifest.get("logs")
    if not isinstance(logs, list):
        raise DatasetPairingError("manifest has no log list")
    if len(logs) != int(summary["good_dies"]) + int(summary["fail_dies"]):
        raise DatasetPairingError(
            f"manifest lists {len(logs)} logs and the pattern table has "
            f"{int(summary['good_dies']) + int(summary['fail_dies'])} dies"
        )
    by_key = {}
    for log in logs:
        by_key[(str(log.get("lot_id")), str(log.get("die_id")), str(log.get("quality")))] = log
    compare_failures_on_good = 0
    for (lot_directory, die_filename), slot in summary["per_die"].items():
        parts = lot_directory.split("_")
        lot_key = "_".join(parts[:2])
        gt_die = str(slot["gt_die"])
        log = by_key.get((lot_key, gt_die, str(slot["quality"])))
        if log is None:
            raise DatasetPairingError(f"manifest has no log for {lot_directory}/{die_filename}")
        listed = log.get("failing_patterns") or []
        if slot["quality"] == "GOOD" and listed and int(slot["structured"]) == 0:
            compare_failures_on_good += 1
    if compare_failures_on_good == 0:
        raise DatasetPairingError(
            "manifest failing_patterns agree with the structured labels on every good die. "
            "That is not this dataset: good dies have compare mismatches and no structured failures."
        )
    return {
        "logs": len(logs),
        "good_dies_with_compare_failures_and_no_structured_label": compare_failures_on_good,
        "manifest_failing_patterns_are_structured_labels": False,
    }
