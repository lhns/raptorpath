import glob, os, re, sys
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
def P(i): return re.compile(r" p%d:infl=(\d+)/.*? sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms rtp_us=(\d+) .*?qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+) " % i)
DG0 = re.compile(r"dgq0\[hand=(\d+) tx=(\d+)")
QB = "congestion controller: BBR (shipped default"
files = []
for d in sys.argv[1:]:
    files += sorted(glob.glob(os.path.join(d, "c8-*-c.log")))
tot_marks = 0; tot_inact = 0; rows = 0
allratio = []; stepfr = []
print("row | med qcwnd0 (xBDP125k) | med rtt0 ms | min rtt0 | rtp_us0 min..max | qce0 end | lost/sent0 | step-frac0 | ratios preMark/dip | leg1: med qcwnd, modal dip xN, med rtt1, rtp1")
for f in files:
    txt = open(f, encoding="utf-8", errors="replace").read()
    if QB not in txt: continue
    rows += 1
    tot_inact += txt.count("marking inactive")
    L = [[], []]; dg = []
    for x in txt.splitlines():
        m = DIAG.match(x)
        if not m: continue
        t = float(m.group(1))
        for i in (0, 1):
            p = P(i).search(x)
            if p: L[i].append((t,) + tuple(int(g) for g in p.groups()))
        g = DG0.search(x)
        dg.append((t, int(g.group(2)) if g else None))
    ts = L[0]
    if len(ts) < 10: continue
    name = os.path.basename(f).replace("-a1-c.log", "") + "/" + f.replace("\\","/").split("/")[-3][-3:]
    tot_marks += int(ts[-1][0] // 10)
    q = sorted(r[6] for r in ts if r[0] >= 6); med = q[len(q)//2]
    rt = sorted(r[3] for r in ts if r[0] >= 6)
    rtp = [r[5] for r in ts if r[0] >= 6 and r[5] > 0]
    steps = [(b[7] - a[7]) > 0 for a, b in zip(ts, ts[1:]) if b[0] >= 6]
    stepfr.append(sum(steps) / len(steps))
    dips = [(t_, r) for t_, *r in ts if t_ >= 6 and r[5] < 0.6 * med]
    c = Counter(r[5] for _, r in dips)
    ratios = []
    if c:
        v, n = c.most_common(1)[0]
        for k in range(1, len(ts)):
            if ts[k][6] == v and ts[k-1][6] != v and ts[k-1][6] > 0.6 * med:
                ratios.append(round(ts[k-1][6] / v, 2))
        allratio += ratios
    t1 = L[1]
    q1 = sorted(r[6] for r in t1 if r[0] >= 6); med1 = q1[len(q1)//2]
    c1 = Counter(r[6] for r in t1 if r[0] >= 6 and r[6] < 0.6 * med1)
    rt1 = sorted(r[3] for r in t1 if r[0] >= 6)
    rtp1 = [r[5] for r in t1 if r[0] >= 6 and r[5] > 0]
    print(f"{name} | {med} ({med/125000:.1f}) | {rt[len(rt)//2]} | {rt[0]} | {min(rtp)}..{max(rtp)} | {ts[-1][7]} | {ts[-1][8]}/{ts[-1][9]} | {stepfr[-1]:.2f} | {ratios} | {med1} ({med1/100000:.1f}), {c1.most_common(1)}, {rt1[len(rt1)//2]}, {min(rtp1) if rtp1 else None}")
    for k in range(1, len(ts)):
        if ts[k][0] >= 6 and ts[k][6] < 9000:
            lo = max(0, k-3); hi = min(len(ts), k+3)
            print("   LOW:", [(r[0], "infl", r[1], "sout", r[2], "qcwnd", r[6], "qce", r[7]) for r in ts[lo:hi]])
            dd = {t_: v for t_, v in dg}
            print("   dgq0 tx:", [(r[0], dd.get(r[0])) for r in ts[lo:hi]], "last t", ts[-1][0])
allratio.sort(); stepfr.sort()
print(f"rows {rows}, marks {tot_marks}, 'marking inactive' {tot_inact}")
print(f"preMark/dip ratio: n {len(allratio)} min {allratio[0]} med {allratio[len(allratio)//2]} max {allratio[-1]}")
print(f"fraction of leg-0 ticks (t>=6) with a qce step: min {stepfr[0]:.2f} med {stepfr[len(stepfr)//2]:.2f} max {stepfr[-1]:.2f}")
