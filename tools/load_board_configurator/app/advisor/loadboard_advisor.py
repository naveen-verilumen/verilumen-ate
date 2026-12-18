"""
Load-board pre-design advisor.

Usage:
    python loadboard_advisor.py <dataset.xlsx> <results.xlsx> <05_Board_Inputs.xlsx> <06_Past_Boards.xlsx> <out_dir> [scenario]

Reads the tester-optimizer dataset + results (scenario B = optimized target by default), board inputs and
past-board history, then produces recommendations, risk flags, SI/PDN estimates and ML predictions:
    <out_dir>/LoadBoard_Brief.xlsx, <out_dir>/brief.json, <out_dir>/dash/*.csv
Estimates are rule-of-thumb pre-layout numbers, not sign-off.
"""
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_predict, KFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

HS_WEIGHT = {"SERDES": 10, "DDR": 4, "REFCLK": 4, "ADC": 3, "DAC": 3}
FEATS = ["Sites", "Signal_Nets_Total", "Diff_Pairs_Total", "Max_Rate_Gbps", "Total_Current_A", "Mat_Loss", "Worst_HS_Route_in"]


def kv(df):
    return dict(zip(df["Parameter"], df["Value"]))


# ----------------------------------------------------------------------------- load
def load(dataset, results, board, past, scenario):
    d = pd.read_excel(dataset, sheet_name=None)
    r = pd.read_excel(results, sheet_name=None)
    b = pd.read_excel(board, sheet_name=None)
    tag = "Target" if scenario == "B" else "Installed"
    pins = d["Pins"]
    pins = pins[pins["Pin_Type"].isin(["DIG_IN", "DIG_OUT", "DIG_IO", "CLK", "DIFF_P", "DIFF_N", "ANALOG_IN", "ANALOG_OUT"])]
    return dict(pins=pins, rails=d["Rails"], inst=d["Instruments"], sysd=kv(d["System"]),
                pinmap=r[f"PinMap_{tag}"], railmap=r[f"RailMap_{tag}"],
                util=pd.read_excel(results, sheet_name=f"Card_Util_{tag}", header=2),
                pkg=kv(b["Package"]), brd=kv(b["Board"]), sockets=b["Socket_Options"], lam=b["Laminates"],
                fab=kv(b["Fab_Limits"]), past=pd.read_excel(past, sheet_name="Past_Boards"))


# ----------------------------------------------------------------------------- geometry
def socket_xy(brd, n_sites):
    cols, rows_ = int(brd["Socket_Cols"]), int(brd["Socket_Rows"])
    px, py = float(brd["Socket_Pitch_X"]), float(brd["Socket_Pitch_Y"])
    out = {}
    for s in range(n_sites):
        c, rr = s % cols, s // cols
        out[f"S{s + 1}"] = ((c - (cols - 1) / 2) * px, ((rows_ - 1) / 2 - rr) * py)
    return out


def slot_xy(brd, slot):
    n, R = int(brd["Slots_On_Ring"]), float(brd["Pogo_Ring_Radius"])
    a = 2 * math.pi * (slot - 0.5) / n
    return R * math.cos(a), R * math.sin(a)


def card_center(brd, first_slot, width):
    xs = [slot_xy(brd, first_slot + k) for k in range(width)]
    return sum(p[0] for p in xs) / width, sum(p[1] for p in xs) / width


def nets(D):
    """One row per routed connection: signal pins and rail gangs."""
    pm = D["pinmap"].copy()
    pm["kind"] = "signal"
    pm["weight"] = pm["Group_Port"].map(HS_WEIGHT).fillna(1.0)
    rm = D["railmap"].copy()
    rcur = dict(zip(D["rails"]["Rail_Name"], D["rails"]["Max_Current_A"]))
    rm = rm.rename(columns={"Rail": "Pin_Name"})
    rm["Group_Port"] = "POWER"
    rm["Pin_Type"] = "PWR"
    rm["kind"] = "rail"
    rm["weight"] = rm["Pin_Name"].map(rcur).fillna(0.1) * 2
    cols = ["Site", "Pin_Name", "Pin_Type", "Group_Port", "Card", "kind", "weight"]
    return pd.concat([pm[cols], rm[cols]], ignore_index=True)


