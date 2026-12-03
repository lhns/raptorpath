"""Is there a drained round on the wire under main's quinn BBR? (host, post hoc)

Usage: python -I probertt.py <extracted-root> > probertt.out

(A) Pinned regime: plan 69c g3 BASE rows (main 3906ac6f, store at its ceiling). Per path, [DIAG] ticks in
    t >= 15 s, excluding the last 3 s of the row (end-of-run drain), whose quinn window qcwnd is below half the
    row's median: quinn's ProbeRtt (window 0.75·max_bw·rtt.min(), quinn-proto 0.11.14 congestion/bbr/mod.rs
    get_probe_rtt_cwnd). Reported: dip window / pipe L·2(D+J), and quinn's smoothed wire RTT there / 2(D+J).
    c8 leg 1 has no ProbeRtt pattern (its window swings 0.4-3 MB at every tick), so it is not tabled.
(B) Store-bound regime: s56 / s60 static arms near the knee (main-era binaries). Per arm: wire srtt / 2(D+J)
    over the LATE ticks. No dip share: with the store binding, quinn is app-limited, skips ProbeRtt
    (is_min_rtt_expired returns false) and its window swings at every tick, so a dip is no ProbeRtt signal.
"""
import sys, os, re, glob, statistics as st
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
LEGS = {"c2-100": [(12.5e6, 16.0)], "c8-100": [(12.5e6, 16.0), (2.5e6, 50.0)]}
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s")
P = re.compile(r"p(\d):infl=.*?wrtt=(\d+)/rtp\d+ms.*?qcwnd=(\d+)")


def series(f, pid):
    seq = []
    for line in open(f, errors="replace"):
        m = DIAG.search(line)
        if not m:
            continue
        for p, w, q in P.findall(line):
            if int(p) == pid:
                seq.append((float(m.group(1)), int(w), int(q)))
    return seq


def q3(v):
    q = st.quantiles(v, n=10)
    return f"{q[0]:.2f}/{st.median(v):.2f}/{q[-1]:.2f}"


print("(A) pinned regime, 69c g3 BASE: dip window / pipe and wire srtt / 2(D+J), p10/p50/p90")
for cell, legs in LEGS.items():
    bps, top = legs[0]
    pipe = bps * top * 1e-3
    win, wr, rows, dips = [], [], 0, 0
    for f in sorted(glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-BASE-*-c.log"))):
        seq = series(f, 0)
        if not seq:
            continue
        rows += 1
        tend = seq[-1][0] - 3.0
        late = [x for x in seq if 15.0 <= x[0] <= tend]
        med = st.median(q for _, _, q in late)
        for t, w, q in late:
            if q < 0.5 * med:
                dips += 1
                win.append(q / pipe)
                wr.append(w / top)
    print(f"  {cell} p0: rows {rows} dip ticks {dips} window/pipe {q3(win)} wire srtt/2(D+J) {q3(wr)}")

print("\n(B) store-bound regime, static arms: wire srtt / 2(D+J) over LATE ticks")
ARMS = {"c2-100": ["s60a/diag-ld/c2-100@def-G160", "s60a/diag-ld/c2-100@def-G192", "s60a/diag-ld/c2-100@def-G256",
                   "s56/run/rep56/diag-ld/c2-100@def-P384"],
        "c8-100": ["s60a/diag-ld/c8-100@def-G320", "s60a/diag-ld/c8-100@def-G512", "s56/run/rep56/diag-ld/c8-100@def-P384"]}
for cell, arms in ARMS.items():
    for arm in arms:
        files = glob.glob(os.path.join(ROOT, arm + "-s*-c.log"))
        for pid, (bps, top) in enumerate(LEGS[cell]):
            n = 0
            wr = []
            for f in files:
                seq = series(f, pid)
                if not seq:
                    continue
                tend = seq[-1][0] - 3.0
                late = [x for x in seq if 15.0 <= x[0] <= tend]
                if not late:
                    continue
                for t, w, q in late:
                    n += 1
                    wr.append(w / top)
            if n:
                print(f"  {os.path.basename(arm)} p{pid}: rows {len(files)} ticks {n} "
                      f"wire srtt/2(D+J) p10/p50/p90 {q3(wr)}")
