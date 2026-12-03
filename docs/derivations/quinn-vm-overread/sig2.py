# quinn-vm-overread (review script): the same check on c2 in-order (floor 0.05), and c2 w0 elasticity on long rows. usage: python -I sig2.py rows.jsonl
import sys, json, math, random, itertools
from collections import defaultdict
random.seed(6)
R = [json.loads(l) for l in open(sys.argv[1])]
LATE = ("hoff69", "bbrrs69c", "s70"); RL = ("hoff69/69b/l/", "hoff69/69b/p/")
def in_late(r): return r["src"].split("/")[0] in LATE and not r["src"].startswith(RL) and "smoke" not in r["src"] and "rehearsal" not in r["src"]
DG = 0.75*1254
def xs(r):
    m = r.get("marks0") or []
    return (m[0][1]/DG if m and m[0][0] == 1 else None), (sum(v for _, v in m)/len(m)/DG if m else None)
def med(a): a = sorted(a); n = len(a); return a[n//2] if n % 2 else (a[n//2-1]+a[n//2])/2
def sd(a): m = sum(a)/len(a); return math.sqrt(sum((z-m)**2 for z in a)/(len(a)-1))
def devs(rows, y, bulk_only):
    g = defaultdict(list)
    for r in rows:
        if r.get(y) and (not bulk_only or r["last"] > 20) and (not bulk_only or "/69b/a/" not in r["src"]):
            g[(r["src"], r["arm"], r["seed"])].append(math.log(r[y]))
    out = []
    for v in g.values():
        if len(v) >= 2:
            m = sum(v)/len(v); s = math.sqrt(len(v)/(len(v)-1)); out += [(z-m)*s for z in v]
    return out
def res(base, floor):
    xv = []
    for a in itertools.combinations(range(6), 3):
        for b in itertools.combinations(range(6, 12), 3):
            sel = set(a+b); ms = med([base[i] for i in sel]); mr = med([base[i] for i in range(12) if i not in sel]); xv.append(abs((ms-mr)/mr))
    xv.sort(); return xv[max(0, math.ceil(0.95*len(xv))-1)], max(floor, 0.5*(max(base)-min(base))/med(base))
c2 = [r for r in R if in_late(r) and r["cell"] == "c2-100"]
for tag, D in (("c2 io, all late rows (the doc's pool: Bulk + Auto + Realtime)", devs(c2, "io", False)), ("c2 io, Bulk long rows", devs(c2, "io", True))):
    for sc in (1.0, 0.5):
        qs, ms, fl, fb = [], [], 0, 0
        for _ in range(1500):
            q, t = res([math.exp(sc*random.choice(D)) for _ in range(12)], 0.05); qs.append(q); ms.append(t-q); fl += q > t; fb += t == 0.05
        print(f"{tag}, spread x{sc}: per-row SD {100*sc*sd(D):.1f} %; q95 mean {100*sum(qs)/1500:.1f} % (SD {100*sd(qs):.1f}); floor binds {fb/1500:.2f}; margin mean {100*sum(ms)/1500:+.1f} pp (SD {100*sd(ms):.1f}); P(q95 > tol) {fl/1500:.3f}")
# analyze.py's own estimator (unrescaled demean for the slope) for c2 w0 on long rows, and sigma(12)
def el(rows):
    g = defaultdict(list)
    for r in rows:
        x = xs(r)[1]
        if x and r.get("w0"): g[(r["src"], r["cell"], r["store"], r["arm"], r["seed"])].append((math.log(x), math.log(r["w0"])))
    G = [v for v in g.values() if len(v) >= 2]; P = []; Q = []
    for v in G:
        mx = sum(x for x, _ in v)/len(v); my = sum(y for _, y in v)/len(v); s = math.sqrt(len(v)/(len(v)-1))
        P += [(x-mx, y-my) for x, y in v]; Q += [((x-mx)*s, (y-my)*s) for x, y in v]
    e = sum(x*y for x, y in P)/sum(x*x for x, _ in P)
    def sm(vals, n): return sd([med([random.choice(vals) for _ in range(n)]) for _ in range(4000)])
    return e, len(P), sm([e*x for x, _ in Q], 12), sm([y for _, y in Q], 12)
for tag, rows in (("c2 w0 all late (doc)", c2), ("c2 w0 long rows", [r for r in c2 if r["last"] > 20]), ("c2 w0 long Bulk rows", [r for r in c2 if r["last"] > 20 and "/69b/a/" not in r["src"]]), ("c2 w0 long, X_bar < 1000", [r for r in c2 if r["last"] > 20 and (xs(r)[1] or 0) < 1000])):
    e, n, lo, tot = el(rows); print(f"{tag}: n {n} elasticity (analyze.py estimator) {e:+.3f}; 2 sigma(n=12) dip {200*lo:.1f} % .. total {200*tot:.1f} %")
