"""fluid4's law side against round 2, and the state it predicts for the round-3 arms (place-load-law.md §3.1, §5).

Usage: python -I fit4.py cells4.out > fit4.out
(1) Per arm and W in 256-336: model share / measured share (cells4.out), and model s_0 against measured s_0.
(2) For the round-3 arms (fluid4 forms), per W in 192-448: S, s_0, s_1 (ms), gp/ctl, and the fast-leg queue
    above its 16.5 ms floor in symbols, lam_0*(s_0 - 16.5).
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fluid4  # noqa: E402

meas = {}
for l in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"(\S+) (\d+) \| \d+ \| (\d+) (\d+) \| ([\d.]+) \| ([\d.]+) ([\d.]+) \|", l)
    if m:
        meas[(m.group(1), int(m.group(2)))] = (float(m.group(5)), float(m.group(6)), float(m.group(7)))
WS = (256, 272, 288, 304, 320, 336)
print("(1) model/measured share [model s0 / measured s0 ms], W " + " ".join(map(str, WS)))
ratios = []
for name, arm in fluid4.ARMS.items():
    out = []
    for W in WS:
        S, g, s = fluid4.solve(W, arm)
        Sm, s0m, s1m = meas[(name, W)]
        ratios.append(S / Sm)
        out.append(f"{S / Sm:.2f} [{s[0]:.1f}/{s0m:.1f}]")
    print(f"{name} | " + " | ".join(out))
print(f"share ratio over all {len(ratios)} cells: min {min(ratios):.2f} max {max(ratios):.2f}")
print()
R3 = {"FWX": fluid4.ARMS["FWX"], "FWQ (wait, no toll)": fluid4.CAND["honest wait, no toll"],
      "FWT (toll)": fluid4.CAND["TOLL (proposed)"], "FWT30 (toll, T 0.30)": fluid4.CAND["TOLL, T 0.30"]}
print("(2) round-3 arms: S | s0 s1 ms | gp/ctl | fast queue above 16.5 ms (symbols)")
for name, arm in R3.items():
    out = []
    for W in fluid4.CELLS:
        S, g, s = fluid4.solve(W, arm)
        lam0 = (1 - S) * g * fluid4.C
        out.append(f"{W}: {S:.3f} | {s[0]:.1f} {s[1]:.1f} | {g:.3f} | {lam0 * (s[0] - 16.5) / 1e3:.0f}")
    print(name)
    for o in out:
        print("   " + o)
