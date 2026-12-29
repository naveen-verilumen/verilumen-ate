"""
V93000 Load Board Configurator - feasibility engine.

Sits in front of the existing loadboard_advisor.py (kept unchanged apart from two documented fixes).
Engine answers: does the pin list fit the tester, how many sites, which pin goes to which card/channel,
what limits it, which risks exist.  Advisor then supplies SI / PDN / socket / ML / slot-plan estimates.

All card capacities come from the Instruments sheet of the tester dataset workbook (columns marked
ENGINEERING-ASSUMPTION in the Provenance sheet).  Nothing here is a manufacturer specification.
"""
import math, os, json, tempfile, importlib
import numpy as np
import pandas as pd

try:                                                   # M2 / M3 modules (work as app.engine.* and as bare imports)
    from app.engine import rules, ganging
except ImportError:                                    # pragma: no cover
    import rules, ganging

DIGITAL = {"DIG_IN", "DIG_OUT", "DIG_IO", "CLK", "DIFF_P", "DIFF_N"}
ANALOG = {"ANALOG_IN", "ANALOG_OUT"}
VALID_TYPES = DIGITAL | ANALOG | {"UTILITY"}
GROUP_BY_PREFIX = {"DDR": "DDR", "SERDES": "SERDES", "SCAN": "SCAN", "GPIO": "GPIO", "SPI": "SPI", "I2C": "I2C",
                   "REFCLK": "REFCLK", "ADC": "ADC", "DAC": "DAC", "T": "JTAG", "UTIL": "UTILITY"}
DEFAULT_CFG = dict(total_slots=32, utility_total=32, handler_sites=8, hc_threshold_a=1.0, gang_headroom_min=0.2,
                   inventory=None, rate_margin=0.9, util_warn=0.85, card_strategy="cheapest_first", gang_rank="legacy")


# ------------------------------------------------------------------ loading
def load_dataset(path):
    x = pd.read_excel(path, sheet_name=None)
    spec = x["Instruments"].set_index("Card_Type")
    sysd = dict(zip(x["System"]["Parameter"], x["System"]["Value"]))
    inv = None
    if "Installed_Inventory" in x:
        inv = dict(zip(x["Installed_Inventory"]["Card_Type"], x["Installed_Inventory"]["Count"].astype(int)))
    return dict(pins=x["Pins"], rails=x["Rails"], spec=spec, system=sysd, installed=inv)


def cfg_from_system(sysd, board_xlsx=None, **over):
    c = dict(DEFAULT_CFG)
    c["total_slots"] = int(sysd.get("Total_Slots", 32))
    c["utility_total"] = int(sysd.get("Utility_Lines_Total", 32))
    c["hc_threshold_a"] = float(sysd.get("HC_Threshold_A", 1.0))
    if board_xlsx:
        b = pd.read_excel(board_xlsx, sheet_name="Board")
        b = dict(zip(b["Parameter"], b["Value"]))
        c["handler_sites"] = int(b["Socket_Cols"]) * int(b["Socket_Rows"])
        c["gang_headroom_min"] = float(b["Gang_Headroom_Min"])
        c["total_slots"] = int(b["Slots_On_Ring"])
    c.update(over)
    return c


