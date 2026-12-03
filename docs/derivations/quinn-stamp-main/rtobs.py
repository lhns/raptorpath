# quinn-stamp-main A: in-poll time of quinn's endpoint drivers (qep-client-p<k>, the sender's ACK receiver) on the
# stored RWM_RTOBS=2 rows. usage: python -I rtobs.py <docs/l1-raw>
# Bound [code]: the EndpointDriver poll takes `now` after the endpoint lock and before draining the socket
# (quinn endpoint.rs:367-374), and the Timed wrapper's wall encloses the whole poll (task_obs.rs). A datagram read in
# that poll arrived at most (read - now) <= poll wall after the stamp, so stamp age <= poll wall: a necessary
# condition, not a measurement. A sample q below the physical RTT R needs a poll of wall >= R - q.
import os, re, sys, glob
sys.stdout.reconfigure(encoding="utf-8")
root = sys.argv[1]
TASK = re.compile(r"^\[TASK\] phase=xfer side=client run=1 task=(qep-client-p\d+) polls=(\d+) cpu_us=(\d+) wall_us=(\d+) .*?"
                  r"asl_vol_us=(\d+) asl_inv_us=(\d+) asl_none_us=(\d+) vcsw=(\d+) ivcsw=(\d+) .*?wall_s=([\d.]+)"
                  r"(?: long_polls=(\d+) max_poll_us=(\d+))?")
LP = re.compile(r"^\[LPOLL\] side=client task=(qep-client-p\d+) end_unix_us=\d+ wall_us=(\d+) cpu_us=(\d+) vcsw=(\d+) ivcsw=(\d+)")
HDR = re.compile(r"mode=(\w+) hint=\w+ A=(c\d) B=(c\d)")
def cell(drv):
    m = HDR.search(drv)
    if not m: return "?"
    mode, a, b = m.groups()
    return "c8" if (a, b) == ("c2", "c3") else (a + ("s" if mode == "single" else "d") if a == b == "c1" else f"{a}/{b}/{mode}")
dirs = ["lag-diag/diag", "lag-diag2/diag", "sk-step0/diag", "thread-r1-diag/diag", "thread-r3-diag/run/diag"]
paths = []; lps = []
for d in dirs:
    for f in sorted(glob.glob(os.path.join(root, d, "*-c.log"))):
        drvp = f[:-6] + "-drv.out"
        drv = open(drvp, encoding="utf-8", errors="replace").read() if os.path.exists(drvp) else ""
        c = cell(drv); row = d.split("/")[0] + "/" + os.path.basename(f)[:-6]
        for x in open(f, encoding="utf-8", errors="replace"):
            m = TASK.match(x)
            if m:
                t, n, cpu, wall, av, ai, an, vc, ic, ws, lpn, mx = m.groups()
                paths.append(dict(row=row, cell=c, task=t, polls=int(n), cpu=int(cpu), wall=int(wall), av=int(av), ai=int(ai),
                                  an=int(an), vc=int(vc), ic=int(ic), ws=float(ws), lp=None if lpn is None else int(lpn),
                                  mx=None if mx is None else int(mx)))
            m = LP.match(x)
            if m: lps.append(dict(row=row, cell=c, task=m.group(1), wall=int(m.group(2)), cpu=int(m.group(3)), vc=int(m.group(4)), ic=int(m.group(5))))
