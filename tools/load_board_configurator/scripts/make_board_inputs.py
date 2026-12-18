"""Sample load-board inputs (05) and past-board history (06) for the pre-design advisor. All values fictional/illustrative."""
import math
import sys
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

F = "Arial"
HF, HFILL = Font(name=F, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
IN = Font(name=F, color="0000FF")
THIN = Side(style="thin", color="BFBFBF")
BR = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def sheet(wb, title, headers, rows, widths, first=False):
    ws = wb.active if first else wb.create_sheet(title)
    ws.title = title
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill, c.border = HF, HFILL, BR
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font, c.border = IN, BR
    for i, w in enumerate(widths):
        ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = w
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 30
    return ws


def board_inputs(path):
    wb = Workbook()
    sheet(wb, "Package", ["Parameter", "Value", "Unit", "Notes"], [
        ["Package", "FCBGA-210", "", "DEMO-SOC-A (fictional)"],
        ["Ball_Pitch", 0.8, "mm", ""],
        ["Body_Size", 13, "mm", "Square body"],
        ["Max_Ball_Current", 0.5, "A", "Per-ball limit from package spec"],
        ["Insertions_Required", 200000, "", "Socket life needed before rebuild"],
    ], [22, 14, 8, 40], first=True)
    sheet(wb, "Board", ["Parameter", "Value", "Unit", "Notes"], [
        ["Pogo_Ring_Radius", 210, "mm", "Tester slots sit on a ring around the board centre"],
        ["Slots_On_Ring", 32, "", "Slot 1 at 0°, counting counter-clockwise"],
        ["Socket_Cols", 4, "", "Handler socket layout"],
        ["Socket_Rows", 2, "", ""],
        ["Socket_Pitch_X", 60, "mm", "Handler pick-and-place pitch"],
        ["Socket_Pitch_Y", 80, "mm", ""],
        ["Route_Detour_Factor", 1.25, "", "Routed length / straight-line length"],
        ["Escape_Length", 10, "mm", "Breakout under socket + pogo via field"],
        ["Fixed_Loss_HS", 1.5, "dB", "Socket + pogo + vias for a high-speed net at Nyquist"],
        ["SerDes_Loss_Budget", 8.0, "dB", "Load-board share of channel loss at Nyquist"],
        ["DDR_Max_Length", 200, "mm", "Longest DDR route allowed"],
        ["DDR_Site_Skew_Max", 50, "mm", "Max length spread of one DDR pin across sites"],
        ["PDN_Ripple_Pct", 0.03, "", "Allowed supply ripple"],
        ["PDN_Step_Fraction", 0.5, "", "Load step as a fraction of max current"],
        ["Gang_Headroom_Min", 0.2, "", "Flag rails whose DPS gang has less current headroom"],
    ], [22, 10, 8, 52])
    sheet(wb, "Socket_Options", ["Socket", "Contact_Type", "Min_Pitch_mm", "Max_Current_A", "Bandwidth_GHz_1dB",
                                  "Life_Insertions", "Cost_USD", "Contact_Res_mOhm"], [
        ["SKT-STD", "Spring pin, standard", 0.5, 1.5, 4, 500000, 1800, 80],
        ["SKT-SHORT", "Short spring pin", 0.4, 2.0, 10, 250000, 2800, 60],
        ["SKT-COAX", "Coaxial shielded pin", 0.5, 1.0, 15, 300000, 3500, 70],
        ["SKT-ELAST", "Elastomer", 0.3, 0.5, 40, 50000, 2200, 40],
    ], [12, 22, 12, 12, 14, 14, 10, 14])
    sheet(wb, "Laminates", ["Laminate", "Class", "Df", "Loss_dB_per_in_4GHz", "Cost_Factor", "Lead_Add_Weeks"], [
        ["FR4-STD", "Standard", 0.020, 0.80, 1.00, 0],
        ["MID-LOSS", "Mid loss", 0.009, 0.50, 1.35, 1],
        ["LOW-LOSS", "Low loss", 0.004, 0.33, 1.90, 2],
        ["ULTRA-LOW", "Ultra-low loss", 0.002, 0.24, 2.60, 3],
    ], [12, 14, 8, 18, 11, 14])
    sheet(wb, "Fab_Limits", ["Parameter", "Value", "Unit"], [
        ["Max_Layers", 40, ""], ["Max_Thickness", 6.35, "mm"], ["Layer_Thickness_Avg", 0.15, "mm"],
        ["Min_Trace", 0.075, "mm"], ["Max_Aspect_Ratio", 20, ":1"],
    ], [22, 10, 8])
    wb.save(path)


def past_boards(path, n=40, seed=7):
    rng = np.random.default_rng(seed)
    mats = [("FR4-STD", 0.80, 1.00), ("MID-LOSS", 0.50, 1.35), ("LOW-LOSS", 0.33, 1.90), ("ULTRA-LOW", 0.24, 2.60)]
    rows = []
    for i in range(n):
        sites = int(rng.choice([1, 2, 4, 4, 8, 8, 16]))
        per_site = int(rng.integers(40, 160))
        sig = sites * per_site
        pairs = sites * int(rng.integers(0, 12))
        rate = float(rng.choice([0.2, 0.8, 1.6, 4, 8, 12.5, 16]))
        cur = round(sites * float(rng.uniform(0.5, 9)), 1)
        mat = mats[int(rng.choice(4, p=[0.4, 0.25, 0.25, 0.1]))] if rate >= 4 else mats[int(rng.choice(2, p=[0.85, 0.15]))]
        route = round(float(rng.uniform(4, 13)) * (1 + 0.15 * (sites >= 8)), 1)
        layers = 6 + sig / 70 + pairs / 18 + 2 * (rate > 5) + cur / 14 + rng.normal(0, 1.6)
        layers = int(min(40, max(8, 2 * round(layers / 2))))
        cost = 6 + 1.05 * layers * (0.55 + 0.45 * mat[2]) + 0.6 * sites + rng.normal(0, 3)
        lead = 3 + layers / 8 + (1 if mat[2] > 1.2 else 0) + (1 if mat[2] > 2 else 0) + rng.normal(0, 0.8)
        loss = route * mat[1] * (rate / 8) ** 0.6 + 1.5 if rate >= 1.6 else 0.5
        p_si = 1 / (1 + math.exp(-(loss - 8.0) / 1.0))
        p_pi = 1 / (1 + math.exp(-(cur / 7 - layers / 6 - 0.3)))
        rows.append([f"LB-{2019 + i // 8}-{i + 1:03d}", f"Device-{chr(65 + i % 26)}{i // 26 + 1}", sites, sig, pairs, rate,
                     cur, mat[0], route, layers, round(cost, 1), round(lead, 1),
                     "Y" if rng.random() < p_si else "N", "Y" if rng.random() < p_pi else "N"])
    wb = Workbook()
    sheet(wb, "Past_Boards", ["Board_ID", "Device", "Sites", "Signal_Nets_Total", "Diff_Pairs_Total", "Max_Rate_Gbps",
                              "Total_Current_A", "Laminate", "Worst_HS_Route_in", "Layers", "Cost_kUSD", "Lead_Time_wk",
                              "SI_Issue", "PI_Issue"], rows, [14, 12, 7, 12, 11, 11, 12, 11, 13, 8, 10, 11, 9, 9], first=True)
    ws = wb.create_sheet("Field_Guide")
    for r in [["Field", "Meaning"], ["SI_Issue", "Y = bench signal-integrity problem found (eye fail, loss over budget, crosstalk)"],
              ["PI_Issue", "Y = bench power-integrity problem (droop, IR drop, oscillation)"],
              ["Worst_HS_Route_in", "Longest high-speed route on the finished board, inches"],
              ["Note", "Sample history is synthetic. Replace with your own board records (one row per released load board)."]]:
        ws.append(r)
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 90
    wb.save(path)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "samples"
    board_inputs(f"{out}/05_Board_Inputs.xlsx")
    past_boards(f"{out}/06_Past_Boards.xlsx")
    print("written 05_Board_Inputs.xlsx, 06_Past_Boards.xlsx")
