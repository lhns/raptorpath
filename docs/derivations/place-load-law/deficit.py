# Review check (Fable, second pass on 8314a2e8), committed as run.
"""Reviewer: per-leg rate deficit at W 288 / 304 against the same arm's own W 2048 cell (cells4.out medians)."""
import re, sys
c = {}
for l in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"(\S+) (\d+) \| \d+ \| (\d+) (\d+) \| ([\d.]+) \| ([\d.]+) ([\d.]+) \|", l)
    if m: c[(m.group(1), int(m.group(2)))] = (float(m.group(3)), float(m.group(4)), float(m.group(5)), float(m.group(6)), float(m.group(7)))
print("arm W | S | fast rate / own W2048 | slow rate / own W2048 | deficit /s fast, slow | slow leg's part of the deficit | s0 s1")
for W in (288, 304):
    for a in ("M", "F", "FW", "MW", "FWX", "MWT30", "FWXT30", "MWT60", "FWXT60"):
        l0, l1, S, s0, s1 = c[(a, W)]; k0, k1 = c[(a, 2048)][:2]
        d0, d1 = k0 - l0, k1 - l1
        print(f"{a} {W} | {S:.3f} | {l0/k0:.3f} | {l1/k1:.3f} | {d0:.0f}, {d1:.0f} | {d1/(d0+d1):.2f} | {s0} {s1}")
