"""Is quinn BBR's ProbeRtt round drained on main? (host, post hoc)

Usage: python -I probertt.py <extracted-root> > probertt.out
On plan 69c g3 BASE rows (main, quinn-proto 0.11.14 BBR), per path, the [DIAG] ticks at t >= 8 s whose
quinn window qcwnd is below half the row's median qcwnd (ProbeRtt sets cwnd to 0.75·max_bw·rtt.min(),
congestion/bbr/mod.rs get_probe_rtt_cwnd). Reported: the dip window over the pipe at the top of the
loop, L·2(D+J), and quinn's smoothed wire RTT at that tick over 2(D+J). A drained round needs the
window at or below the pipe (bbrrs-upper-loop-registration.md §2), so dip/pipe > 1 means the round
the substrate already runs is not drained.
"""
import sys, os, re, glob, statistics as st
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
CELL = {"c2-100": [(12.5e6, 16.0)], "c8-100": [(12.5e6, 16.0), (2.5e6, 50.0)]}
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s")
P = re.compile(r"p(\d):infl=.*?wrtt=(\d+)/rtp\d+ms.*?qcwnd=(\d+)")
for cell, legs in CELL.items():
    for pid, (bps, top) in enumerate(legs):
        pipe = bps * top * 1e-3
        dips, ratios, wr, rows = 0, [], [], 0
        for f in sorted(glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-BASE-*-c.log"))):
            seq = []
            for line in open(f, errors="replace"):
                m = DIAG.search(line)
                if not m or float(m.group(1)) < 8.0:
                    continue
                for p, w, q in P.findall(line):
                    if int(p) == pid:
                        seq.append((float(m.group(1)), int(w), int(q)))
            if not seq:
                continue
            rows += 1
            med = st.median(q for _, _, q in seq)
            for t, w, q in seq:
                if q < 0.5 * med:
                    dips += 1
                    ratios.append(q / pipe)
                    wr.append(w / top)
        if ratios:
            print(f"{cell} p{pid}: rows {rows} dip ticks {dips} window/pipe p10/p50/p90 "
                  f"{st.quantiles(ratios, n=10)[0]:.2f}/{st.median(ratios):.2f}/{st.quantiles(ratios, n=10)[-1]:.2f} "
                  f"wire srtt/2(D+J) p10/p50/p90 {st.quantiles(wr, n=10)[0]:.2f}/{st.median(wr):.2f}/{st.quantiles(wr, n=10)[-1]:.2f}")
        else:
            print(f"{cell} p{pid}: rows {rows} no dip ticks")
