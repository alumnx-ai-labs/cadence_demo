"""Run the motor-drive PWM regression: every test as its own simulation, one log per test.
Usage:  py regress.py                      (design rtl/pwm_hb.v, logs in regression/local)
        py regress.py --design work\\pwm_hb.v
"""
import argparse, re, subprocess, sys, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent
TESTS = ["R01","R02","R03","R04","R05","R06","R07","R08","R09","R10","R11"]
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--design", default="rtl/pwm_hb.v"); ap.add_argument("--tb", default="tb/tb_pwm_hb.v")
    ap.add_argument("--out", default="regression/local"); a = ap.parse_args()
    if not shutil.which("iverilog"): sys.exit("iverilog not found: run the set PATH line first.")
    out = ROOT / a.out; out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["iverilog", "-g2012", "-o", str(out / "sim.vvp"), str(ROOT / a.tb), str(ROOT / a.design)], capture_output=True, text=True)
    if r.returncode: sys.exit("compile error:\n" + r.stdout + r.stderr)
    rows = []
    for t in TESTS:
        s = subprocess.run(["vvp", "-n", "sim.vvp", f"+TEST={t}"], cwd=out, capture_output=True, text=True).stdout
        s = "\n".join(l for l in s.splitlines() if not l.startswith("VCD") and "$finish" not in l)
        (out / f"{t}.log").write_text(f"test: {t}   design: {a.design}\n{s}\n", encoding="utf-8")
        m = re.search(r"\[(PASS|FAIL)\] (\S+)", s); first = next((l.strip() for l in s.splitlines() if l.startswith("       ")), "")
        rows.append((m.group(2) if m else t, m.group(1) if m else "NO RESULT", first))
        print(f"  {rows[-1][1]:5}  {rows[-1][0]:28} {first[:70]}")
    n = sum(r[1] == "PASS" for r in rows)
    print(f"RESULT: {n} of {len(rows)} tests passed   (logs in {a.out})")
if __name__ == "__main__": main()
