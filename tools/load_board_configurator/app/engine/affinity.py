"""M7.2 - site-affinity packing.

Same inputs and same output tables as the capacity-first planner (planner.plan), but the
pins are placed so that one site's pins stay together on as few cards as possible and
neighbouring sites share a card.  Why that matters for the load board:

* DDR: all pins of a site go to ONE card.  A pin name then has exactly one route per site,
  so the cross-site length spread is set by card position only, not by pins that happen to
  straddle two cards.
* SerDes / analog cards are shared by a compact block of neighbouring sites (2x2 on a 4x2
  array) instead of a whole row.
* Spare channels on a card that can serve only one site (DDR card: 34 of 64 used) are filled
  with that site's slower pins, so no extra DIG200 card is bought for them.

Capacity checks are unchanged: a pin only goes to a card type whose rate/voltage limits it
meets (_chain below is the planner's own rule).  This module never decides feasibility on its
own: planner_strategy.plan() falls back to capacity-first whenever this packer would need more
resources than capacity-first.
"""
import math

import numpy as np
import pandas as pd

from . import ganging, rules
from .geometry import cluster_order, DEFAULT_COLS, DEFAULT_ROWS


def _chain(pin, spec):
    """Card types allowed for a pin (the planner's own rule: rate AND voltage range, cheapest first)."""
    return rules.pin_chain(pin, spec)


RAIL_COLUMNS = ["Site", "Rail", "Card", "Headroom", "Voltage_V", "Current_A", "Gang_Channels", "Gang_Capacity_A", "First_Channel"]


