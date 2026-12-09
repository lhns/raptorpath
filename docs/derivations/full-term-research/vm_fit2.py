"""Step 2 (a), second pass: (1) the hole wait with -expm1 (the frozen scorer's (1 - exp(-x))/lam cancels when 1 - P_fec
is one ulp: ka sim-constants rN read 47.16 ms against d_inf 36.32); (2) sigma^2 = 2.90 g^alpha over alpha 0..3 against the
PAIRED delay (each capped arm minus its group's uncapped arm), with a bootstrap over the six groups; (3) r*(delta) swept
over delta (0.01..100), the global argmax of U(r) = log(1/(1 + D r)) - delta log d(r) on [0, 0.6] and the first-crossing scan.
usage: python vm_fit2.py <run dir> <tools/l1>"""
import math, random, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import s_vm_knee as sk

def d_of(r, inp, eps, s2):
    th = (inp["srtt"] + 1.0) / (1 - eps)
    lam = (1 - sk.pfec(r, inp["W"], eps, s2)) * inp["x_src"] / inp["W"] / 1e3
    if lam <= 0:
        return inp["d_inf"]
    x = lam * th
    return inp["d_inf"] + th + math.expm1(-x) / lam

def groups(stage):
    by = {}
    for ln in open(f"{sys.argv[1]}/{stage}/score.txt", errors="replace"):
        if ln.startswith("KNROW") and "status=VALID" in ln:
            arm = re.search(r"arm=(\S+)", ln).group(1); g = re.search(r" (s\d+) ", ln).group(1)
            d = dict(re.findall(r"(\w+)=([0-9.]+)", ln))
            by.setdefault(g, {})[arm] = {k: float(v) for k, v in d.items()}
    return by

def inputs(rows):
    m = lambda k: st.median([r[k] for r in rows])
    return {"d_inf": m("inorder_ms"), "W": m("W"), "srtt": m("srtt_ms"), "x_src": m("x_src")}, m("loss"), m("gso")

def sse(by, gs, alpha):
    unc = [by[g]["rN"] for g in gs]; inp, eps, gso = inputs(unc); s2 = 2.90 * gso ** alpha
    caps = sorted({a for g in gs for a in by[g] if a != "rN"})
    errs = []
    for a in caps:
        dd = st.median([by[g][a]["inorder_ms"] - by[g]["rN"]["inorder_ms"] for g in gs if a in by[g]])
        r = st.median([by[g][a]["r"] for g in gs if a in by[g]])
        errs.append(d_of(r, inp, eps, s2) - inp["d_inf"] - dd)
    return math.sqrt(sum(e * e for e in errs) / len(errs)), errs

ALPHAS = [i / 4 for i in range(0, 13)]
def fit(stage, D):
    by = groups(stage); gs = sorted(by)
    print(f"== {stage}: paired fit, alpha 0..3")
    for a in ALPHAS:
        rms, errs = sse(by, gs, a)
        print(f"   alpha={a:4.2f} rms={rms:5.2f} errs=" + " ".join(f"{e:+.1f}" for e in errs))
    random.seed(1); best = []
    for _ in range(400):
        bs = [random.choice(gs) for _ in gs]
        best.append(min(ALPHAS, key=lambda a: sse(by, bs, a)[0]))
    best.sort()
    print(f"   bootstrap best alpha over groups (400 draws): median {st.median(best)}, 10-90 % [{best[40]}, {best[360]}], share at the grid edges 0 / 3: {best.count(0.0)/400:.2f} / {best.count(3.0)/400:.2f}")
    return by

def sweep(stage, D, alphas=(0, 1, 2)):
    by = groups(stage); inp, eps, gso = inputs([by[g]["rN"] for g in by])
    print(f"== {stage}: r*(delta), global argmax of U on [0, 0.6] (step 0.001) | first-crossing scan")
    for a in alphas:
        s2 = 2.90 * gso ** a; line = []
        for dl in (0.01, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2, 5, 16, 50, 100):
            U = lambda r: -math.log(1 + D * r) - dl * math.log(d_of(r, inp, eps, s2))
            rg = max((i / 1000 for i in range(0, 601)), key=U)
            line.append(f"{dl}:{rg:.3f}|{sk.derived_rate(inp, D, dl, eps, s2)}")
        print(f"   alpha={a} sig2={s2:.2f}: " + " ".join(line))

if __name__ == "__main__":
    fit("kr", 1.05); fit("ka", 1.02)
    sweep("kr", 1.05); sweep("ka", 1.02)
