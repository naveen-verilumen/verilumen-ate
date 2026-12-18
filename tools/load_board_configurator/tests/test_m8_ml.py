"""M8 checks. Run: python -m pytest tests/test_m8_ml.py -q
Needs app/data: 05_Board_Inputs.xlsx, 06_Past_Boards.xlsx, Tester_Dataset.xlsx, Tester_Results.xlsx
and app/advisor/loadboard_advisor.py."""
import math, os, random, re, sys, time
import numpy as np, pandas as pd, pytest
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "app", "data")
f = lambda n: os.path.join(DATA, n)

from app.ml import evaluate as ev, decision as dc
from app.ml.fastcost import FastCost, optimise_slots_fast
from app.advisor import loadboard_advisor as adv


@pytest.fixture(scope="module")
def past():
    return ev.load_past(f("06_Past_Boards.xlsx"), f("05_Board_Inputs.xlsx"))


@pytest.fixture(scope="module")
def adv_inputs():
    D = adv.load(f("Tester_Dataset.xlsx"), f("Tester_Results.xlsx"), f("05_Board_Inputs.xlsx"), f("06_Past_Boards.xlsx"), "B")
    sites = sorted(D["pinmap"]["Site"].unique(), key=lambda s: int(s[1:]))
    return D, adv.socket_xy(D["brd"], len(sites)), adv.nets(D)


LIGHT_REG = {"current_rf": RandomForestRegressor(n_estimators=40, min_samples_leaf=2, random_state=0),
             "ridge": make_pipeline(StandardScaler(), Ridge())}
LIGHT_CLF = {"current_logreg": make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000))}


def test_01_past_boards_load(past):
    assert past.shape[0] == 40 and past["Mat_Loss"].notna().all()
    assert all(c in past.columns for c in ev.FEATS)


def test_02_every_model_has_a_baseline(past):
    L = ev.evaluate(past, n_repeats=2, reg=LIGHT_REG, clf=LIGHT_CLF)
    S = ev.summarise(L)
    for t in ev.REG_TARGETS + ev.CLF_TARGETS:
        rows = S[S.target == t]
        assert rows.model.str.startswith("baseline").sum() == 1
        assert rows[rows.model.str.startswith("baseline")].skill_vs_baseline.iloc[0] == 0
    assert S[(S.target == "Layers") & (S.model == "current_rf")].skill_vs_baseline.iloc[0] > 0.3


def test_03_evaluation_is_repeatable(past):
    a = ev.evaluate(past, n_repeats=2, reg=LIGHT_REG, clf=LIGHT_CLF)
    b = ev.evaluate(past, n_repeats=2, reg=LIGHT_REG, clf=LIGHT_CLF)
    pd.testing.assert_frame_equal(a, b)


def _fake(target, cur, cand_errs, cur_errs, base=10.0):
    rows = []
    for i, (c, k) in enumerate(zip(cur_errs, cand_errs)):
        rows += [dict(target=target, model=cur, repeat=i, error=c), dict(target=target, model="cand", repeat=i, error=k),
                 dict(target=target, model="baseline_mean", repeat=i, error=base)]
    return pd.DataFrame(rows)


def _full(layers_df):
    parts = [layers_df]
    for t in ("Cost_kUSD", "Lead_Time_wk"):
        parts.append(_fake(t, "current_rf", [1] * 5, [1] * 5))
    for t in ("SI_Issue", "PI_Issue"):
        parts.append(_fake(t, "current_logreg", [0.1] * 5, [0.1] * 5, base=0.2))
    return pd.concat(parts)


def test_04_decision_rule():
    clear = dc.decide(_full(_fake("Layers", "current_rf", [2.0] * 5, [3.0, 3.1, 2.9, 3.0, 3.0])), 40)
    assert clear["Layers"]["chosen"] == "cand" and clear["Layers"]["changed"]
    tiny = dc.decide(_full(_fake("Layers", "current_rf", [2.95] * 5, [3.0] * 5)), 40)       # <5% gain
    assert not tiny["Layers"]["changed"]
    noisy = dc.decide(_full(_fake("Layers", "current_rf", [1.0, 5.0, 1.0, 5.0, 3.0], [3.0] * 5)), 40)  # gain inside noise
    assert not noisy["Layers"]["changed"]
    worse = dc.decide(_full(_fake("Layers", "current_rf", [4.0] * 5, [3.0] * 5)), 40)
    assert not worse["Layers"]["changed"]


def test_05_gpu_gate():
    d = dc.decide(_full(_fake("Layers", "current_rf", [3] * 5, [3] * 5)), 40)
    assert d["_gpu"]["nn_or_gpu_justified"] is False
    d = dc.decide(_full(_fake("Layers", "current_rf", [3] * 5, [3] * 5)), 5000)
    assert d["_gpu"]["nn_or_gpu_justified"] is True


def test_06_fast_cost_equals_advisor_cost(adv_inputs):
    D, sock, N = adv_inputs
    fc = FastCost(N, D, sock)
    brd = D["brd"]
    random.seed(1)
    for _ in range(25):
        order = fc.cards[:]; random.shuffle(order)
        perm = fc.sites[:]; random.shuffle(perm)
        pos, _ = adv.slot_layout(order, fc.widths, brd)
        sk = {s: sock[p] for s, p in zip(fc.sites, perm)}
        L = adv.lengths(N, brd, pos, sk)
        w = N["weight"].to_numpy(); hs = (N["Group_Port"] == "SERDES").to_numpy()
        ref = float((L * w).sum() + 0.25 * w.sum() * L[hs].max())
        assert math.isclose(fc.cost(order, perm), ref, rel_tol=1e-9)


def test_07_fast_search_matches_original_and_is_faster(adv_inputs):
    D, sock, N = adv_inputs
    t = time.perf_counter(); a = adv.optimise_slots(N, D, sock); t1 = time.perf_counter() - t
    t = time.perf_counter(); b = optimise_slots_fast(N, D, sock); t2 = time.perf_counter() - t
    assert a[1] == b[1] and a[6] == b[6] and a[0] == b[0] and a[2] == b[2]
    assert round(a[3], 4) == round(b[3], 4) and round(a[4], 4) == round(b[4], 4)
    assert a[5] == b[5]
    assert t2 < t1 / 3, f"fast {t2:.2f}s vs original {t1:.2f}s"


def test_08_target_still_gives_brief_numbers(adv_inputs):
    """Fast search must lead to the same Brief headline: worst SerDes 15.3 -> 11.87 in."""
    D, sock, N = adv_inputs
    base, best, widths, c0, c1, sock1, _ = optimise_slots_fast(N, D, sock)
    brd = D["brd"]
    pos0, _ = adv.slot_layout(base, widths, brd); pos1, _ = adv.slot_layout(best, widths, brd)
    hs = N["Group_Port"] == "SERDES"
    before = adv.lengths(N, brd, pos0, sock)[hs.to_numpy()].max() / 25.4
    after = adv.lengths(N, brd, pos1, sock1)[hs.to_numpy()].max() / 25.4
    assert round(before, 1) == 15.3 and round(after, 2) == 11.87


def test_09_ml_package_does_not_touch_feasibility_code():
    for fn in os.listdir(os.path.join(ROOT, "app", "ml")):
        if fn.endswith(".py"):
            src = open(os.path.join(ROOT, "app", "ml", fn)).read()
            assert not re.search(r"^\s*(from|import)\s+.*(planner|sweep|verify|lb_configurator)", src, re.M), fn