def q(a, p): a = sorted(a); return a[min(len(a) - 1, int(p * (len(a) - 1) + 0.5))] if a else None
for c in sorted({p["cell"] for p in paths}):
    P = [p for p in paths if p["cell"] == c]
    print(f"\n=== {c}: {len({p['row'] for p in P})} rows, {len(P)} endpoint-driver path-rows (client side, phase xfer)")
    rate = [p["polls"] / p["ws"] for p in P]; mw = [p["wall"] / p["polls"] for p in P]
    off = [(p["ai"] + p["an"]) / 1e3 for p in P]; offs = [(p["ai"] + p["an"]) / p["ws"] / 1e3 for p in P]
    print(f"  polls/s p10/p50/p90 {q(rate,.1):.0f}/{q(rate,.5):.0f}/{q(rate,.9):.0f}; mean gap between poll starts {1e6/q(rate,.5):.0f} us (median row)")
    pp = [(p["ai"] + p["an"]) / p["polls"] for p in P]
    print(f"  off-CPU per poll (asl_inv + asl_none) / polls, us: p50 {q(pp,.5):.2f}")
    print(f"  mean poll wall p10/p50/p90 {q(mw,.1):.1f}/{q(mw,.5):.1f}/{q(mw,.9):.1f} us")
    print(f"  off-CPU inside polls (asl_inv + asl_none) per path-row, ms: p10/p50/p90/max {q(off,.1):.1f}/{q(off,.5):.1f}/{q(off,.9):.1f}/{max(off):.1f}; per s of row {q(offs,.5):.2f} ms/s (median)")
    print(f"  of which involuntary (preempted): {sum(p['ai'] for p in P)/max(1,sum(p['ai']+p['an'] for p in P)):.2f}; "
          f"voluntary (mutex/futex, may precede the stamp): {sum(p['av'] for p in P)/1e3:.1f} ms total; involuntary switches {sum(p['ic'] for p in P)}")
    for x in (1000, 1880, 2000):
        ub = [(p["ai"] + p["an"]) / x for p in P]
        print(f"  [bound] polls with >= {x} us off-CPU per path-row are at most (asl_inv + asl_none)/{x}: median {q(ub,.5):.1f}, max {max(ub):.1f} (does not exclude 0)")
    M = [p for p in P if p["mx"] is not None]
    if M:
        mx = [p["mx"] for p in M]; lp = [p["lp"] for p in M]
        print(f"  max_poll_us over {len(M)} path-rows: min/p50/p90/max {min(mx)}/{q(mx,.5)}/{q(mx,.9)}/{max(mx)}; "
              f"path-rows with a poll >= 1 ms: {sum(1 for v in lp if v > 0)}, >= 2 ms: {sum(1 for v in mx if v >= 2000)}; long polls per path-row p50/max {q(lp,.5)}/{max(lp)}")
        for leg in ("p0", "p1"):
            ml = [p["mx"] for p in M if p["task"].endswith(leg)]
            if ml: print(f"    {leg}: max_poll_us p50/max {q(ml,.5)}/{max(ml)} over {len(ml)} path-rows")
    L = [l for l in lps if l["cell"] == c]
    if L:
        offc = [l["wall"] - l["cpu"] for l in L]
        cls = {"preempted (ivcsw > 0)": [l for l in L if l["ic"] > 0], "voluntary only (vcsw > 0)": [l for l in L if l["vc"] > 0 and l["ic"] == 0],
               "no switch counted (steal, clock granularity or uncharged irq/softirq; not verified)": [l for l in L if l["vc"] == 0 and l["ic"] == 0]}
        print(f"  [LPOLL] polls >= 1 ms: {len(L)}; wall p50/p90/max {q([l['wall'] for l in L],.5)}/{q([l['wall'] for l in L],.9)}/{max(l['wall'] for l in L)} us; "
              f"cpu p50 {q([l['cpu'] for l in L],.5)} us; off-CPU share of wall {sum(offc)/sum(l['wall'] for l in L):.2f}")
        for k, v in cls.items(): print(f"    {k}: {len(v)}" + (f", wall p50 {q([l['wall'] for l in v],.5)} us" if v else ""))
        print(f"    any voluntary switch (vcsw > 0, a lock or futex wait), whatever the class: {sum(1 for l in L if l['vc'] > 0)}")
print("\n=== c1 path-rows (no max_poll_us on these binaries): row, task, polls/s, mean wall us, asl_inv ms, asl_none ms, ivcsw, wall_s")
for p in paths:
    if p["cell"].startswith("c1"):
        print(f"  {p['row']} {p['task']} {p['polls']/p['ws']:.0f} {p['wall']/p['polls']:.1f} {p['ai']/1e3:.1f} {p['an']/1e3:.1f} {p['ic']} {p['ws']:.1f}")