# ------------------------------------------------------------------ Module 1: pin-list analyser
def analyse_pins(pins):
    """Return (clean_df, issues). issues: list of dict(level, pin, issue). level ERROR blocks the run."""
    issues = []
    df = pins.copy()
    need = ["Pin_Name", "Pin_Type"]
    for c in need:
        if c not in df.columns:
            issues.append(dict(level="ERROR", pin="*", issue=f"Required column missing: {c}"))
    if any(i["level"] == "ERROR" for i in issues):
        return df, issues
    for c, d in [("Group_Port", None), ("Data_Rate_Mbps", np.nan), ("Voltage_V", np.nan), ("Diff_Partner", None), ("Direction", None)]:
        if c not in df.columns:
            df[c] = d
            if c in ("Data_Rate_Mbps",):
                issues.append(dict(level="WARNING", pin="*", issue=f"Column {c} absent - digital pins cannot be speed-checked"))
    df["Pin_Name"] = df["Pin_Name"].astype("string").str.strip()
    df["Pin_Type"] = df["Pin_Type"].astype("string").str.strip().str.upper()
    for r in df.itertuples():
        nm = r.Pin_Name if isinstance(r.Pin_Name, str) and r.Pin_Name else None
        if nm is None:
            issues.append(dict(level="ERROR", pin=f"row {r.Index + 2}", issue="Missing Pin_Name")); continue
        if not isinstance(r.Pin_Type, str) or r.Pin_Type in ("", "<NA>"):
            issues.append(dict(level="ERROR", pin=nm, issue="Missing Pin_Type"))
        elif r.Pin_Type not in VALID_TYPES:
            issues.append(dict(level="ERROR", pin=nm, issue=f"Unknown Pin_Type '{r.Pin_Type}' (valid: {', '.join(sorted(VALID_TYPES))})"))
    dup = df[df["Pin_Name"].notna() & df["Pin_Name"].duplicated(keep=False)]
    for nm in dup["Pin_Name"].unique():
        issues.append(dict(level="ERROR", pin=nm, issue=f"Duplicate pin definition ({int((dup.Pin_Name == nm).sum())} rows)"))
    rate = pd.to_numeric(df["Data_Rate_Mbps"], errors="coerce")
    for i, r in df.iterrows():
        t = r["Pin_Type"]
        raw = r["Data_Rate_Mbps"]
        if t in DIGITAL:
            if pd.isna(rate[i]):
                issues.append(dict(level="ERROR", pin=r["Pin_Name"], issue=f"Missing/non-numeric Data_Rate_Mbps ('{raw}')" if not pd.isna(raw) else "Missing Data_Rate_Mbps"))
            elif rate[i] < 0:
                issues.append(dict(level="ERROR", pin=r["Pin_Name"], issue="Negative data rate"))
            if pd.isna(pd.to_numeric(r["Voltage_V"], errors="coerce")):
                issues.append(dict(level="WARNING", pin=r["Pin_Name"], issue="Voltage_V missing - IO voltage compatibility not checked"))
        if t in ANALOG and pd.isna(r["Group_Port"]):
            pass
    df["Data_Rate_Mbps"] = rate
    df["Voltage_V"] = pd.to_numeric(df["Voltage_V"], errors="coerce")
    # group derive
    def grp(r):
        if isinstance(r["Group_Port"], str) and r["Group_Port"].strip():
            return r["Group_Port"].strip().upper()
        n = str(r["Pin_Name"]).upper()
        for k in sorted(GROUP_BY_PREFIX, key=len, reverse=True):
            if n.startswith(k):
                return GROUP_BY_PREFIX[k]
        return "OTHER"
    miss_g = df["Group_Port"].isna().sum()
    df["Group_Port"] = df.apply(grp, axis=1)
    if miss_g:
        issues.append(dict(level="WARNING", pin="*", issue=f"{miss_g} pins had no Group_Port; derived from name prefix"))
    # differential pairs
    names = set(df["Pin_Name"].dropna())
    partner = {}
    for r in df.itertuples():
        if r.Pin_Type in ("DIFF_P", "DIFF_N") and isinstance(r.Pin_Name, str):
            p = r.Diff_Partner if isinstance(r.Diff_Partner, str) and r.Diff_Partner.strip() else None
            if p is None:
                if r.Pin_Name.endswith("_P"): p = r.Pin_Name[:-2] + "_N"
                elif r.Pin_Name.endswith("_N"): p = r.Pin_Name[:-2] + "_P"
            partner[r.Pin_Name] = p
    ptype = dict(zip(df["Pin_Name"], df["Pin_Type"]))
    for n, p in partner.items():
        if p is None or p not in names:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential pin has no partner pin in the list ({p})"))
        elif ptype[n] == ptype[p]:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential partner {p} has the same polarity ({ptype[n]})"))
        elif partner.get(p) != n:
            issues.append(dict(level="ERROR", pin=n, issue=f"Differential pairing not reciprocal with {p}"))
    df["Diff_Partner"] = df["Pin_Name"].map(partner)
    return df, issues


