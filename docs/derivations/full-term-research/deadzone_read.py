"""Research 30: the dead-zone law on new rows, scored as registered (written before any row).
usage: python -I deadzone_read.py <dump dir>   (rt_b<run>_<arm>-<seed>.log from cap_sweep on priced-rate 4c1a6a06)"""
import glob, math, os, re, sys
T_ACK = 1.53e-3
def ratio(r, mu):
    x = 1.0 / (r * mu)
    return (1.0 / math.expm1(x)) / (r * mu) if x < 700 else 0.0
rows = {}
for p in glob.glob(os.path.join(sys.argv[1], "*.log")):
    m = re.match(r"rt_b(\d+)_(c\d+|cN)-(\d+)\.log$", os.path.basename(p))
    if not m:
        continue
    last = None
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            last = ln
    if not last:
        print(f"DZROW {os.path.basename(p)} NO [DEBT]"); continue
    g = {k: float(x.group(1)) for k in ("t", "added", "emissions", "fired") for x in [re.search(r"(?:^|\s|\])" + k + r"=([-0-9.e]+)", last)] if x}
    t = float(re.search(r"t=([0-9.]+)s", last).group(1))
    r = g["added"] / g["emissions"]; mu = g["emissions"] / t * T_ACK
    rows[(int(m.group(1)), m.group(3), m.group(2))] = (r, g["fired"] / g["added"], ratio(r, mu), mu)
ok = 0
for k, (r, meas, pred, mu) in sorted(rows.items()):
    hit = abs(pred - meas) <= 0.015; ok += hit
    print(f"DZROW run={k[0]} seed={k[1]} {k[2]} given={r:.4f} mu={mu:.1f} measured {meas:.4f} predicted {pred:.4f} ({pred - meas:+.4f}) {'ok' if hit else 'MISS'}")
print(f"DZLINE P1 {ok}/{len(rows)} within 0.015 -> {'HOLDS' if rows and ok >= 0.8 * len(rows) else 'FAILS'}")
for run in sorted({k[0] for k in rows}):
    good = 0; seeds = sorted({k[1] for k in rows if k[0] == run})
    for sd in seeds:
        v = sorted((r, meas) for (ru, s, _), (r, meas, _, _) in rows.items() if ru == run and s == sd)
        good += all(b[1] >= a[1] - 1e-9 for a, b in zip(v, v[1:]))
    print(f"DZLINE P2 run={run} {good}/{len(seeds)} -> {'HOLDS' if good >= 2 else 'FAILS'}")
