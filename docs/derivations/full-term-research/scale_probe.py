"""Research 29 (exploration, post hoc on the section 24 and 28 rows): which change to the hole wait closes the delay-scale miss?
From each uncapped row's [PRICE] medians (srtt, eps, w, x_src, mean_burst) and dcurve, the model's hole rate lam(r) is backed out of
d(r) - d_inf = T_h + expm1(-lam T_h) / lam on the dcurve grid (T_h = (SRTT + 1 ms)/(1 - eps)). Then three one-parameter variants are fitted per
(hint, run) on the paired measured Δd of the capped rows (r as sent; rows below the grid's first point dropped):
  M  hole-rate multiplier: lam' = m lam                       (more holes than failed windows / W)
  T  repair-time add-on:   T' = T_h + t                       (a hole waits longer than one round)
  O  overlap share:        lam' = lam / (1 + lam T_h)         (holes inside one round share the wait; can only lower d)
Prints the fitted parameter, rms, and the inputs (mean_burst per symbol, F at the uncapped rate, W) for each (hint, run).
usage: python -I scale_probe.py <section 24 dump> <section 28 dump> <docs/derivations/realtime-goodput-098 dir>"""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[3])
import read as R


def dwait(lam, T):
    return T + math.expm1(-lam * T) / lam if lam > 0 else 0.0


def lam_of(dd, T):
    """Invert dwait for lam (per ms) by bisection; dd in [0, T)."""
    if dd <= 0:
        return 0.0
    dd = min(dd, 0.999 * T)
    lo, hi = 1e-9, 1e3
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if dwait(mid, T) < dd else (lo, mid)
    return math.sqrt(lo * hi)


def row(p):
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    debt, pr, curve = None, {}, {}
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            debt = {k: float(m.group(1)) for k in ("emissions", "fired") for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m}
        elif "[PRICE]" in ln:
            t = R.T_RE.search(ln)
            if not (t and 2.0 <= float(t.group(1)) <= end):
                continue
            for k in ("srtt", "eps", "w", "x_src", "mean_burst", "F", "d_inf", "dlaw"):
                m = re.search(r" " + k + r"=([-0-9.e]+)", ln)
                if m:
                    pr.setdefault(k, []).append(float(m.group(1)))
            x = re.search(r" dcurve=(\S+)", ln)
            if x:
                for kv in x.group(1).split(","):
                    rr, dd = kv.split(":"); curve.setdefault(float(rr), []).append(float(dd))
    dsrc = b[1] - a[1]
    r = debt["fired"] / debt["emissions"] if debt and debt.get("emissions") else (b[2] - a[2]) / dsrc
    return {"r": r, "io": R.inorder_ms(diag, 2.0, end), "pr": {k: st.median(v) for k, v in pr.items()},
            "curve": {k: st.median(v) for k, v in sorted(curve.items())}}


def interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])


def main():
    groups = {}
    for d, pat, unc in ((sys.argv[1], r"rt_b(\d+)_(c\d+|cN)-(\d+)\.log$", "cN"), (sys.argv[2], r"au_b(\d+)_(a\d+|aN)-(\d+)\.log$", "aN")):
        rx = re.compile(pat)
        rows = {}
        for p in glob.glob(os.path.join(d, "*.log")):
            n = rx.search(os.path.basename(p))
            if n:
                rows[(int(n.group(1)), n.group(2), n.group(3))] = row(p)
        hint = "rt" if unc == "cN" else "au"
        for (run, arm, sd), v in rows.items():
            if arm == unc:
                continue
            un = rows.get((run, unc, sd))
            if not un or not un["curve"]:
                continue
            groups.setdefault((hint, run), []).append((v, un))
    for (hint, run), pairs in sorted(groups.items()):
        pts = []
        for v, un in pairs:
            p = un["pr"]; T = (p["srtt"] + 1.0) / (1 - p["eps"])
            xs = sorted(un["curve"]); d0 = p["d_inf"]
            lam = [lam_of(un["curve"][x] - d0, T) for x in xs]
            if v["r"] < xs[0]:
                continue
            pts.append((xs, lam, T, v["r"], un["r"], v["io"] - un["io"]))
        def err(kind, q):
            e = []
            for xs, lam, T, rc, ru, mea in pts:
                lc, lu = interp(xs, lam, rc), interp(xs, lam, ru)
                if kind == "M":
                    f = lambda l: dwait(q * l, T)
                elif kind == "T":
                    f = lambda l: dwait(l, T + q)
                elif kind == "O":
                    f = lambda l: dwait(l / (1 + l * T), T)
                else:
                    f = lambda l: dwait(l, T)
                e.append(f(lc) - f(lu) - mea)
            return math.sqrt(sum(x * x for x in e) / len(e)) if e else float("nan")
        base = err("0", 0)
        bm = min((err("M", m), m) for m in [x / 10 for x in range(5, 101)])
        bt = min((err("T", t), t) for t in [x / 2 for x in range(0, 81)])
        bo = err("O", 0)
        ins = [un["pr"] for _, un in pairs]
        mb = st.median([x["mean_burst"] for x in ins]); F = st.median([x["F"] for x in ins]); W = st.median([x["w"] for x in ins])
        print(f"{hint} run={run}: n={len(pts)} rms model {base:.2f} ms | M: m={bm[1]:.1f} rms {bm[0]:.2f} | T: t={bt[1]:.1f} ms rms {bt[0]:.2f} | O (overlap): rms {bo:.2f}"
              f" | inputs mean_burst/sym {mb:.2f} F(r_unc) {F:.4g} W {W:.0f}")


if __name__ == "__main__":
    main()
