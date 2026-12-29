"""Value normalisation: pin-type words, units inside values, decimal commas."""
import re

TYPES = {"DIG_IN", "DIG_OUT", "DIG_IO", "CLK", "DIFF_P", "DIFF_N", "ANALOG_IN", "ANALOG_OUT", "UTILITY"}
TYPE_SYNONYMS = {
    "DIG_IN": ["IN", "INPUT", "I", "DIGIN", "DIGITAL_IN", "DIGITAL_INPUT"],
    "DIG_OUT": ["OUT", "OUTPUT", "O", "DIGOUT", "DIGITAL_OUT", "DIGITAL_OUTPUT"],
    "DIG_IO": ["IO", "I/O", "INOUT", "IN/OUT", "BIDIR", "BIDI", "BIDIRECTIONAL", "DIGIO", "DIGITAL_IO"],
    "CLK": ["CLOCK"],
    "ANALOG_IN": ["AIN", "ADC", "ANALOG_INPUT", "A_IN"],
    "ANALOG_OUT": ["AOUT", "DAC", "ANALOG_OUTPUT", "A_OUT"],
    "UTILITY": ["RELAY", "GPO", "UTIL"],
}
LOOKUP = {s: t for t, syn in TYPE_SYNONYMS.items() for s in syn}
POWER_WORDS = {"POWER", "PWR", "SUPPLY", "PG"}
GROUND_WORDS = {"GROUND", "GND", "VSS"}
DIFF_WORDS = {"DIFF", "DIFFERENTIAL", "LVDS"}
_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def type_word(v):
    """Return (canonical type | 'POWER' | 'GROUND' | 'DIFF' | None if unknown)."""
    s = re.sub(r"[\s\-]+", "_", str(v).strip().upper())
    if s in TYPES:
        return s
    if s in LOOKUP:
        return LOOKUP[s]
    if s in POWER_WORDS:
        return "POWER"
    if s in GROUND_WORDS:
        return "GROUND"
    return "DIFF" if s in DIFF_WORDS else None


def _number(text, comma_is_decimal):
    s = text.strip()
    if "," in s:
        if re.match(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?(?!\d)", s) and not comma_is_decimal:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    m = re.match(rf"^({_NUM})\s*(.*)$", s)
    return (float(m.group(1)), m.group(2).strip().lower()) if m else (None, "")


def header_unit(header, kind):
    h = str(header or "").lower()
    keys = ("gbps", "gt/s", "gt_s", "ghz", "mhz", "khz", "kbps", "mbps") if kind == "rate" else ("mv",)
    for k in keys:
        if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", h.replace("_", " ")):
            return k
    return ""


def rate_mbps(value, comma_is_decimal=False, default_unit="", bits_per_cycle=1):
    """Return (Mbps | None, note | None). None means: leave the original value so the checker reports it."""
    if isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        num, unit = float(value), ""
    else:
        num, unit = _number(str(value), comma_is_decimal)
    if num is None:
        return None, None
    u = (unit or default_unit).replace(" ", "")
    scale = {"": 1, "m": 1, "mbps": 1, "mbit/s": 1, "mb/s": 1, "mt/s": 1, "g": 1000, "gbps": 1000, "gbit/s": 1000, "gb/s": 1000,
             "gt/s": 1000, "gt_s": 1000, "k": 0.001, "kbps": 0.001, "kbit/s": 0.001}
    if u in ("hz", "khz", "mhz", "ghz"):
        mhz = num * {"hz": 1e-6, "khz": 0.001, "mhz": 1, "ghz": 1000}[u]
        return round(mhz * bits_per_cycle, 6), f"frequency read as data rate x{bits_per_cycle} bit per cycle (assumption)"
    if u not in scale:
        return None, None
    return round(num * scale[u], 6), (f"unit '{u}' converted to Mbps" if scale[u] != 1 else None)


def volts(value, comma_is_decimal=False, default_unit=""):
    if isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        num, unit = float(value), ""
    else:
        s = re.sub(r"^\s*(\d+)[vV](\d+)\s*$", r"\1.\2", str(value))     # 1V8 -> 1.8
        num, unit = _number(s, comma_is_decimal or "," in s)
    if num is None:
        return None, None
    u = (unit or default_unit).replace(" ", "")
    if u == "mv":
        return round(num / 1000, 6), "mV converted to V"
    return (num, None) if u in ("", "v", "volt", "volts") else (None, None)
