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
import sys, os, json, random, math
from collections import defaultdict
random.seed(1)
R = [json.loads(l) for l in open(sys.argv[1])]
LATE = ("hoff69", "bbrrs69c", "s70")
MAIN = {"B", "BASE", "Bon", "Boff", "P2048"}         # BASE binary or 70a's binary, empty arm_env (ld.log headers)
RATE_LIMITED = ("hoff69/69b/l/", "hoff69/69b/p/")   # BASEP binary with RWM_PERF_RATE_MBIT set (ld.log headers): not main
REALTIME = ("hoff69/69b/rt/", "bbrrs69c/69c1/d/")   # hint=realtime, 100 MB rows of ~11 s: one ProbeRtt mark at most, read
                                                    # before the row's steady window; out of the fits (counted below)
AUTO = ("hoff69/69b/a/",)                           # hint=auto; every other late stage is hint=bulk (ld.log headers)
def hint(r):
    return "realtime" if r["src"].startswith(REALTIME) else "auto" if r["src"].startswith(AUTO) else "bulk"
def in_late(r):
    return (r["src"].split("/")[0] in LATE and not r["src"].startswith(RATE_LIMITED) and "smoke" not in r["src"]
            and hint(r) != "realtime")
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
        "late, Bulk only": lambda r: in_late(r) and hint(r) == "bulk",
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
      "\n## elasticity .. with the reverse-fit elasticity (capped at the total); total = all within-group (host) spread of ln Y."
      "\n## For io and mbps the lower bound is 0: their slopes are associations, not attributed to the dip (section 3.3)")
late = [r for r in R if in_late(r)]
for cell, hset in (("c2-100", ("bulk", "auto")), ("c8-100", ("bulk", "auto")), ("c2-100", ("bulk",)), ("c8-100", ("bulk",)), ("c2-100", ("auto",)), ("c8-100", ("auto",))):
  print(f"# {cell}, hints {'+'.join(hset)}")
  for ykey, li, xi in (("w0", 0, 1), ("w1", 1, 1), ("io", 0, 0), ("mbps", 0, 0)):
        G = groups([r for r in late if r["cell"] == cell and hint(r) in hset], lambda r: xs(r, li)[xi], lambda r: r.get(ykey))
        G = [[(math.log(x), math.log(y)) for x, y in v] for v in G if all(x > 0 and y > 0 for x, y in v)]
        if len(G) < 3: continue
        D = demean(G); e = slope(D)
        sxy = sum(x * y for v in D for x, y in v); syy = sum(y * y for v in D for _, y in v)
        erev = syy / sxy if sxy else 0.0
        out = []
        for n in (1, 3, 4, 6, 12):
            tot = stat_sd(D, 1.0, n, col=1)
            lo = 0.0 if ykey in ("io", "mbps") else stat_sd(D, e, n); hi = min(stat_sd(D, erev, n), tot)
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

