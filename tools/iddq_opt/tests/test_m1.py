def test_workbook_values(sheets):
    w = sheets["die_vectors"].pivot(index="ecid", columns="vector_id", values="iddq_ua")
    assert len(w) == 2800
    assert 3.6 < w["1"].median() < 4.4
