"""
M2 - Pin-list analyser (app/engine/pins.py).

Split out of lb_configurator.py with the SAME function names and behaviour (analyse_pins, pin_summary), plus:
  M2.1  read_pinlist()   safe upload reader: .xlsx / .csv only, 5 MB cap, read-only Excel, no pickle/eval, no paths echoed
  M2.2  analyse_pins()   the existing rules (missing column / name / type, unknown type, duplicate, rate, differential pairs)
  M2.3  optional columns Peak_Current_A and Connected (Y/N); unconnected pins are skipped by mapping_pins()
  M2.4  pin_summary()    totals by type and group, differential pair count, max rate (+ pairs by group, coverage note)
Without the optional columns the output is identical to the legacy functions (tests/test_pins.py proves it).
"""
from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union

import numpy as np
import pandas as pd

DIGITAL = {"DIG_IN", "DIG_OUT", "DIG_IO", "CLK", "DIFF_P", "DIFF_N"}
ANALOG = {"ANALOG_IN", "ANALOG_OUT"}
VALID_TYPES = DIGITAL | ANALOG | {"UTILITY"}
GROUP_BY_PREFIX = {"DDR": "DDR", "SERDES": "SERDES", "SCAN": "SCAN", "GPIO": "GPIO", "SPI": "SPI", "I2C": "I2C",
                   "REFCLK": "REFCLK", "ADC": "ADC", "DAC": "DAC", "T": "JTAG", "UTIL": "UTILITY"}

ALLOWED_EXTENSIONS = (".xlsx", ".csv")
MAX_BYTES = 5 * 1024 * 1024            # upload size cap
MAX_ROWS = 50_000                      # a real pin list is a few thousand at most
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024  # guards against zip bombs inside .xlsx
YES, NO = {"Y", "YES", "TRUE", "1"}, {"N", "NO", "FALSE", "0"}