def lengths(N, brd, card_pos, sock):
    det, esc = float(brd["Route_Detour_Factor"]), float(brd["Escape_Length"])
    L = []
    for r in N.itertuples():
        cx, cy = card_pos[r.Card]
        sx, sy = sock[r.Site]
        L.append(math.hypot(cx - sx, cy - sy) * det + esc)
    return np.array(L)


def slot_layout(order, widths, brd):
    pos, first, slot = {}, {}, 1
    for c in order:
        first[c] = slot
        pos[c] = card_center(brd, slot, widths[c])
        slot += widths[c]
    return pos, first


def optimise_slots(N, D, sock):
    """Local search over (card order around the pogo ring) x (which socket each logical site uses).
    Objective = weighted route length + penalty on the longest SerDes route."""
    brd = D["brd"]
    util = D["util"].dropna(subset=["Card"])
    widths = {c: int(D["inst"].set_index("Card_Type").loc[t, "Slots_per_Card"]) for c, t in zip(util["Card"], util["Card_Type"])}
    base = list(util.sort_values("Slot")["Card"])
    sites = sorted(sock, key=lambda s: int(s[1:]))
    w = N["weight"].to_numpy()
    hs = (N["Group_Port"] == "SERDES").to_numpy()
    lam = 0.25 * w.sum()

    def cost(order, perm):
        pos, _ = slot_layout(order, widths, brd)
        sk = {s: sock[p] for s, p in zip(sites, perm)}
        L = lengths(N, brd, pos, sk)
        return float((L * w).sum() + lam * (L[hs].max() if hs.any() else 0))

    order, perm = base[:], sites[:]
    c0 = cost(order, perm)
    bc = c0
    improved = True
    while improved:
        improved = False
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                cand = order[:]
                cand[i], cand[j] = cand[j], cand[i]
                c = cost(cand, perm)
                if c < bc - 1e-6:
                    order, bc, improved = cand, c, True
        for i in range(len(perm)):
            for j in range(i + 1, len(perm)):
                cand = perm[:]
                cand[i], cand[j] = cand[j], cand[i]
                c = cost(order, cand)
                if c < bc - 1e-6:
                    perm, bc, improved = cand, c, True
    sock_new = {s: sock[p] for s, p in zip(sites, perm)}
    socket_of = dict(zip(sites, perm))
    return base, order, widths, c0, bc, sock_new, socket_of


# ----------------------------------------------------------------------------- ML
def ml(D, feat_row):
    P = D["past"].copy()
    lam = D["lam"].set_index("Laminate")
    P["Mat_Loss"] = P["Laminate"].map(lam["Loss_dB_per_in_4GHz"])
    X = P[FEATS].to_numpy(float)
    x = np.array([[feat_row[f] for f in FEATS]], float)
    out, cv = {}, {}
    kf = KFold(5, shuffle=True, random_state=0)
    for tgt in ["Layers", "Cost_kUSD", "Lead_Time_wk"]:
        y = P[tgt].to_numpy(float)
        m = RandomForestRegressor(n_estimators=400, min_samples_leaf=2, random_state=0)
        pred_cv = cross_val_predict(m, X, y, cv=kf)
        m.fit(X, y)
        trees = np.array([t.predict(x)[0] for t in m.estimators_])
        out[tgt] = dict(pred=float(m.predict(x)[0]), lo=float(np.percentile(trees, 10)), hi=float(np.percentile(trees, 90)),
                        cv_mae=float(np.mean(np.abs(pred_cv - y))))
        imp = sorted(zip(FEATS, m.feature_importances_), key=lambda t: -t[1])[:3]
        out[tgt]["top_drivers"] = [f for f, _ in imp]
    for tgt in ["SI_Issue", "PI_Issue"]:
        y = (P[tgt] == "Y").astype(int).to_numpy()
        m = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000))
        prob_cv = cross_val_predict(m, X, y, cv=kf, method="predict_proba")[:, 1]
        m.fit(X, y)
        acc = float(np.mean((prob_cv > 0.5) == y))
        out[tgt] = dict(prob=float(m.predict_proba(x)[0, 1]), cv_accuracy=acc, base_rate=float(y.mean()))
    # nearest past boards
    sc = StandardScaler().fit(X)
    dist = np.linalg.norm(sc.transform(X) - sc.transform(x), axis=1)
    near = P.assign(distance=dist).sort_values("distance").head(3)
    return out, near, len(P)


