# Review check (Fable, second pass on 8314a2e8), committed as run.
"""Reviewer: among rows round 2 scored as goodput-valid (score3.load on the scoring tree, static W <= 448), LATE
source collapses that the registered voids do not take: [DIAG] src= below half the row's LATE median on >= N
consecutive ticks (0.25 s each), win still W/W. stall2 voids src == 0 for >= 2 s only. Runs that start on the first
LATE tick or touch the last 4 ticks are dropped. Signature from [C8CONV-S] deltas over the run:
  L0  leg 0 nearly silent (< 15 % of its row median per tick) while leg 1 carries >= 60 % of its own median
  BOTH both legs below half their medians          OTHER anything else
Post hoc count, not a registered void."""
import contextlib, io, os, re, statistics as st, sys, collections
sys.path.insert(0, sys.argv[2]); import score3
d = sys.argv[1]
with contextlib.redirect_stdout(io.StringIO()):
    raw, kinds, nodata, cells, cell_void = score3.load([d])
D = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) src=(\d+)sym/s cum=(\d+)/"); C = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) p1:sp=(\d+)")
def ticks(f):
    out = []; cur = None
    for l in open(f, errors="replace"):
        m = D.match(l)
        if m:
            cur = (float(m.group(1)), int(m.group(4)), int(m.group(2)) == int(m.group(3)), int(m.group(5))); continue
        c = C.match(l)
        if c and cur: out.append(cur + (int(c.group(1)), int(c.group(2)))); cur = None
    return out
rows = []
for a in score3.ARMS:
    for w in score3.WS:
        for r in cells[(a, w)]["gp"]:
            tk = ticks(os.path.join(d, f"c8-100@def-{a}W{w}-s{r['seed']}-r1-a1-all.log"))
            late = [(t, s, full, b0 - a0, b1 - a1) for (t0, s0, f0, c0, a0, a1), (t, s, full, c, b0, b1) in zip(tk, tk[1:]) if t >= 15.0 and c > 100]
            if len(late) < 24: rows.append((a, w, r["seed"], 0, "")); continue
            late = late[:-4]
            med = st.median(x[1] for x in late); m0 = st.median(x[3] for x in late); m1 = st.median(x[4] for x in late)
            best = (0, ""); i = 0
            while i < len(late):
                if late[i][1] < 0.5 * med:
                    j = i
                    while j < len(late) and late[j][1] < 0.5 * med: j += 1
                    if i > 0 and j < len(late) and j - i > best[0]:
                        seg = late[i:j]; d0 = st.mean(x[3] for x in seg); d1 = st.mean(x[4] for x in seg)
                        sig = "L0" if d0 < 0.15 * m0 and d1 >= 0.6 * m1 else ("BOTH" if d0 < 0.5 * m0 and d1 < 0.5 * m1 else "OTHER")
                        best = (j - i, sig + ("" if all(x[2] for x in seg) else "*"))
                    i = j
                else: i += 1
            rows.append((a, w, r["seed"], best[0], best[1]))
print(f"goodput-valid static rows: {len(rows)}   ('*' = the window read below W on some tick of the run)")
for N in (4, 8, 24):
    print(f"-- collapse >= {N*0.25:.0f} s")
    for a in score3.ARMS:
        h = [x for x in rows if x[0] == a and x[3] >= N]; n = sum(1 for x in rows if x[0] == a)
        c = collections.Counter(x[4] for x in h)
        cross = [f"W{x[1]}s{x[2]}({x[3]*0.25:.1f}s,{x[4]})" for x in h if 272 <= x[1] <= 320]
        print(f"  {a}: {len(h)} of {n}  by signature {dict(c)}  at W 272-320: " + (" ".join(cross) or "-"))
    print(f"  total {sum(1 for x in rows if x[3] >= N)} of {len(rows)}")
