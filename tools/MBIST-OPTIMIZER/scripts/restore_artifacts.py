#!/usr/bin/env python
"""Restore MBIST-OPTIMIZER binary artifacts from a local bundle and verify them."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.artifacts.manifest import ManifestError, default_manifest_path  # noqa: E402
from app.artifacts.restore import restore_artifacts  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle",
        default=os.environ.get("MBIST_ARTIFACT_BUNDLE") or None,
        type=Path,
        help="Local directory whose layout mirrors project-relative artifact paths. Defaults to MBIST_ARTIFACT_BUNDLE.",
    )
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument(
        "--mandatory-only",
        action="store_true",
        help="Verify and restore only mandatory artifacts. Optional and test-only files are ignored if absent.",
    )
    args = parser.parse_args()
    if args.bundle is None:
        parser.error("--bundle or MBIST_ARTIFACT_BUNDLE is required")

    project_root = args.project_root.resolve()
    manifest_path = args.manifest.resolve() if args.manifest else default_manifest_path(project_root)
    try:
        report = restore_artifacts(
            project_root,
            args.bundle,
            manifest_path,
            verify_only=args.verify_only,
            require_optional=not args.mandatory_only,
        )
    except ManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report.to_dict(), indent=2))
    if report.missing:
        print("MISSING:", *report.missing, sep="\n  ")
    if report.unexpected:
        print("UNEXPECTED:", *report.unexpected, sep="\n  ")
    if report.mismatched:
        print("MISMATCHED:")
        for item in report.mismatched:
            print(f"  {item['path']}")
    if report.bundle_missing:
        print("BUNDLE MISSING:", *report.bundle_missing, sep="\n  ")
    if report.bundle_mismatched:
        print("BUNDLE MISMATCHED:")
        for item in report.bundle_mismatched:
            print(f"  {item['path']}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
