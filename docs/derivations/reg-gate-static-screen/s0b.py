"""Stage 0b and G7's stage 0 readout (reported, not scored): per arm and cell, medians [min, max] and per-seed values of
goodput, source share, the leg-1 start-up exit (sgs.leg1_exit), the LATE and post-exit source rates, and st0's gate and
queue fields over 5 s <= t <= last tick - 2 s (plan 69's window). usage: python -I s0b.py <rows dir> > s0b.out"""
import contextlib
import glob
import io
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgs  # noqa: E402
import st0  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
D = sys.argv[1]
rx = re.compile(r"def-(R|G7|G)W(\d+|dyn)-s(\d+)-r1-a1-all\.log$")
rows = {}
for f in sorted(glob.glob(os.path.join(D, "*-all.log"))):
    m = rx.search(f)
    if not m:
        continue
    a, W, s = m.group(1), m.group(2), int(m.group(3))
    x = st0.row(f, 600e6, t_lo=5.0)
    ex, qs, post = sgs.leg1_exit(f)
    with contextlib.redirect_stdout(io.StringIO()):
        r = sgs.hi.row(f)
    capw = (sum(c == int(W) for c in r["caps"]) / len(r["caps"])) if (r and W != "dyn") else None
    rows.setdefault((a, W), []).append(dict(s=s, ex=ex, qs=qs, post=post, x=x, gp=x.get("gp"), share=x.get("s_src"),
                                            lam=r and sum(r["lam"]), capw=capw, stall=sgs.stall2.stall_kind(f)))
K = [("gp", "goodput Mbit/s", 1), ("share", "source share", 4), ("ex", "leg-1 exit s", 1), ("qs", "leg-1 qm=S share", 2),
     ("post", "post-exit src/s", 0), ("lam", "LATE src/s", 0)]
XK = [("h_L0", "L ms", 2), ("h_beta0", "beta 0", 1), ("h_beta1", "beta 1", 1), ("B0", "B 0", 0), ("B1", "B 1", 0),
      ("swait0", "sender wait 0 ms", 1), ("swait1", "sender wait 1 ms", 1), ("echo0", "echo 0 ms", 1), ("echo1", "echo 1 ms", 1),
      ("wpl0", "wire 0 ms", 1), ("wpl1", "wire 1 ms", 1), ("h_hb0", "hand_bind 0", 2), ("h_hb1", "hand_bind 1", 2),
      ("h_starve0", "starve 0", 3), ("h_starve1", "starve 1", 3), ("qcwnd0", "quinn cwnd 0 dgr", 0), ("qcwnd1", "quinn cwnd 1 dgr", 0),
      ("occ", "occupancy", 0), ("cap", "cap", 0), ("at_cap", "at cap", 2)]
for k, v in sorted(rows.items()):
    print(f"== {k[0]} W{k[1]} n={len(v)} stalls={[r['stall'] for r in v if r['stall']]} capw={[r['capw'] for r in v]}")
    for key, nm, d in K:
        xs = [r[key] for r in v if r[key] is not None]
        per = " ".join(f"{r['s']}:{r[key]:.{d}f}" if r[key] is not None else f"{r['s']}:-" for r in sorted(v, key=lambda r: r["s"]))
        print(f"  {nm:18s} med {st.median(xs):.{d}f} [{min(xs):.{d}f}, {max(xs):.{d}f}]  per seed {per}" if xs else f"  {nm:18s} -")
    for key, nm, d in XK:
        xs = [r["x"].get(key) for r in v if r["x"].get(key) is not None]
        if xs:
            print(f"  {nm:18s} med {st.median(xs):.{d}f} [{min(xs):.{d}f}, {max(xs):.{d}f}]")
