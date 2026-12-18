"""Run the M8 evaluation + profile and write reports/. Usage (from the agent root):
    python scripts/m8_report.py [--repeats 5] [--out reports]
Writes: m8_eval_summary.csv, m8_eval_long.csv, M8_DECISION.md (paste into PROGRESS.md), m8_profile.txt
"""
import argparse, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.ml.evaluate import evaluate, load_past, summarise
from app.ml.decision import decide, progress_text

ap = argparse.ArgumentParser()
ap.add_argument("--repeats", type=int, default=5)
ap.add_argument("--out", default=os.path.join(ROOT, "reports"))
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
D = os.path.join(ROOT, "app", "data")
past = load_past(os.path.join(D, "06_Past_Boards.xlsx"), os.path.join(D, "05_Board_Inputs.xlsx"))
t = time.time()
long_df = evaluate(past, n_repeats=a.repeats)
summ = summarise(long_df)
dec = decide(long_df, len(past))
long_df.to_csv(os.path.join(a.out, "m8_eval_long.csv"), index=False)
summ.to_csv(os.path.join(a.out, "m8_eval_summary.csv"), index=False)
open(os.path.join(a.out, "M8_DECISION.md"), "w").write(progress_text(dec, len(past), summ) + "\n")
print(summ.to_string(index=False)); print(); print(progress_text(dec, len(past), summ))
print(f"\nevaluation took {time.time() - t:.1f} s")

# M8.3 profile
from app.advisor import loadboard_advisor as adv
from app.ml.fastcost import optimise_slots_fast
f = lambda n: os.path.join(D, n)
Dd = adv.load(f("Tester_Dataset.xlsx"), f("Tester_Results.xlsx"), f("05_Board_Inputs.xlsx"), f("06_Past_Boards.xlsx"), "B")
sites = sorted(Dd["pinmap"]["Site"].unique(), key=lambda s: int(s[1:]))
sock = adv.socket_xy(Dd["brd"], len(sites)); N = adv.nets(Dd)
t = time.time(); r1 = adv.optimise_slots(N, Dd, sock); t1 = time.time() - t
t = time.time(); r2 = optimise_slots_fast(N, Dd, sock); t2 = time.time() - t
txt = (f"optimise_slots original: {t1:.2f} s\noptimise_slots_fast:     {t2:.2f} s\nspeed-up: {t1 / t2:.1f}x\n"
       f"same card order: {r1[1] == r2[1]}; same socket map: {r1[6] == r2[6]}; cost diff: {abs(r1[4] - r2[4]):.2e}\n"
       "GPU not used: the loop is ~10^4 tiny array operations; a GPU would be slower (transfer overhead).\n")
open(os.path.join(a.out, "m8_profile.txt"), "w").write(txt); print(txt)