def pin_summary(df):
    d = df.copy()
    return dict(total=len(d), by_type=d["Pin_Type"].value_counts().to_dict(), by_group=d["Group_Port"].value_counts().to_dict(),
                diff_pairs=int((d["Pin_Type"] == "DIFF_P").sum()),
                max_rate_mbps=float(d["Data_Rate_Mbps"].max()) if d["Data_Rate_Mbps"].notna().any() else None)


# ------------------------------------------------------------------ Modules 2/3/5/7: planner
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


def pinmap_explained(pl):
    """Pin_Map with the M2 Reason column (kept apart in plan() so the core tables stay identical to the prototype)."""
    pm, r = pl["pinmap"], pl.get("pin_reasons")
    return pm if r is None or not len(pm) else pm.merge(r, on=["Site", "Pin_Name"], how="left")


def railmap_explained(pl):
    """Power_Allocation with the M3 columns Card_Type, Selection, Rejected_Candidates."""
    rm, r = pl["railmap"], pl.get("rail_notes")
    return rm if r is None or not len(rm) else rm.merge(r, on=["Site", "Rail"], how="left")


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


# ------------------------------------------------------------------ independent verifier
def verify_plan(pl, pins, rails, spec, cfg):
    """Re-derive every constraint from the output tables only. Returns list of violations (empty = consistent)."""
    v = []
    pm = pl["pinmap"]; mapped = pm[pm.Status == "MAPPED"]
    if mapped.duplicated(["Site", "Pin_Name"]).any(): v.append("duplicate (Site,Pin) mapping")
    if mapped.duplicated(["Card", "Channel"]).any(): v.append("duplicate (Card,Channel) assignment")
    ctype = dict(zip(pl["cards"].Card, pl["cards"].Card_Type))
    for card, g in mapped.groupby("Card"):
        t = ctype[card]
        if g.Channel.max() > spec.loc[t, "Channels_per_Card"]: v.append(f"{card} channel index exceeds card capacity")
        if spec.loc[t, "Resource_Class"] == "DIGITAL":
            bad = g[g.Data_Rate_Mbps > spec.loc[t, "Max_Rate_Mbps"]]
            if len(bad): v.append(f"{card}: {len(bad)} pins faster than card max rate")
            volts = g.Pin_Name.map(pins.drop_duplicates("Pin_Name").set_index("Pin_Name")["Voltage_V"]).astype(float)
            outside = volts[(volts > spec.loc[t, "Max_IO_V"]) | (volts < rules.io_lo(spec, t))]
            if len(outside): v.append(f"{card}: {len(outside)} pins outside the card I/O voltage range")
    pr = pins.set_index("Pin_Name")
    for (site, card), g in mapped.groupby(["Site", "Card"]):
        for r in g.itertuples():
            if r.Pin_Type == "DIFF_P":
                n = pr.loc[r.Pin_Name, "Diff_Partner"]
                m = mapped[(mapped.Site == site) & (mapped.Pin_Name == n)]
                if len(m) != 1 or m.iloc[0].Card != r.Card or abs(int(m.iloc[0].Channel) - int(r.Channel)) != 1:
                    v.append(f"differential pair {r.Pin_Name}/{n} broken at {site}")
    rs = pl.get("pin_reasons")
    if rs is not None and len(mapped):
        m = mapped.merge(rs, on=["Site", "Pin_Name"], how="left")
        if m.Reason.isna().any() or (m.Reason == "").any(): v.append("placement without a reason code")
    if pl["feasible"]:
        want = len(pins[pins.Pin_Type != "UTILITY"]) * pl["n"]
        if len(mapped) != want: v.append(f"mapped {len(mapped)} pins, expected {want}")
        rm = pl["railmap"]
        if len(rm) != len(rails) * pl["n"] or (rm.Headroom < -1e-9).any() or (rm.Card == "").any(): v.append("rail allocation incomplete or over capacity")
        dpsload = rm.groupby("Card").Gang_Channels.sum()
        for c, used in dpsload.items():
            if used > spec.loc[ctype[c], "Channels_per_Card"]: v.append(f"{c} DPS channels oversubscribed")
        if pl["slots_used"] > cfg["total_slots"]: v.append("slot capacity exceeded in feasible plan")
        if pl["utility_used"] > cfg["utility_total"]: v.append("utility lines exceeded in feasible plan")
        inv = cfg.get("inventory")
        if inv is not None:
            for t, k in pl["cards"].groupby("Card_Type").size().items():
                if k > inv.get(t, 0): v.append(f"{t} cards exceed inventory")
    return v