def plan_affinity(pins, rails, spec, cfg, n):
    inv = cfg.get("inventory")
    order = list(spec.index)
    cols = int(cfg.get("socket_cols", DEFAULT_COLS))
    rows_ = int(cfg.get("socket_rows", DEFAULT_ROWS))
    P = pins.to_dict("records")
    prow = {p["Pin_Name"]: p for p in P}
    util_per_site = sum(1 for p in P if p["Pin_Type"] == "UTILITY")

    # ---- per-site placement units: a pin, or a differential pair kept together
    members, done = [], set()
    for p in P:
        nm = p["Pin_Name"]
        if nm in done or p["Pin_Type"] == "UTILITY":
            continue
        names = [nm]
        if p["Pin_Type"] in ("DIFF_P", "DIFF_N") and isinstance(p["Diff_Partner"], str) and p["Diff_Partner"] in prow:
            names = [nm, p["Diff_Partner"]] if p["Pin_Type"] == "DIFF_P" else [p["Diff_Partner"], nm]
        done.update(names)
        ch = _chain(p, spec)
        members.append(dict(names=names, need=len(names), chain=ch, head=(ch[0] if ch else None), group=p["Group_Port"]))

    cards = {t: [] for t in order}
    pin_rows, rail_rows, short = [], [], {}

    def cap_of(t):
        return int(spec.loc[t, "Channels_per_Card"])

    def find_card(t, size):
        c = next((c for c in cards[t] if c["cap"] - c["used"] >= size), None)
        if c is None and size <= cap_of(t) and (inv is None or len(cards[t]) < inv.get(t, 0)):
            c = dict(name=f"{t}_{len(cards[t]) + 1}", type=t, used=0, cap=cap_of(t))
            cards[t].append(c)
        return c

    def put(c, site, m):
        first = c["used"] + 1
        c["used"] += m["need"]
        for k, nm in enumerate(m["names"]):
            pr = prow[nm]
            pin_rows.append(dict(Site=site, Pin_Name=nm, Pin_Type=pr["Pin_Type"], Group_Port=pr["Group_Port"], Card=c["name"],
                                 Channel=first + k, Data_Rate_Mbps=pr["Data_Rate_Mbps"], Status="MAPPED"))

    def mark_short(site, m, label, need, names):
        short.setdefault(label, dict(units=0, channels=0, sites=set()))
        short[label]["units"] += 1
        short[label]["channels"] += need
        short[label]["sites"].add(site)
        for nm in names:
            pin_rows.append(dict(Site=site, Pin_Name=nm, Pin_Type=prow[nm]["Pin_Type"], Group_Port=prow[nm]["Group_Port"], Card="",
                                 Channel=None, Data_Rate_Mbps=prow[nm]["Data_Rate_Mbps"], Status=f"UNMAPPED - no {label} channel"))

    def place_single(site, m):
        for t in m["chain"]:
            c = find_card(t, m["need"])
            if c is not None:
                put(c, site, m)
                return True
        mark_short(site, m, (m["chain"][0] if m["chain"] else "UNSUPPORTED rate/voltage"), m["need"], m["names"])
        return False

    sites = [f"S{s}" for s in range(1, n + 1)]
    remaining = {s: list(range(len(members))) for s in sites}

    # ---- pins: head types fastest first, so a fast card's spare channels can absorb slower pins
    def rank(t):
        if spec.loc[t, "Resource_Class"] == "DIGITAL":
            r = spec.loc[t, "Max_Rate_Mbps"]
            return (0, -(0 if pd.isna(r) else float(r)))
        return (1, 0.0)

    heads = sorted({m["head"] for m in members if m["head"] is not None}, key=rank)
    for t in heads:
        per_site = [sum(members[i]["need"] for i in remaining[s] if members[i]["head"] == t) for s in sites]
        need_t = max(per_site) if per_site else 0
        if need_t == 0:
            continue
        cap = cap_of(t)
        group = max(1, cap // need_t)               # sites that can share one card
        exclusive = 2 * need_t > cap                # card can serve one site only -> spare channels are stranded
        for s0 in cluster_order(n, group, cols, rows_):
            site = f"S{s0 + 1}"
            mine = [i for i in remaining[site] if members[i]["head"] == t]
            need = sum(members[i]["need"] for i in mine)
            if not mine:
                continue
            c = find_card(t, need)
            if c is not None:
                for i in mine:
                    put(c, site, members[i])
                remaining[site] = [i for i in remaining[site] if i not in mine]
                if exclusive:                        # fill the stranded channels with this site's other pins
                    spare = c["cap"] - c["used"]
                    byg = {}
                    for i in remaining[site]:
                        if t in members[i]["chain"]:
                            byg.setdefault(members[i]["group"], []).append(i)
                    for g, idx in sorted(byg.items(), key=lambda kv: (-sum(members[i]["need"] for i in kv[1]), kv[0])):
                        tot = sum(members[i]["need"] for i in idx)
                        if tot <= spare:
                            for i in idx:
                                put(c, site, members[i])
                            remaining[site] = [i for i in remaining[site] if i not in idx]
                            spare -= tot
            else:                                    # no card left (fixed inventory): pin by pin, like capacity-first
                for i in mine:
                    place_single(site, members[i])
                remaining[site] = [i for i in remaining[site] if i not in mine]
    # pins with no allowed card type at all
    for site in sites:
        for i in remaining[site]:
            place_single(site, members[i])

    # ---- rails: gang sizing identical to the planner; units go in site order
    units, seq, rnotes = [], 0, []
    for s in range(1, n + 1):
        for r in rails.itertuples():
            cand, rejected = ganging.rail_candidates(r.Voltage_V, r.Max_Current_A, spec, cfg["hc_threshold_a"], cfg.get("gang_rank", "legacy"))
            units.append(dict(site=f"S{s}", rail=r, chain=cand, idx=seq, rejected=rejected))
            seq += 1
    units.sort(key=lambda u: (len(u["chain"]), u["idx"]))
    for u in units:
        r = u["rail"]
        placed, skipped = False, []
        for t, size in u["chain"]:
            c = find_card(t, size)
            if c is None:
                skipped.append(t)
                continue
            first = c["used"] + 1
            c["used"] += size
            chI = spec.loc[t, "Ch_Max_Current_A"]
            rail_rows.append(dict(Site=u["site"], Rail=r.Rail_Name, Card=c["name"], Headroom=round(size * chI / r.Max_Current_A - 1, 4),
                                  Voltage_V=r.Voltage_V, Current_A=r.Max_Current_A, Gang_Channels=size,
                                  Gang_Capacity_A=round(size * chI, 3), First_Channel=first))
            sel, rej = ganging.explain(t, u["chain"], u["rejected"], skipped)
            rnotes.append(dict(Site=u["site"], Rail=r.Rail_Name, Card_Type=t, Selection=sel, Rejected_Candidates=rej))
            placed = True
            break
        if not placed:
            sel, rej = ganging.explain(None, u["chain"], u["rejected"], skipped)
            rnotes.append(dict(Site=u["site"], Rail=r.Rail_Name, Card_Type="", Selection=sel, Rejected_Candidates=rej))
            lab = u["chain"][0][0] if u["chain"] else "UNSUPPORTED rail V/I"
            short.setdefault(lab, dict(units=0, channels=0, sites=set()))
            short[lab]["units"] += 1
            short[lab]["channels"] += (u["chain"][0][1] if u["chain"] else 0)
            short[lab]["sites"].add(u["site"])
            rail_rows.append(dict(Site=u["site"], Rail=r.Rail_Name, Card="", Headroom=None, Voltage_V=r.Voltage_V,
                                  Current_A=r.Max_Current_A, Gang_Channels=None, Gang_Capacity_A=None, First_Channel=None))

    ctype = {c["name"]: c["type"] for t in order for c in cards[t]}
    why = [dict(Site=r["Site"], Pin_Name=r["Pin_Name"], Reason=(rules.reason_for(ctype[r["Card"]], prow[r["Pin_Name"]], spec)
                                                              if r["Card"] else "UNMAPPED")) for r in pin_rows]

    # ---- physical card list, slots, reasons, utility lines (same bookkeeping as planner.plan)
    phys = {t: list(cards[t]) for t in order}
    if inv is not None:
        for t in order:
            while len(phys[t]) < inv.get(t, 0):
                phys[t].append(dict(name=f"{t}_{len(phys[t]) + 1}", type=t, used=0, cap=cap_of(t)))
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
            have = (inv.get(lab, 0) * cap_of(lab)) if inv is not None else None
        reasons.append(f"{lab}: {d['channels']} channel(s) cannot be placed for {len(d['sites'])} site(s)"
                       + (f" (installed capacity {have} ch)" if have is not None else ""))
    slots_ok = slots_used <= cfg["total_slots"]
    if not slots_ok:
        reasons.append(f"Tester slots: {slots_used} required vs {cfg['total_slots']} available")
    util_need = util_per_site * n
    util_ok = util_need <= cfg["utility_total"]
    if not util_ok:
        reasons.append(f"Utility lines: {util_need} required vs {cfg['utility_total']} available")
    utility_pins = [q for q in P if q["Pin_Type"] == "UTILITY"]
    umap = [dict(Site=f"S{s}", Pin_Name=p["Pin_Name"], Utility_Line=(s - 1) * util_per_site + k + 1)
            for s in range(1, n + 1) for k, p in enumerate(utility_pins)]
    limiting = list(short) + ([] if slots_ok else ["Tester slots"]) + ([] if util_ok else ["Utility lines"])
    return dict(n=n, feasible=not reasons, reasons=reasons, limiting=limiting, pinmap=pd.DataFrame(pin_rows),
                railmap=pd.DataFrame(rail_rows, columns=None if rail_rows else RAIL_COLUMNS), cards=pd.DataFrame(crow), slots_used=slots_used, slots_total=cfg["total_slots"],
                utility_used=util_need, utility_total=cfg["utility_total"], utilmap=pd.DataFrame(umap), short=short,
                pin_reasons=pd.DataFrame(why, columns=["Site", "Pin_Name", "Reason"]),
                rail_notes=pd.DataFrame(rnotes, columns=["Site", "Rail", "Card_Type", "Selection", "Rejected_Candidates"]),
                card_strategy="cheapest_first", gang_rank=cfg.get("gang_rank", "legacy"))
