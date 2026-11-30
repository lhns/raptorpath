"""68u post-data (reg-handoff-gate.md section 15): each W row's readings split at T_CUT = 10 s (t < 10 s: the saturating lead-in and its drain;
t >= 10 s: the frame phase, the window the scorer's qbw_after and probebw_share read). The lead-in qbw median is t < 5 s (126 000 datagrams at the link is about 4.8 s).
closed/turns = sum(round(hand_bind x n)) / sum(n) over the windows (t >= 2 s, the scorer's warm-up cut); on a gate-off arm hand_bind is the shadow model's reading.
Run: python -I split.py <tools/l1 of launch68w> <diag-ld dir> [68t]   (68t: arm letters B / R / G of plan 68t)"""
import sys, os, glob, re
sys.path.insert(0, sys.argv[1])
import s68_report as s, threadp1_parse as t1
D = sys.argv[2]; T_CUT = 10.0
SEAT = {"B": "68t-BASE", "R": "68t-R4", "G": "68t-GATE"} if sys.argv[3:] == ["68t"] else {"X": "BASE-R4", "Y": "BASE-GATE", "R": "CAND-R4", "G": "CAND-GATE"}
def q(d, f): return d[min(len(d)-1, int(f*(len(d)-1)+0.5))] if d else None
def med(v):
    v = sorted(v); n = len(v)
    return None if not n else (v[n//2] if n % 2 else 0.5*(v[n//2-1]+v[n//2]))
QT = re.compile(r"^\[QCC\] t=([\d.]+)s.*?\bp0:.*?\bqbw=(\d+)")
for f in sorted(glob.glob(os.path.join(D, "*-c.log"))):
    arm = re.search(r"def-(\w)W(\d)-s42-r(\d)", f)
    a, w, r = arm.groups()
    L = open(f, encoding="utf-8", errors="replace").read().splitlines()
    dl = t1.inorder_delay(L)
    lead = sorted(x*1e3 for t, x in dl if t < T_CUT); fr = sorted(x*1e3 for t, x in dl if t >= T_CUT)
    ws = s.parse_hoff(L)
    def agg(sel):
        ps = [w_["paths"][0] for w_ in ws if 0 in w_["paths"] and sel(w_["t"])]
        n = sum(p.get("n") or 0 for p in ps)
        cl = sum(round(p["hand_bind"]*p["n"]) for p in ps if isinstance(p.get("hand_bind"), float) and isinstance(p.get("n"), (int, float)))
        bm = [p["beta_max"][0] for p in ps if isinstance(p.get("beta_max"), list)]
        ab = [p["ack_bind"] for p in ps if isinstance(p.get("ack_bind"), float)]
        be = [p["beta"] for p in ps if isinstance(p.get("beta"), float)]
        b95 = [p["B_p95"] for p in ps if isinstance(p.get("B_p95"), (int, float))]
        return n, cl, (max(bm) if bm else None), (sum(ab)/len(ab) if ab else None), med(be), (max(b95) if b95 else None)
    nL, cL, bmL, abL, beL, bpL = agg(lambda t: s.WARM_S <= t < T_CUT)
    nF, cF, bmF, abF, beF, bpF = agg(lambda t: t >= T_CUT)
    qb = [(float(m.group(1)), int(m.group(2))) for m in (QT.match(s._ANSI.sub("", x).strip()) for x in L if "[QCC]" in x) if m]
    ql = med([b for t, b in qb if t < 5.0]); qf = med([b for t, b in qb if t >= T_CUT])
    fmt = lambda v, p=1: "-" if v is None else f"{v:.{p}f}"
    print(f"{SEAT[a]:<9} W{w} r{r} delay p99/max lead={fmt(q(lead,.99))}/{fmt(lead[-1] if lead else None)} frames={fmt(q(fr,.99))}/{fmt(fr[-1] if fr else None)} "
          f"qbw_MBs lead(t<5)={fmt(ql and ql/1e6,2)} frames={fmt(qf and qf/1e6,2)} ratio={fmt(qf/ql if ql and qf else None,2)} "
          f"closed/turns lead={cL}/{nL}={fmt(cL/nL if nL else None,3)} frames={cF}/{nF}={fmt(cF/nF if nF else None,4)} "
          f"B_p95_max lead={fmt(bpL,0)} frames={fmt(bpF,0)} beta_max lead={fmt(bmL,1)} frames={fmt(bmF,1)} beta_med frames={fmt(beF,1)} ack_bind lead={fmt(abL,3)} frames={fmt(abF,3)}")
