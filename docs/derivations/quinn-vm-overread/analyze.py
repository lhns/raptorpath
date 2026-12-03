# quinn-vm-overread: how much of the between-repeat spread of stock-quinn VM rows the ProbeRtt dip level explains.
# usage: python -I analyze.py rows.jsonl   (rows.jsonl from extract.py)
#
# Proxy (quinn-bhat.md section 4; Q:bbr ProbeRtt window = 0.75 * b_hat * m_hat):
#   X_first = b_hat*m_hat at the first 10 s mark = marks_i[k=1] / 0.75 / 1254, datagrams (quinn-bhat's unit).
#             Set before most of the row has run, so a slow row cannot raise it by living longer (b_hat ratchets).
#   X_bar   = the same over the mean of all on-grid marks: the level the window actually had through the row.
# Comparison: rows of one group = same session directory, cell, store, arm and seed (same binary, env and netem
# seeds; repeats differ by host timing). Every fit is within-group: X and Y demeaned per group.
# Reported per (set, cell, metric, X): n rows, groups; within-group slope b (Y units per 100 datagrams) with a
# 95 % group-bootstrap interval; R2_within = share of the within-group variance of Y that b * X explains;
# Spearman of the demeaned pairs; a permutation p (X shuffled within groups); s_Y = pooled within-group SD of Y.
import sys, json, random, math
from collections import defaultdict
random.seed(1)
R = [json.loads(l) for l in open(sys.argv[1])]
LATE = ("hoff69", "bbrrs69c", "s70")
MAIN = {"B", "BASE", "Bon", "Boff", "P2048"}   # BASE binary or 70a's binary, empty arm_env (ld.log headers)
DG = 0.75 * 1254

def xs(r, i):
    m = r.get(f"marks{i}") or []
    first = m[0][1] / DG if m and m[0][0] == 1 else None
    bar = sum(v for _, v in m) / len(m) / DG if m else None
    return first, bar

def groups(rows, xkey, ykey):
    g = defaultdict(list)
    for r in rows:
        x, y = xkey(r), ykey(r)
        if x is None or y is None: continue
        g[(r["src"], r["cell"], r["store"], r["arm"], r["seed"])].append((x, y))
    return [v for v in g.values() if len(v) >= 2]

def demean(G):
    out = []
    for v in G:
        mx = sum(x for x, _ in v) / len(v); my = sum(y for _, y in v) / len(v)
        out.append([(x - mx, y - my) for x, y in v])
    return out

def slope(D):
    sxx = sum(x * x for v in D for x, _ in v); sxy = sum(x * y for v in D for x, y in v)
    return sxy / sxx if sxx else float("nan")

def rank(a):
    s = sorted(range(len(a)), key=lambda i: a[i]); r = [0] * len(a)
    for k, i in enumerate(s): r[i] = k
    return r

def spearman(P):
    rx, ry = rank([p[0] for p in P]), rank([p[1] for p in P]); n = len(P); m = (n - 1) / 2
    num = sum((a - m) * (b - m) for a, b in zip(rx, ry)); den = sum((a - m) ** 2 for a in rx)
    return num / den

def fit(G, nb=2000, npm=2000):
    D = demean(G); b = slope(D)
    syy = sum(y * y for v in D for _, y in v); res = sum((y - b * x) ** 2 for v in D for x, y in v)
    r2 = 1 - res / syy if syy else float("nan")
    N = sum(len(v) for v in D); sY = math.sqrt(syy / (N - len(D)))
    sp = spearman([p for v in D for p in v])
    bs = []
    for _ in range(nb):
        bs.append(slope(demean([random.choice(G) for _ in G])))
    bs.sort()
    ge = 0
    for _ in range(npm):
        P = []
        for v in G:
            x = [a for a, _ in v]; random.shuffle(x); P.append(list(zip(x, [c for _, c in v])))
        ge += abs(slope(demean(P))) >= abs(b)
    sxx = sum(x * x for v in D for x, _ in v); sxy = sum(x * y for v in D for x, y in v)
    brev = syy / sxy if sxy else float("nan")   # 1 / slope of X on Y: the other end of the errors-in-variables bracket
    L = [[(math.log(x), math.log(y)) for x, y in v] for v in G if all(x > 0 and y > 0 for x, y in v)]
    el = slope(demean(L)) if L else float("nan")
    xsd = math.sqrt(sum(x * x for v in D for x, _ in v) / (N - len(D)))
    return dict(n=N, g=len(G), b=b, lo=bs[int(.025 * nb)], hi=bs[int(.975 * nb)], r2=r2, rho=sp,
                p=(ge + 1) / (npm + 1), sY=sY, sX=xsd, D=D, brev=brev, el=el)

