"""Run the Phase 11 hybrid evaluation and write only Phase 11 artifacts."""

from evaluation.hybrid_policy import run_hybrid_evaluation, write_hybrid_reports


def main() -> None:
    results = run_hybrid_evaluation()
    write_hybrid_reports(results)
    if not results["protected_files_unchanged"]:
        raise SystemExit("protected files changed")
    if not results["endpoint_equivalence_passed"]:
        raise SystemExit("endpoint equivalence failed")
    if results["production_policy_unchanged"] != "ml_adaptive":
        raise SystemExit("production policy changed")


if __name__ == "__main__":
    main()
