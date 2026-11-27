"""Run the Phase 10 workflow validation and write its report."""

from evaluation.phase10_end_to_end import run_phase10, write_phase10_reports


def main() -> None:
    results = run_phase10()
    write_phase10_reports(results)
    if not results["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
