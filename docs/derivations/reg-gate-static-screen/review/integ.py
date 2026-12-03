"""Line-class density per row (lines per virtual second), flag rows below 0.93 x the arm median; rows finishing in the disk-full window marked.
usage: python -I integ.py <rows dir> <grid-done.txt>"""
import os, re, sys, statistics as st, collections
R, done = sys.argv[1], sys.argv[2]
fin = {}
for l in open(done):
    p = l.split()
    if len(p) >= 5: fin[(p[0], p[1], p[2])] = (p[3], p[4][11:19])
N = re.compile(r"c8-100@def-(M|R|G7|G)W(\d+)-s(\d+)-r1-a1-all\.log$")
V = re.compile(r"\[FS\].*outcome=(\S+) virt_s=([\d.]+)")
rows = collections.defaultdict(list)
for f in sorted(os.listdir(R)):
    m = N.search(f)
    if not m: continue
    t = open(os.path.join(R, f), encoding="utf-8", errors="replace").read()
    drv = open(os.path.join(R, f.replace("-all.log", "-drv.out")), encoding="utf-8", errors="replace").read()
    v = V.search(drv) or V.search(t)
    if not v or v[1] != "client_ok": continue
    vs = float(v[2])
    c = {k: len(re.findall(r"^\[" + k + r"\]", t, re.M)) / vs for k in ("DIAG", "HOFF", "QCC", "C8CONV-S")}
    last = t.rstrip().splitlines()[-1][:40]
    rows[m[1]].append((m[1], m[2], m[3], vs, c, fin.get((m[1], "W" + m[2], "s" + m[3]), ("?", "?"))[1]))
for a, v in rows.items():
    med = {k: st.median(r[4][k] for r in v) for k in v[0][4]}
    bad = [(r[1], r[2], r[5], {k: round(r[4][k] / med[k], 2) for k in med if med[k] and r[4][k] < 0.93 * med[k]}) for r in v]
    bad = [b for b in bad if b[3]]
    win = [r for r in v if "08:20:00" <= r[5] <= "08:36:00"]
    print(a, "rows", len(v), "median lines/s", {k: round(x, 2) for k, x in med.items()}, "| rows finishing 08:20-08:36:", len(win), "| low-density rows:", len(bad), bad[:8])
    if win:
        print("   window rows min density ratio:", {k: round(min(r[4][k] / med[k] for r in win), 3) for k in med if med[k]})
