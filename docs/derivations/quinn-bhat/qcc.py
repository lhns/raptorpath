# quinn-bhat: the route-around witness. Rows of sim_full_store run with RWM_QUIC_CC=bbr_rs: does b_hat read the
# link on the sim's 1 ms clock, and how large is leg 0's ProbeRtt window?   usage: python -I qcc.py <rows dir>
# [QCC] carries per path qm (S/D/B/R), qbw (b_hat, B/s) and qrt_us (m_hat); it reads the controller one DIAG tick
# late, so a ProbeRtt (qm=R) is matched to the qcwnd of the DIAG tick before and the one at the [QCC] line.
# Both peers run in one process: the server's reply sender prints its own DIAG (cum <= 100, sim_full_store.rs:86)
# and [QCC] every 2 s; those lines are skipped.
# Leg liveness: these rows carry no tracing lines, so a 'marking inactive' count would be vacuous. A leg is counted
# alive when every client DIAG tick at t >= 6 s has np_act=2 (diag.rs:541-554, scheduler/mod.rs:226-231: np_act counts paths that are live, p.active, and have cwnd room),
# and the row completed when its -drv.out says client_ok.
import glob, os, re, sys
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
def LEG(i): return re.compile(r" p%d:infl=\d+/.*?qcwnd=(\d+) " % i)
def QL(i): return re.compile(r" p%d:qm=(\w) qrt_us=(\d+) qsr_us=\d+ qbw=(\d+) " % i)
LINK = (12.5e6, 2.5e6)
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*-all.log"))):
    name = os.path.basename(f).replace("-r1-a1-all.log", "")
    lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
    npa = [x for x in lines if DIAG.match(x) and (c := re.search(r" cum=(\d+)", x)) and int(c.group(1)) > 100
           and float(DIAG.match(x).group(1)) >= 6]
    n2 = sum(" np_act=2 " in x for x in npa)
    drv = f.replace("-all.log", "-drv.out")
    ok = os.path.exists(drv) and "client_ok" in open(drv, encoding="utf-8", errors="replace").read()
    print(f"== {name}: client DIAG ticks at t >= 6 s with np_act=2: {n2}/{len(npa)}; client_ok: {ok}")
    for leg in (0, 1):
        pr, ql = LEG(leg), QL(leg)
        t = None; prevq = []; bws = []; rw = []; qmin = None; client = False
        for x in lines:
            d = DIAG.match(x)
            if d:
                c = re.search(r" cum=(\d+)", x); client = bool(c) and int(c.group(1)) > 100
                p = pr.search(x) if client else None
                if p:
                    t = float(d.group(1)); prevq = (prevq + [int(p.group(1))])[-2:]
                    if t >= 6: qmin = int(p.group(1)) if qmin is None else min(qmin, int(p.group(1)))
                continue
            if x.startswith("[QCC]") and client and t is not None and t >= 6:
                m = ql.search(x)
                if not m: continue
                bws.append(int(m.group(3)))
                if m.group(1) == "R": rw.append((t, min(prevq), int(m.group(2))))
        bws.sort()
        if bws:
            print(f"  leg {leg}: b_hat at t >= 6 s: min {bws[0]} median {bws[len(bws)//2]} max {bws[-1]} B/s = "
                  f"{bws[0]/LINK[leg]:.2f}/{bws[len(bws)//2]/LINK[leg]:.2f}/{bws[-1]/LINK[leg]:.2f} x link; "
                  f"min qcwnd at t >= 6 s {qmin} B ({qmin/1254:.0f} dgrams)")
        print(f"    ProbeRtt ticks (t, the smaller qcwnd of the two ticks, m_hat us): {rw[:12]}{' ...' if len(rw) > 12 else ''}")
