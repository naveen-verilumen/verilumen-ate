from iddq_opt import compare, settle, timing


def test_time_model_matches_guide_at_assumed_settle():
    assert [timing.phase_ms(p) for p in (1, 2, 3)] == [94.1, 58.1, 49.1]


def test_settle_from_workbook(sheets):
    s = compare.settle_values(sheets["settle_curves"])
    assert s["curves"] == 600 and timing.phase_ms(3, s["range_ms"], s["plain_ms"]) == 51.3


def test_t8_estimate_matches_screen():
    e = settle.t8_estimate()
    assert timing.phase_ms(3, e["settle_range_ms"], e["settle_plain_ms"]) == 41.2