# ----------------------------------------------------------------------------- legacy rules (verbatim logic)
def _analyse_core(pins):
    """Return (clean_df, issues). issues: list of dict(level, pin, issue). level ERROR blocks the run."""
    issues = []
    df = pins.copy()
    need = ["Pin_Name", "Pin_Type"]
    for c in need:
        if c not in df.columns:
            issues.append(dict(level="ERROR", pin="*", issue=f"Required column missing: {c}"))
    if any(i["level"] == "ERROR" for i in issues):
        return df, issues
    for c, d in [("Group_Port", None), ("Data_Rate_Mbps", np.nan), ("Voltage_V", np.nan), ("Diff_Partner", None), ("Direction", None)]:
        if c not in df.columns:
            df[c] = d
            if c in ("Data_Rate_Mbps",):
                issues.append(dict(level="WARNING", pin="*", issue=f"Column {c} absent - digital pins cannot be speed-checked"))
    df["Pin_Name"] = df["Pin_Name"].astype("string").str.strip()
    df["Pin_Type"] = df["Pin_Type"].astype("string").str.strip().str.upper()
    for r in df.itertuples():
        nm = r.Pin_Name if isinstance(r.Pin_Name, str) and r.Pin_Name else None
        if nm is None:
            issues.append(dict(level="ERROR", pin=f"row {r.Index + 2}", issue="Missing Pin_Name")); continue
        if not isinstance(r.Pin_Type, str) or r.Pin_Type in ("", "<NA>"):
            issues.append(dict(level="ERROR", pin=nm, issue="Missing Pin_Type"))
        elif r.Pin_Type not in VALID_TYPES:
            issues.append(dict(level="ERROR", pin=nm, issue=f"Unknown Pin_Type '{r.Pin_Type}' (valid: {', '.join(sorted(VALID_TYPES))})"))
    dup = df[df["Pin_Name"].notna() & df["Pin_Name"].duplicated(keep=False)]
    for nm in dup["Pin_Name"].unique():
        issues.append(dict(level="ERROR", pin=nm, issue=f"Duplicate pin definition ({int((dup.Pin_Name == nm).sum())} rows)"))
    rate = pd.to_numeric(df["Data_Rate_Mbps"], errors="coerce")
    for i, r in df.iterrows():
        t = r["Pin_Type"]
        raw = r["Data_Rate_Mbps"]
        if t in DIGITAL:
            if pd.isna(rate[i]):
                issues.append(dict(level="ERROR", pin=r["Pin_Name"], issue=f"Missing/non-numeric Data_Rate_Mbps ('{raw}')" if not pd.isna(raw) else "Missing Data_Rate_Mbps"))
            elif rate[i] < 0:
                issues.append(dict(level="ERROR", pin=r["Pin_Name"], issue="Negative data rate"))
            if pd.isna(pd.to_numeric(r["Voltage_V"], errors="coerce")):
                issues.append(dict(level="WARNING", pin=r["Pin_Name"], issue="Voltage_V missing - IO voltage compatibility not checked"))
        if t in ANALOG and pd.isna(r["Group_Port"]):
            pass
    df["Data_Rate_Mbps"] = rate
    df["Voltage_V"] = pd.to_numeric(df["Voltage_V"], errors="coerce")
    # group derive
    def grp(r):
        if isinstance(r["Group_Port"], str) and r["Group_Port"].strip():
            return r["Group_Port"].strip().upper()
        n = str(r["Pin_Name"]).upper()
        for k in sorted(GROUP_BY_PREFIX, key=len, reverse=True):
            if n.startswith(k):
                return GROUP_BY_PREFIX[k]
        return "OTHER"
    miss_g = df["Group_Port"].isna().sum()
    df["Group_Port"] = df.apply(grp, axis=1)
    if miss_g:
        issues.append(dict(level="WARNING", pin="*", issue=f"{miss_g} pins had no Group_Port; derived from name prefix"))
    # differential pairs
    names = set(df["Pin_Name"].dropna())
    partner = {}
    for r in df.itertuples():
        if r.Pin_Type in ("DIFF_P", "DIFF_N") and isinstance(r.Pin_Name, str):
            p = r.Diff_Partner if isinstance(r.Diff_Partner, str) and r.Diff_Partner.strip() else None
            if p is None:
                if r.Pin_Name.endswith("_P"): p = r.Pin_Name[:-2] + "_N"
                elif r.Pin_Name.endswith("_N"): p = r.Pin_Name[:-2] + "_P"
            partner[r.Pin_Name] = p
    ptype = dict(zip(df["Pin_Name"], df["Pin_Type"]))
    for n, p in partner.items():
        if p is None or p not in names:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential pin has no partner pin in the list ({p})"))
        elif ptype[n] == ptype[p]:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential partner {p} has the same polarity ({ptype[n]})"))
        elif partner.get(p) != n:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential pairing not reciprocal with {p}"))
    df["Diff_Partner"] = df["Pin_Name"].map(partner)
    return df, issues


def _summary_core(df):
    d = df.copy()
    return dict(total=len(d), by_type=d["Pin_Type"].value_counts().to_dict(), by_group=d["Group_Port"].value_counts().to_dict(),
                diff_pairs=int((d["Pin_Type"] == "DIFF_P").sum()),
                max_rate_mbps=float(d["Data_Rate_Mbps"].max()) if d["Data_Rate_Mbps"].notna().any() else None)


