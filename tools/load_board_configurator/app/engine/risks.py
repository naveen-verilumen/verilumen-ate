"""
M5 - Risk analyser.

utilisation() and risk_list() are moved unchanged from lb_configurator.py.
Thresholds (M5.3) are read from cfg, so TE can change them without touching code:

    util_warn          0.85   High-utilisation warning (utilisation >= this and < 100 %)
    rate_margin        0.90   Pin rate >= this fraction of card max rate
    gang_headroom_min  0.20   DPS gang headroom below this is flagged (comes from 05 > Board)

risk_thresholds(cfg) returns the values in force; with_thresholds(cfg) fills any that are missing.
Every risk row has Severity, Risk, Value, Limit, Reason, Mitigation.
"""
import numpy as np
import pandas as pd

DEFAULT_THRESHOLDS = dict(util_warn=0.85, rate_margin=0.9, gang_headroom_min=0.2)
RISK_FIELDS = ("Severity", "Risk", "Value", "Limit", "Reason", "Mitigation")


def risk_thresholds(cfg):
    return {k: cfg.get(k, v) for k, v in DEFAULT_THRESHOLDS.items()}


def with_thresholds(cfg):
    return {**DEFAULT_THRESHOLDS, **cfg}


def utilisation(plan_, spec):
    c = plan_["cards"]
    rows = []
    for t in spec.index:
        s = c[c.Card_Type == t]
        tot = int(s.Channels_Total.sum()); used = int(s.Channels_Used.sum())
        rows.append(dict(Resource=f"{t} channels", Used=used, Available=tot, Utilisation=round(used / tot, 3) if tot else None,
                         Cards=len(s), Cards_Active=int((s.Channels_Used > 0).sum())))
    rows.append(dict(Resource="Tester slots", Used=plan_["slots_used"], Available=plan_["slots_total"],
                     Utilisation=round(plan_["slots_used"] / plan_["slots_total"], 3), Cards=len(c), Cards_Active=int((c.Channels_Used > 0).sum())))
    rows.append(dict(Resource="Utility lines", Used=plan_["utility_used"], Available=plan_["utility_total"],
                     Utilisation=round(plan_["utility_used"] / plan_["utility_total"], 3) if plan_["utility_total"] else None, Cards=None, Cards_Active=None))
    return pd.DataFrame(rows)


def risk_list(res):
    R = []
    def add(sev, name, val, lim, why, fix): R.append(dict(Severity=sev, Risk=name, Value=val, Limit=lim, Reason=why, Mitigation=fix))
    pl, spec, cfg = res["plan"], res["spec"], res["cfg"]
    if pl is None: return R
    u = utilisation(pl, spec)
    for r in u.itertuples():
        if r.Available and r.Utilisation is not None:
            if r.Utilisation >= 1.0 and r.Resource != "Utility lines" and r.Used > 0:
                add("Medium", f"No spare capacity: {r.Resource}", f"{r.Used}/{r.Available}", "< 100% for margin", "Resource is fully used; any pin-list growth forces a new card or fewer sites.", "Reserve spare channels or plan the next card purchase now.")
            elif r.Utilisation >= cfg["util_warn"] and r.Utilisation < 1.0:
                add("Low" if r.Resource != "Tester slots" else "Medium", f"High utilisation: {r.Resource}", f"{r.Utilisation:.0%}", f"< {cfg['util_warn']:.0%}", "Little room for pin-list changes.", "Review before DFT freezes the pin list.")
    pt = res["power"]
    for r in pt.itertuples():
        if r.Min_Headroom < 0:
            add("High", f"{r.Rail} exceeds DPS capacity", f"{r.Min_Headroom:.0%}", ">= 0%", "Gang cannot deliver the rail current.", "Add channels to the gang or use higher-current DPS.")
        elif r.Min_Headroom < cfg["gang_headroom_min"]:
            add("Medium", f"{r.Rail} DPS gang headroom", f"{r.Min_Headroom:.0%}", f">= {cfg['gang_headroom_min']:.0%}", "Low spare current on ganged DPS channels.", "Add one channel to the gang or use a higher-current DPS.")
    if "Card_Max_Current_A" in spec.columns and len(pl["railmap"]):          # M3 gang stress: per-card supply limit
        rmx = pl["railmap"][pl["railmap"].Card != ""]
        cty = dict(zip(pl["cards"].Card, pl["cards"].Card_Type))
        for card, g in rmx.groupby("Card"):
            lim = spec.loc[cty[card], "Card_Max_Current_A"]
            if not pd.isna(lim) and g.Current_A.sum() > lim:
                add("High", f"{card} exceeds the card supply limit", f"{g.Current_A.sum():.1f} A", f"{lim:g} A", "Rails on this DPS card together need more current than the card can deliver.", "Spread the rails over more cards or use a higher-current card.")
    spec_rate = pl["pinmap"][pl["pinmap"].Status == "MAPPED"]
    ctype = dict(zip(pl["cards"].Card, pl["cards"].Card_Type))
    if len(spec_rate):
        sr = spec_rate.assign(t=spec_rate.Card.map(ctype))
        sr = sr[sr.t.map(spec.Resource_Class) == "DIGITAL"]
        sr["frac"] = sr.Data_Rate_Mbps / sr.t.map(spec.Max_Rate_Mbps)
        for t, g in sr.groupby("t"):
            f = g.frac.max()
            if f >= cfg["rate_margin"]:
                add("Medium", f"Pin speed at {t} limit", f"{g.Data_Rate_Mbps.max():.0f} Mbps", f"{spec.loc[t, 'Max_Rate_Mbps']:.0f} Mbps", "Pins run at >= 90% of assumed card rate; timing margin and edge-rate risk.", "Confirm real card spec and consider a faster card class for these pins.")
    sk = res.get("socket")
    if sk is not None:
        s, info = sk
        if not s.passes.any(): add("High", "No socket passes pitch/current/bandwidth/life", "-", "-", "; ".join(s.fails_on), "Add socket options or relax requirements.")
        if info["max_ball_current_a"] > info["package_ball_limit_a"]:
            add("High", "Package ball current", f"{info['max_ball_current_a']:.3f} A", f"{info['package_ball_limit_a']} A", "Rail current per ball exceeds the package limit.", "Increase ball count on that rail with DFT/packaging.")
    if res["target_sites"] > res["handler_limit"]:
        add("Medium", "Target sites exceed socket array", res["target_sites"], res["handler_limit"], "Board socket array (Socket_Cols x Socket_Rows) is smaller than the target.", "Change handler pattern or reduce target sites.")
    adv = res.get("advisor")
    if adv:
        for r in adv["risks"]:
            add(r["severity"], "[advisor] " + r["risk"], r["detail"], "-", "From loadboard_advisor.py (SI/PDN/DDR/ML rules).", r["mitigation"])
    order = {"High": 0, "Medium": 1, "Low": 2}
    R.sort(key=lambda x: order[x["Severity"]])
    return R
