"""read -> choose sheet -> find header -> map columns -> normalise -> infer -> report."""
import os

import numpy as np
import pandas as pd

from . import infer, mapper, normalise
from .mapper import FIELDS
from .reader import IngestError, read_tables

ALLOWED_EXTENSIONS = (".xlsx", ".csv", ".tsv", ".txt", ".json")
RAIL_COLUMNS = ("Rail_Name", "Voltage_V", "Max_Current_A", "Low_Noise", "Ball_Count")
RAIL_SYN = {"Rail_Name": ["rail name", "rail", "supply", "power rail", "name"], "Voltage_V": ["voltage v", "voltage", "volts", "v"],
            "Max_Current_A": ["max current a", "max current", "current", "current a", "imax"], "Low_Noise": ["low noise"],
            "Ball_Count": ["ball count", "balls", "pin count", "pins"]}


def _blank(c):
    return c is None or (not isinstance(c, str) and pd.isna(c)) or str(c).strip() == ""


def _table(raw, hdr):
    """Data rows under the header; keeps the file row number (1-based) as the index source."""
    headers = [("" if _blank(c) else str(c).strip()) for c in raw.iloc[hdr].tolist()]
    body = raw.iloc[hdr + 1:]
    body = body[[not all(_blank(c) for c in r) for r in body.itertuples(index=False)]]
    return headers, body


def read_rails(raw):
    """Rails sheet -> DataFrame with the engine's columns. Raises when a required column is missing."""
    best = None
    for i in range(min(20, len(raw))):
        cells = [mapper.norm(c) if not _blank(c) else "" for c in raw.iloc[i]]
        found = {f: next((k for s in syn for k, c in enumerate(cells) if c == s), None) for f, syn in RAIL_SYN.items()}
        n = sum(v is not None for v in found.values())
        if best is None or n > best[0]:
            best = (n, i, found)
    _, hdr, found = best or (0, 0, {f: None for f in RAIL_SYN})
    miss = sorted(f for f in ("Rail_Name", "Voltage_V", "Max_Current_A", "Ball_Count") if found.get(f) is None)
    if miss:
        raise IngestError("Rails sheet is missing required column(s): " + ", ".join(miss), 422)
    _, body = _table(raw, hdr)
    return check_rails([{f: (r[found[f]] if found[f] is not None else None) for f in RAIL_COLUMNS} for r in body.values.tolist()])


def check_rails(rows):
    out, seen = [], set()
    if not rows or len(rows) > 64:
        raise IngestError("Give between 1 and 64 power rails", 422)
    for r in rows:
        name = str(r.get("Rail_Name") if not _blank(r.get("Rail_Name")) else "").strip()
        if not name or name.upper() in seen or len(name) > 64:
            raise IngestError("Every rail needs a unique name", 422)
        seen.add(name.upper())
        v, _ = normalise.volts(r.get("Voltage_V"))
        try:
            cur, balls = float(r.get("Max_Current_A")), float(r.get("Ball_Count"))
        except (TypeError, ValueError):
            raise IngestError(f"Rail {name}: current and ball count must be numbers", 422)
        if v is None or not (0 < v <= 100) or not (0 < cur <= 1000) or not (1 <= balls <= 100000) or balls != int(balls):
            raise IngestError(f"Rail {name}: voltage, current or ball count is out of range", 422)
        low = str(r.get("Low_Noise") or "N").strip().upper()
        out.append(dict(Rail_Name=name, Voltage_V=v, Max_Current_A=cur, Low_Noise="Y" if low in ("Y", "YES", "TRUE", "1") else "N", Ball_Count=int(balls)))
    return pd.DataFrame(out, columns=list(RAIL_COLUMNS))


def _choose_sheet(tables, sheet):
    if sheet:
        if sheet not in tables:
            raise IngestError("That sheet is not in the file", 422)
        return sheet
    cands = [n for n in tables if n.strip().lower() != "rails" and len(tables[n])]
    if not cands:
        raise IngestError("The file has no pin rows")
    for n in cands:
        if n.strip().lower() == "pins":
            return n
    return max(cands, key=lambda n: mapper.header_row(tables[n])[1])