# ------------------------------------------------------------------ Module 5 / 8 / 9 helpers
def power_table(pl, spec, cfg):
    rm = pl["railmap"]
    if not len(rm): return pd.DataFrame()
    ctype = dict(zip(pl["cards"].Card, pl["cards"].Card_Type))
    g = rm.assign(Card_Type=rm.Card.map(ctype)).groupby("Rail").agg(Voltage_V=("Voltage_V", "first"), I_site_A=("Current_A", "first"),
        I_total_A=("Current_A", "sum"), Gang_Channels_per_site=("Gang_Channels", "min"), Min_Headroom=("Headroom", "min"),
        DPS_Types=("Card_Type", lambda s: ", ".join(sorted(set(x for x in s if isinstance(x, str)))))).reset_index()
    g["Headroom_Flag"] = np.where(g.Min_Headroom < 0, "OVER CAPACITY", np.where(g.Min_Headroom < cfg["gang_headroom_min"], "LOW", "OK"))
    return g


def socket_check(board_xlsx, rails, pins):
    b = pd.read_excel(board_xlsx, sheet_name=None)
    pkg = dict(zip(b["Package"]["Parameter"], b["Package"]["Value"]))
    maxr = float(pins["Data_Rate_Mbps"].max() or 0) / 1000
    need = maxr / 2 * 1.5
    ball_i = float((rails.Max_Current_A / rails.Ball_Count.clip(lower=1)).max())
    out = []
    for s in b["Socket_Options"].itertuples():
        rs = []
        if s.Min_Pitch_mm > pkg["Ball_Pitch"]: rs.append("pitch")
        if s.Max_Current_A < ball_i: rs.append("current")
        if s.Bandwidth_GHz_1dB < need: rs.append(f"bandwidth < {need:.1f} GHz")
        if s.Life_Insertions < pkg["Insertions_Required"]: rs.append("life")
        out.append(dict(socket=s.Socket, passes=not rs, fails_on=", ".join(rs), cost_per_k_ins=round(s.Cost_USD / (s.Life_Insertions / 1000), 2)))
    out = pd.DataFrame(out).sort_values(["passes", "cost_per_k_ins"], ascending=[False, True])
    return out, dict(max_ball_current_a=ball_i, package_ball_limit_a=float(pkg["Max_Ball_Current"]), need_bw_ghz=need)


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


# ------------------------------------------------------------------ tester workbooks + advisor
def _write_card_util(w, sheet, cards_df, note):
    cu = cards_df[["Card", "Card_Type", "Slot"]]
    pd.DataFrame().to_excel(w, sheet_name=sheet, index=False)
    cu.to_excel(w, sheet_name=sheet, startrow=2, index=False)
    w.sheets[sheet]["A1"] = note


def write_results_workbook(path, target, installed=None, note=""):
    """target / installed: plan dicts. Sheet names and columns follow loadboard_advisor.load()."""
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        for tag, p in (("Target", target), ("Installed", installed if installed is not None else target)):
            p["pinmap"].to_excel(w, sheet_name=f"PinMap_{tag}", index=False)
            p["railmap"][["Site", "Rail", "Card", "Headroom", "Voltage_V", "Current_A", "Gang_Channels", "Gang_Capacity_A"]].to_excel(w, sheet_name=f"RailMap_{tag}", index=False)
            _write_card_util(w, f"Card_Util_{tag}", p["cards"], f"{tag}: card list and slot order (header on row 3 as loadboard_advisor.load expects). {note}")
            p["utilmap"].to_excel(w, sheet_name=f"UtilityMap_{tag}", index=False)
    return path


def write_dataset_workbook(path, pins, rails, spec, system, inventory=None, provenance=None):
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        pins[["Pin_Name", "Pin_Type", "Group_Port", "Data_Rate_Mbps", "Voltage_V", "Diff_Partner"]].to_excel(w, sheet_name="Pins", index=False)
        rails.to_excel(w, sheet_name="Rails", index=False)
        spec.reset_index().to_excel(w, sheet_name="Instruments", index=False)
        pd.DataFrame(list(system.items()), columns=["Parameter", "Value"]).to_excel(w, sheet_name="System", index=False)
        if inventory:
            pd.DataFrame(list(inventory.items()), columns=["Card_Type", "Count"]).to_excel(w, sheet_name="Installed_Inventory", index=False)
        if provenance is not None:
            provenance.to_excel(w, sheet_name="Provenance", index=False)
    return path


