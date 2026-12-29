"""
M5 - Independent verifier.

verify_plan() is moved unchanged from lb_configurator.py. It re-derives every constraint from the output
tables only (duplicates, channel index, pin rate vs card rate, pair integrity, completeness, DPS capacity,
slots, utility lines, inventory). An empty list means the plan is consistent.
"""
import numpy as np
import pandas as pd

from app.engine import rules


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
