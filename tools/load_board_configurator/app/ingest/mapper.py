"""Header detection and column mapping (synonym table + stdlib fuzzy match)."""
import difflib, re

FIELDS = ("Pin_Name", "Pin_Type", "Data_Rate_Mbps", "Voltage_V", "Group_Port", "Diff_Partner")
SYNONYMS = {
    "Pin_Name": ["pin name", "pinname", "pin", "signal", "signal name", "net", "net name", "ball name", "port name", "pad", "pad name", "name"],
    "Pin_Type": ["pin type", "type", "direction", "dir", "io", "i o", "io type", "signal type"],
    "Data_Rate_Mbps": ["data rate mbps", "data rate", "datarate", "rate", "speed", "bit rate", "bitrate", "frequency", "freq", "mhz", "mbps", "gbps", "gt s", "max rate", "max speed"],
    "Voltage_V": ["voltage v", "voltage", "vdd", "io voltage", "level", "vio", "volts", "io level", "supply voltage"],
    "Group_Port": ["group port", "group", "interface", "bus", "block", "port", "port group", "function"],
    "Diff_Partner": ["diff partner", "partner", "pair", "complement", "mate", "diff pair", "differential partner"],
}
UNIT_WORDS = {"mbps", "gbps", "kbps", "mhz", "ghz", "khz", "mt", "gt", "s", "v", "mv", "volt", "volts"}
CONFIRM_BELOW = 0.9


def norm(h):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(h if h is not None else ""))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def score(header, field):
    """1.0 exact canonical name, 0.95 synonym, 0.9 synonym plus a unit word, < 0.9 fuzzy (needs confirmation)."""
    h = norm(header)
    if not h:
        return 0.0
    if str(header).strip() == field:
        return 1.0
    syn = SYNONYMS[field]
    if h in syn or h.replace(" ", "") in [s.replace(" ", "") for s in syn]:
        return 0.95
    stripped = " ".join(w for w in h.split() if w not in UNIT_WORDS)
    if stripped and stripped != h and stripped in syn:
        return 0.9
    best = max(difflib.SequenceMatcher(None, h, s).ratio() for s in syn)
    if any(len(s) > 3 and set(s.split()) <= set(h.split()) for s in syn):
        best = max(best, 0.85)
    return round(min(best, 0.89), 2) if best >= 0.75 else 0.0


def map_columns(headers):
    """Greedy one-to-one assignment, best score first. Returns {field: (column index, confidence)}."""
    cands = sorted(((score(h, f), -i, -FIELDS.index(f), i, f) for i, h in enumerate(headers) for f in FIELDS), reverse=True)
    out, used = {}, set()
    for s, _, _, i, f in cands:
        if s > 0 and f not in out and i not in used:
            out[f] = (i, s)
            used.add(i)
    return out


def header_row(raw, scan=20):
    """Index of the row with the most recognised column names (skips title banners and blank rows)."""
    best, best_key = 0, (-1.0, -1)
    for i in range(min(scan, len(raw))):
        cells = [c for c in raw.iloc[i].tolist()]
        m = map_columns(["" if _blank(c) else str(c) for c in cells])
        key = (round(sum(s for _, s in m.values()), 2), sum(not _blank(c) for c in cells))
        if key > best_key:
            best, best_key = i, key
    return best, best_key[0]


def _blank(c):
    return c is None or (isinstance(c, float) and c != c) or str(c).strip() == ""
