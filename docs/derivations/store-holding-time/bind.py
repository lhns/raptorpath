"""Per-tick bind fractions and the bbr_rs rate input on stored rows (host, post hoc).

Usage: python -I bind.py <extracted-root> > bind.out
(1) SHIPPED: on plan 69c g3 BASE rows (main 3906ac6f, quinn BBR), LATE ticks (t >= 15 s; c1 t >= 5 s)
    whose [DIAG] win= denominator equals N*2048 (ceiling) or 10 (floor).
(2) bbr_rs b̂ as the rate input: on g3 CAND rows ([QCC] qbw, B/s), b̂ / link payload rate per tick,
    and the F1 ask (1+q)·Σ b̂_i/S·T_i with T = netem 2(D+J); S = 1 270 B per wire datagram (store-law-state §3.2)
    times 1.032 wire per source (Bulk). Bind shares against N*2048 and 10.
(3) F2 (delivered rate) with T = TOP: per-tick ask on every s56/s60 map row, from 1 s sliding source counts.
(4) Whether b̂ was ever read with the store binding below its ceiling, and at which caps (§27's circularity
    needs a binding store near the knee).
"""
import sys, os, re, glob, statistics as st
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
Q = 0.10
TOP = {"c2-100": [16.0], "c8-100": [16.0, 50.0], "c1s-400": [2.0], "c1d-400": [2.0, 2.0]}
LINK_BPS = {"c2-100": [12.5e6], "c8-100": [12.5e6, 2.5e6], "c1s-400": [125e6], "c1d-400": [125e6, 125e6]}
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+)")
QCC = re.compile(r"\[QCC\] t=([\d.]+)s")
QBW = re.compile(r"p(\d):qm=\w qrt_us=\d+ qsr_us=\d+ qbw=(\d+)")
CONV = re.compile(r"(p\d):sp=(\d+)")


def late(cell, short=False):
    # g3's c1 rows are 400 MB (about 4 s), so (1) and (2) read them from t >= 1 s
    return (1.0 if short else 5.0) if cell.startswith("c1") else 15.0


def npaths(cell):
    return len(TOP[cell])


print("(1) SHIPPED law, per-tick share of LATE [DIAG] ticks at the ceiling N*2048 / at the floor 10 (69c g3 BASE)")
for cell in TOP:
    tot = ceil = flo = 0
    rows = glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-BASE-*-c.log"))
    for f in rows:
        for line in open(f, errors="replace"):
            m = DIAG.search(line)
            if m and float(m.group(1)) >= late(cell, True):
                cap = int(m.group(3))
                tot += 1
                ceil += cap >= 2048 * npaths(cell)
                flo += cap <= 10
    if tot:
        print(f"  {cell}: rows {len(rows)} ticks {tot} ceiling {ceil / tot:.3f} floor {flo / tot:.3f}")

print("\n(2) bbr_rs b̂ (QCC qbw) on 69c g3 CAND rows: b̂/link per path (p05/p50/p95), F1 ask with TOP, bind shares")
S = 1270.0 * 1.032
for cell in TOP:
    rows = glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-CAND-*-c.log"))
    ratios = {}
    asks = []
    for f in rows:
        for line in open(f, errors="replace"):
            m = QCC.search(line)
            if not m or float(m.group(1)) < late(cell, True):
                continue
            bw = {int(p): int(b) for p, b in QBW.findall(line)}
            if len(bw) != npaths(cell):
                continue
            for p, b in bw.items():
                ratios.setdefault(p, []).append(b / LINK_BPS[cell][p])
            asks.append((1 + Q) * sum(bw[p] / S * TOP[cell][p] * 1e-3 for p in bw))
    if not asks:
        print(f"  {cell}: no LATE [QCC] ticks")
        continue
    def q3(v):
        v = sorted(v); n = len(v)
        return f"{v[int(0.05 * (n - 1))]:.3f}/{v[n // 2]:.3f}/{v[int(0.95 * (n - 1))]:.3f}"
    rtxt = " ".join(f"p{p}:{q3(v)}" for p, v in sorted(ratios.items()))
    ceil = sum(a >= 2048 * npaths(cell) for a in asks) / len(asks)
    flo = sum(a <= 10 for a in asks) / len(asks)
    print(f"  {cell}: rows {len(rows)} ticks {len(asks)} b̂/link {rtxt} ask p05/p50/p95 {q3(asks)} ceiling {ceil:.3f} floor {flo:.3f}")

