"""
Workbook writers (moved unchanged from lb_configurator.py).

The advisor reads workbooks, not DataFrames, so the engine's plan is written to temporary workbooks first.
Sheet names and the header-on-row-3 layout of Card_Util_* follow loadboard_advisor.load().
"""
import pandas as pd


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