def ingest(filename, data, mapping=None, sheet=None):
    """Return dict(pins, rails, report). `mapping` = {field: source column name | ""} confirmed by the user."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestError("Accepted files: " + ", ".join(ALLOWED_EXTENSIONS), 415)
    if not data:
        raise IngestError("The file is empty")
    try:
        tables, info = read_tables(ext, data)
        sheet = _choose_sheet(tables, sheet)
        raw = tables[sheet]
        hdr, _ = mapper.header_row(raw)
        headers, body = _table(raw, hdr)
    except IngestError:
        raise
    except Exception:                                  # noqa: BLE001 - never echo parser text or paths
        raise IngestError("Could not read the file as a pin list")
    if body.empty:
        raise IngestError("The file has no pin rows")

    # ---- columns
    auto = mapper.map_columns(headers)
    if mapping is not None:
        chosen = {}
        for f, col in mapping.items():
            if f not in FIELDS or (col and col not in headers):
                raise IngestError("Unknown field or column in the mapping", 422)
            if col:
                chosen[f] = (headers.index(col), 1.0)
        if len({i for i, _ in chosen.values()}) != len(chosen):
            raise IngestError("One column cannot be used for two fields", 422)
    else:
        chosen = auto
    notes, inferred = [], []
    pending = [f for f, (_, s) in chosen.items() if s < mapper.CONFIRM_BELOW]
    colmap = [dict(field=f, column=headers[chosen[f][0]] if f in chosen else None, confidence=chosen[f][1] if f in chosen else 0.0,
                   confirm=f in pending) for f in FIELDS]
    report = dict(format=info["format"], delimiter=info["delimiter"], encoding=info["encoding"], sheet=sheet,
                  sheets=list(tables), header_row=hdr + 1, columns=headers, mapping=colmap, notes=notes, inferred=inferred,
                  rows_read=len(body), rows_dropped=0, needs_mapping="Pin_Name" not in chosen or bool(pending),
                  suggested_rails=[], signature="|".join(mapper.norm(h) for h in headers))
    if hdr:
        notes.append(f"Skipped {hdr} title/blank row(s) above the header")
    used = {i for i, _ in chosen.values()}
    ignored = [h for i, h in enumerate(headers) if h and i not in used]
    if ignored:
        notes.append("Columns not used: " + ", ".join(ignored[:12]))

    rails = None
    rsheet = next((n for n in tables if n.strip().lower() == "rails" and n != sheet), None)
    if rsheet:
        rails = read_rails(tables[rsheet])

    if "Pin_Name" not in chosen:
        notes.append("No pin-name column recognised: choose it in the column mapping")
        return dict(pins=pd.DataFrame(), rails=rails, report=report)

    cols = {f: body.iloc[:, i].tolist() for f, (i, _) in chosen.items()}
    n = len(body)
    names = ["" if _blank(v) else str(v).strip() for v in cols["Pin_Name"]]
    recs = [{f: (None if _blank(cols[f][k]) else cols[f][k]) if f in cols else None for f in FIELDS} for k in range(n)]
    rows = (body.index + 1).tolist()
    for k, r in enumerate(recs):
        r["Pin_Name"] = names[k] or None

    changed = {}
    def note(msg):
        changed[msg] = changed.get(msg, 0) + 1

    # ---- pin types, power and ground pins
    has_type = "Pin_Type" in chosen
    power, drop = {}, []
    for k, r in enumerate(recs):
        nm = r["Pin_Name"] or ""
        if has_type:
            if r["Pin_Type"] is None:
                continue
            raw_t = str(r["Pin_Type"]).strip()
            t = normalise.type_word(raw_t)
            if t == "DIFF":
                g = infer.guess_type(nm)
                t = g if g in ("DIFF_P", "DIFF_N") else None
            if t is None:
                r["Pin_Type"] = raw_t
                continue
            if t != raw_t.upper():
                note(f"Pin type '{raw_t}' read as {t}")
        else:
            t = infer.guess_type(nm)
            if t is None:
                continue
        if t in ("POWER", "GROUND"):
            drop.append(k)
            if t == "POWER":
                p = power.setdefault(infer.rail_base(nm), dict(Rail_Name=infer.rail_base(nm), Voltage_V=None, Max_Current_A=None, Low_Noise="N", Ball_Count=0))
                p["Ball_Count"] += 1
                if r["Voltage_V"] is not None and p["Voltage_V"] is None:
                    p["Voltage_V"] = normalise.volts(r["Voltage_V"])[0]
        else:
            r["Pin_Type"] = t
    if not has_type:
        inferred.append("Pin_Type guessed from pin names (no type column). Check the preview table.")
    if drop:
        notes.append(f"{len(drop)} power/ground pin(s) are not signal pins: removed from the pin list")
        report["rows_dropped"] = len(drop)
        report["suggested_rails"] = list(power.values())

    # ---- units
    comma_dec = info["delimiter"] in (";", "tab", "|")
    runit = normalise.header_unit(headers[chosen["Data_Rate_Mbps"][0]], "rate") if "Data_Rate_Mbps" in chosen else ""
    vunit = normalise.header_unit(headers[chosen["Voltage_V"][0]], "volt") if "Voltage_V" in chosen else ""
    for r in recs:
        if r["Data_Rate_Mbps"] is not None:
            grp = f"{r['Group_Port'] or ''} {r['Pin_Name'] or ''}".upper()
            val, why = normalise.rate_mbps(r["Data_Rate_Mbps"], comma_dec, runit, 2 if grp.strip().startswith(("DDR", "LPDDR")) else 1)
            if val is not None:
                r["Data_Rate_Mbps"] = val
                if why:
                    note("Data rate: " + why)
        if r["Voltage_V"] is not None:
            val, why = normalise.volts(r["Voltage_V"], comma_dec, vunit)
            if val is not None:
                r["Voltage_V"] = val
                if why:
                    note("Voltage: " + why)

    keep = [k for k in range(n) if k not in set(drop)]
    recs, rows = [recs[k] for k in keep], [rows[k] for k in keep]
    if not recs:
        raise IngestError("No signal pins were found in the file")

    # ---- missing columns
    if "Data_Rate_Mbps" not in chosen:
        hit = 0
        for r in recs:
            prefix, rate = infer.default_rate(r["Pin_Name"], r["Group_Port"])
            if rate is None and r["Pin_Type"] in ("ANALOG_IN", "ANALOG_OUT", "UTILITY"):
                rate = 0
            if rate is not None:
                r["Data_Rate_Mbps"] = rate
                hit += 1
        inferred.append(f"Data rate filled from the default table by name prefix for {hit} of {len(recs)} pins (no rate column). These are assumptions: confirm with DFT.")
    if "Voltage_V" not in chosen:
        inferred.append("No voltage column: IO voltage compatibility is NOT checked.")
    if "Group_Port" not in chosen:
        for r in recs:
            if r["Pin_Name"]:
                r["Group_Port"] = infer.guess_group(r["Pin_Name"])
        inferred.append("No group column: groups are derived from pin-name prefixes.")

    # ---- differential pairs written as +/- or _DP/_DN
    nameset = {r["Pin_Name"] for r in recs if r["Pin_Name"]}
    for r in recs:
        nm = r["Pin_Name"]
        if nm and r["Pin_Type"] in ("DIFF_P", "DIFF_N") and r["Diff_Partner"] is None and not nm.endswith(("_P", "_N")):
            p = infer.pair_partner(nm, nameset)
            if p:
                r["Diff_Partner"] = p
                note("Differential partner taken from the name suffix")

    notes.extend(f"{m} ({c} pins)" for m, c in changed.items())
    pins = pd.DataFrame(recs, columns=list(FIELDS), index=pd.Index([x - 2 for x in rows]))
    pins["Voltage_V"] = pins["Voltage_V"].where(pins["Voltage_V"].notna(), np.nan)
    for c in ("Pin_Name", "Group_Port", "Diff_Partner"):
        pins[c] = pins[c].map(lambda v: None if v is None else str(v).strip())
    return dict(pins=pins, rails=rails, report=report)