print("\n(3) F2 with TOP: per-tick ask from 1 s sliding per-path source counts on s56/s60 map rows")
for cell in ("c2-100", "c8-100", "c1s-400"):
    files = glob.glob(os.path.join(ROOT, "s56/run/rep56/diag-ld", f"{cell}@*-c.log")) + \
            glob.glob(os.path.join(ROOT, "s60a/diag-ld", f"{cell}@*-c.log")) + \
            glob.glob(os.path.join(ROOT, "s60b/diag-ld", f"{cell}@*-c.log"))
    tot = ceil = flo = 0
    for f in files:
        t = None
        hist = []
        for line in open(f, errors="replace"):
            m = DIAG.search(line)
            if m:
                t = float(m.group(1)); continue
            if "[C8CONV-S]" in line and t is not None:
                hist.append((t, {int(p[1:]): int(v) for p, v in CONV.findall(line)}))
        for i in range(len(hist)):
            t1, c1 = hist[i]
            if t1 < late(cell):
                continue
            j = i
            while j > 0 and t1 - hist[j - 1][0] <= 1.0:
                j -= 1
            t0, c0 = hist[j]
            if t1 - t0 < 0.5:
                continue
            lam = [(c1.get(p, 0) - c0.get(p, 0)) / (t1 - t0) for p in range(npaths(cell))]
            if sum(lam) <= 0:
                continue        # source finished
            a = (1 + Q) * sum(l * x * 1e-3 for l, x in zip(lam, TOP[cell]))
            tot += 1
            ceil += a >= 2048 * npaths(cell)
            flo += a <= 10
    print(f"  {cell}: rows {len(files)} ticks {tot} ceiling {ceil / tot:.3f} floor {flo / tot:.3f}")

print("\n(4) Was b̂ ever read under a binding store below the ceiling? bbr_rs rows (69c g3 CAND, 69b k R4 and G), t >= 1 s:")
print("    ticks with cap < N*2048 and O >= cap; b̂/link on the [QCC] lines that follow them; cap and t on those ticks")
for cell in TOP:
    files = glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-CAND-*-c.log")) + \
            glob.glob(os.path.join(ROOT, "k/diag-ld", f"{cell}@def-R4-*-c.log")) + \
            glob.glob(os.path.join(ROOT, "k/diag-ld", f"{cell}@def-G-*-c.log"))
    n = npaths(cell)
    tot = 0
    caps, ts, rat = [], [], []
    for f in files:
        cap = num = None
        for line in open(f, errors="replace"):
            m = DIAG.search(line)
            if m:
                t, num, cap = float(m.group(1)), int(m.group(2)), int(m.group(3))
                if t < 1.0:
                    cap = None
                    continue
                tot += 1
                if cap < 2048 * n and num >= cap:
                    caps.append(cap); ts.append(t)
                continue
            if "[QCC]" in line and cap is not None and cap < 2048 * n and num >= cap:
                for p, b in QBW.findall(line):
                    rat.append(int(b) / LINK_BPS[cell][int(p)])
    if not tot:
        continue
    if caps:
        print(f"  {cell}: rows {len(files)} ticks {tot} binding share {len(caps) / tot:.3f} cap p10/p50/p90 "
              f"{st.quantiles(caps, n=10)[0]:.0f}/{st.median(caps):.0f}/{st.quantiles(caps, n=10)[-1]:.0f} "
              f"t p50/p90 {st.median(ts):.1f}/{st.quantiles(ts, n=10)[-1]:.1f} s "
              f"b̂/link p50 {st.median(rat) if rat else float('nan'):.3f} (n {len(rat)})")
    else:
        print(f"  {cell}: rows {len(files)} ticks {tot} binding share 0")
