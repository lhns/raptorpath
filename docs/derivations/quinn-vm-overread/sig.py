# quinn-vm-overread (review script): 41d resolution check (q95 |x| of 6 v 6 medians vs tol = max(floor, half-range/median)) under redraws of 12 rows, c8 in-order; sigma variants. usage: python -I sig.py rows.jsonl <relative floor, 0.05>
import sys, json, math, random, itertools
from collections import defaultdict
random.seed(4)
R = [json.loads(l) for l in open(sys.argv[1])]
LATE = ("hoff69", "bbrrs69c", "s70"); RL = ("hoff69/69b/l/", "hoff69/69b/p/")
def in_late(r): return r["src"].split("/")[0] in LATE and not r["src"].startswith(RL) and "smoke" not in r["src"] and "rehearsal" not in r["src"]
DG = 0.75 * 1254
def xs(r, i=0):
    m = r.get(f"marks{i}") or []
    return (m[0][1] / DG if m and m[0][0] == 1 else None), (sum(v for _, v in m) / len(m) / DG if m else None)
def key(r): return (r["src"], r["cell"], r["store"], r["arm"], r["seed"])
def grp(rows, xf, yf):
    g = defaultdict(list)
    for r in rows:
        x, y = xf(r), yf(r)
        if x is None or y is None or x <= 0 or y <= 0: continue
        g[key(r)].append((math.log(x), math.log(y)))
    return {k: v for k, v in g.items() if len(v) >= 2}
def dem(v):
    mx = sum(x for x, _ in v)/len(v); my = sum(y for _, y in v)/len(v); s = math.sqrt(len(v)/(len(v)-1))
    return [((x-mx)*s, (y-my)*s) for x, y in v]
