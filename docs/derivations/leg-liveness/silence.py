"""Leg-0 silence survival in the round-2 static rows (leg-liveness.md §3.3).
Reads the slim extract (sim-c8-honest-inputs/r2-extract.txz, rows/): per row, the client [C8CONV-S] p0:sp (cumulative
symbols placed on leg 0) per tick. A silence is a maximal run of ticks, at t >= 5 s and before the row's last src > 0
tick, on which leg 0's per-tick delta is < 15 % of the row's upper-quartile delta (not the median: in a row
whose leg 0 dies, the zeros after the death are a large share of the ticks), starting at t >= 6 s (no
leg-1 filter: during a leg-0 stall the source collapses too, because stuck leg-0 symbols hold the window). Its duration is end tick - start tick.
Prints, per duration threshold, the number of silences that reach it, split by start phase (within 1 s after a
10k + 0.2 s mark, or not), and how many of the reaching ones never end before the row's end (censored).
Usage: python -I silence.py <rows dir>"""
import glob, os, re, statistics as st, sys
from collections import Counter
D = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) src=(\d+)sym/s")
C = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) p1:sp=(\d+)")
N = re.compile(r"c8-100@def-([A-Z0-9]+?)(\d+|dyn)-s(\d+)-r1")
TH = [0.5, 1, 2, 4, 6, 8, 10, 12, 14, 20]
near, off, cens = Counter(), Counter(), Counter()
rows = 0; marks = 0
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*-all.log"))):
    m = N.search(os.path.basename(f))
    if m.group(2) == "dyn" or int(m.group(2)) > 448: continue
    tk = []; cur = None
    for l in open(f, errors="replace"):
        d = D.match(l)
        if d: cur = (float(d.group(1)), int(d.group(4))); continue
        c = C.match(l)
        if c and cur: tk.append(cur + (int(c.group(1)), int(c.group(2)))); cur = None
    act = [t for t, s, _, _ in tk if s > 0]
    if len(tk) < 10 or not act: continue
    end = act[-1]; rows += 1
    marks += sum(1 for k in range(1, 20) if 10 * k + 0.2 < end)
    dl = [(t, b - a, b1 - a1) for (_, _, a, a1), (t, _, b, b1) in zip(tk, tk[1:]) if 5 <= t <= end]
    if not dl: continue
    med = st.quantiles([x for _, x, _ in dl], n=4)[2] or 1  # upper quartile: a dead leg's zeros must not set the reference
    i = 0
    while i < len(dl):
        if dl[i][1] < 0.15 * med:
            j = i
            while j + 1 < len(dl) and dl[j + 1][1] < 0.15 * med: j += 1
            t0 = dl[i][0] - 0.25; dur = dl[j][0] - t0
            if t0 < 6: i = j + 1; continue  # start-up transient
            ph = (t0 - 0.2) % 10
            nm = ph < 1.0 or ph > 9.9
            if dur >= 4 and os.environ.get("V"): print("LONG", os.path.basename(f)[11:-11], f"t0={t0:.2f} ph={ph:.2f} dur={dur:.2f} censored={j == len(dl) - 1}")
            for th in TH:
                if dur >= th - 1e-9:
                    (near if nm else off)[th] += 1
                    if j == len(dl) - 1: cens[th] += 1
            i = j + 1
        else:
            i += 1
print(f"static rows {rows}, 10 s marks in transfer {marks}")
print("T(s)  near-mark  off-mark  censored(at row end)")
for th in TH: print(f"{th:>4}  {near[th]:>9}  {off[th]:>8}  {cens[th]:>8}")
