from iddq_opt import quality


def test_release_checks_from_workbook(sheets):
    g = {x["name"]: x["status"] for x in quality.run(sheets)["gates"]}
    assert g["Delta limit at least 6 sigma above good-die mean"] == "fail"
    assert g["Noise with 4 readings < 30 nA"] == "pass"


def test_release_checks_without_data_are_pending():
    assert {x["status"] for x in quality.run({})["gates"]} == {"pending"}
