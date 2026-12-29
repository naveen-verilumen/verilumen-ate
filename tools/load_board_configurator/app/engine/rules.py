"""M2 - digital card compatibility and spill-over rules.  Deterministic: no ML ever decides feasibility.

Eligibility of a digital card for a pin:   pin rate <= card Max_Rate_Mbps   and   IO_V_Min <= pin voltage <= IO_V_Max
(IO_V_Max is the old Max_IO_V column; a spec table without IO_V_Min has no lower bound, exactly like the old engine).
A 1.8 V pin is therefore never placed on a 1.2 V-only card.

Card strategies (the order in which eligible card types are tried):
  cheapest_first  lowest Cost_Weight first, then slowest. DEFAULT. Reproduces every existing result.
  spare_first     any eligible type that already has free channels (or an unopened installed card) before one that would need a new card.
  fewest_slots    types that use the fewest tester slots per channel first.

Reason codes written for every placement (new Reason column of Pin_Map):
  PREFERRED            placed on the card type cheapest_first would pick
  HIGH_SPEED_REQUIRED  placed on the preferred type, which is above the cheapest class only because the pin rate needs it
  SPILL_FROM_<card>    placed on another eligible type because the preferred <card> type was full or the strategy asked for it
  UNMAPPED             no eligible card type had room
"""
import numpy as np
import pandas as pd

CARD_STRATEGIES = ("cheapest_first", "spare_first", "fewest_slots")
DEFAULT_CARD_STRATEGY = "cheapest_first"
REASONS = ("PREFERRED", "HIGH_SPEED_REQUIRED", "UNMAPPED")


def check_strategy(s):
    if s not in CARD_STRATEGIES:
        raise ValueError(f"unknown card strategy '{s}' (choose from {', '.join(CARD_STRATEGIES)})")
    return s


def io_lo(spec, t):
    if "IO_V_Min" in spec.columns and not pd.isna(spec.loc[t, "IO_V_Min"]):
        return float(spec.loc[t, "IO_V_Min"])
    return -np.inf


def _digital_order(d, strategy):
    if strategy == "fewest_slots":
        d = d.assign(_spc=d.Slots_per_Card / d.Channels_per_Card)
        keys = ["_spc"] + (["Cost_Weight"] if "Cost_Weight" in d.columns else []) + ["Max_Rate_Mbps"]
        return d.sort_values(keys, kind="stable")
    if "Cost_Weight" in d.columns and d.Cost_Weight.notna().all():
        return d.sort_values(["Cost_Weight", "Max_Rate_Mbps"], kind="stable")
    return d.sort_values("Max_Rate_Mbps")                       # the original ordering


def pin_chain(pin, spec, card_strategy=DEFAULT_CARD_STRATEGY):
    """Card types a pin may use, in the order they are tried (static part of the strategy)."""
    t, r, v = pin["Pin_Type"], pin["Data_Rate_Mbps"], pin["Voltage_V"]
    if t == "ANALOG_IN":
        return list(spec.index[spec.Resource_Class == "ANALOG_IN"])
    if t == "ANALOG_OUT":
        return list(spec.index[spec.Resource_Class == "ANALOG_OUT"])
    d = _digital_order(spec[spec.Resource_Class == "DIGITAL"], card_strategy)
    d = d[d.Max_Rate_Mbps >= (0 if pd.isna(r) else r)]
    if not pd.isna(v):
        d = d[(d.Max_IO_V >= v) & np.array([io_lo(spec, x) <= v for x in d.index], dtype=bool)]
    return list(d.index)


def order_chain(chain, card_strategy, has_spare):
    """Dynamic part: spare_first moves types with spare capacity to the front (stable)."""
    if card_strategy != "spare_first":
        return chain
    return [x for x in chain if has_spare(x)] + [x for x in chain if not has_spare(x)]


def reason_for(placed_type, pin, spec):
    """Reason code of one placement. `placed_type` is the card type used."""
    base = pin_chain(pin, spec, DEFAULT_CARD_STRATEGY)
    if not base or placed_type != base[0]:
        return f"SPILL_FROM_{base[0]}" if base else "PREFERRED"
    r = pin["Data_Rate_Mbps"]
    dig = spec[spec.Resource_Class == "DIGITAL"]
    if pin["Pin_Type"] not in ("ANALOG_IN", "ANALOG_OUT") and len(dig) and not pd.isna(r):
        cheapest = _digital_order(dig, DEFAULT_CARD_STRATEGY).index[0]
        if placed_type != cheapest and r > dig.loc[cheapest, "Max_Rate_Mbps"]:
            return "HIGH_SPEED_REQUIRED"
    return "PREFERRED"
