import sys, glob, re, os, statistics as St
sys.path.insert(0, r"C:\Users\pierr\Documents\claude\raptorpath\tools\l1")
import threadp1_parse as tp, uscore as us
out = sys.argv[1]
DELTA = {"bulk": 0.005, "auto": 0.5, "d5": 5.0, "rt": 50.0}
def row(f, s):
    L0 = open(f, errors="replace").read().splitlines()
    # the sim log merges both peers: keep the client's [DIAG] ticks (the source-sent count is monotone; the
    # server's ticks read cum=1/0/1 with src=0)
    L, last = [], -1
    for ln in L0:
        if ln.startswith("[DIAG]"):
            m = re.search(r" cum=(\d+)/", ln)
            if not m or int(m.group(1)) < last: continue
            last = int(m.group(1))
        L.append(ln)
    m = re.search(r"outcome=(\S+) virt_s=([0-9.]+)", L[0]); ok = m.group(1) == "client_ok"
    g = 30e6 * 8 / float(m.group(2)) / 1e6 if ok else 0.0
    st = tp.inorder_delay_stats(L); d = st["mean"] * 1e3 if st else None
    rtt, sps, win, infl = [], [], [], []
    for ln in L:
        if not ln.startswith("[DIAG]"): continue
        a = re.search(r" rtt=([0-9.]+)ms", ln); b = re.search(r"src=(\d+)sym/s cod=(\d+)sym/s", ln); w = re.search(r" win=(\d+)/(\d+)", ln); c = re.search(r" cwnd=(\d+) infl=(\d+)", ln)
        if a: rtt.append(float(a.group(1)))
        if b: sps.append(int(b.group(1)) + int(b.group(2)))
        if w: win.append(int(w.group(1)) / int(w.group(2)))
        if c: infl.append(int(c.group(2)) / max(1, int(c.group(1))))
    wire = St.median(sps) * (s + 66) * 8 / 1e6 if sps else None
    return g, d, St.median(rtt) if rtt else None, wire, max(win) if win else None, max(infl) if infl else None
for pt in ("bulk", "auto", "d5", "rt"):
    for c in (0, 70):
        R = {}
        for s in (512, 1200):
            R[s] = {}
            for f in glob.glob(f"{out}/{pt}-s{s}-c{c}-*.log"):
                R[s][f.rsplit("-", 1)[1][:-4]] = row(f, s)
        if not R[512] or not R[1200]: continue
        for s in (512, 1200):
            v = list(R[s].values())
            med = lambda k: St.median([x[k] for x in v if x[k] is not None])
            print(f"{pt:4} cpu{c:<3} s={s:<5} n={len(v)} g={med(0):6.1f}Mbit d={med(1):6.1f}ms rtt={med(2):5.1f}ms wire~{med(3):6.1f}Mbit win_max={max(x[4] for x in v):.2f} infl/cwnd_max={max(x[5] for x in v):.2f}")
        base = [(k, R[512][k][0], R[512][k][1]) for k in R[512]]
        cand = [(k, R[1200][k][0], R[1200][k][1]) for k in R[1200]]
        r = us.score(base, cand, DELTA[pt])
        gr = St.median([x[1] for x in cand]) / St.median([x[1] for x in base]); dr = St.median([x[2] for x in cand]) / St.median([x[2] for x in base])
        print("   " + us.line("SSZ", f"{pt}-cpu{c}", r) + f"  g_ratio={gr:.3f} d_ratio={dr:.3f}")
