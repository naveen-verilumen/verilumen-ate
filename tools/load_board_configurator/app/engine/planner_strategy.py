"""M7.3 - switchable packing strategy.

Drop-in replacement for planner.plan():  same signature, same output tables.

    strategy = "capacity_first"   the M3 planner, unchanged
    strategy = "site_affinity"    affinity.plan_affinity (default, see DEFAULT_STRATEGY)

The strategy is taken from the argument, else from cfg["strategy"], else DEFAULT_STRATEGY.

Feasibility never depends on the strategy.  Capacity-first is always computed; if the
affinity packer cannot place everything (or needs more slots than capacity-first) the
capacity-first plan is returned and tagged.  So every feasible/infeasible verdict, every
limiting-resource message and the maximum site count are exactly those of M3-M4.
Only the pin-to-card mapping of a feasible plan can differ.

Extra keys added to the plan dict:  strategy (what was asked), strategy_used, strategy_note.
"""
from .planner import plan as _plan_capacity_first
from .affinity import plan_affinity

STRATEGIES = ("capacity_first", "site_affinity")
DEFAULT_STRATEGY = "site_affinity"


def plan(pins, rails, spec, cfg, n, strategy=None):
    s = strategy or cfg.get("strategy") or DEFAULT_STRATEGY
    if s not in STRATEGIES:
        raise ValueError(f"unknown strategy {s!r}; choose one of {STRATEGIES}")
    cf = _plan_capacity_first(pins, rails, spec, cfg, n)
    cf.update(strategy=s, strategy_used="capacity_first", strategy_note="")
    if s == "capacity_first" or not cf["feasible"]:
        return cf
    af = plan_affinity(pins, rails, spec, cfg, n)
    if not af["feasible"]:
        cf["strategy_note"] = "site_affinity did not fit: " + "; ".join(af["reasons"])
        return cf
    af.update(strategy=s, strategy_used="site_affinity", strategy_note="")
    return af


def compare(pins, rails, spec, cfg, n):
    """Cards / slots / channels of both strategies at n sites (for reports and tests)."""
    out = {}
    for s in STRATEGIES:
        p = plan(pins, rails, spec, cfg, n, strategy=s)
        out[s] = dict(feasible=p["feasible"], used=p["strategy_used"], cards=len(p["cards"]), slots=p["slots_used"])
    return out
