"""M5 - engine facade: the API talks to the SPLIT modules instead of the monolithic legacy file.

`service.py` used to do `from app.engine import lb_configurator_legacy as lc`.  After M5 it does
`from app.engine import engine_api as lc`.  This module exposes the same names the service uses:

    plan / sweep / sweep_table / utilisation / verify_plan / power_table / risk_list / analyse
        -> implemented by planner.py, planner_strategy.py, sweep.py, risks.py, verify.py, power.py
    load_dataset, cfg_from_system, analyse_pins, pin_summary, socket_check, build_report,
    write_dataset_workbook, write_results_workbook, run_advisor, DEFAULT_CFG ...
        -> still the legacy implementations (input checking and Excel output are not part of M5)

Any other attribute falls through to the legacy module, so nothing the service imported is lost.

Packing strategy (new, optional):
    strategy="capacity_first"  (default)  the M3 planner - identical to the legacy results
    strategy="site_affinity"              M7.3 packer; falls back to capacity_first when it cannot fit
Feasibility, the maximum site count and the limiting-resource text never depend on the strategy
(see planner_strategy.py): only the pin-to-card mapping of a feasible plan can differ.
"""
import pandas as pd

from app.engine import lb_configurator_legacy as _legacy
from app.engine import planner_strategy as _ps
from app.engine.affinity import plan_affinity
from app.engine.planner import plan as _plan_capacity_first
from app.engine.power import power_table
from app.engine.risks import risk_list, utilisation
from app.engine.sweep import explain, recommend, sweep_table
from app.engine.verify import verify_plan

# legacy pieces kept on purpose (input checking and workbook writers are outside M5)
from app.engine.lb_configurator_legacy import (  # noqa: F401
    DEFAULT_CFG, analyse_pins, build_report, cfg_from_system, load_dataset, pin_summary, run_advisor,
    socket_check, write_dataset_workbook, write_results_workbook,
)

STRATEGIES = _ps.STRATEGIES
DEFAULT = "capacity_first"          # keeps every existing number unchanged


def __getattr__(name):              # anything not listed above comes from the legacy module
    return getattr(_legacy, name)


def _strategy(strategy, cfg=None):
    s = strategy or (cfg or {}).get("strategy") or DEFAULT
    if s not in STRATEGIES:
        raise ValueError(f"unknown strategy {s!r}; choose one of {STRATEGIES}")
    return s


def plan(pins, rails, spec, cfg, n, strategy=None):
    """Same signature and tables as the legacy plan(); `strategy` is optional.

    site_affinity is used only when it is feasible AND needs no more slots than capacity_first.  (planner_strategy.py
    documents the slot rule but only checks feasibility; M5 enforces it here without touching that file.)
    Otherwise the capacity_first plan is returned and strategy_note says why."""
    s = _strategy(strategy, cfg)
    cf = _plan_capacity_first(pins, rails, spec, cfg, n)
    cf.update(strategy=s, strategy_used="capacity_first", strategy_note="")
    if s == "capacity_first" or not cf["feasible"]:
        return cf
    if cfg.get("card_strategy", "cheapest_first") != "cheapest_first":
        cf["strategy_note"] = "site_affinity works with the cheapest_first card preference only; capacity_first plan kept"
        return cf
    af = plan_affinity(pins, rails, spec, cfg, n)
    if not af["feasible"]:
        cf["strategy_note"] = "site_affinity did not fit: " + "; ".join(af["reasons"])
        return cf
    if verify_plan(af, pins, rails, spec, cfg):                # independent check before it may replace the plan
        cf["strategy_note"] = "site_affinity produced a plan that failed verification; capacity_first plan kept"
        return cf
    if af["slots_used"] > cf["slots_used"]:
        cf["strategy_note"] = (f"site_affinity needs {af['slots_used']} slots vs {cf['slots_used']} for capacity_first; "
                               "capacity_first plan kept")
        return cf
    af.update(strategy=s, strategy_used="site_affinity", strategy_note="")
    return af


