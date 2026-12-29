"""M5.2 - exact check of the greedy packer (TEST / REPORT TOOL, not used by the running API).

The greedy planner (planner.plan) packs pins first-fit.  This module solves the SAME problem exactly with an
integer program, so we can say either "greedy = optimal" or report the gap.  It never replaces the greedy result.

Model (identical constraints to planner.plan):
  * a unit is one pin, one differential pair (2 adjacent channels, one card) or one rail (a gang of channels);
  * a unit may go on any card type in its eligibility chain (planner._pin_chain / DPS candidates);
  * a card of type t holds units whose sizes sum to <= Channels_per_Card (exact bin packing via maximal patterns);
  * Target mode: cards are bought as needed, sum(slots) <= total_slots;
    Installed mode: at most inventory[t] cards of type t, and the whole inventory occupies its slots;
  * utility lines: utility pins per site * n <= utility_total.
Feasible(n) is solved for n = 1, 2, ...; the maximum is the largest n with every smaller n feasible (same rule as
sweep.sweep).  For each n the minimum number of slots is also reported.

The solver (OR-Tools CP-SAT) is imported lazily and lives in requirements-dev.txt only.  The runtime stays pure Python.
"""
from collections import Counter

import numpy as np

from app.engine import ganging
from app.engine.planner import _pin_chain

PATTERN_LIMIT = 60000


def solver_available():
    try:
        import ortools.sat.python.cp_model  # noqa: F401
        return True
    except Exception:                                   # noqa: BLE001
        return False


def _groups(pins, rails, spec, cfg):
    """Unit signatures per site: {tuple of (card_type, size): count}.  Empty tuple = nothing can carry the unit."""
    P = pins.to_dict("records")
    prow = {p["Pin_Name"]: p for p in P}
    done, g, util = set(), Counter(), 0
    for p in P:
        nm = p["Pin_Name"]
        if p["Pin_Type"] == "UTILITY":
            util += 1
            continue
        if nm in done:
            continue
        names = [nm]
        if p["Pin_Type"] in ("DIFF_P", "DIFF_N") and isinstance(p["Diff_Partner"], str) and p["Diff_Partner"] in prow:
            names = [nm, p["Diff_Partner"]] if p["Pin_Type"] == "DIFF_P" else [p["Diff_Partner"], nm]
        done.update(names)
        g[tuple((t, len(names)) for t in _pin_chain(p, spec))] += 1
    for r in rails.itertuples():
        cand, _ = ganging.rail_candidates(r.Voltage_V, r.Max_Current_A, spec, cfg.get("hc_threshold_a", 1.0))
        g[tuple(cand)] += 1
    return g, util


