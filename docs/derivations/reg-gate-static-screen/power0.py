"""Pre-registration power and control check on round 2's committed rows (sim-c8-honest-inputs/r2-extract.txz).
Not a result of this screen. Reads M's rows (round 2's voids applied by score3.load) and asks:
  (a) W95(M) against round 2's pooled control (reproduces reg7.out's 324.8) and against M's own W 2048 control;
  (b) the 90 % bootstrap width of W95(M) when its own control has n = 10, 16 or 20 rows (drawn with replacement
      from M's W 2048 rows) and each static cell n = 12;
  (d) M's share medians per W (the replication constants of P1b).
  (c) the per-seed spread of M's share at W 288 and 320 (the share comparisons' power).
usage: python -I power0.py <extract rows dir> <sim-c8-honest-inputs dir>
"""
import contextlib, io, random, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import score3, hi
with contextlib.redirect_stdout(io.StringIO()):
    raw, kinds, nodata, cells, cell_void = score3.load([sys.argv[1]])
WS = score3.WS
pool = [r for a in score3.POOL_ARMS for r in cells[(a, 2048)]["gp"]]
pc = st.median(r["gp"] for r in pool)
mc = [r["gp"] for r in cells[("M", 2048)]["gp"]]
gp = {w: cells[("M", w)]["gp"] for w in WS}
print(f"pooled control {pc:.2f} (n {len(pool)}); M's own W 2048: median {st.median(mc):.2f} n {len(mc)} values {sorted(round(x, 1) for x in mc)}")
for a in score3.POOL_ARMS:
    v = [r['gp'] for r in cells[(a, 2048)]['gp']]
    print(f"  {a} W 2048 median {st.median(v):.2f} n {len(v)}")
print(f"(a) W95(M): pooled control {score3.w95_of(gp, pc):.1f}; M's own control {score3.w95_of(gp, st.median(mc)):.1f}")
rnd = random.Random(5)
for nc in (10, 16, 20):
    xs = []
    for _ in range(2000):
        c = st.median(rnd.choice(mc) for _ in range(nc))
        xs.append(score3.w95_of({w: [rnd.choice(v) for _ in range(12)] for w, v in gp.items()}, c))
    lo, hi_ = score3.ci(xs)
    print(f"(b) own control n = {nc}, static n = 12: W95(M) 90 % range [{lo:.1f}, {hi_:.1f}], width {hi_ - lo:.1f}")
for w in (256, 288, 320):
    s = sorted(r["share"] for r in cells[("M", w)]["sh"])
    print(f"(c) M share at W {w}: n {len(s)} median {st.median(s):.4f} range [{s[0]:.4f}, {s[-1]:.4f}] sd {st.pstdev(s):.4f}")
print("(d) M's share medians by W (round 2, its voids): " + " ".join(f"{w}:{st.median(r['share'] for r in cells[('M', w)]['sh']):.4f}" for w in WS))
