import glob, os, re, sys
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
P0 = re.compile(r" p0:infl=\d+/.*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*?qcwnd=(\d+) qce=(\d+) ")
DGQ = re.compile(r"dgq0\[hand=(\d+) tx=(\d+)")
QB = "congestion controller: BBR (shipped default"
pts = []
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "c8-*-c.log"))):
        txt = open(f, encoding="utf-8", errors="replace").read()
        if QB not in txt: continue
        w = []; q = []; bk = []
        for x in txt.splitlines():
            m = DIAG.match(x)
            if not m or not (10 <= float(m.group(1)) <= 40): continue
            p = P0.search(x); g = DGQ.search(x)
            if p: w.append(int(p.group(2))); q.append(int(p.group(3)))
            if g: bk.append(int(g.group(1)) - int(g.group(2)))
        if len(w) < 20: continue
        med = lambda a: sorted(a)[len(a)//2]
        pts.append((med(q), med(w), med(bk), os.path.basename(f)[:28], d[-18:]))
pts.sort()
for p in pts: print(p[0], p[1], p[2], p[3], p[4], "cwnd/C ms = %.0f" % (p[0]/12.5e3))
n = len(pts)
def rank(v):
    s = sorted(range(n), key=lambda i: v[i]); r = [0]*n
    for k, i in enumerate(s): r[i] = k
    return r
ra, rb = rank([p[0] for p in pts]), rank([p[1] for p in pts])
ma = sum(ra)/n
rho = sum((a-ma)*(b-ma) for a, b in zip(ra, rb)) / sum((a-ma)**2 for a in ra)
print("rows", n, "Spearman(qcwnd median, wrtt median) =", round(rho, 2))