# ----------------------------------------------------------------------------- M2.3 optional columns
def _optional_columns(df: pd.DataFrame, issues: list) -> pd.DataFrame:
    """Validate Connected (Y/N) and Peak_Current_A.  Only runs when the column exists, so old files are untouched."""
    def who(i):
        nm = df.at[i, "Pin_Name"]
        return nm if isinstance(nm, str) and nm else f"row {i + 2}"

    if "Connected" in df.columns:
        raw = df["Connected"].astype("string").str.strip().str.upper()
        out, blank = [], 0
        for i, v in raw.items():
            if pd.isna(v) or v == "":
                out.append("Y"); blank += 1
            elif v in YES:
                out.append("Y")
            elif v in NO:
                out.append("N")
            else:
                out.append("Y")
                issues.append(dict(level="WARNING", pin=who(i), issue=f"Connected must be Y or N (got '{v}'); treated as Y"))
        df["Connected"] = out
        if blank:
            issues.append(dict(level="WARNING", pin="*", issue=f"{blank} pins have a blank Connected value; treated as connected"))
        conn = dict(zip(df["Pin_Name"], df["Connected"]))
        seen = set()
        for r in df.itertuples():
            p = r.Diff_Partner
            if isinstance(r.Pin_Name, str) and isinstance(p, str) and p in conn and (p, r.Pin_Name) not in seen:
                seen.add((r.Pin_Name, p))
                if conn[r.Pin_Name] != conn[p]:
                    issues.append(dict(level="ERROR", pin=r.Pin_Name,
                                       issue=f"Differential pair {r.Pin_Name}/{p} is half connected (both pins must be Y or both N)"))
    if "Peak_Current_A" in df.columns:
        num = pd.to_numeric(df["Peak_Current_A"], errors="coerce")
        for i, raw_v, v in zip(df.index, df["Peak_Current_A"], num):
            if pd.isna(v) and not pd.isna(raw_v) and str(raw_v).strip() != "":
                issues.append(dict(level="WARNING", pin=who(i), issue=f"Peak_Current_A is not a number ('{raw_v}'); ignored"))
            elif not pd.isna(v) and v < 0:
                issues.append(dict(level="ERROR", pin=who(i), issue="Negative Peak_Current_A"))
        df["Peak_Current_A"] = num
        have, n = int(num.notna().sum()), len(df)
        if have == 0:
            issues.append(dict(level="WARNING", pin="*", issue="Peak_Current_A column is present but empty; no pin is current-checked"))
        elif have < n:
            issues.append(dict(level="WARNING", pin="*", issue=f"Peak_Current_A given for {have} of {n} pins; the others are not current-checked"))
    return df


def analyse_pins(pins):
    """Return (clean_df, issues).  Same contract as the legacy function; ERROR issues block the run."""
    df, issues = _analyse_core(pins)
    if any(str(i["issue"]).startswith("Required column missing") for i in issues):
        return df, issues                                   # structural failure: nothing more can be checked
    if "Connected" in df.columns or "Peak_Current_A" in df.columns:
        df = _optional_columns(df, issues)
    return df, issues


def mapping_pins(df: pd.DataFrame) -> pd.DataFrame:
    """Pins that must be mapped to tester cards: unconnected pins (Connected = N) are skipped."""
    if "Connected" not in df.columns:
        return df
    return df[df["Connected"] != "N"].reset_index(drop=True)


# ----------------------------------------------------------------------------- M2.4 summary
def coverage_note(df: pd.DataFrame) -> str:
    n = len(df)
    bits = []
    if "Peak_Current_A" in df.columns:
        have = int(df["Peak_Current_A"].notna().sum())
        bits.append(f"Peak current given for {have} of {n} pins ({have / n:.0%})" if n else "No pins")
    else:
        bits.append("No per-pin peak current supplied (optional column Peak_Current_A)")
    if "Connected" in df.columns:
        nc = int((df["Connected"] == "N").sum())
        bits.append(f"{nc} unconnected pin(s) skipped from card mapping" if nc else "All pins marked connected")
    else:
        bits.append("No Connected column: all pins treated as connected")
    return "; ".join(bits) + "."


def pin_summary(df):
    s = _summary_core(df)
    pairs = df[df["Pin_Type"] == "DIFF_P"]
    s["diff_pairs_by_group"] = pairs["Group_Port"].value_counts().to_dict()
    s["connected"] = int((df["Connected"] != "N").sum()) if "Connected" in df.columns else len(df)
    s["unconnected"] = len(df) - s["connected"]
    s["peak_current_pins"] = int(df["Peak_Current_A"].notna().sum()) if "Peak_Current_A" in df.columns else 0
    s["coverage_note"] = coverage_note(df)
    return s


