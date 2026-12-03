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
MAIN = {"B", "BASE", "Bon", "Boff", "P2048"}
RATE_LIMITED = ("hoff69/69b/l/", "hoff69/69b/p/")   # BASEP binary with RWM_PERF_RATE_MBIT set (ld.log headers): not main
def in_late(r):
    return r["src"].split("/")[0] in LATE and not r["src"].startswith(RATE_LIMITED) and "smoke" not in r["src"]   # BASE binary or 70a's binary, empty arm_env (ld.log headers)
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

def stat_sd(D, b, n, k=4000, col=0):
    """SD of the median of n rows' dip component b * (X - group mean), X drawn from the pooled demeaned X."""
    xs_ = [p[col] * math.sqrt(len(v) / (len(v) - 1)) for v in D for p in v]; m = []
    for _ in range(k):
        s = sorted(b * random.choice(xs_) for _ in range(n)); m.append(s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)
    mu = sum(m) / k
    return math.sqrt(sum((z - mu) ** 2 for z in m) / (k - 1))

SETS = {"late (69a/69b/69c/70a)": in_late,
        "late, main arms only": lambda r: in_late(r) and r["arm"] in MAIN,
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
        a = sorted(r[f"w{i}"] / (1e3 * 8 / 3 * xs(r, i)[1] * DG / r[f"C{i}"]) for r in R if in_late(r) and r["cell"] == cell
                   and xs(r, i)[1] and r.get(f"w{i}") and r.get(f"C{i}"))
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
print("\n## relative (log) SD of a median-of-n statistic, late set; per-row = n 1. dip lo..hi = the dip component with the OLS"
      "\n## elasticity .. with the reverse-fit elasticity (capped at the total); total = all within-group (host) spread of ln Y")
late = [r for r in R if in_late(r)]
for cell in ("c2-100", "c8-100"):
    for ykey, li, xi in (("w0", 0, 1), ("w1", 1, 1), ("io", 0, 0), ("mbps", 0, 0)):
        G = groups([r for r in late if r["cell"] == cell], lambda r: xs(r, li)[xi], lambda r: r.get(ykey))
        G = [[(math.log(x), math.log(y)) for x, y in v] for v in G if all(x > 0 and y > 0 for x, y in v)]
        if len(G) < 3: continue
        D = demean(G); e = slope(D)
        sxy = sum(x * y for v in D for x, y in v); syy = sum(y * y for v in D for _, y in v)
        erev = syy / sxy if sxy else 0.0
        out = []
        for n in (1, 3, 4, 6, 12):
            tot = stat_sd(D, 1.0, n, col=1)
            lo = stat_sd(D, e, n); hi = min(stat_sd(D, erev, n), tot)
            out.append(f"n={n}: dip {100*lo:.2f}..{100*hi:.2f} %, total {100*tot:.2f} %")
        print(f"{cell} {ykey}: elasticity {e:+.3f} (reverse-fit {erev:+.3f}); " + "; ".join(out))

# Confounder check. The dip is a host poll-gap extreme, so it may stand in for host speed. Refit with the client
# runtime's tick lag (p50, min; drv.out [LAG]) and, on c8, leg 1's dip as co-regressors, on the same rows.
# Within-group OLS by normal equations; 95 % group bootstrap for the leg-0 dip coefficient. c3-25 is the negative
# control: leg 0's window never binds there, so a dip "effect" on c3 is the host, not the window.
def solve(A, b):
    n = len(b); M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c])); M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-300: return None
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]; M[r] = [a - f * bb for a, bb in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]

def mfit(G):
    D = []
    for v in G:
        k = len(v[0][0]); mx = [sum(x[j] for x, _ in v) / len(v) for j in range(k)]; my = sum(y for _, y in v) / len(v)
        D += [([x[j] - mx[j] for j in range(k)], y - my) for x, y in v]
    k = len(D[0][0])
    A = [[sum(x[i] * x[j] for x, _ in D) for j in range(k)] for i in range(k)]
    return solve(A, [sum(x[i] * y for x, y in D) for i in range(k)])

def feats(r, cell, ykey, full):
    x0 = xs(r, 0)[0]
    if x0 is None or r.get(ykey) is None or r.get("lag_p50") is None: return None
    f = [x0]
    if full:
        f += [r["lag_p50"], r["lag_min"]]
        if cell == "c8-100":
            x1 = xs(r, 1)[1]
            if x1 is None: return None
            f.append(x1)
    return f

print("\n## confounder check: leg-0 dip (X_first) coefficient alone and with host-lag (and c8 leg-1 dip) co-regressors, per 100 dgrams")
BREADTH = lambda r: r["src"].split("/")[0] not in LATE and "smoke" not in r["src"] and "rehearsal" not in r["src"]
for sname, sel in (("late", in_late), ("breadth", BREADTH)):
    for cell in ("c2-100", "c8-100", "c3-25"):
        for ykey in ("io", "mbps", "w0"):
            res = []
            for full in (False, True):
                g = defaultdict(list)
                for r in R:
                    if not sel(r) or r["cell"] != cell or feats(r, cell, ykey, True) is None: continue
                    g[(r["src"], r["cell"], r["store"], r["arm"], r["seed"])].append((feats(r, cell, ykey, full), r[ykey]))
                G = [v for v in g.values() if len(v) >= 2]
                if sum(len(v) for v in G) < 12: break
                b = mfit(G)
                bs = sorted((mfit([random.choice(G) for _ in G]) or [float("nan")])[0] for _ in range(1000))
                res.append((b, bs[25], bs[974], sum(len(v) for v in G), len(G)))
            if len(res) < 2: continue
            (b0, l0, h0, _, _), (b1, l1, h1, n1, g1) = res
            extra = f"; lag_p50 {b1[1]:+.3g} per us, lag_min {b1[2]:+.3g} per us" + (f", leg-1 dip {100*b1[3]:+.3g} per 100" if len(b1) > 3 else "")
            print(f"{sname} {cell} {ykey}: n {n1} groups {g1} | dip alone {100*b0[0]:+.3g} [{100*l0:+.3g}, {100*h0:+.3g}] | "
                  f"with co-regressors {100*b1[0]:+.3g} [{100*l1:+.3g}, {100*h1:+.3g}]{extra}")

# The quinn-bhat anchor (69b a/k B and Z, 70a P arms; smoke rows excluded by in_late).
A = [r for r in R if in_late(r) and r["cell"] == "c8-100" and r["src"].startswith(("hoff69/69b/a/", "hoff69/69b/k/", "s70/"))
     and r["arm"] in ("B", "Z", "P1024", "P1536", "P2048")]
print(f"\n## anchor: quinn-bhat's 69b/70a c8 rows: {len(A)}; w0 within 2 ms of qcwnd0/C0 on "
      f"{sum(abs(r['w0'] - 1e3 * r['q0'] / r['C0']) <= 2 for r in A)}")
