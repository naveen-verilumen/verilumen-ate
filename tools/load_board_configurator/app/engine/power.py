"""
Power and socket helpers (moved unchanged from lb_configurator.py).

power_table(plan, spec, cfg)         per-rail summary and OK / LOW / OVER CAPACITY flag
socket_check(board_xlsx, rails, pins) pass/fail of each candidate socket + package ball-current numbers
"""
import numpy as np
import pandas as pd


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
