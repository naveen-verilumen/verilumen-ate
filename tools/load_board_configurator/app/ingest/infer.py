"""Guesses for missing columns. Every result is flagged 'inferred' by the caller. All tables are assumptions."""
import re

# Default data rates by name prefix (assumption: published interface rates, to be confirmed by DFT).
DEFAULT_RATES = [
    ("LPDDR5", 6400), ("LPDDR4", 4266), ("LPDDR", 4266), ("DDR4", 3200), ("DDR", 3200), ("MIPI", 2500), ("USB3", 5000),
    ("PCIE5", 32000), ("PCIE_GEN5", 32000), ("PCIE4", 16000), ("PCIE_GEN4", 16000), ("PCIE", 8000), ("SERDES", 8000),
    ("REFCLK", 100), ("SCAN", 200), ("GPIO", 100), ("JTAG", 50), ("TDI", 50), ("TDO", 50), ("TCK", 50), ("TMS", 50), ("TRST", 50),
    ("SPI", 50), ("I2C", 1), ("UART", 1), ("RESET", 1), ("RST", 1),
]
POWER_NAME = re.compile(r"^(A|D|P)?V(DD|CC|BAT|PP)[A-Z0-9_]*$|^VDD|^VCC", re.I)
GROUND_NAME = re.compile(r"^(A|D|P)?(GND|VSS)[A-Z0-9_]*$", re.I)


def default_rate(name, group=None):
    for text in (str(group or "").upper(), str(name).upper()):
        for prefix, rate in DEFAULT_RATES:
            if text.startswith(prefix):
                return prefix, rate
    return None, None


def guess_type(name):
    n = str(name).upper()
    if GROUND_NAME.match(n):
        return "GROUND"
    if POWER_NAME.match(n):
        return "POWER"
    if re.search(r"(_P|_DP|\+)$", n):
        return "DIFF_P"
    if re.search(r"(_N|_DN|-)$", n):
        return "DIFF_N"
    for pat, t in ((r"^ADC|^AIN", "ANALOG_IN"), (r"^DAC|^AOUT", "ANALOG_OUT"), (r"CLK|^TCK", "CLK"), (r"^UTIL|RLY|RELAY", "UTILITY"),
                   (r"^TDO", "DIG_OUT"), (r"^(TDI|TMS|TRST|RST|RESET)", "DIG_IN"),
                   (r"^(GPIO|SPI|I2C|UART|SCAN|DDR|LPDDR|DQ|MIPI|USB|PCIE|SERDES|CAN|LIN|PWM|INT)", "DIG_IO")):
        if re.search(pat, n):
            return t
    return None


def pair_partner(name, names):
    """Partner for +/- and _DP/_DN style names (the engine itself already handles _P/_N)."""
    for a, b in (("_DP", "_DN"), ("_DN", "_DP"), ("+", "-"), ("-", "+"), ("_P", "_N"), ("_N", "_P")):
        if name.upper().endswith(a):
            want = name[: -len(a)] + b
            for cand in (want, want.lower(), name[: -len(a)] + b.lower()):
                if cand in names:
                    return cand
    return None


def rail_base(name):
    return re.sub(r"(_\d+|\[\d+\])$", "", str(name).upper())


KNOWN_GROUPS = ("LPDDR5", "LPDDR4", "LPDDR", "DDR4", "DDR", "PCIE", "SERDES", "REFCLK", "SCAN", "GPIO", "SPI", "I2C", "UART", "USB", "MIPI", "CAN", "ADC", "DAC", "UTIL")


def guess_group(name):
    n = str(name).upper()
    if re.match(r"^(TCK|TMS|TDI|TDO|TRST)", n):
        return "JTAG"
    for k in KNOWN_GROUPS:
        if n.startswith(k):
            return "UTILITY" if k == "UTIL" else k
    stem = re.split(r"[_\[+\-]", n)[0]
    return re.sub(r"\d+$", "", stem) or "OTHER"
