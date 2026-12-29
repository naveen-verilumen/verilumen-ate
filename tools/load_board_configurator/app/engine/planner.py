"""
M3 - Resource planner and pin-to-channel mapper.

Code moved unchanged from lb_configurator.py (plan, _pin_chain). Function names, arguments and
returned tables are identical to the prototype so the old tests still apply.

  plan(pins, rails, spec, cfg, n) -> dict with pinmap, railmap, cards, utilmap, slots_used,
                                      feasible, reasons, limiting, short

All card capacities come from the Instruments table (engineering assumptions, not V93000 specs).
"""
import math
import numpy as np
import pandas as pd

from app.engine import rules, ganging


def _pin_chain(pin, spec, card_strategy="cheapest_first"):
    """Card types a pin may use, in trial order (M2: rate AND voltage range, see rules.py)."""
    return rules.pin_chain(pin, spec, card_strategy)


def plan(pins, rails, spec, cfg, n):
    """Pack n sites onto cards.  Returns dict with mapping, cards, shortages, feasibility."""
    inv = cfg.get("inventory")
    cstrat = rules.check_strategy(cfg.get("card_strategy", "cheapest_first"))
    grank = ganging.check_rank(cfg.get("gang_rank", "legacy"))
    order = list(spec.index)
    P = pins.to_dict("records")
    prow = {p["Pin_Name"]: p for p in P}
    units, seq = [], 0
    _cache = {}

    def _memo(kind, p, *extra):
        k = (kind, p["Pin_Type"], None if pd.isna(p["Data_Rate_Mbps"]) else p["Data_Rate_Mbps"], None if pd.isna(p["Voltage_V"]) else p["Voltage_V"]) + extra
        if k not in _cache:
            _cache[k] = _pin_chain(p, spec, cstrat) if kind == "chain" else rules.reason_for(extra[0], p, spec)
        return _cache[k]
    util_per_site = sum(1 for p in P if p["Pin_Type"] == "UTILITY")
    for s in range(1, n + 1):
        site, done = f"S{s}", set()
        for p in P:
            nm = p["Pin_Name"]
            if nm in done or p["Pin_Type"] == "UTILITY":
                continue
            names = [nm]
            if p["Pin_Type"] in ("DIFF_P", "DIFF_N") and isinstance(p["Diff_Partner"], str) and p["Diff_Partner"] in prow:
                names = [nm, p["Diff_Partner"]] if p["Pin_Type"] == "DIFF_P" else [p["Diff_Partner"], nm]
            for x in names: done.add(x)
            types = _memo("chain", p)
            units.append(dict(kind="pin", site=site, names=names, chain=[(t, len(names)) for t in types], idx=seq,
                              label=(types[0] if types else "UNSUPPORTED rate/voltage"), group=p["Group_Port"],
                              rate=p["Data_Rate_Mbps"], need=len(names), pin=p)); seq += 1
    for s in range(1, n + 1):
        for r in rails.itertuples():
            cand, rejected = ganging.rail_candidates(r.Voltage_V, r.Max_Current_A, spec, cfg["hc_threshold_a"], grank)
            units.append(dict(kind="rail", site=f"S{s}", names=[r.Rail_Name], chain=cand, idx=seq, rejected=rejected,
                              label=(cand[0][0] if cand else "UNSUPPORTED rail V/I"), group="POWER", rate=np.nan,
                              need=cand[0][1] if cand else 0, rail=r)); seq += 1
    units.sort(key=lambda u: (len(u["chain"]), u["idx"]))
    cards = {t: [] for t in order}
    short, rows, rrows, why, rnotes = {}, [], [], [], []

    def has_spare(t, size):
        return any(spec.loc[t, "Channels_per_Card"] - c["used"] >= size for c in cards[t]) or (inv is not None and len(cards[t]) < inv.get(t, 0))
    for u in units:
        placed = False
        chain = u["chain"]
        if u["kind"] == "pin":
            chain = rules.order_chain(chain, cstrat, lambda x: has_spare(x[0], x[1]))
        skipped = []
        for t, size in chain:
            cap = int(spec.loc[t, "Channels_per_Card"])
            c = next((c for c in cards[t] if cap - c["used"] >= size), None)
            if c is None and (inv is None or len(cards[t]) < inv.get(t, 0)):
                c = dict(name=f"{t}_{len(cards[t]) + 1}", type=t, used=0, cap=cap)
                cards[t].append(c)
            if c is None:
                skipped.append(t)
                continue
            first = c["used"] + 1
            c["used"] += size
            if u["kind"] == "pin":
                why_code = _memo("reason", u["pin"], t)
                for k, nm in enumerate(u["names"]):
                    pr = prow[nm]
                    rows.append(dict(Site=u["site"], Pin_Name=nm, Pin_Type=pr["Pin_Type"], Group_Port=pr["Group_Port"], Card=c["name"],
                                     Channel=first + k, Data_Rate_Mbps=pr["Data_Rate_Mbps"], Status="MAPPED"))
                    why.append(dict(Site=u["site"], Pin_Name=nm, Reason=why_code))
            else:
                r = u["rail"]; chI = spec.loc[t, "Ch_Max_Current_A"]
                rrows.append(dict(Site=u["site"], Rail=r.Rail_Name, Card=c["name"], Headroom=round(size * chI / r.Max_Current_A - 1, 4),
                                  Voltage_V=r.Voltage_V, Current_A=r.Max_Current_A, Gang_Channels=size,
                                  Gang_Capacity_A=round(size * chI, 3), First_Channel=first))
                sel, rej = ganging.explain(t, u["chain"], u["rejected"], skipped)
                rnotes.append(dict(Site=u["site"], Rail=r.Rail_Name, Card_Type=t, Selection=sel, Rejected_Candidates=rej))
            placed = True
            break
        if not placed:
            lab = u["label"]
            short.setdefault(lab, dict(units=0, channels=0, sites=set()))
            short[lab]["units"] += 1; short[lab]["channels"] += u["need"]; short[lab]["sites"].add(u["site"])
            if u["kind"] == "pin":
                for nm in u["names"]:
                    rows.append(dict(Site=u["site"], Pin_Name=nm, Pin_Type=prow[nm]["Pin_Type"], Group_Port=prow[nm]["Group_Port"], Card="",
                                     Channel=None, Data_Rate_Mbps=prow[nm]["Data_Rate_Mbps"], Status=f"UNMAPPED - no {lab} channel"))
                    why.append(dict(Site=u["site"], Pin_Name=nm, Reason="UNMAPPED"))
            else:
                rrows.append(dict(Site=u["site"], Rail=u["rail"].Rail_Name, Card="", Headroom=None, Voltage_V=u["rail"].Voltage_V,
                                  Current_A=u["rail"].Max_Current_A, Gang_Channels=None, Gang_Capacity_A=None, First_Channel=None))
                sel, rej = ganging.explain(None, u["chain"], u["rejected"], skipped)
                rnotes.append(dict(Site=u["site"], Rail=u["rail"].Rail_Name, Card_Type="", Selection=sel, Rejected_Candidates=rej))
    # physical card list (fixed mode: all installed cards occupy slots)
    phys = {t: list(cards[t]) for t in order}
    if inv is not None:
        for t in order:
            while len(phys[t]) < inv.get(t, 0):
                phys[t].append(dict(name=f"{t}_{len(phys[t]) + 1}", type=t, used=0, cap=int(spec.loc[t, "Channels_per_Card"])))
    slot, crow = 1, []
    for t in order:
        for c in phys[t]:
            w = int(spec.loc[t, "Slots_per_Card"])
            crow.append(dict(Card=c["name"], Card_Type=t, Slot=slot, Slots=w, Channels_Used=c["used"], Channels_Total=c["cap"],
                             Utilisation=round(c["used"] / c["cap"], 3)))
            slot += w
    slots_used = slot - 1
    reasons = []
    for lab, d in short.items():
        have = None
        if lab in order:
            have = (inv.get(lab, 0) * int(spec.loc[lab, "Channels_per_Card"])) if inv is not None else None
        reasons.append(f"{lab}: {d['channels']} channel(s) cannot be placed for {len(d['sites'])} site(s)" + (f" (installed capacity {have} ch)" if have is not None else ""))
    slots_ok = slots_used <= cfg["total_slots"]
    if not slots_ok:
        reasons.append(f"Tester slots: {slots_used} required vs {cfg['total_slots']} available")
    util_need = util_per_site * n
    util_ok = util_need <= cfg["utility_total"]
    if not util_ok:
        reasons.append(f"Utility lines: {util_need} required vs {cfg['utility_total']} available")
    umap = [dict(Site=f"S{s}", Pin_Name=p["Pin_Name"], Utility_Line=(s - 1) * util_per_site + k + 1)
            for s in range(1, n + 1) for k, p in enumerate([q for q in P if q["Pin_Type"] == "UTILITY"])]
    limiting = [k for k in short] + ([] if slots_ok else ["Tester slots"]) + ([] if util_ok else ["Utility lines"])
    return dict(n=n, feasible=not reasons, reasons=reasons, limiting=limiting, pinmap=pd.DataFrame(rows), railmap=pd.DataFrame(rrows, columns=None if rrows else ["Site", "Rail", "Card", "Headroom", "Voltage_V", "Current_A", "Gang_Channels", "Gang_Capacity_A", "First_Channel"]),
                cards=pd.DataFrame(crow), slots_used=slots_used, slots_total=cfg["total_slots"], utility_used=util_need,
                utility_total=cfg["utility_total"], utilmap=pd.DataFrame(umap), short=short,
                pin_reasons=pd.DataFrame(why, columns=["Site", "Pin_Name", "Reason"]),
                rail_notes=pd.DataFrame(rnotes, columns=["Site", "Rail", "Card_Type", "Selection", "Rejected_Candidates"]),
                card_strategy=cstrat, gang_rank=grank)
