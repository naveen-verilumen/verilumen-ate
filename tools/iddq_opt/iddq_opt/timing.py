"""Phase time when the guide's assumed settle (6 ms / 4 ms) is replaced by measured settle."""
from . import config as C

COVERAGE_VECTORS = {1: 6, 2: 2, 3: 2}


def phase_ms(phase, settle_range_ms=6.0, settle_plain_ms=4.0):
    base = sum(C.PHASE_MS[phase].values())
    return round(base + 2 * (settle_range_ms - 6.0) + COVERAGE_VECTORS[phase] * (settle_plain_ms - 4.0), 1)