# ----------------------------------------------------------------------------- main analysis
def advise(dataset, results, board, past, out_dir, scenario="B"):
    D = load(dataset, results, board, past, scenario)
    brd, pkg, fab = D["brd"], D["pkg"], D["fab"]
    sites = sorted(D["pinmap"]["Site"].unique(), key=lambda s: int(s[1:]))
    n_sites = len(sites)
    sock = socket_xy(brd, n_sites)
    N = nets(D)

    # ---- slot placement
    base, best, widths, c0, c1, sock1, socket_of = optimise_slots(N, D, sock)
    pos0, first0 = slot_layout(base, widths, brd)
    pos1, first1 = slot_layout(best, widths, brd)
    N["len_before_mm"] = lengths(N, brd, pos0, sock)
    N["len_mm"] = lengths(N, brd, pos1, sock1)
    sock0, sock = sock, sock1

    # ---- SI + material
    hs = N[N["Group_Port"] == "SERDES"]
    worst_in = hs["len_mm"].max() / 25.4 if len(hs) else 0
    worst_in_before = hs["len_before_mm"].max() / 25.4 if len(hs) else 0
    fixed, budget = float(brd["Fixed_Loss_HS"]), float(brd["SerDes_Loss_Budget"])
    max_rate = D["pins"]["Data_Rate_Mbps"].max() / 1000
    nyq = max_rate / 2
    lam = D["lam"].sort_values("Cost_Factor")
    lam_rows = []
    for l in lam.itertuples():
        loss = worst_in * l.Loss_dB_per_in_4GHz * (nyq / 4) ** 0.6 + fixed
        lam_rows.append(dict(laminate=l.Laminate, loss_db=round(loss, 2), margin_db=round(budget - loss, 2),
                             passes=loss <= budget, cost_factor=l.Cost_Factor, lead_add_wk=l.Lead_Add_Weeks))
    lam_df = pd.DataFrame(lam_rows)
    ok = lam_df[lam_df["margin_db"] >= 1.0]
    choice = (ok.iloc[0] if len(ok) else lam_df[lam_df.passes].iloc[0] if lam_df.passes.any() else lam_df.iloc[-1])
    hs_lam = choice["laminate"]
    hs_lam_loss = float(lam.set_index("Laminate").loc[hs_lam, "Loss_dB_per_in_4GHz"])

    # per site worst per class
    si_rows = []
    for (s, port), g in N[N["kind"] == "signal"].groupby(["Site", "Group_Port"]):
        mx = g["len_mm"].max()
        loss = (mx / 25.4 * hs_lam_loss * (nyq / 4) ** 0.6 + fixed) if port == "SERDES" else None
        si_rows.append(dict(site=s, port=port, max_len_mm=round(mx, 1), max_len_before_mm=round(g["len_before_mm"].max(), 1),
                            serdes_loss_db=None if loss is None else round(loss, 2)))
    si_df = pd.DataFrame(si_rows)
    ddr = N[N["Group_Port"] == "DDR"]
    ddr_max = ddr["len_mm"].max()
    skew = ddr.groupby("Pin_Name")["len_mm"].agg(lambda v: v.max() - v.min()).max()

    # ---- PDN
    rr = D["rails"]
    ripple, step = float(brd["PDN_Ripple_Pct"]), float(brd["PDN_Step_Fraction"])
    head = D["railmap"].groupby("Rail")["Headroom"].min()
    pdn = []
    for r in rr.itertuples():
        z = r.Voltage_V * ripple / (step * r.Max_Current_A) * 1000
        caps = max(4, math.ceil(60 / z))
        bulk = 1 if r.Max_Current_A >= 1 else 0
        pdn.append(dict(rail=r.Rail_Name, voltage_v=r.Voltage_V, i_site_a=r.Max_Current_A, i_total_a=round(r.Max_Current_A * n_sites, 2),
                        z_target_mohm=round(z, 1), mlcc_per_site=caps, bulk_per_site=bulk,
                        remote_sense="Yes" if (r.Voltage_V <= 1.0 or r.Max_Current_A >= 1) else "Optional",
                        low_noise=r.Low_Noise, gang_headroom=round(float(head.get(r.Rail_Name, np.nan)), 3),
                        ball_current_a=round(r.Max_Current_A / max(1, r.Ball_Count), 3)))
    pdn_df = pd.DataFrame(pdn)
    i_total = float(pdn_df["i_total_a"].sum())

    # ---- socket
    need_bw = nyq * 1.5
    max_ball_i = float(pdn_df["ball_current_a"].max())
    soc = []
    for s in D["sockets"].itertuples():
        reasons = []
        if s.Min_Pitch_mm > pkg["Ball_Pitch"]: reasons.append("pitch")
        if s.Max_Current_A < max_ball_i: reasons.append("current")
        if s.Bandwidth_GHz_1dB < need_bw: reasons.append(f"bandwidth < {need_bw:.1f} GHz")
        if s.Life_Insertions < pkg["Insertions_Required"]: reasons.append("life")
        soc.append(dict(socket=s.Socket, contact=s.Contact_Type, bandwidth_ghz=s.Bandwidth_GHz_1dB, life=s.Life_Insertions,
                        cost_usd=s.Cost_USD, cost_per_k_ins=round(s.Cost_USD / (s.Life_Insertions / 1000), 2),
                        passes=not reasons, fails_on=", ".join(reasons)))
    soc_df = pd.DataFrame(soc).sort_values(["passes", "cost_per_k_ins"], ascending=[False, True])
    sock_pick = soc_df.iloc[0]

    # ---- ML
    n_sig = len(D["pinmap"])
    n_pairs = int((D["pinmap"]["Pin_Type"] == "DIFF_P").sum())
    feat = dict(Sites=n_sites, Signal_Nets_Total=n_sig, Diff_Pairs_Total=n_pairs, Max_Rate_Gbps=max_rate,
                Total_Current_A=i_total, Mat_Loss=hs_lam_loss, Worst_HS_Route_in=worst_in)
    M, near, n_hist = ml(D, feat)
    layers = int(2 * round(M["Layers"]["pred"] / 2))
    rule_sig_layers = math.ceil(n_sig / 90)
    rule_layers = int(2 * math.ceil((rule_sig_layers * 2 + 4) / 2))
    thick = layers * float(fab["Layer_Thickness_Avg"])
    hs_layers = 4 if n_pairs else 0

    # ---- recommendations
    util = D["util"].dropna(subset=["Card"])
    recs = []
    def rec(area, decision, why, conf):
        recs.append(dict(area=area, recommendation=decision, reason=why, confidence=conf))
    rec("Site count", f"{n_sites} sites, {int(brd['Socket_Cols'])}×{int(brd['Socket_Rows'])} socket array",
        f"Tester optimizer: cheapest config reaching target; {n_sites + 1}+ sites exceed tester slots", "High")
    remapped = sum(1 for k, v in socket_of.items() if k != v)
    rec("Slot plan", "Reorder cards around the pogo ring (Slot_Plan sheet)" + (f"; re-map {remapped} sites to other sockets" if remapped else "; keep default site-to-socket order"),
        f"Weighted route length −{(1 - c1 / c0):.0%}; worst SerDes route {worst_in_before:.1f} → {worst_in:.1f} in", "High")
    rec("Socket", f"{sock_pick['socket']} ({sock_pick['contact']})",
        f"Meets {pkg['Ball_Pitch']} mm pitch, {need_bw:.1f} GHz bandwidth, {int(pkg['Insertions_Required']):,} insertions; "
        f"lowest cost per 1k insertions ({sock_pick['cost_per_k_ins']} USD)", "Medium")
    rec("Layer count", f"{layers} layers (range {2 * math.floor(M['Layers']['lo'] / 2)}–{2 * math.ceil(M['Layers']['hi'] / 2)})",
        f"ML on {n_hist} past boards (CV error ±{M['Layers']['cv_mae']:.1f}); routing-density rule gives {rule_layers}", "Medium")
    rec("Laminate", f"Hybrid: {hs_lam} on {hs_layers} high-speed layers, FR4-STD elsewhere",
        f"Worst SerDes net {worst_in:.1f} in → {choice['loss_db']} dB vs {budget} dB budget ({choice['margin_db']:+.1f} dB margin); "
        + "; ".join(f"{r.laminate} {r.margin_db:+.1f} dB" for r in lam_df.itertuples() if r.laminate != hs_lam and r.cost_factor < choice['cost_factor'])
        + " (cheaper options fail the 1 dB margin)", "High")
    rec("Impedance", "50 Ω single-ended; 100 Ω differential (SerDes, DDR CK/DQS, REFCLK)",
        f"{n_pairs} differential pairs across {n_sites} sites", "High")
    rec("DDR routing", f"Hold DDR routes ≤ {brd['DDR_Max_Length']:.0f} mm; match each DDR pin across sites within {brd['DDR_Site_Skew_Max']:.0f} mm",
        f"Estimate today: longest {ddr_max:.0f} mm, worst cross-site spread {skew:.0f} mm", "Medium")
    core = pdn_df.sort_values("i_total_a").iloc[-1]
    rec("Power planes", f"Dedicated 2 oz plane pair for {core['rail']}; split planes for other rails",
        f"{core['rail']} carries {core['i_total_a']:.0f} A across all sites; board total {i_total:.0f} A", "Medium")
    rec("Decoupling", "Per-site MLCC + bulk per PDN table; caps within 5 mm of socket balls",
        f"Tightest target {pdn_df['z_target_mohm'].min():.1f} mΩ ({pdn_df.loc[pdn_df['z_target_mohm'].idxmin(), 'rail']})", "Medium")
    rec("Remote sense", ", ".join(pdn_df[pdn_df.remote_sense == "Yes"]["rail"]), "Rails ≤ 1.0 V or ≥ 1 A per site", "High")
    rec("Analog isolation", "Separate analog zone and filtered VDDA_18 island per site; ADC/DAC away from DDR and SerDes",
        "VDDA_18 marked low-noise; ADC/DAC ports present", "High")
    rec("Fab check", f"{layers} layers ≈ {thick:.1f} mm thick (limit {fab['Max_Thickness']} mm, {int(fab['Max_Layers'])} layers)",
        "Within vendor capability" if layers <= fab["Max_Layers"] and thick <= fab["Max_Thickness"] else "Exceeds vendor capability",
        "High")
    rec("Cost and lead time", f"≈ {M['Cost_kUSD']['pred']:.0f} kUSD, ≈ {M['Lead_Time_wk']['pred']:.0f} weeks",
        f"ML 80% range {M['Cost_kUSD']['lo']:.0f}–{M['Cost_kUSD']['hi']:.0f} kUSD, {M['Lead_Time_wk']['lo']:.0f}–{M['Lead_Time_wk']['hi']:.0f} weeks", "Low")

    # ---- risks
    risks = []
    def risk(sev, item, detail, fix):
        risks.append(dict(severity=sev, risk=item, detail=detail, mitigation=fix))
    if lam_df.iloc[0]["loss_db"] > budget:
        risk("High", "SerDes loss on standard FR4", f"{lam_df.iloc[0]['loss_db']} dB on FR4-STD vs {budget} dB budget",
             f"Use {hs_lam} on high-speed layers; keep the slot plan that shortens SerDes routes")
    if choice["margin_db"] < 2:
        risk("Medium", "Thin SerDes loss margin", f"{choice['margin_db']:+.1f} dB with {hs_lam}", "Back-drill via stubs; confirm with EM simulation of the worst site")
    for r in pdn_df.itertuples():
        if not np.isnan(r.gang_headroom) and r.gang_headroom < float(brd["Gang_Headroom_Min"]):
            risk("Medium", f"{r.rail} DPS headroom", f"Gang headroom {r.gang_headroom:.0%} (< {brd['Gang_Headroom_Min']:.0%})",
                 "Add one channel to the gang or use a higher-current DPS")
    if skew > float(brd["DDR_Site_Skew_Max"]):
        risk("Medium", "Site-to-site DDR skew", f"Up to {skew:.0f} mm length spread for one DDR pin across sites",
             "Serpentine shorter sites to match, or adjust per-site timing calibration")
    if ddr_max > float(brd["DDR_Max_Length"]):
        risk("Medium", "Long DDR routes", f"{ddr_max:.0f} mm > {brd['DDR_Max_Length']:.0f} mm", "Move DDR cards closer to the sockets")
    if M["SI_Issue"]["prob"] >= 0.3 and M["SI_Issue"]["prob"] > M["SI_Issue"]["base_rate"]:
        risk("High" if M["SI_Issue"]["prob"] >= 0.5 else "Medium", "SI issue likelihood (past boards)",
             f"{M['SI_Issue']['prob']:.0%} predicted vs {M['SI_Issue']['base_rate']:.0%} history average", "Pre-layout SI simulation of SerDes and DDR")
    if M["PI_Issue"]["prob"] >= 0.3 and M["PI_Issue"]["prob"] > M["PI_Issue"]["base_rate"]:
        risk("High" if M["PI_Issue"]["prob"] >= 0.5 else "Medium", "PI issue likelihood (past boards)",
             f"{M['PI_Issue']['prob']:.0%} predicted vs {M['PI_Issue']['base_rate']:.0%} history average", "PDN impedance simulation of VDD_CORE with the decap plan")
    risk("Low", "Socket life", f"{sock_pick['socket']} rated {int(sock_pick['life']):,} insertions",
         "Plan contactor replacement in the maintenance schedule")
    sev_rank = {"High": 0, "Medium": 1, "Low": 2}
    risks.sort(key=lambda x: sev_rank[x["severity"]])

    # ---- slot plan + layout drawing data
    tmap = dict(zip(util["Card"], util["Card_Type"]))
    slot_rows = [dict(card=c, card_type=tmap[c], slots=widths[c], slot_before=first0[c], slot_after=first1[c],
                      x_mm=round(pos1[c][0], 1), y_mm=round(pos1[c][1], 1)) for c in best]
    pos_name = {p: f"P{k + 1}" for k, p in enumerate(sorted(sock0, key=lambda q: int(q[1:])))}
    sock_rows = [dict(site=s, socket_position=pos_name[socket_of[s]], x_mm=sock[s][0], y_mm=sock[s][1]) for s in sites]
    # draw SerDes + DDR routes (one per site × card) for the layout view
    route_rows = []
    for (s, c, port), g in N[N["Group_Port"].isin(["SERDES", "DDR"])].groupby(["Site", "Card", "Group_Port"]):
        route_rows.append(dict(id=f"{s}-{c}-{port}", site=s, card=c, port=port, x1=sock[s][0], y1=sock[s][1],
                               x2=round(pos1[c][0], 1), y2=round(pos1[c][1], 1), len_mm=round(g["len_mm"].max(), 1)))

    brief = dict(scenario=scenario, sites=n_sites, signal_nets=n_sig, diff_pairs=n_pairs, max_rate_gbps=max_rate,
                 nyquist_ghz=nyq, total_current_a=round(i_total, 1), worst_serdes_in=round(worst_in, 2),
                 worst_serdes_in_before=round(worst_in_before, 2), weighted_len_cut=round(1 - c1 / c0, 3),
                 hs_laminate=hs_lam, layers=layers, rule_layers=rule_layers, thickness_mm=round(thick, 2),
                 socket=sock_pick["socket"], ddr_max_mm=round(ddr_max, 1), ddr_skew_mm=round(skew, 1),
                 ml={k: v for k, v in M.items()}, n_history=n_hist,
                 near=near[["Board_ID", "Sites", "Signal_Nets_Total", "Max_Rate_Gbps", "Laminate", "Layers", "Cost_kUSD",
                            "Lead_Time_wk", "SI_Issue", "PI_Issue", "distance"]].round(2).to_dict("records"),
                 recs=recs, risks=risks, laminates=lam_df.to_dict("records"), pdn=pdn_df.to_dict("records"),
                 sockets=soc_df.to_dict("records"), budget_db=budget, socket_map=sock_rows)

    os.makedirs(f"{out_dir}/dash", exist_ok=True)
    json.dump(brief, open(f"{out_dir}/brief.json", "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_xlsx(f"{out_dir}/LoadBoard_Brief.xlsx", brief, lam_df, pdn_df, soc_df, si_df, slot_rows, near, M, N)
    pd.DataFrame(recs).assign(id=lambda d: [f"R{i + 1:02d}" for i in range(len(d))]).to_csv(f"{out_dir}/dash/lb_recs.csv", index=False)
    pd.DataFrame(risks).assign(id=lambda d: [f"K{i + 1:02d}" for i in range(len(d))]).to_csv(f"{out_dir}/dash/lb_risks.csv", index=False)
    lam_df.to_csv(f"{out_dir}/dash/lb_laminates.csv", index=False)
    pdn_df.to_csv(f"{out_dir}/dash/lb_pdn.csv", index=False)
    pd.DataFrame(slot_rows).to_csv(f"{out_dir}/dash/lb_slots.csv", index=False)
    pd.DataFrame(sock_rows).to_csv(f"{out_dir}/dash/lb_sockets.csv", index=False)
    pd.DataFrame(route_rows).to_csv(f"{out_dir}/dash/lb_routes.csv", index=False)
    mlrows = [dict(metric=k, prediction=round(v["pred"], 1), low_p10=round(v["lo"], 1), high_p90=round(v["hi"], 1),
                   cv_error=round(v["cv_mae"], 2), drivers=", ".join(v["top_drivers"])) for k, v in M.items() if "pred" in v]
    mlrows += [dict(metric=k, prediction=round(v["prob"], 3), low_p10=None, high_p90=None, cv_error=round(1 - v["cv_accuracy"], 2),
                    drivers=f"history rate {v['base_rate']:.0%}") for k, v in M.items() if "prob" in v]
    pd.DataFrame(mlrows).to_csv(f"{out_dir}/dash/lb_ml.csv", index=False)
    kpi = dict(id=scenario, sites=n_sites, layers=layers, hs_laminate=hs_lam, worst_serdes_in=round(worst_in, 2),
               worst_serdes_loss_db=choice["loss_db"], loss_budget_db=budget, loss_margin_db=choice["margin_db"],
               total_current_a=round(i_total, 1), cost_kusd=round(M["Cost_kUSD"]["pred"], 1), lead_wk=round(M["Lead_Time_wk"]["pred"], 1),
               si_risk=round(M["SI_Issue"]["prob"], 3), pi_risk=round(M["PI_Issue"]["prob"], 3), socket=sock_pick["socket"],
               high_risks=sum(1 for r in risks if r["severity"] == "High"), route_cut=round(1 - c1 / c0, 3))
    pd.DataFrame([kpi]).to_csv(f"{out_dir}/dash/lb_kpi.csv", index=False)
    return brief


def write_xlsx(path, B, lam_df, pdn_df, soc_df, si_df, slot_rows, near, M, N):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    F = "Arial"
    HF, HFILL = Font(name=F, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    th = Side(style="thin", color="BFBFBF")
    BR = Border(left=th, right=th, top=th, bottom=th)
    wb = Workbook()
    first = True

    def put(title, df, widths=None, note=None):
        nonlocal first
        ws = wb.active if first else wb.create_sheet(title)
        ws.title, first = title, False
        r0 = 1
        if note:
            ws.cell(1, 1, note).font = Font(name=F, italic=True, color="595959")
            r0 = 3
        for j, h in enumerate(df.columns, 1):
            c = ws.cell(r0, j, h)
            c.font, c.fill, c.border = HF, HFILL, BR
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for i, row in enumerate(df.itertuples(index=False), r0 + 1):
            for j, v in enumerate(row, 1):
                v = None if (isinstance(v, float) and np.isnan(v)) else (v.item() if hasattr(v, "item") else v)
                c = ws.cell(i, j, v)
                c.font, c.border = Font(name=F), BR
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for j, w in enumerate(widths or [16] * len(df.columns), 1):
            ws.column_dimensions[ws.cell(r0, j).column_letter].width = w
        ws.freeze_panes = ws.cell(r0 + 1, 1)

    note = "Pre-layout estimates from loadboard_advisor.py on sample data — rule-of-thumb, not sign-off."
    put("Recommendations", pd.DataFrame(B["recs"]), [18, 46, 62, 12], note)
    put("Risks", pd.DataFrame(B["risks"]), [10, 30, 50, 55], note)
    put("SI_Laminates", lam_df, [12, 10, 11, 8, 11, 12], f"Worst SerDes route {B['worst_serdes_in']} in at {B['nyquist_ghz']} GHz Nyquist; budget {B['budget_db']} dB")
    put("SI_By_Site", si_df, [7, 10, 12, 16, 14])
    put("PDN", pdn_df, [12, 9, 9, 9, 12, 12, 12, 13, 9, 13, 13], "Z_target = V × ripple / (step × I). MLCC count = max(4, 60 mΩ / Z_target) per site.")
    put("Sockets", soc_df, [11, 20, 13, 9, 9, 13, 8, 22])
    put("Slot_Plan", pd.DataFrame(slot_rows), [12, 10, 7, 11, 10, 9, 9], f"Card order on the pogo ring after swap search: route cost −{B['weighted_len_cut']:.0%}")
    put("Socket_Map", pd.DataFrame(B["socket_map"]), [8, 16, 9, 9], "Which handler socket position each logical site uses (P1 = top-left, row-major)")
    mlr = [dict(metric=k, prediction=round(v.get("pred", v.get("prob", 0)), 3), p10=round(v["lo"], 1) if "lo" in v else None,
                p90=round(v["hi"], 1) if "hi" in v else None,
                cv_quality=f"MAE {v['cv_mae']:.2f}" if "cv_mae" in v else f"accuracy {v['cv_accuracy']:.0%}") for k, v in M.items()]
    put("ML_Predictions", pd.DataFrame(mlr), [14, 12, 8, 8, 16], f"Random forest / logistic regression trained on {B['n_history']} past boards, 5-fold CV")
    put("Similar_Boards", near.round(2), [14, 12, 7, 12, 12, 11, 12, 11, 13, 8, 10, 11, 9, 9, 9])
    put("Route_Estimates", N.round(1), [7, 14, 10, 10, 12, 8, 8, 13, 10])
    wb.save(path)


if __name__ == "__main__":
    if len(sys.argv) < 6:
        print(__doc__)
        sys.exit(1)
    b = advise(*sys.argv[1:6], scenario=sys.argv[6] if len(sys.argv) > 6 else "B")
    print(json.dumps({k: v for k, v in b.items() if k not in ("recs", "risks", "laminates", "pdn", "sockets", "near")}, indent=1, default=str))
    for r in b["recs"]: print("REC", r)
    for r in b["risks"]: print("RISK", r)
    for r in b["laminates"]: print("LAM", r)
    for r in b["sockets"]: print("SKT", r)
    for r in b["near"]: print("NEAR", r)
