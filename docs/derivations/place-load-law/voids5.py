"""Dry run of round 3's void order (place-load-law.md §5.3) on the round-2 scoring tree.

Usage: python -I voids5.py <scoring tree> > voids5.out
LOST-PATH (completed rows): the client's LATE [DIAG] win=O/C reads C = W/2 on consecutive ticks spanning >= 2.0 s
(one 2 s report tick, the dead-path check's cadence, net/tasks/report.rs). Then the static-store witness
(C = W on >= 95 % of LATE ticks) on the rows LOST-PATH did not take, as round 2. Static cells W <= 448 only;
STALL is not applied here (its rows are listed by stall2.py and are disjoint from neither class by construction).
"""
import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?cum=(\d+)/")
NAME = re.compile(r"c8-100@def-(.+)W(\d+)-s(\d+)-r1-a1-all\.log$")


def scan(path, W):
    ticks = []
    for line in open(path, errors="replace"):
        m = DIAG.match(line)
        if m and int(m.group(4)) > 100 and float(m.group(1)) >= 15.0:
            ticks.append((float(m.group(1)), int(m.group(3))))
    if not ticks:
        return None, None
    run, best = None, 0.0
    for t, c in ticks:
        if c == W // 2:
            run = t if run is None else run
            best = max(best, t - run)
        else:
            run = None
    capw = sum(c == W for _, c in ticks) / len(ticks)
    return best, capw


def main():
    d = sys.argv[1]
    lost, wit, both = [], [], []
    for f in sorted(glob.glob(os.path.join(d, "*-all.log"))):
        m = NAME.search(os.path.basename(f))
        if not m or int(m.group(2)) > 448:
            continue
        W = int(m.group(2))
        best, capw = scan(f, W)
        if best is None:
            continue
        tag = f"{m.group(1)} W{W} s{m.group(3)}"
        if best >= 2.0:
            lost.append((tag, best, capw))
        elif capw < 0.95:
            wit.append((tag, best, capw))
    print(f"LOST-PATH rows (C = W/2 for >= 2 s in LATE): {len(lost)}")
    for x in lost:
        print(f"  {x[0]}  run {x[1]:.1f} s  capw {x[2]:.2f}")
    print(f"static-witness failures left after LOST-PATH: {len(wit)}")
    for x in wit:
        print(f"  {x[0]}  longest W/2 run {x[1]:.1f} s  capw {x[2]:.2f}")


if __name__ == "__main__":
    main()
