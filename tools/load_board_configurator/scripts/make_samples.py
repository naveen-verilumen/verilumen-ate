"""Plan module M8: writes the built-in sample pin lists and manifest.json. Deterministic. All new lists are SYNTHETIC.
Run from the project folder:  python scripts/make_samples.py
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "data" / "samples"
COLS = ["Pin_Name", "Pin_Type", "Group_Port", "Data_Rate_Mbps", "Voltage_V", "Diff_Partner"]


def bus(group, n, type_, rate, volt, prefix=None):
    return [[f"{prefix or group + '_D'}{i}", type_, group, rate, volt, None] for i in range(n)]


def pairs(group, stem, n, rate, volt):
    out = []
    for i in range(n):
        p, q = f"{stem}{i}_P", f"{stem}{i}_N"
        out += [[p, "DIFF_P", group, rate, volt, q], [q, "DIFF_N", group, rate, volt, p]]
    return out


def rails(*rows):
    return pd.DataFrame(rows, columns=["Rail_Name", "Voltage_V", "Max_Current_A", "Low_Noise", "Ball_Count"])


def jtag(volt):
    return [[n, t, "JTAG", 50, volt, None] for n, t in (("TCK", "CLK"), ("TMS", "DIG_IN"), ("TDI", "DIG_IN"), ("TDO", "DIG_OUT"), ("TRST_N", "DIG_IN"))]


def analog(prefix, type_, group, n, volt):
    return [[f"{prefix}{i}", type_, group, 0, volt, None] for i in range(n)]


def util(n):
    return [[f"UTIL_RLY{i}", "UTILITY", "UTILITY", None, 3.3, None] for i in range(n)]


def build():
    demo = pd.read_excel(ROOT / "app" / "data" / "Tester_Dataset.xlsx", sheet_name=None)
    small = (jtag(1.8) + bus("GPIO", 24, "DIG_IO", 100, 1.8, "GPIO") + bus("SPI", 6, "DIG_IO", 50, 1.8, "SPI_IO")
             + bus("I2C", 4, "DIG_IO", 1, 1.8, "I2C_IO") + pairs("SERDES", "SERDES_TX", 2, 3000, 0.9) + pairs("SERDES", "SERDES_RX", 2, 3000, 0.9)
             + pairs("REFCLK", "REFCLK", 1, 100, 1.8) + analog("ADC_IN", "ANALOG_IN", "ADC", 4, 1.8) + analog("DAC_OUT", "ANALOG_OUT", "DAC", 2, 1.8) + util(3))
    mcu = (jtag(3.3) + bus("GPIO", 48, "DIG_IO", 50, 3.3, "GPIO") + bus("SPI", 12, "DIG_IO", 50, 3.3, "SPI_IO")
           + bus("I2C", 6, "DIG_IO", 1, 3.3, "I2C_IO") + bus("UART", 8, "DIG_IO", 1, 3.3, "UART_IO") + bus("CAN", 4, "DIG_IO", 8, 3.3, "CAN_IO")
           + analog("ADC_IN", "ANALOG_IN", "ADC", 12, 3.3) + analog("DAC_OUT", "ANALOG_OUT", "DAC", 2, 3.3) + util(4))
    pmic = (jtag(1.8) + bus("GPIO", 12, "DIG_IO", 10, 1.8, "GPIO") + bus("I2C", 4, "DIG_IO", 1, 1.8, "I2C_IO")
            + analog("ADC_SENSE", "ANALOG_IN", "ADC", 24, 3.3) + analog("DAC_REF", "ANALOG_OUT", "DAC", 8, 1.8) + util(6))
    accel = (jtag(1.8) + bus("GPIO", 24, "DIG_IO", 100, 1.8, "GPIO") + bus("SCAN", 32, "DIG_IO", 200, 1.8, "SCAN_IO")
             + bus("LPDDR5", 128, "DIG_IO", 6400, 0.5, "LPDDR5_DQ") + pairs("LPDDR5", "LPDDR5_DQS", 8, 6400, 0.5)
             + pairs("PCIE", "PCIE4_TX", 16, 16000, 0.8) + pairs("PCIE", "PCIE4_RX", 16, 16000, 0.8)
             + pairs("PCIE", "PCIE5_TX", 8, 32000, 0.8) + pairs("PCIE", "PCIE5_RX", 8, 32000, 0.8) + util(8))
    defects = [list(r) for r in small]
    defects.append(list(defects[5]))                                   # 1: the same pin twice
    defects[6][1] = "BANANA"                                           # 2: unknown type
    defects[7][3] = None                                               # 3: rate missing
    defects = [r for r in defects if r[0] != "SERDES_TX0_N"]           # 4: differential pin without partner

    sets = [
        ("demo_soc_a", "DEMO-SOC-A", "System-on-chip", "The project's demo device", "valid", demo["Pins"][COLS].values.tolist(), demo["Rails"]),
        ("small_no_ddr", "SMALL-SOC-B", "Small SoC", "Small device with no DDR", "no DDR", small,
         rails(["VDD_CORE", 0.9, 1.2, "N", 10], ["VDD_IO", 1.8, 0.4, "N", 8], ["VDDA", 1.8, 0.1, "Y", 4])),
        ("defects", "DEFECT-EXAMPLE", "Validation example", "Four deliberate mistakes", "rejection demo", defects,
         rails(["VDD_CORE", 0.9, 1.2, "N", 10], ["VDD_IO", 1.8, 0.4, "N", 8])),
        ("auto_mcu", "AUTO-MCU-C", "Automotive MCU", "Slow digital, serial buses and analog", "slow digital", mcu,
         rails(["VDD_CORE", 1.2, 0.6, "N", 8], ["VDD_IO", 3.3, 0.5, "N", 10], ["VDDA", 3.3, 0.1, "Y", 4])),
        ("pmic", "PMIC-D", "Power / mixed-signal IC", "Many analog pins and high-current rails", "analog heavy", pmic,
         rails(["VIN", 5.0, 3.0, "N", 16], ["VBUCK1", 1.0, 4.0, "N", 20], ["VBUCK2", 1.8, 2.0, "N", 12], ["VLDO1", 3.3, 0.5, "Y", 4], ["VLDO2", 1.2, 0.3, "Y", 4])),
        ("ai_accel", "AI-ACCEL-E", "AI/HPC accelerator", "LPDDR5 and PCIe Gen5: shows where the assumed cards run out", "stress test", accel,
         rails(["VDD_CORE", 0.75, 8.0, "N", 120], ["VDD_SRAM", 0.85, 3.0, "N", 40], ["VDD_SERDES", 0.9, 2.0, "Y", 24], ["VDDQ", 0.5, 2.0, "N", 24], ["VDD_IO", 1.8, 0.5, "N", 12])),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for sid, device, klass, desc, tag, pins, rl in sets:
        with pd.ExcelWriter(OUT / f"{sid}.xlsx", engine="openpyxl") as w:
            pd.DataFrame(pins, columns=COLS).to_excel(w, sheet_name="Pins", index=False)
            rl.to_excel(w, sheet_name="Rails", index=False)
        manifest.append(dict(id=sid, file=f"{sid}.xlsx", name=device, device=device, device_class=klass, description=desc, tag=tag,
                             pins=len(pins), provenance="project demo data" if sid == "demo_soc_a" else "synthetic (C)"))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    for m in build():
        print(f"{m['id']:14} {m['pins']:4} pins  {m['tag']}")
