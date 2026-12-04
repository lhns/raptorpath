"""Where the store goes at the crossing cells: the split-dependent part against the off-envelope part (place-load-law.md §3.2).

Usage: python -I offenv4.py cells4.out > offenv4.out
Per arm and W in 288-320 (cells4.out medians), in symbols of store:
  pipe   lam_0*env_0(lam_0) + lam_1*env_1(lam_1): what the carried rates need with both legs on their envelopes (fluid4.ENV)
  off0   lam_0*(s_0 - env_0(lam_0)): the fast leg's queue above its envelope;  off1 likewise for the slow leg
  R      the Little residual (W - lam_0*s_0 - lam_1*s_1)
W = pipe + off0 + off1 + R by construction.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fluid4  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
print("arm W | S | pipe | off0 off1 | R | gp/ctl")
for l in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"(\S+) (\d+) \| \d+ \| (\d+) (\d+) \| ([\d.]+) \| ([\d.]+) ([\d.]+) \|.*\| ([\d.]+) \| ([\d.]+)$", l.strip())
    if not m or int(m.group(2)) not in (288, 304, 320):
        continue
    a, W, l0, l1, S, s0, s1, gp, R = m.group(1), int(m.group(2)), *map(float, m.groups()[2:])
    e0, e1 = fluid4.s_of(0, l0), fluid4.s_of(1, l1)
    pipe = (l0 * e0 + l1 * e1) / 1e3
    print(f"{a} {W} | {S:.3f} | {pipe:.1f} | {l0 * (s0 - e0) / 1e3:.1f} {l1 * (s1 - e1) / 1e3:.1f} | {R:.1f} | {gp:.3f}")
