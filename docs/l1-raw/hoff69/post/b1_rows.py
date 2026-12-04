#!/usr/bin/env python3
"""Batch-1 registration readings (docs/derivations/batch1-vm-guard-registration.md) from the stored plan 69b client logs.
Run from the directory where a stage's diag-ld.tgz is extracted, e.g. `python b1_rows.py "diag-ld/c2-100@def-B-*-c.log"`.
Per client log, data-sender [DIAG] lines only (the reply sender's `cum=1/0/1` lines dropped):
  rtt      median per-path p0 `rtt=` (the estimator's RTT, ms) and the share of lines with 4 x rtt < 250 ms (a proxy for the sweep's horizon floor; the sweep reads srtt())
  infl5    median of the top-level `infl=` (sum over paths) over t >= 5 s, the ticks read, and the share of those ticks with infl > 0
  tcount   p0 `infl`/`sout` median over t >= 10 s, and on flat pairs (both counts > 100, |d sout| <= 20, inflight-count.md 4.2)
  cwnd     sum over legs of `scw=` (Copa cwnd): first t at the cap (10 000 per leg), share of t >= 1 s lines at the cap, mean over t <= 10 s
  full     the last `dgq0[...full=]`"""
import glob
import os
import re
import statistics as st
import sys


def lines(f):
    for l in open(f, errors="replace"):
        if l.startswith("[DIAG] t=") and "cum=1/0/1" not in l:
            yield float(re.search(r"t=([\d.]+)s", l).group(1)), l


def row(f):
    rtt, infl, tc, pairs, pts, full, prev = [], [], [], [], [], None, None
    for t, l in lines(f):
        m = re.search(r" p0:infl=(\d+)/\S+ sout=(\d+)", l)
        r = re.search(r" p0:infl=\S+ .*? rtt=(\d+)/wrtt", l)
        if r:
            rtt.append(float(r.group(1)))
        i = re.search(r" cwnd=\d+ infl=(\d+)", l)
        if i and t >= 5:
            infl.append(int(i.group(1)))
        if m:
            a = (int(m.group(1)), int(m.group(2)))
            if t >= 10 and a[1] > 0:
                tc.append(a[0] / a[1])
            if prev and prev[0] > 100 and a[0] > 100 and abs(a[1] - prev[1]) <= 20 and prev[1] > 0:
                pairs.append(prev[0] / prev[1])
            prev = a
        sc = [int(x) for x in re.findall(r" scw=(\d+)", l)]
        if sc:
            pts.append((t, sum(sc), len(sc)))
        fl = re.search(r"dgq0\[[^\]]*full=(\d+)", l)
        if fl:
            full = int(fl.group(1))
    out = [os.path.basename(f)]
    if rtt:
        out.append("rtt med %.0f floor-proxy %.2f" % (st.median(rtt), sum(1 for x in rtt if 4 * x < 250) / len(rtt)))
    if infl:
        out.append("infl5 med %g ticks %d nonzero %.2f" % (st.median(infl), len(infl), sum(1 for x in infl if x > 0) / len(infl)))
    if tc:
        out.append("tcount all %.3f flat %s (%d pairs)" % (st.median(tc), ("%.2f" % st.median(pairs)) if pairs else "-", len(pairs)))
    if pts:
        cap = 10000 * pts[-1][2]
        tcap = next((t for t, s, n in pts if s >= cap), None)
        post = [s for t, s, n in pts if t >= 1]
        ramp = [s for t, s, n in pts if t <= 10]
        out.append("cwnd t_cap %s at_cap %.2f ramp_mean %.0f" % (tcap, sum(1 for s in post if s >= cap) / max(1, len(post)), sum(ramp) / max(1, len(ramp))))
    out.append("full0 %s" % full)
    return "  ".join(out)


if __name__ == "__main__":
    for pat in sys.argv[1:]:
        for f in sorted(glob.glob(pat)):
            print(row(f))
