"""Load the synthetic PMIC workbook and flag bad values. The source file is never modified."""
from pathlib import Path
import pandas as pd

REQUIRED = ["LOT", "WAFER", "X", "Y", "ECID", "SITE", "TEMP_C", "IDDQ_UA", "SOFT_BIN", "TEST_TIME_MS"]


def load_wafer_sort(path: str | Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name="WaferSort_Datalog")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    df["BAD_TEST_TIME"] = ~(df["TEST_TIME_MS"] > 0)
    df["BAD_IDDQ"] = ~(df["IDDQ_UA"] > 0)
    return df


def summary(df: pd.DataFrame) -> dict:
    return {
        "dies": int(len(df)),
        "wafers": int(df["WAFER"].nunique()),
        "duplicate_ecid": int(df["ECID"].duplicated().sum()),
        "bad_test_time": int(df["BAD_TEST_TIME"].sum()),
        "bad_iddq": int(df["BAD_IDDQ"].sum()),
        "median_iddq_ua": round(float(df["IDDQ_UA"].median()), 2),
    }