def _patterns(sizes, cap):
    """All maximal ways to fill one card: tuples of counts per item size (sizes ascending)."""
    sizes = sorted(sizes)
    out = []

    def rec(i, left, cur):
        if len(out) > PATTERN_LIMIT:
            return
        if i < 0:
            if left < sizes[0]:
                out.append(tuple(cur))
            return
        s = sizes[i]
        for k in range(left // s, -1, -1):
            cur[i] = k
            rec(i - 1, left - k * s, cur)
        cur[i] = 0

    rec(len(sizes) - 1, cap, [0] * len(sizes))
    return sizes, out


def solve_n(pins, rails, spec, cfg, n, time_limit=20.0, minimize_slots=False, slots_time_limit=10.0):
    """Exact feasibility at n sites (phase 1), then optionally the smallest slot count found (phase 2).

    Returns dict(n, feasible True/False/None, min_slots, slots_proven, status, exact).  feasible=None means the solver
    hit its time limit.  min_slots is the best slot count the solver FOUND (a valid assignment exists with that many
    slots); slots_proven says whether it is proven minimal."""
    from ortools.sat.python import cp_model
    g, util = _groups(pins, rails, spec, cfg)
    if util * n > cfg["utility_total"]:
        return dict(n=n, feasible=False, min_slots=None, status="UTILITY_LINES", exact=True)
    if any(len(chain) == 0 for chain in g):
        return dict(n=n, feasible=False, min_slots=None, status="UNSUPPORTED_UNIT", exact=True)
    inv = cfg.get("inventory")
    types = list(spec.index)
    slots = {t: int(spec.loc[t, "Slots_per_Card"]) for t in types}
    chan = {t: int(spec.loc[t, "Channels_per_Card"]) for t in types}
    if inv is not None and sum(inv.get(t, 0) * slots[t] for t in types) > cfg["total_slots"]:
        return dict(n=n, feasible=False, min_slots=None, status="SLOTS_INVENTORY", exact=True)
    m = cp_model.CpModel()
    x = {}
    for gi, (chain, cnt) in enumerate(g.items()):
        for t, _ in chain:
            x[gi, t] = m.NewIntVar(0, cnt * n, f"x{gi}_{t}")
        m.Add(sum(x[gi, t] for t, _ in chain) == cnt * n)
    exact, y = True, {}
    for t in types:
        size_of = {}
        for gi, chain in enumerate(g):
            for tt, s in chain:
                if tt == t:
                    size_of.setdefault(s, []).append(gi)
        ub = inv.get(t, 0) if inv is not None else cfg["total_slots"] // slots[t]
        y[t] = m.NewIntVar(0, ub, f"y_{t}")
        if not size_of:
            m.Add(y[t] == 0) if inv is None else None
            continue
        sizes, pats = _patterns(size_of.keys(), chan[t])
        if len(pats) > PATTERN_LIMIT:                   # too many patterns: fall back to a capacity relaxation
            exact = False
            m.Add(sum(s * x[gi, t] for s, gis in size_of.items() for gi in gis) <= chan[t] * y[t])
            continue
        z = [m.NewIntVar(0, ub, f"z_{t}_{k}") for k in range(len(pats))]
        m.Add(sum(z) <= y[t])
        for si, s in enumerate(sizes):
            m.Add(sum(p[si] * z[k] for k, p in enumerate(pats)) >= sum(x[gi, t] for gi in size_of[s]))
    if inv is not None:
        slot_expr = sum(inv.get(t, 0) * slots[t] for t in types)
    else:
        slot_expr = sum(slots[t] * y[t] for t in types)
    m.Add(slot_expr <= cfg["total_slots"])
    sv = cp_model.CpSolver()
    sv.parameters.max_time_in_seconds = time_limit
    sv.parameters.num_workers = 8
    sv.parameters.random_seed = 1
    st = sv.Solve(m)
    if st == cp_model.INFEASIBLE:
        return dict(n=n, feasible=False, min_slots=None, slots_proven=False, status="NO_ASSIGNMENT", exact=exact)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return dict(n=n, feasible=None, min_slots=None, slots_proven=False, status=sv.StatusName(st), exact=False)
    min_slots, proven = int(sv.Value(slot_expr)) if inv is None else int(sum(inv.get(t, 0) * slots[t] for t in types)), inv is not None
    if minimize_slots and inv is None:
        m.Minimize(slot_expr)
        sv2 = cp_model.CpSolver()
        sv2.parameters.max_time_in_seconds = slots_time_limit
        sv2.parameters.num_workers = 1
        sv2.parameters.random_seed = 1
        st2 = sv2.Solve(m)
        if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            min_slots, proven = int(round(sv2.ObjectiveValue())), st2 == cp_model.OPTIMAL
    return dict(n=n, feasible=True, min_slots=min_slots, slots_proven=proven and minimize_slots or inv is not None,
                status="FEASIBLE", exact=exact)


def exact_max_sites(pins, rails, spec, cfg, n_max=None, time_limit=20.0, minimize_slots=False):
    """Largest n such that every site count 1..n is feasible, with the per-n table."""
    n_max = n_max or max(2 * cfg["handler_sites"], 16)
    rows, best = [], 0
    for n in range(1, n_max + 1):
        r = solve_n(pins, rails, spec, cfg, n, time_limit, minimize_slots)
        rows.append(r)
        if r["feasible"]:
            best = n
        else:
            break                                       # feasibility only gets harder with n
    return dict(max_sites=best, rows=rows, undetermined=any(r["feasible"] is None for r in rows))


def compare_with_greedy(pins, rails, spec, cfg, strategy="capacity_first", n_max=None, time_limit=20.0, minimize_slots=False):
    """Greedy sweep vs exact. verdict: 'greedy = optimal' or a description of the gap (never silently replaced)."""
    from app.engine import engine_api as api
    plans, g_max = api.sweep(pins, rails, spec, cfg, n_max, strategy=strategy)
    ex = exact_max_sites(pins, rails, spec, cfg, len(plans), time_limit, minimize_slots)
    rows = []
    for p, e in zip(plans, ex["rows"] + [None] * len(plans)):
        if e is None:
            break
        rows.append(dict(Sites=p["n"], Greedy_Feasible=p["feasible"], Exact_Feasible=e["feasible"],
                         Greedy_Slots=p["slots_used"] if p["feasible"] else None, Exact_Slots_Found=e["min_slots"] if minimize_slots else None,
                         Slots_Proven_Minimal=e["slots_proven"] if minimize_slots else None, Exact_Status=e["status"]))
    if ex["undetermined"]:
        verdict = "undetermined: the exact solver hit its time limit"
    elif ex["max_sites"] == g_max:
        verdict = "greedy = optimal"
    elif ex["max_sites"] > g_max:
        verdict = f"GAP: greedy finds {g_max} site(s), exact solver finds {ex['max_sites']}"
    else:
        verdict = f"INCONSISTENT: exact {ex['max_sites']} < greedy {g_max} (model differs from planner - investigate)"
    slot_gaps = [r for r in rows if r["Greedy_Feasible"] and r["Exact_Feasible"] and r["Exact_Slots_Found"] is not None
                 and r["Greedy_Slots"] > r["Exact_Slots_Found"]]
    return dict(greedy_max=g_max, exact_max=ex["max_sites"], verdict=verdict, rows=rows,
                slot_gap_sites=[r["Sites"] for r in slot_gaps])