def med(a): a = sorted(a); n = len(a); return a[n//2] if n % 2 else (a[n//2-1]+a[n//2])/2
def sd(a): m = sum(a)/len(a); return math.sqrt(sum((z-m)**2 for z in a)/(len(a)-1))
def sdmed(vals, n, k=4000): return sd([med([random.choice(vals) for _ in range(n)]) for _ in range(k)])
late = [r for r in R if in_late(r)]
print("## c8 io: within-group SD of ln io by session/arm (rescaled deviations)")
G = grp([r for r in late if r["cell"] == "c8-100"], lambda r: xs(r)[0], lambda r: r.get("io"))
by = defaultdict(list)
for k, v in G.items(): by[(k[0].split(".tgz")[0], k[3])] += dem(v)
for k in sorted(by): print(f"  {k}: n {len(by[k])} SD ln io {100*math.sqrt(sum(y*y for _, y in by[k])/len(by[k])):.1f} %  SD ln X {100*math.sqrt(sum(x*x for x, _ in by[k])/len(by[k])):.0f} %")
allp = [p for v in G.values() for p in dem(v)]
print(f"  pooled: SD ln io {100*math.sqrt(sum(y*y for _, y in allp)/len(allp)):.1f} %; excluding 69b/a: {100*math.sqrt(sum(y*y for k, v in G.items() if '/69b/a/' not in k[0] for _, y in dem(v))/sum(len(v) for k, v in G.items() if '/69b/a/' not in k[0])):.1f} %")
def table(tag, G):
    P = [p for v in G.values() for p in dem(v)]
    sxx = sum(x*x for x, _ in P); sxy = sum(x*y for x, y in P); syy = sum(y*y for _, y in P); e = sxy/sxx
    out = []
    for n in (1, 6, 12):
        out.append(f"n={n}: dip {100*sdmed([e*x for x, _ in P], n):.1f} .. total {100*sdmed([y for _, y in P], n):.1f} %")
    print(f"  {tag}: rows {len(P)} elasticity {e:+.3f} R2 {sxy*sxy/(sxx*syy):.2f} | " + "; ".join(out))
print("## sigma table variants (log space)")
c8 = [r for r in late if r["cell"] == "c8-100"]; c2 = [r for r in late if r["cell"] == "c2-100"]
table("c8 io all (doc)", grp(c8, lambda r: xs(r)[0], lambda r: r.get("io")))
table("c8 io without 69b/a", grp([r for r in c8 if "/69b/a/" not in r["src"]], lambda r: xs(r)[0], lambda r: r.get("io")))
table("c8 io, BASE/B/P2048 cap-4096 main rows w/o 69b/a", grp([r for r in c8 if "/69b/a/" not in r["src"] and r["arm"] in ("BASE", "B", "P2048")], lambda r: xs(r)[0], lambda r: r.get("io")))
table("c8 io X_first<1000", grp([r for r in c8 if (xs(r)[0] or 0) < 1000], lambda r: xs(r)[0], lambda r: r.get("io")))
table("c2 w0 all (doc)", grp(c2, lambda r: xs(r)[1], lambda r: r.get("w0")))
table("c2 w0 long rows", grp([r for r in c2 if r["last"] > 20], lambda r: xs(r)[1], lambda r: r.get("w0")))
table("c2 w0 long, X<1000", grp([r for r in c2 if r["last"] > 20 and (xs(r)[1] or 0) < 1000], lambda r: xs(r)[1], lambda r: r.get("w0")))
table("c8 w0 all (doc)", grp(c8, lambda r: xs(r)[1], lambda r: r.get("w0")))
table("c8 w0 X<1000", grp([r for r in c8 if (xs(r)[1] or 0) < 1000], lambda r: xs(r)[1], lambda r: r.get("w0")))
table("c2 io all (doc)", grp(c2, lambda r: xs(r)[0], lambda r: r.get("io")))
table("c2 io long", grp([r for r in c2 if r["last"] > 20], lambda r: xs(r)[0], lambda r: r.get("io")))
# 41d resolution check: q95 of |x| over half-per-seed splits of 12 rows (2 seeds x 6) vs tol = max(floor, half-range / median)
REL_FLOOR = float(sys.argv[2])
def res(vals):  # vals: dict seed -> 6 values
    base = vals[0] + vals[1]; idx = {0: list(range(6)), 1: list(range(6, 12))}
    xv = []
    for a in itertools.combinations(idx[0], 3):
        for b in itertools.combinations(idx[1], 3):
            sel = set(a + b); ms = med([base[i] for i in sel]); mr = med([base[i] for i in range(12) if i not in sel])
            xv.append(abs((ms - mr) / mr))
    xv.sort(); q = xv[max(0, math.ceil(0.95*len(xv)) - 1)]
    tol = max(REL_FLOOR, 0.5*(max(base)-min(base))/med(base))
    return q, tol
print("## 41d resolution check under redraws of 12 rows (c8 io, pooled within-group log deviations, late set w/o 69b/a)")
G2 = grp([r for r in c8 if "/69b/a/" not in r["src"]], lambda r: xs(r)[0], lambda r: r.get("io"))
P = [p for v in G2.values() for p in dem(v)]
sxx = sum(x*x for x, _ in P); sxy = sum(x*y for x, y in P); e = sxy/sxx
for tag, vals in (("total deviations", [y for _, y in P]), ("dip component removed (y - e x)", [y - e*x for x, y in P]), ("total, scaled x0.5", [0.5*y for _, y in P]), ("normal, same SD", None)):
    s = sd([y for _, y in P])
    qs, ts, ms, fl = [], [], [], 0
    for _ in range(1500):
        draw = (lambda: math.exp(random.gauss(0, s))) if vals is None else (lambda: math.exp(random.choice(vals)))
        q, t = res({0: [draw() for _ in range(6)], 1: [draw() for _ in range(6)]})
        qs.append(q); ts.append(t); ms.append(t - q); fl += q > t
    print(f"  {tag}: q95 mean {100*sum(qs)/len(qs):.1f} % (SD {100*sd(qs):.1f}); tol mean {100*sum(ts)/len(ts):.1f} % (SD {100*sd(ts):.1f}); margin tol-q95 mean {100*sum(ms)/len(ms):+.1f} pp (SD {100*sd(ms):.1f}); P(q95 > tol) {fl/1500:.2f}")
