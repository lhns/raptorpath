import sys, re, glob, os, statistics as st
# Per-row timeline: below_floor per RDIAG tick vs coded arrivals (RFA rep_n) and the sender's p1 rtt / coded rate.
D = sys.argv[1]; pat = sys.argv[2]; verbose = len(sys.argv) > 3
def gi(p, s, d=None):
    m = re.search(p, s) if s else None
    return int(m.group(1)) if m else d
summ = []
for f in sorted(glob.glob(os.path.join(D, pat + "-s.log"))):
    sl = open(f, errors="replace").read().splitlines()
    cl = open(f[:-6] + "-c.log", errors="replace").read().splitlines()
    # sequence of events in server log order
    ev = []
    bf = rep = None
    rows = []
    for l in sl:
        if l.startswith("[RDIAG]"):
            bf = gi(r"below_floor=(\d+)", l)
        elif l.startswith("[RFA]"):
            rep = gi(r"rep_n=(\d+)", l); src = gi(r"src_n=(\d+)", l)
            rows.append((src, rep, bf))
    # sender ticks
    stx = []
    for l in cl:
        if l.startswith("[DIAG] t="):
            t = float(re.search(r"t=([\d.]+)s", l).group(1))
            src, cod, _ = map(int, re.search(r"cum=(\d+)/(\d+)/(\d+)", l).groups())
            r1 = re.search(r"p1:infl=.*?rtt=(\d+)/", l)
            r0 = re.search(r"p0:infl=.*?rtt=(\d+)/", l)
            stx.append((t, src, cod, int(r0.group(1)) if r0 else None, int(r1.group(1)) if r1 else None))
    fin_bf = rows[-1][2]; fin_rep = rows[-1][1]
    # share of below_floor accrued after source arrivals pass 90% / 50%
    tot_src = rows[-1][0]
    def at_frac(fr):
        for s, r, b in rows:
            if s >= fr * tot_src: return b, r
        return rows[-1][2], rows[-1][1]
    b10, r10 = at_frac(0.10); b50, r50 = at_frac(0.5); b90, r90 = at_frac(0.9); b99, r99 = at_frac(0.99)
    summ.append((os.path.basename(f), fin_bf, fin_rep, b10, b50, b90, b99, r10, r50, r90))
    if verbose:
        print(os.path.basename(f))
        prev = (0, 0, 0)
        for s, r, b in rows:
            db = (b or 0) - (prev[2] or 0); dr = r - prev[1]
            print(f"  src={s:7d} d_src={s-prev[0]:6d} d_rep={dr:6d} d_bf={db:6d} bf/rep_tick={db/max(1,dr):.2f}")
            prev = (s, r, b)
        for t, s, c, r0, r1 in stx[::5]:
            print(f"  snd t={t:5.1f} src={s} cod={c} rtt0={r0} rtt1={r1}")
for x in summ:
    n, fb, fr, b10, b50, b90, b99, r10, r50, r90 = x
    print(f"{n}: bf={fb} rep={fr} | bf share at src 10/50/90/99%: {b10/fb:.2f} {b50/fb:.2f} {b90/fb:.2f} {b99/fb:.2f} | rep share 10/50/90: {r10/fr:.2f} {r50/fr:.2f} {r90/fr:.2f} | bf/rep in 2nd half {(b90-b50)/max(1,r90-r50):.2f}")