def run_advisor(pins, rails, spec, system, pl, board_xlsx, past_xlsx, out_dir, scenario="B"):
    import loadboard_advisor as adv
    importlib.reload(adv)
    tmp = tempfile.mkdtemp()
    d, r = os.path.join(tmp, "dataset.xlsx"), os.path.join(tmp, "results.xlsx")
    write_dataset_workbook(d, pins.assign(Diff_Partner=pins.get("Diff_Partner")), rails, spec, system)
    write_results_workbook(r, pl)
    return adv.advise(d, r, board_xlsx, past_xlsx, out_dir, scenario=scenario)


# ------------------------------------------------------------------ Module 10: full analysis
def analyse(pins_raw, rails, spec, cfg, system, target_sites, board_xlsx, past_xlsx, out_dir=None, use_advisor=True,
            device="DEVICE", scenario="B", n_max=None):
    pins, issues = analyse_pins(pins_raw)
    res = dict(device=device, scenario=scenario, cfg=cfg, spec=spec, issues=pd.DataFrame(issues, columns=["level", "pin", "issue"]),
               target_sites=target_sites, handler_limit=cfg["handler_sites"], pins=pins, rails=rails, plan=None, advisor=None,
               status="INVALID_INPUT" if any(i["level"] == "ERROR" for i in issues) else None)
    if res["status"]:
        res.update(summary=pin_summary(pins) if "Pin_Type" in pins else {}, sweep=pd.DataFrame(), max_resource_sites=0, max_sites=0, recommended=0,
                   power=pd.DataFrame(), risks=[dict(Severity="High", Risk="Invalid pin list", Value=f"{(res['issues'].level == 'ERROR').sum()} errors", Limit="0",
                          Reason="Configuration cannot be evaluated until the pin list is repaired.", Mitigation="Fix the listed pin errors and re-run.")],
                   explanation="Pin list rejected: " + "; ".join(f"{i['pin']}: {i['issue']}" for i in issues if i["level"] == "ERROR")[:600],
                   violations=[], util=pd.DataFrame(), socket=None)
        return res
    res["summary"] = pin_summary(pins)
    plans, max_res = sweep(pins, rails, spec, cfg, n_max)
    res["plans"], res["max_resource_sites"] = plans, max_res
    res["max_sites"] = min(max_res, cfg["handler_sites"])
    req = plans[target_sites - 1] if target_sites <= len(plans) else plan(pins, rails, spec, cfg, target_sites)
    res["requested_plan"] = req
    rec = target_sites if (req["feasible"] and target_sites <= res["handler_limit"]) else res["max_sites"]
    res["recommended"] = rec
    res["sweep"] = sweep_table(plans, spec)
    res["plan"] = plans[rec - 1] if rec >= 1 else plans[0]
    res["util"] = utilisation(res["plan"], spec)
    res["power"] = power_table(res["plan"], spec, cfg)
    res["violations"] = verify_plan(res["plan"], pins, rails, spec, cfg) if rec >= 1 else []
    res["status"] = "FEASIBLE" if (req["feasible"] and target_sites <= res["handler_limit"]) else ("PARTIAL (reduce sites)" if rec >= 1 else "INFEASIBLE")
    if board_xlsx:
        res["socket"] = socket_check(board_xlsx, rails, pins)
    # explanation
    first_fail = next((p for p in plans if not p["feasible"]), None)
    ex = []
    if req["feasible"]:
        ex.append(f"PASS: {target_sites} site(s) fit the tester configuration.")
    else:
        ex.append(f"FAIL at {target_sites} site(s): " + "; ".join(req["reasons"]) + ".")
    if target_sites > res["handler_limit"]:
        ex.append(f"The board socket array allows only {res['handler_limit']} sites.")
    ex.append(f"Resource-limited maximum = {max_res} site(s); socket-array limit = {res['handler_limit']}; supported maximum = {res['max_sites']}.")
    if first_fail:
        ex.append(f"Site count {first_fail['n']} is the first to fail. Limiting resource: {', '.join(first_fail['limiting'])}. " + "; ".join(first_fail["reasons"]) + ".")
    else:
        ex.append("No failure found up to the swept site count.")
    res["explanation"] = " ".join(ex)
    # advisor
    if use_advisor and rec >= 1 and out_dir:
        try:
            res["advisor"] = run_advisor(pins, rails, spec, system, res["plan"], board_xlsx, past_xlsx, out_dir, scenario)
        except Exception as e:  # keep the engine usable even when advisor inputs are odd
            res["advisor_error"] = f"{type(e).__name__}: {e}"
    res["risks"] = risk_list(res)
    return res