# ----------------------------------------------------------------------------- M2.1 safe upload reader
@dataclass
class PinListResult:
    pins: Optional[pd.DataFrame] = None
    rails: Optional[pd.DataFrame] = None
    issues: List[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.pins is not None and not any(i["level"] == "ERROR" for i in self.issues)


def _reject(msg: str) -> PinListResult:
    return PinListResult(issues=[dict(level="ERROR", pin="*", issue=msg)])


def _sheet_to_df(ws) -> pd.DataFrame:
    rows = ws.iter_rows(values_only=True)
    try:
        header = next(rows)
    except StopIteration:
        return pd.DataFrame()
    keep = [i for i, h in enumerate(header) if h is not None and str(h).strip() != ""]
    names = [str(header[i]).strip() for i in keep]
    data = []
    for k, r in enumerate(rows):
        if k >= MAX_ROWS:
            raise ValueError("too many rows")
        vals = [r[i] if i < len(r) else None for i in keep]
        if any(v is not None and str(v).strip() != "" for v in vals):
            data.append(vals)
    return pd.DataFrame(data, columns=names)


def read_pinlist(source: Union[str, Path, bytes, io.BytesIO], filename: Optional[str] = None,
                 max_bytes: int = MAX_BYTES) -> PinListResult:
    """
    Read an uploaded pin list.  source = a file path, raw bytes, or a BytesIO (give filename for the last two).
    Accepts only .xlsx (sheet 'Pins', optional 'Rails') and .csv.  Never raises for bad input and never echoes paths.
    """
    try:
        if isinstance(source, (str, Path)):
            p = Path(source)
            filename = filename or p.name
            if not p.is_file():
                return _reject("The uploaded file could not be found.")
            with open(p, "rb") as f:
                data = f.read(max_bytes + 1)
        elif isinstance(source, io.BytesIO):
            data = source.read(max_bytes + 1)
        else:
            data = bytes(source)
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            return _reject("Only .xlsx and .csv files are accepted.")
        if len(data) > max_bytes:
            return _reject(f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit.")
        if not data:
            return _reject("The file is empty.")
        return _read_csv(data) if ext == ".csv" else _read_xlsx(data)
    except Exception as e:      # last-resort net: report the type only, never the content or a path
        return _reject(f"The file could not be read ({type(e).__name__}).")


def _read_csv(data: bytes) -> PinListResult:
    if b"\x00" in data:
        return _reject("The file does not look like a text CSV file.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        sep = dialect.delimiter
    except csv.Error:
        sep = ","
    df = pd.read_csv(io.StringIO(text), sep=sep, nrows=MAX_ROWS + 1, dtype=object, keep_default_na=True)
    if len(df) > MAX_ROWS:
        return _reject("The pin list has too many rows.")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all")
    return PinListResult(pins=df.reset_index(drop=True))


def _read_xlsx(data: bytes) -> PinListResult:
    if data[:4] != b"PK\x03\x04":
        return _reject("The file is not a valid .xlsx workbook.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in zf.infolist()) > MAX_UNZIPPED_BYTES:
            return _reject("The workbook expands to an unreasonable size and was rejected.")
    except zipfile.BadZipFile:
        return _reject("The file is not a valid .xlsx workbook.")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        by_lower = {n.lower(): n for n in wb.sheetnames}
        issues: List[dict] = []
        if "pins" in by_lower:
            pins_name = by_lower["pins"]
        elif len(wb.sheetnames) == 1:
            pins_name = wb.sheetnames[0]
            issues.append(dict(level="WARNING", pin="*", issue="No sheet named 'Pins'; the only sheet was used"))
        else:
            return _reject("The workbook has no sheet named 'Pins'.")
        pins = _sheet_to_df(wb[pins_name])
        rails = _sheet_to_df(wb[by_lower["rails"]]) if "rails" in by_lower else None
    finally:
        wb.close()
    return PinListResult(pins=pins, rails=rails, issues=issues)


# ----------------------------------------------------------------------------- one call for the API / app
@dataclass
class PinAnalysis:
    ok: bool
    pins: Optional[pd.DataFrame]          # cleaned, all pins
    mapping_pins: Optional[pd.DataFrame]  # connected pins only: what goes to the planner
    rails: Optional[pd.DataFrame]
    issues: pd.DataFrame                  # columns level, pin, issue
    summary: dict


def analyse_pinlist(source, filename: Optional[str] = None, max_bytes: int = MAX_BYTES) -> PinAnalysis:
    """read_pinlist + analyse_pins + pin_summary in one call.  Never raises."""
    res = read_pinlist(source, filename, max_bytes)
    cols = ["level", "pin", "issue"]
    if res.pins is None:
        return PinAnalysis(False, None, None, None, pd.DataFrame(res.issues, columns=cols), {})
    df, issues = analyse_pins(res.pins)
    issues = list(res.issues) + issues
    bad = any(i["level"] == "ERROR" for i in issues)
    summ = pin_summary(df) if "Pin_Type" in df.columns and "Group_Port" in df.columns else {}
    return PinAnalysis(not bad, df, None if bad else mapping_pins(df), res.rails,
                       pd.DataFrame(issues, columns=cols), summ)
