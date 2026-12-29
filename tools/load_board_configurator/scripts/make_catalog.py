"""Build app/data/card_catalog_v1.xlsx (M1).  Run from the project folder:  python scripts/make_catalog.py

Profile 'default'            = the seven original demo cards, copied from Tester_Dataset.xlsx > Instruments, so every
                               existing result is reproduced exactly. New fields are added with neutral values.
Profile 'exa_scale_reference' = real Advantest card names. Only what Advantest publishes is category A; the rest is an
                               explicit assumption (B) or synthetic (C). Nothing here is a specification unless it is A.
"""
import os, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.catalog import schema  # noqa: E402

DATA = os.path.join(ROOT, "app", "data")
OUT = os.path.join(DATA, "card_catalog_v1.xlsx")

SOURCES = [
    ("SRC_DEMO", "LBC demo dataset (Tester_Dataset.xlsx > Instruments / Provenance)", "", "2026-12", "project file",
     "Slots from LoadBoard_Brief.xlsx (A); channels, rates, IO voltage, DPS current are engineering assumptions (B). Not Advantest data."),
    ("SRC_ADV_2020", "Advantest: Introduces Evolutionary V93000 EXA Scale SoC Test System (23 Sep 2020)",
     "https://www.advantest.com/en/news/2020/20200923.html", "2020-09-23", "public press release",
     "256 channels for Pin Scale 5000 and XPS256 together; Pin Scale 5000 = 5 Gbit/s; XPS256 = fine-granular power, unlimited and flexible ganging. No XPS256 per-channel current or slot count."),
    ("SRC_ADV_2024", "Advantest: Unveils New Ultra-High-Current Power Supply for V93000 EXA Scale (15 May 2024)",
     "https://www.advantest.com/en/news/2024/20240515.html", "2024-05-15", "public press release",
     "XHC32: 32 channels, single-instrument total current up to 640 A, unlimited and flexible ganging. No per-channel current, voltage range or slot count."),
    ("SRC_TIMELINE", "Advantest V93000 timeline screenshot (supplied by the project owner)", "", "", "screenshot, small text - verify",
     "PS400 64 ch 400 Mbit/s; PS1600 128 ch 1600 Mbit/s; Pin Scale Multilevel Serial 64 ch / 16 lanes 32 Gbit/s; XPS256 caption 'up to 1 A'. Verify at full zoom."),
    ("SRC_ASSUME", "LBC engineering assumption (typical for the card class)", "", "2026-12", "assumption",
     "Not from any Advantest document. Replace with a real value from the card documentation (TDC, via the seniors' licence)."),
    ("SRC_SYNTH", "Synthetic test data", "", "2026-12", "synthetic", "Invented to exercise the tool."),
]


def row(profile, ct, vendor, fam, slots, ch, rate=None, vmin=None, vmax=None, ich=None, vch=None, gang=None, gmax=None,
        unl="N", cardmax=None, cost=1.0, platform="", src="SRC_DEMO", conf="B", notes=""):
    return dict(Profile=profile, Card_Type=ct, Vendor_Name=vendor, Family=fam, Slots_per_Card=slots, Channels_per_Card=ch,
                Max_Rate_Mbps=rate, IO_V_Min=vmin, IO_V_Max=vmax, Ch_Max_Current_A=ich, Ch_Max_Voltage_V=vch, Gang_Allowed=gang,
                Gang_Max_Channels=gmax, Unlimited_Gang=unl, Card_Max_Current_A=cardmax, Cost_Weight=cost, Platform=platform,
                Source_ID=src, Confidence=conf, Spec_Date="", Notes=notes)


