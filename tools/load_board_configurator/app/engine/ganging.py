"""M3 - DPS ganging engine.  Deterministic.

For a rail (V, I) every DPS card type is a candidate when
  V <= Ch_Max_Voltage_V                      else rejected VOLTAGE
  gang = ceil(I / Ch_Max_Current_A)
  gang == 1, or Gang_Allowed                 else rejected GANG_NOT_ALLOWED
  Unlimited_Gang, or gang <= Gang_Max_Channels   else rejected GANG_LIMIT
  gang <= Channels_per_Card                  else rejected GANG_EXCEEDS_CARD
A gang must sit on ONE card (same-card requirement). 'Unlimited ganging' across several cards is NOT modelled: such a gang is
rejected with GANG_EXCEEDS_CARD so the limit is visible, never silently ignored.
At placement time a candidate with no free channels is recorded as NO_CHANNELS.

Ranking (cfg 'gang_rank'):
  legacy (default)  ascending channel current; rails at or above the HC threshold try the highest-current type first. Reproduces today's numbers.
  cost              lowest Cost_Weight x (gang / channels per card), then highest headroom.

A spec table without the new columns behaves exactly like the old engine (gang allowed, limit = card size).
"""
import math

import numpy as np
import pandas as pd

GANG_RANKS = ("legacy", "cost")
DEFAULT_GANG_RANK = "legacy"
CODES = ("VOLTAGE", "GANG_NOT_ALLOWED", "GANG_LIMIT", "GANG_EXCEEDS_CARD", "NO_CHANNELS")


def check_rank(r):
    if r not in GANG_RANKS:
        raise ValueError(f"unknown gang ranking '{r}' (choose from {', '.join(GANG_RANKS)})")
    return r


def _flag(spec, t, col, default):
    if col not in spec.columns or pd.isna(spec.loc[t, col]):
        return default
    v = spec.loc[t, col]
    return bool(v) if not isinstance(v, str) else v.strip().upper() == "Y"


def rail_candidates(voltage, current, spec, hc_threshold, rank=DEFAULT_GANG_RANK):
    """Return (candidates [(card_type, gang_size)], rejected [dict(type, code, detail)])."""
    dps = spec[spec.Resource_Class == "DPS"].sort_values("Ch_Max_Current_A")
    cand, rej = [], []
    for t in dps.index:
        row = dps.loc[t]
        if voltage > row.Ch_Max_Voltage_V:
            rej.append(dict(type=t, code="VOLTAGE", detail=f"rail {voltage:g} V exceeds the channel limit {row.Ch_Max_Voltage_V:g} V")); continue
        size = math.ceil(current / row.Ch_Max_Current_A - 1e-9)
        if size > 1 and not _flag(spec, t, "Gang_Allowed", True):
            rej.append(dict(type=t, code="GANG_NOT_ALLOWED", detail=f"needs a gang of {size} but ganging is not allowed on {t}")); continue
        unlimited = _flag(spec, t, "Unlimited_Gang", False)
        gmax = spec.loc[t, "Gang_Max_Channels"] if "Gang_Max_Channels" in spec.columns else np.nan
        if not unlimited and not pd.isna(gmax) and size > gmax:
            rej.append(dict(type=t, code="GANG_LIMIT", detail=f"needs a gang of {size} channels, limit is {int(gmax)}")); continue
        if size > row.Channels_per_Card:
            rej.append(dict(type=t, code="GANG_EXCEEDS_CARD", detail=f"needs {size} channels, one card has {int(row.Channels_per_Card)} (a gang must sit on one card)")); continue
        cand.append((t, size))
    if rank == "cost":
        def key(c):
            t, size = c
            cw = spec.loc[t, "Cost_Weight"] if "Cost_Weight" in spec.columns and not pd.isna(spec.loc[t, "Cost_Weight"]) else 1.0
            head = size * spec.loc[t, "Ch_Max_Current_A"] / current - 1 if current else 0
            return (cw * size / spec.loc[t, "Channels_per_Card"], -head)
        cand = sorted(cand, key=key)
    elif current >= hc_threshold:
        cand = cand[::-1]
    return cand, rej


def explain(selected, chain, static_rejected, skipped):
    """(selection code, rejected-candidates text) for one rail placement."""
    rej = [f"{r['type']}: {r['code']} ({r['detail']})" for r in static_rejected] + [f"{t}: NO_CHANNELS (no free channel on the cards available)" for t in skipped]
    if selected is None:
        sel = "NO_CANDIDATE" if not chain else "UNPLACED"
    elif chain and selected == chain[0][0]:
        sel = "RANK1"
    else:
        sel = f"FALLBACK_FROM_{chain[0][0]}"
    return sel, "; ".join(rej)
