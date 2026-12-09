"""Research 20 (post hoc): the P arm's own [PRICE] gauges per cell, medians over t >= 2 s (then over seeds).
usage: python -I price_gauges.py <dump dir>"""
import glob, os, re, statistics as st, sys
K = ("r_law", "r_u", "r_eff", "bind_law", "bind_price", "F", "eps", "sig2", "mean_burst", "warm", "d_inf", "D", "w", "x_src", "pi_sd")
by = {}
for p in sorted(glob.glob(os.path.join(sys.argv[1], "*_P-*.log"))):
    cell = os.path.basename(p).split("_P-")[0]
    rows = []
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[PRICE]" in ln:
            t = re.search(r"t=([0-9.]+)s", ln)
            if t and float(t.group(1)) >= 2.0:
                rows.append({k: float(m.group(1)) for k in K for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m})
    by.setdefault(cell, []).append({k: st.median([r[k] for r in rows if k in r]) for k in K if any(k in r for r in rows)})
for cell, seeds in by.items():
    print(cell, " ".join(f"{k}={st.median([s[k] for s in seeds if k in s]):.4g}" for k in K if any(k in s for s in seeds)))