def build():
    ins = pd.read_excel(os.path.join(DATA, "Tester_Dataset.xlsx"), sheet_name="Instruments")
    cost = {"DIG200": 1, "DIG1G6": 2, "HSIO16": 4, "AWG8": 2, "DGT16": 2, "DPS_LC": 2, "DPS_HC": 3}
    cards, fsrc = [], []
    for r in ins.itertuples():
        nn = lambda v: None if pd.isna(v) else v
        fam = r.Resource_Class
        cards.append(row("default", r.Card_Type, "LBC stand-in (not a real card)", fam, int(r.Slots_per_Card), int(r.Channels_per_Card),
                         rate=nn(r.Max_Rate_Mbps), vmin=0.0 if fam == "DIGITAL" else None, vmax=nn(r.Max_IO_V),
                         ich=nn(r.Ch_Max_Current_A), vch=nn(r.Ch_Max_Voltage_V),
                         gang="Y" if fam == "DPS" else None, gmax=int(r.Channels_per_Card) if fam == "DPS" else None,
                         cost=cost[r.Card_Type], platform="Stand-in", src="SRC_DEMO", conf="B",
                         notes="Copied from the demo Instruments sheet so existing results reproduce." +
                               (" IO_V_Min = 0: the old table had no lower voltage bound." if fam == "DIGITAL" else "") +
                               (" Gang limit = card size: the old engine had no other limit." if fam == "DPS" else "")))
        fsrc.append(("default", r.Card_Type, "Slots_per_Card", "SRC_DEMO", "A"))
        fsrc.append(("default", r.Card_Type, "Cost_Weight", "SRC_SYNTH", "C"))
    R = "exa_scale_reference"
    A = "EXA Scale"
    cards += [
        row(R, "PS400", "Advantest Pin Scale 400", "DIGITAL", 1, 64, 400, 0.8, 3.6, platform="Smart Scale", src="SRC_TIMELINE", conf="B", cost=1,
            notes="Channels and rate from the timeline screenshot (verify). Slots and IO range are assumptions."),
        row(R, "PS1600", "Advantest Pin Scale 1600", "DIGITAL", 1, 128, 1600, 0.8, 3.6, platform="Smart Scale", src="SRC_TIMELINE", conf="B", cost=2,
            notes="Channels and rate from the timeline screenshot (verify). Slots and IO range are assumptions."),
        row(R, "PS5000", "Advantest Pin Scale 5000", "DIGITAL", 1, 256, 5000, 0.8, 1.8, platform=A, src="SRC_ADV_2020", conf="A", cost=4,
            notes="256 channels and 5 Gbit/s are published (the 256 figure is stated for Pin Scale 5000 and XPS256 together). Slots and IO voltage range are NOT published: 0.8-1.8 V is an assumption. OPEN QUESTION: does the real card drive 1.8 V / 3.3 V levels?"),
        row(R, "PS_MLS", "Advantest Pin Scale Multilevel Serial", "DIGITAL", 2, 64, 32000, 0.5, 1.2, platform=A, src="SRC_TIMELINE", conf="B", cost=8,
            notes="64 ch and 32 Gbit/s NRZ from the timeline screenshot (verify). 2 slots and IO range are assumptions (same as the HSIO16 stand-in)."),
        row(R, "AWG8", "LBC stand-in (not a real card)", "ANALOG_OUT", 1, 8, src="SRC_DEMO", conf="C", cost=2, platform="Stand-in",
            notes="Analog stand-in kept so analog pins can be placed."),
        row(R, "DGT16", "LBC stand-in (not a real card)", "ANALOG_IN", 1, 16, src="SRC_DEMO", conf="C", cost=2, platform="Stand-in",
            notes="Analog stand-in kept so analog pins can be placed."),
        row(R, "XPS256", "Advantest DC Scale XPS256", "DPS", 1, 256, ich=1.0, vch=6.0, gang="Y", unl="Y", platform=A, cost=4,
            src="SRC_ADV_2020", conf="B",
            notes="256 channels and unlimited, flexible ganging are published (A). 1 A per channel appears only in the timeline caption (B, verify). Voltage limit and slots are assumptions."),
        row(R, "XHC32", "Advantest DC Scale XHC32", "DPS", 1, 32, ich=20.0, vch=6.0, gang="Y", unl="Y", cardmax=640.0, platform=A, cost=6,
            src="SRC_ADV_2024", conf="B",
            notes="32 channels, unlimited ganging and 640 A per instrument are published (A). 20 A per channel is DERIVED as 640 / 32 (B). Voltage limit and slots are assumptions."),
    ]
    for ct, fields in {"PS5000": [("Max_Rate_Mbps", "SRC_ADV_2020", "A"), ("Channels_per_Card", "SRC_ADV_2020", "A"), ("IO_V_Min", "SRC_ASSUME", "B"),
                                  ("IO_V_Max", "SRC_ASSUME", "B"), ("Slots_per_Card", "SRC_ASSUME", "B")],
                       "XPS256": [("Channels_per_Card", "SRC_ADV_2020", "A"), ("Unlimited_Gang", "SRC_ADV_2020", "A"), ("Ch_Max_Current_A", "SRC_TIMELINE", "B"),
                                  ("Ch_Max_Voltage_V", "SRC_ASSUME", "B"), ("Slots_per_Card", "SRC_ASSUME", "B")],
                       "XHC32": [("Channels_per_Card", "SRC_ADV_2024", "A"), ("Unlimited_Gang", "SRC_ADV_2024", "A"), ("Card_Max_Current_A", "SRC_ADV_2024", "A"),
                                 ("Ch_Max_Current_A", "SRC_ADV_2024", "B"), ("Ch_Max_Voltage_V", "SRC_ASSUME", "B"), ("Slots_per_Card", "SRC_ASSUME", "B")],
                       "PS_MLS": [("Channels_per_Card", "SRC_TIMELINE", "B"), ("Max_Rate_Mbps", "SRC_TIMELINE", "B"), ("Slots_per_Card", "SRC_ASSUME", "B"), ("IO_V_Max", "SRC_ASSUME", "B")],
                       "PS400": [("Channels_per_Card", "SRC_TIMELINE", "B"), ("Max_Rate_Mbps", "SRC_TIMELINE", "B"), ("IO_V_Max", "SRC_ASSUME", "B")],
                       "PS1600": [("Channels_per_Card", "SRC_TIMELINE", "B"), ("Max_Rate_Mbps", "SRC_TIMELINE", "B"), ("IO_V_Max", "SRC_ASSUME", "B")]}.items():
        fsrc += [(R, ct, f, s, c) for f, s, c in fields]
    for c in [x for x in cards if x["Profile"] == R]:
        fsrc.append((R, c["Card_Type"], "Cost_Weight", "SRC_SYNTH", "C"))
    inv = [("default", k, v) for k, v in {"DIG200": 2, "DIG1G6": 5, "HSIO16": 1, "DGT16": 1, "AWG8": 1, "DPS_HC": 4, "DPS_LC": 2}.items()]
    inv += [(R, k, v) for k, v in {"PS400": 2, "PS1600": 2, "PS5000": 1, "PS_MLS": 1, "AWG8": 1, "DGT16": 1, "XPS256": 1, "XHC32": 1}.items()]
    tabs = {
        "Cards": pd.DataFrame(cards, columns=schema.CARD_COLUMNS),
        "Sources": pd.DataFrame(SOURCES, columns=schema.SOURCE_COLUMNS),
        "Profiles": pd.DataFrame([
            ("default", "The seven original demo cards. Default. Reproduces all existing results (8/9/4 sites).", "Stand-in", "Y"),
            ("exa_scale_reference", "Real Advantest card names (Pin Scale, XPS256, XHC32). Only published facts are confidence A; see Notes.", "EXA Scale", "N")],
            columns=schema.PROFILE_COLUMNS),
        "Field_Sources": pd.DataFrame(fsrc, columns=schema.FIELD_SOURCE_COLUMNS),
        "Profile_Inventory": pd.DataFrame(inv, columns=schema.INVENTORY_COLUMNS),
        "Meta": pd.DataFrame([("catalog_version", "1.0"), ("notice", "Confidence A = cited public Advantest source; B = engineering assumption, NOT a specification; C = synthetic.")],
                             columns=["Key", "Value"]),
    }
    return tabs


def main():
    from openpyxl.styles import Font, PatternFill
    tabs = build()
    with pd.ExcelWriter(OUT, engine="openpyxl") as w:
        for n, df in tabs.items():
            df.to_excel(w, sheet_name=n, index=False)
            ws = w.sheets[n]
            for c in ws[1]:
                c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3864")
            for col in ws.columns:
                m = max(len(str(c.value)) if c.value is not None else 0 for c in list(col)[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, m + 2), 60)
            ws.freeze_panes = "A2"
    print("wrote", OUT)


if __name__ == "__main__":
    main()