# ---------------------------------------------------------------- review additions (Fable review, 2026-12-03)
def theil_sen(G):
    ps = sorted((y2 - y1) / (x2 - x1) for v in G for i, (x1, y1) in enumerate(v) for (x2, y2) in v[i + 1:] if x2 != x1)
    return ps[len(ps) // 2] if ps else float("nan")
def bound0(r):
    return r.get("w0") is not None and r.get("q0") and r.get("C0") and abs(r["w0"] - 1e3 * r["q0"] / r["C0"]) <= max(2, 0.05 * r["w0"])
def med_(a):
    a = sorted(a); return a[len(a) // 2]

print("\n## hint mix of the late stock-quinn rows (ld.log headers); realtime rows are out of the fits")
for cell in ("c2-100", "c8-100"):
    base = [r for r in R if r["src"].split("/")[0] in LATE and not r["src"].startswith(RATE_LIMITED) and "smoke" not in r["src"] and r["cell"] == cell]
    for h in ("bulk", "auto", "realtime"):
        hr = [r for r in base if hint(r) == h]
        if hr: print(f"{cell} {h}: {len(hr)} rows, length median {med_([r['last'] for r in hr]):.1f} s, with a first-mark dip {sum(1 for r in hr if xs(r, 0)[0])}, "
                     f"store at cap median {med_([r['occbind'] for r in hr]):.2f} of ticks (min {min(r['occbind'] for r in hr):.2f}, max {max(r['occbind'] for r in hr):.2f})")

print("\n## F1 slope, selection-free and robust (late set; ms per 100 datagrams; F1 = 20)")
for cell in ("c8-100", "c2-100"):
    cr = [r for r in R if in_late(r) and r["cell"] == cell]
    for tag, rows in (("all", cr), ("X_bar < 1000", [r for r in cr if (xs(r, 0)[1] or 0) < 1000]), ("window-bound (supporting only)", [r for r in cr if bound0(r)])):
        G = groups(rows, lambda r: xs(r, 0)[1], lambda r: r.get("w0"))
        f = fit(G, nb=1000, npm=200)
        print(f"{cell} w0 on X_bar, {tag}: n {f['n']} groups {f['g']} | OLS {100*f['b']:+.1f} [{100*f['lo']:+.1f}, {100*f['hi']:+.1f}] R2 {f['r2']:.2f} | "
              f"within-group Theil-Sen {100*theil_sen(G):+.1f}")
    G = groups(cr, lambda r: xs(r, 0)[1], lambda r: r["q0"] / 1254 if r.get("q0") else None)
    f = fit(G, nb=1000, npm=200)
    print(f"{cell} median qcwnd0 [dgrams] on X_bar (F1: 2): {f['b']:+.3f} [{f['lo']:+.3f}, {f['hi']:+.3f}] R2 {f['r2']:.2f}")
    G = groups(cr, lambda r: xs(r, 0)[1], lambda r: r.get("w0")); D = demean(G)
    sxx = sum(x * x for v in D for x, _ in v)
    keyed = []
    for r in cr:
        x = xs(r, 0)[1]
        if x is None or r.get("w0") is None: continue
        k = (r["src"], r["cell"], r["store"], r["arm"], r["seed"])
        v = [xs(q, 0)[1] for q in cr if (q["src"], q["cell"], q["store"], q["arm"], q["seed"]) == k and xs(q, 0)[1] is not None]
        if len(v) < 2: continue
        keyed.append(((x - sum(v) / len(v)) ** 2 / sxx, r, x))
    keyed.sort(key=lambda z: -z[0])
    for lev, r, x in keyed[:2]:
        print(f"   leverage {lev:.2f}: {r['src'].split('.tgz')[0]} {r['arm']} s{r['seed']} r{r['rep']}: X_bar {x:.0f}, w0 {r['w0']} ms, F1 (8/3 D/C) {1e3*8/3*x*DG/r['C0']:.0f} ms, "
              f"store cap {r['cap']} x 1254 B / C0 = {1e3*r['cap']*1254/r['C0']:.0f} ms")
    rows = sorted((r for r in cr if xs(r, 0)[1] and r.get("w0") and r.get("C0")), key=lambda r: xs(r, 0)[1]); n = len(rows)
    for a, b in ((0, n // 3), (n // 3, 2 * n // 3), (2 * n // 3, n)):
        seg = rows[a:b]
        print(f"   tercile X_bar {xs(seg[0], 0)[1]:.0f}-{xs(seg[-1], 0)[1]:.0f}: w0 / (8/3 D_bar / C) median {med_([r['w0'] / (1e3*8/3*xs(r, 0)[1]*DG/r['C0']) for r in seg]):.2f}")

print("\n## hypothesis: the store cap bounds a one-leg queue, w <= cap * 1254 B / C (not established); c2 rows by store cap, every session")
for cap in sorted(set(r["cap"] for r in R if r["cell"] == "c2-100" and r.get("cap"))):
    cr = [r for r in R if r["cell"] == "c2-100" and r.get("cap") == cap and r.get("w0") and r.get("C0") and r["last"] > 20 and "smoke" not in r["src"]]
    if len(cr) < 3: continue
    srcs = sorted(set(r["src"].split("/")[0] for r in cr))
    print(f"cap {cap}: {len(cr)} rows ({', '.join(srcs)}); cap*1254/C0 {1e3*cap*1254/cr[0]['C0']:.0f} ms; w0 min {min(r['w0'] for r in cr)} median {med_([r['w0'] for r in cr])} max {max(r['w0'] for r in cr)}")
c8 = [r for r in R if in_late(r) and r["cell"] == "c8-100" and r.get("C0")]
print(f"c8 late: max w0 / (cap * 1254 / C0) = {max(r['w0'] / (1e3*r['cap']*1254/r['C0']) for r in c8):.2f}")

print("\n## c8 in-order and goodput: robustness of the association (late set)")
c8 = [r for r in R if in_late(r) and r["cell"] == "c8-100"]
for y in ("io", "mbps"):
    for tag, rows in (("all", c8), ("X_first < 1000", [r for r in c8 if (xs(r, 0)[0] or 0) < 1000])):
        G = groups(rows, lambda r: xs(r, 0)[0], lambda r: r.get(y)); f = fit(G, nb=1000, npm=1000)
        print(f"c8 {y} on X_first, {tag}: n {f['n']} | OLS {100*f['b']:+.3g} [{100*f['lo']:+.3g}, {100*f['hi']:+.3g}] R2 {f['r2']:.2f} | Theil-Sen {100*theil_sen(G):+.3g} | rho {f['rho']:+.2f} perm p {f['p']:.3f}")
print(f"c8 rows with X_first >= 1000: {sum(1 for r in c8 if (xs(r, 0)[0] or 0) >= 1000)}")
c2 = [r for r in R if in_late(r) and r["cell"] == "c2-100"]
for xi, xn in ((0, "X_first"), (1, "X_bar")):
    G = groups(c2, lambda r: xs(r, 0)[xi], lambda r: r.get("mbps")); f = fit(G, nb=1000, npm=1000)
    print(f"c2 mbps on {xn}: n {f['n']} | OLS {100*f['b']:+.3g} [{100*f['lo']:+.3g}, {100*f['hi']:+.3g}] per 100 dgrams R2 {f['r2']:.2f} | rho {f['rho']:+.2f} perm p {f['p']:.3f} | "
          f"within-group SD of X {f['sX']:.0f}: upper end x SD = {f['hi']*f['sX']:.3f} Mbit/s")

print("\n## c3-25 control and c8 breadth replication (log-log, within-group)")
def loglog(rows, y):
    G = groups(rows, lambda r: xs(r, 0)[0], lambda r: r.get(y))
    G = [[(math.log(x), math.log(yy)) for x, yy in v] for v in G if all(x > 0 and yy > 0 for x, yy in v)]
    D = demean(G); P = [p for v in D for p in v]
    return len(P), len(G), slope(D), spearman(P), math.sqrt(sum(x * x for x, _ in P) / len(P))
BR = [r for r in R if r["src"].split("/")[0] not in LATE and "smoke" not in r["src"] and "rehearsal" not in r["src"]]
c3 = [r for r in BR if r["cell"] == "c3-25"]
print(f"c3-25: {len(c3)} rows, sessions {sorted(set(r['src'].split('/')[0] for r in c3))}, store caps {sorted(set(r['cap'] for r in c3))}, legs {sorted(set(r['np'] for r in c3))}")
for nm, rows in (("c3-25", c3), ("c8 late", c8), ("c8 breadth, cap 4096, rows > 20 s", [r for r in BR if r["cell"] == "c8-100" and r.get("cap") == 4096 and r["last"] > 20])):
    for y in ("io", "mbps"):
        n, g, e, rho, sx = loglog(rows, y)
        print(f"  {nm} {y}: n {n} groups {g} | log-log slope {e:+.3f} | Spearman {rho:+.2f} | SD ln X {sx:.2f}")

print("\n## facts behind section 1 (late set)")
for cell in ("c2-100", "c8-100"):
    cr = [r for r in R if in_late(r) and r["cell"] == cell]
    ch = [r for r in cr if len(r["marks0"]) >= 2]
    print(f"{cell}: rows with >= 2 marks {len(ch)}; dip rises over the row on {sum(r['marks0'][-1][1] > r['marks0'][0][1] for r in ch)}, falls on {sum(r['marks0'][-1][1] < r['marks0'][0][1] for r in ch)}")
    for i in (0, 1):
        a = sorted(xs(r, i)[1] for r in cr if xs(r, i)[1])
        if a: print(f"   leg {i} X_bar range {a[0]:.0f}-{a[-1]:.0f} datagrams, median {a[len(a)//2]:.0f} (n {len(a)})")
    lr = sorted(r["io"] / (1e3 * r["occ"] / r["srate"]) for r in cr if r.get("srate") and r.get("occ"))
    print(f"   Little: io / (occ / srate) median {lr[len(lr)//2]:.2f} (n {len(lr)})")
A = [r for r in R if in_late(r) and r["cell"] == "c8-100" and r["src"].startswith(("hoff69/69b/a/", "hoff69/69b/k/", "s70/"))
     and r["arm"] in ("B", "Z", "P1024", "P1536", "P2048")]
bm = sorted(xs(r, 0)[1] for r in A if xs(r, 0)[1])
pm = sorted(sum(v for _, v in r["marks0"]) / len(r["marks0"]) for r in A if r["marks0"])
md = sorted(v / DG for r in A for _, v in r["marks0"])
print(f"anchor rows {len(A)}: per-mark b_hat*m_hat {md[0]:.0f}-{md[-1]:.0f} datagrams; per-row X_bar {bm[0]:.0f}-{bm[-1]:.0f}")
if len(sys.argv) > 2:   # P69ROW check: python -I analyze.py rows.jsonl <docs/l1-raw>
    import glob
    P = {}
    for f in glob.glob(os.path.join(sys.argv[2], "hoff69", "69b", "*", "ld.log")):
        sub = os.path.basename(os.path.dirname(f))
        for x in open(f, encoding="utf-8", errors="replace"):
            if x.startswith("P69ROW "):
                j = json.loads(x[7:]); P[(sub, j["cell"], j["arm"], str(j["seed"]), j["rep"])] = j
    gaps = []
    for r in R:
        if r["src"].startswith("hoff69/69b/"):
            j = P.get((r["src"].split("/")[2], r["cell"], r["arm"], r["seed"], r["rep"]))
            if j and j.get("inorder_mean") and j.get("mbps"):
                gaps.append(max(abs(r["io"] - j["inorder_mean"]) / j["inorder_mean"], abs(r["mbps"] - j["mbps"]) / j["mbps"]))
    print(f"P69ROW: {len(gaps)} matched 69b rows; worst relative gap of io and mbps {max(gaps):.1e}")
