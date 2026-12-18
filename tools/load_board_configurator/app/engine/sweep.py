"""
M4 - Site sweep and maximum-site optimiser.

sweep() and sweep_table() are moved unchanged from lb_configurator.py.  New helpers (same logic the
prototype's analyse() used inline, now callable on their own):

  first_failure(plans)                         first site count that fails + what limits it
  recommend(plans, max_res, target, handler)   recommended / supported-max / status   (M4.3)
  explain(...)                                 plain-English pass/fail text
  purchase_gap(target_plan, inventory)         cards to buy to reach Target          (M4.4)
"""
import numpy as np
import pandas as pd

from app.engine.planner import plan


def sweep(pins, rails, spec, cfg, n_max=None):
    n_max = n_max or max(2 * cfg["handler_sites"], 16)
    plans, ok = [], 0
    for n in range(1, n_max + 1):
        p = plan(pins, rails, spec, cfg, n)
        plans.append(p)
    for p in plans:
        if p["feasible"]: ok = p["n"]
        else: break
    return plans, ok


def sweep_table(plans, spec):
    rows = []
    for p in plans:
        c = p["cards"]
        r = dict(Sites=p["n"], Feasible="YES" if p["feasible"] else "NO", Slots_Used=p["slots_used"], Slots_Available=p["slots_total"],
                 Utility_Used=p["utility_used"], Limiting_Resource=", ".join(p["limiting"]) or "-",
                 Explanation="; ".join(p["reasons"]) or "All resources sufficient")
        for t in spec.index:
            sub = c[c.Card_Type == t]
            r[f"{t}_cards_used"] = int((sub.Channels_Used > 0).sum())
            r[f"{t}_ch_used"] = int(sub.Channels_Used.sum())
        rm = p["railmap"]
        r["Power_A_total"] = round(float(rm["Current_A"].sum()), 2) if len(rm) else 0
        rows.append(r)
    return pd.DataFrame(rows)


def first_failure(plans):
    """First plan in the sweep that is infeasible, or None (M4.2)."""
    return next((p for p in plans if not p["feasible"]), None)


def recommend(plans, max_res, target_sites, handler_limit):
    """Recommendation rule (M4.3): requested if feasible and inside the socket array, else the supported maximum.
    Never silently accepts the requested count."""
    supported = min(max_res, handler_limit)
    req = plans[target_sites - 1] if 1 <= target_sites <= len(plans) else None
    ok = bool(req and req["feasible"] and target_sites <= handler_limit)
    rec = target_sites if ok else supported
    status = "FEASIBLE" if ok else ("PARTIAL (reduce sites)" if rec >= 1 else "INFEASIBLE")
    return dict(recommended=rec, max_resource_sites=max_res, max_sites=supported, status=status, requested_feasible=ok)


def explain(plans, req_plan, target_sites, max_res, handler_limit):
    """Plain-English reason, same wording as the prototype's analyse()."""
    supported = min(max_res, handler_limit)
    ff = first_failure(plans)
    ex = []
    if req_plan["feasible"]:
        ex.append(f"PASS: {target_sites} site(s) fit the tester configuration.")
    else:
        ex.append(f"FAIL at {target_sites} site(s): " + "; ".join(req_plan["reasons"]) + ".")
    if target_sites > handler_limit:
        ex.append(f"The board socket array allows only {handler_limit} sites.")
    ex.append(f"Resource-limited maximum = {max_res} site(s); socket-array limit = {handler_limit}; supported maximum = {supported}.")
    if ff:
        ex.append(f"Site count {ff['n']} is the first to fail. Limiting resource: {', '.join(ff['limiting'])}. " + "; ".join(ff["reasons"]) + ".")
    else:
        ex.append("No failure found up to the swept site count.")
    return " ".join(ex)


def purchase_gap(target_plan, inventory):
    """Cards the Target plan needs minus the installed inventory = what to buy (M4.4). Returns {card_type: count}."""
    need = target_plan["cards"].groupby("Card_Type").size().to_dict()
    have = inventory or {}
    gap = {t: int(k - have.get(t, 0)) for t, k in need.items() if k > have.get(t, 0)}
    return dict(sorted(gap.items()))