def sweep(pins, rails, spec, cfg, n_max=None, strategy=None):
    """Same rule as sweep.sweep(): maximum n such that every site count 1..n is feasible."""
    s = _strategy(strategy, cfg)
    n_max = n_max or max(2 * cfg["handler_sites"], 16)
    plans = [plan(pins, rails, spec, cfg, n, strategy=s) for n in range(1, n_max + 1)]
    ok = 0
    for p in plans:
        if p["feasible"]:
            ok = p["n"]
        else:
            break
    return plans, ok


def analyse(pins_raw, rails, spec, cfg, system, target_sites, board_xlsx, past_xlsx, out_dir=None, use_advisor=True,
            device="DEVICE", scenario="B", n_max=None, strategy=None):
    """Full analysis, same result dict as legacy analyse() plus strategy, strategy_used, strategy_note."""
    s = _strategy(strategy, cfg)
    pins, issues = analyse_pins(pins_raw)
    res = dict(device=device, scenario=scenario, cfg=cfg, spec=spec, issues=pd.DataFrame(issues, columns=["level", "pin", "issue"]),
               target_sites=target_sites, handler_limit=cfg["handler_sites"], pins=pins, rails=rails, plan=None, advisor=None,
               strategy=s, strategy_used=None, strategy_note="",
               status="INVALID_INPUT" if any(i["level"] == "ERROR" for i in issues) else None)
    if res["status"]:
        res.update(summary=pin_summary(pins) if "Pin_Type" in pins else {}, sweep=pd.DataFrame(), max_resource_sites=0, max_sites=0, recommended=0,
                   power=pd.DataFrame(), risks=[dict(Severity="High", Risk="Invalid pin list", Value=f"{(res['issues'].level == 'ERROR').sum()} errors", Limit="0",
                          Reason="Configuration cannot be evaluated until the pin list is repaired.", Mitigation="Fix the listed pin errors and re-run.")],
                   explanation="Pin list rejected: " + "; ".join(f"{i['pin']}: {i['issue']}" for i in issues if i["level"] == "ERROR")[:600],
                   violations=[], util=pd.DataFrame(), socket=None)
        return res
    res["summary"] = pin_summary(pins)
    plans, max_res = sweep(pins, rails, spec, cfg, n_max, strategy=s)
    res["plans"], res["max_resource_sites"] = plans, max_res
    res["max_sites"] = min(max_res, cfg["handler_sites"])
    req = plans[target_sites - 1] if target_sites <= len(plans) else plan(pins, rails, spec, cfg, target_sites, strategy=s)
    res["requested_plan"] = req
    r = recommend(plans, max_res, target_sites, res["handler_limit"])
    rec = r["recommended"]
    res["recommended"] = rec
    res["sweep"] = sweep_table(plans, spec)
    res["plan"] = plans[rec - 1] if rec >= 1 else plans[0]
    res["strategy_used"] = res["plan"].get("strategy_used", "capacity_first")
    res["strategy_note"] = res["plan"].get("strategy_note", "")
    res["util"] = utilisation(res["plan"], spec)
    res["power"] = power_table(res["plan"], spec, cfg)
    res["violations"] = verify_plan(res["plan"], pins, rails, spec, cfg) if rec >= 1 else []
    res["status"] = r["status"]
    if board_xlsx:
        res["socket"] = socket_check(board_xlsx, rails, pins)
    res["explanation"] = explain(plans, req, target_sites, max_res, res["handler_limit"])
    if use_advisor and rec >= 1 and out_dir:
        try:
            res["advisor"] = run_advisor(pins, rails, spec, system, res["plan"], board_xlsx, past_xlsx, out_dir, scenario)
        except Exception as e:  # keep the engine usable even when advisor inputs are odd
            res["advisor_error"] = f"{type(e).__name__}: {e}"
    res["risks"] = risk_list(res)
    return res