def rng_med(G):
    a = sorted(max(y for _, y in v) - min(y for _, y in v) for v in G)
    return a[len(a) // 2]

def stat_sd(D, b, n, k=4000):
    """SD of the median of n rows' dip component b * (X - group mean), X drawn from the pooled demeaned X."""
    xs_ = [x for v in D for x, _ in v]; m = []
    for _ in range(k):
        s = sorted(b * random.choice(xs_) for _ in range(n)); m.append(s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)
    mu = sum(m) / k
    return math.sqrt(sum((z - mu) ** 2 for z in m) / (k - 1))

SETS = {"late (69a/69b/69c/70a)": lambda r: r["src"].split("/")[0] in LATE,
        "late, main arms only": lambda r: r["src"].split("/")[0] in LATE and r["arm"] in MAIN,
        "breadth (all other sessions)": lambda r: r["src"].split("/")[0] not in LATE}
METRICS = [("w0", "ms", 0), ("w1", "ms", 1), ("io", "ms", None), ("mbps", "Mbit/s", None), ("occ", "slots", None), ("share0", "fraction", None)]
keep = {}
print("# rows read", len(R), "; smoke/rehearsal rows are dropped; c1s/c1d rows are out of scope (see below)")
for sname, sel in SETS.items():
    rows = [r for r in R if sel(r) and "smoke" not in r["src"] and "rehearsal" not in r["src"]]
    for cell in ("c2-100", "c8-100", "c3-25"):
        cr = [r for r in rows if r["cell"] == cell]
        if not cr: continue
        nb = sum(1 for r in cr if r.get("w0") is not None and r.get("q0") and r.get("C0") and abs(r["w0"] - 1e3 * r["q0"] / r["C0"]) <= max(2, 0.05 * r["w0"]))
        ob = sorted(r["occbind"] for r in cr if r.get("occbind") is not None)
        print(f"\n## {sname} | {cell}: {len(cr)} rows; leg-0 window binds (|w0 - qcwnd0/C0| <= max(2 ms, 5 %)) on {nb}; "
              f"store at cap: median {ob[len(ob)//2]:.2f} of ticks (p10 {ob[len(ob)//10]:.2f}, p90 {ob[9*len(ob)//10]:.2f})")
        for ykey, unit, leg in METRICS:
            for xname, xi in (("X_first", 0), ("X_bar", 1)):
                li = leg if leg is not None else 0
                G = groups(cr, lambda r, li=li, xi=xi: xs(r, li)[xi], lambda r, y=ykey: r.get(y))
                if sum(len(v) for v in G) < 8: continue
                f = fit(G)
                keep[(sname, cell, ykey, xname)] = f
                print(f"{ykey:>6} [{unit}] on {xname}{li}: n {f['n']} groups {f['g']} | b {100*f['b']:+.4g} per 100 dgrams "
                      f"[{100*f['lo']:+.4g}, {100*f['hi']:+.4g}], reverse-fit bound {100*f['brev']:+.4g} | elasticity d ln Y / d ln X {f['el']:+.2f} | "
                      f"R2_within {f['r2']:.2f} rho {f['rho']:+.2f} perm p {f['p']:.4f} | "
                      f"within-group SD of Y {f['sY']:.4g}, median range {rng_med(G):.4g} | within-group SD of X {f['sX']:.0f} dgrams")
# The absolute law for a window-bound leg (section 2 of the doc): w_i = (8/3 * D_i + h) / C_i, D_i the ProbeRtt
# window, h the ack-height term. With h = 0, w_pred = 8/3 * D_bar / C_i. Ratio w / w_pred per row:
print("\n## absolute wire-RTT law, w_i / (8/3 * D_bar_i / C_i), late set")
for cell in ("c2-100", "c8-100"):
    for i in (0, 1):
        a = sorted(r[f"w{i}"] / (1e3 * 8 / 3 * xs(r, i)[1] * DG / r[f"C{i}"]) for r in R if r["src"].split("/")[0] in LATE and r["cell"] == cell
                   and "smoke" not in r["src"] and xs(r, i)[1] and r.get(f"w{i}") and r.get(f"C{i}"))
        if a: print(f"{cell} leg {i}: n {len(a)} ratio p10 {a[len(a)//10]:.2f} median {a[len(a)//2]:.2f} p90 {a[9*len(a)//10]:.2f}")
# Spread of a clause statistic (median of n rows) that the dip component alone carries, for question 2.
print("\n## SD of a median-of-n statistic carried by the dip component alone (b * within-group X), late set, X_bar for w, X_first otherwise")
for cell in ("c2-100", "c8-100"):
    for ykey, xname in (("w0", "X_bar"), ("w1", "X_bar"), ("io", "X_first"), ("mbps", "X_first")):
        f = keep.get(("late (69a/69b/69c/70a)", cell, ykey, xname))
        if not f: continue
        print(f"{cell} {ykey}: " + ", ".join(f"n={n}: {stat_sd(f['D'], f['b'], n):.2f}" for n in (3, 6, 12)) +
              f"  (all host spread, SD of Y within group: {f['sY']:.2f})")
# Out of scope, with counts.
c1 = [r for r in R if r["cell"].startswith("c1")]
print(f"\n# c1s/c1d: {len(c1)} rows, median length {sorted(r['last'] for r in c1)[len(c1)//2]:.1f} s; rows with a first-mark dip: "
      f"{sum(1 for r in c1 if xs(r, 0)[0])}. Most never reach the 10 s ProbeRtt mark: not fitted.")
# The same in log space, for ratio and relative clauses: SD of ln(median of n) carried by the dip component
# e * (ln X - group mean), e the within-group elasticity; and per row (n = 1).
print("\n## relative (log) SD of a median-of-n statistic carried by the dip alone, late set; per-row = n 1")
late = [r for r in R if r["src"].split("/")[0] in LATE and "smoke" not in r["src"]]
for cell in ("c2-100", "c8-100"):
    for ykey, li, xi in (("w0", 0, 1), ("w1", 1, 1), ("io", 0, 0), ("mbps", 0, 0)):
        G = groups([r for r in late if r["cell"] == cell], lambda r: xs(r, li)[xi], lambda r: r.get(ykey))
        G = [[(math.log(x), math.log(y)) for x, y in v] for v in G if all(x > 0 and y > 0 for x, y in v)]
        if len(G) < 3: continue
        D = demean(G); e = slope(D)
        print(f"{cell} {ykey}: elasticity {e:+.3f}; " + ", ".join(f"n={n}: {100*stat_sd(D, e, n):.2f} %" for n in (1, 4, 6, 12)))
