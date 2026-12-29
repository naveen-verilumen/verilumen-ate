"""Read .csv/.tsv/.txt/.xlsx/.json bytes into raw cell tables. No eval, no pickle, no formulas executed."""
import csv, io, json, zipfile

import pandas as pd

MAX_ROWS = 20000
MAX_COLS = 200
MAX_UNZIPPED = 50 * 1024 * 1024


class IngestError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.msg, self.status = msg, status


def _decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16"), "utf-16"
    if b"\x00" in data:
        raise IngestError("The file looks binary, not a text pin list")
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def _delimiter(text):
    """The delimiter that splits the most lines into the same number (>1) of fields."""
    lines = [ln for ln in text.splitlines()[:60] if ln.strip()]
    best, score = ",", (0, 0)
    for d in (",", ";", "\t", "|"):
        counts = [len(r) for r in csv.reader(lines, delimiter=d)]
        wide = [c for c in counts if c > 1]
        if not wide:
            continue
        mode = max(set(wide), key=wide.count)
        s = (wide.count(mode), mode)
        if s > score:
            best, score = d, s
    return best


def _frame(rows):
    if len(rows) > MAX_ROWS:
        raise IngestError(f"Too many rows (limit {MAX_ROWS})", 413)
    width = max((len(r) for r in rows), default=0)
    if width > MAX_COLS:
        raise IngestError(f"Too many columns (limit {MAX_COLS})", 413)
    return pd.DataFrame([list(r) + [None] * (width - len(r)) for r in rows], dtype=object)


def read_tables(ext, data):
    """Return ({sheet_name: raw DataFrame without header}, info)."""
    if ext == ".xlsx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise IngestError("Workbook is too large when unpacked", 413)
        x = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object, engine="openpyxl", nrows=MAX_ROWS + 1)
        for df in x.values():
            if len(df) > MAX_ROWS or df.shape[1] > MAX_COLS:
                raise IngestError("Workbook has too many rows or columns", 413)
        return x, dict(format="xlsx", delimiter=None, encoding=None)
    text, enc = _decode(data)
    if ext == ".json":
        obj = json.loads(text)
        rails = None
        if isinstance(obj, dict):
            low = {str(k).lower(): v for k, v in obj.items()}
            rails, obj = low.get("rails"), low.get("pins")
        def table(recs):
            if not isinstance(recs, list) or not recs or not all(isinstance(r, dict) for r in recs):
                raise IngestError("JSON must be a list of pin records, or {\"pins\": [...], \"rails\": [...]}")
            cols = list(dict.fromkeys(k for r in recs for k in r))
            return _frame([cols] + [[None if isinstance(r.get(c), (dict, list)) else r.get(c) for c in cols] for r in recs])
        out = {"Pins": table(obj)}
        if rails:
            out["Rails"] = table(rails)
        return out, dict(format="json", delimiter=None, encoding=enc)
    d = _delimiter(text)
    rows = []
    for r in csv.reader(io.StringIO(text), delimiter=d):
        rows.append(r)
        if len(rows) > MAX_ROWS:
            break
    return {"Pins": _frame(rows)}, dict(format=ext[1:], delimiter={"\t": "tab"}.get(d, d), encoding=enc)
