"""Reproduce the live Random Forest prior and write the explainability audit."""

from evaluation.rf_audit import run_rf_audit, write_rf_audit_reports


def main() -> None:
    results = run_rf_audit()
    write_rf_audit_reports(results)
    if not results["protected_files_unchanged"]:
        raise SystemExit("The audit changed a protected file.")


if __name__ == "__main__":
    main()
