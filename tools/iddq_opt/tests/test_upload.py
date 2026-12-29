import pytest
from iddq_opt.upload import screen_file


def test_vector_file_uses_delta_and_flags_bad_values():
    raw = b"ECID,vector_id,iddq_ua\nA,1,3\nA,2,3.1\nB,1,3\nB,2,5\nC,1,-1\nC,2,3\n"
    out = screen_file(raw, "x.csv")
    result = {r["ecid"]: r["result"] for r in out["rows"]}
    assert result == {"A": "Pass", "B": "Fail", "C": "Check data"}


def test_hot_die_file_is_not_judged():
    out = screen_file(b"ECID,TEMP_C,IDDQ_UA\nA,85,39\n", "x.csv")
    assert out["rows"][0]["result"] == "Not judged" and out["rows"][0]["delta_ua"] is None


def test_missing_column_is_rejected():
    with pytest.raises(ValueError):
        screen_file(b"ECID\nA\n", "x.csv")