# ------------------------------------------------------------------ report
def build_report(res, path):
    from openpyxl.styles import Font, PatternFill, Alignment
    spec = res["spec"]
    pl = res["plan"]
    summ = [("Device", res["device"]), ("Scenario", "Target (buy as needed, slot-limited)" if res["cfg"].get("inventory") is None else "Installed (fixed inventory)"),
            ("Overall status", res["status"]), ("Target sites requested", res["target_sites"]),
            ("Resource-limited maximum sites", res.get("max_resource_sites")), ("Socket-array limit", res["handler_limit"]),
            ("Supported maximum sites", res.get("max_sites")), ("Recommended sites", res.get("recommended")),
            ("Why pass / fail", res["explanation"])]
    a = res.get("advisor")
    if a:
        summ += [("Recommended layers", a["layers"]), ("Laminate (high-speed layers)", a["hs_laminate"]), ("Socket", a["socket"]),
                 ("Worst SerDes route (in)", a["worst_serdes_in"]), ("Total current (A)", a["total_current_a"]),
                 ("Cost estimate (kUSD, ML)", round(a["ml"]["Cost_kUSD"]["pred"], 1)), ("Lead time (wk, ML)", round(a["ml"]["Lead_Time_wk"]["pred"], 1)),
                 ("SI issue probability (ML)", round(a["ml"]["SI_Issue"]["prob"], 3)), ("PI issue probability (ML)", round(a["ml"]["PI_Issue"]["prob"], 3)),
                 ("ML note", f"Trained on {a['n_history']} SYNTHETIC past boards; deterministic resource checks are the primary feasibility decision.")]
    elif res.get("advisor_error"):
        summ.append(("Advisor", res["advisor_error"]))
    summ.append(("Data note", "Card capacities are ENGINEERING ASSUMPTIONS (see Assumptions sheet); not V93000 manufacturer specs."))
    sheets = {"Summary": pd.DataFrame(summ, columns=["Item", "Value"]), "Pin_Issues": res["issues"]}
    if pl is not None:
        sheets.update({"Site_Sweep": res["sweep"], "Utilisation": res["util"], "Pin_Map": pinmap_explained(pl), "Card_Allocation": pl["cards"],
                       "Power_Allocation": railmap_explained(pl), "Power_Summary": res["power"], "Utility_Map": pl["utilmap"]})
        if res.get("socket"): sheets["Socket_Check"] = res["socket"][0]
    sheets["Risks"] = pd.DataFrame(res["risks"])
    if a:
        sheets["Advisor_Recs"] = pd.DataFrame(a["recs"])
        sheets["SI_Laminates"] = pd.DataFrame(a["laminates"])
        sheets["PDN"] = pd.DataFrame(a["pdn"])
        sheets["ML_Similar_Boards"] = pd.DataFrame(a["near"])
    sheets["Assumptions"] = spec.reset_index()
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        for n, df in sheets.items():
            df.to_excel(w, sheet_name=n[:31], index=False)
            ws = w.sheets[n[:31]]
            for c in ws[1]:
                c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3864")
            for col in ws.columns:
                m = max(len(str(c.value)) if c.value is not None else 0 for c in list(col)[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, m + 2), 70 if n != "Summary" else 110)
            ws.freeze_panes = "A2"
            if n == "Summary":
                for r in ws.iter_rows(min_row=2):
                    r[1].alignment = Alignment(wrap_text=True, vertical="top")
    return path
