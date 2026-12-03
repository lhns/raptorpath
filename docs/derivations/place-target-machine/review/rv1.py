"""Reviewer's re-read of plan 69 c8 rows. usage: python -I rv1.py <stage dir with ld.log> <dir holding diag-ld/>"""
import json, math, os, re, statistics as st, sys
stage, base = sys.argv[1], sys.argv[2]
LD, DIAG = os.path.join(stage, "ld.log"), os.path.join(base, "diag-ld")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
HDR = re.compile(r"^=== rep=(\d+) seed=(\d+) cell=(\S+) arm=(\S+) attempt=(\d+) .*? arm_env='([^']*)'")
rows = []
for ln in open(LD, encoding="utf-8", errors="replace"):
    m = HDR.match(ln)
    if m and m[3].startswith("c8"):
        rows.append({"rep": int(m[1]), "seed": m[2], "cell": m[3], "arm": m[4], "attempt": int(m[5]), "env": m[6]})
T_RE = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) ")
US = re.compile(r" n=\d+ us=(\d+) busy=")
DGQ = re.compile(r" dgq(\d+)\[hand=(\d+) tx=(\d+) full=(\d+) err=\d+ sp=(\d+)\]")
LEG = re.compile(r" p(\d+):infl=(\d+)/sinfl=\d+/bdp\S+ sout=(\d+) .*? pl=([\d.]+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*? qcwnd=(\d+) .*? wpl_us=(\d+) scw=(\d+) ")
HOFF_T = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+)")
HOFF_LEG = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=(\d+) dgq=(\d+) .*? L=([\d.]+)ms beta=([\w.-]+) hand_bind=([\w.-]+) spare_i=\S+ spare_bind=([\w.-]+) .*? starve=([\d.]+) .*? pend_max=(\d+)\]")
C8S = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) ro=(\d+) .*? p1:sp=(\d+) ro=(\d+) ")
QD = re.compile(r"QDISC cli(\d+): .*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt")
T = 0.15
def q(xs, p):
    xs = sorted(xs); 
    return xs[min(len(xs) - 1, max(0, int(p * (len(xs) - 1) + 0.5)))] if xs else float("nan")
def med(xs):
    xs = [x for x in xs if x is not None and x == x]
    return st.median(xs) if xs else float("nan")
def pslow(e0, e1, ref):
    d = (e1 - e0) / ref / T
    return 1 / (1 + math.exp(max(-700, min(700, d))))
out = {}
for r in rows:
    p = os.path.join(DIAG, f"{r['cell']}@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r['attempt']}-")
    if not os.path.exists(p + "c.log"): continue
    cli = [ANSI.sub("", x) for x in open(p + "c.log", encoding="utf-8", errors="replace").read().splitlines()]
    drv = open(p + "drv.out", encoding="utf-8", errors="replace").read()
    qd = {int(m[1]): (int(m[2]), int(m[3]), int(m[4])) for m in QD.finditer(ANSI.sub("", drv))}
    size = {i: qd[i][1] / qd[i][2] for i in qd}
    ticks, hoff, cur = [], [], None
    for ln in cli:
        m = T_RE.match(ln)
        if m:
            u = US.search(ln)
            cur = {"t": float(m[1]), "us": int(u[1]) if u else None, "dgq": {}, "leg": {}, "sp": None}
            for d in DGQ.finditer(ln): cur["dgq"][int(d[1])] = (int(d[2]), int(d[3]), int(d[4]))
            for g in LEG.finditer(ln):
                cur["leg"][int(g[1])] = dict(infl=int(g[2]), pl=float(g[4]), rtt=int(g[5]), wpl=int(g[8]) / 1e3, scw=int(g[9]))
            ticks.append(cur); continue
        m = C8S.match(ln)
        if m and cur is not None and cur["sp"] is None:
            cur["sp"] = (int(m[1]), int(m[3])); cur["ro"] = (int(m[2]), int(m[4])); continue
        m = HOFF_T.match(ln)
        if m:
            h = {"t": float(m[1]), "leg": {}}
            for g in HOFF_LEG.finditer(ln):
                h["leg"][int(g[1])] = dict(B50=int(g[2]), B95=int(g[3]), n=int(g[5]), dgq=int(g[6]), L=float(g[7]), beta=g[8], hb=g[9], sb=g[10], starve=float(g[11]), pend=int(g[12]))
            hoff.append(h)
    last = ticks[-1]["t"]
    ok = lambda t: 5.0 <= t["t"] <= last - 2.0 and len(t["leg"]) == 2 and len(t["dgq"]) == 2
    late = [t for t in ticks if ok(t)]
    a, b = late[0], late[-1]
    dt = b["t"] - a["t"]
    o = {}
    la = [t for t in late if t["sp"]]
    sa, sb = la[0], la[-1]
    dsp = [sb["sp"][i] - sa["sp"][i] for i in (0, 1)]
    dh = [sb["dgq"][i][0] - sa["dgq"][i][0] for i in (0, 1)]
    dtx = [sb["dgq"][i][1] - sa["dgq"][i][1] for i in (0, 1)]
    dro = [sb["ro"][i] - sa["ro"][i] for i in (0, 1)]
    o["src_share_late"] = dsp[1] / sum(dsp)
    o["src_share_whole"] = ticks[-1]["sp"][1] / sum(ticks[-1]["sp"]) if ticks[-1]["sp"] else None
    o["hand_share_late"] = dh[1] / sum(dh)
    o["nonsrc_share_late"] = (dh[1] - dsp[1]) / (sum(dh) - sum(dsp))
    for i in (0, 1):
        o[f"nonsrc_frac{i}"] = (dh[i] - dsp[i]) / dh[i]
        o[f"util_late{i}"] = dtx[i] / (sb["t"] - sa["t"]) * size[i] * 8 / (qd[i][0] * 1e6)
        o[f"retx_orig_per_src{i}"] = dro[i] / dsp[i]
    # per tick: shipped price split, proposed price split (Q = 0), B/x closure with the PREVIOUS tick's rate
    ps, pn, pole, nt, rat = [], [], [0, 0], 0, {0: [], 1: []}
    bx_now = {0: [], 1: []}
    xmin = {0: [], 1: []}
    allt = [t for t in ticks if len(t["leg"]) == 2 and len(t["dgq"]) == 2]
    for k in range(2, len(allt)):
        t, t1, t2 = allt[k], allt[k - 1], allt[k - 2]
        if not ok(t) or not t1["us"]: continue
        L = t["leg"]
        ref = min(L[0]["rtt"], L[1]["rtt"])
        if ref <= 0: continue
        e = [L[i]["infl"] / max(1, L[i]["scw"]) * L[i]["rtt"] + (0.5 + L[i]["pl"]) * L[i]["wpl"] for i in (0, 1)]
        ps.append(pslow(e[0], e[1], ref))
        nt += 1
        xh, B, bx = [], [], []
        full = t["dgq"][0][2] + t["dgq"][1][2]
        for i in (0, 1):
            x = (t1["dgq"][i][1] - t2["dgq"][i][1]) / (t1["us"] / 1e6)  # the previous tick's transmit rate, dgr/s
            xh.append(x); B.append(t["dgq"][i][0] - t["dgq"][i][1])
            xmin[i].append(x)
            if x <= 0 and B[i] > 0: pole[i] += 1
            bx.append(B[i] / x * 1e3 if x > 0 else float("inf"))
            w = L[i]["rtt"] - L[i]["wpl"]
            if full == 0 and w >= 20 and x > 0: rat[i].append(bx[i] / w)
            if full == 0: bx_now[i].append(bx[i])
        if full == 0:
            en = [bx[i] + (0.5 + L[i]["pl"]) * L[i]["wpl"] for i in (0, 1)]
            pn.append(pslow(en[0], en[1], ref))
    o["P_slow_shipped_med"] = med(ps); o["P_slow_shipped_mean"] = sum(ps) / len(ps)
    o["P_slow_new_med"] = med(pn); o["P_slow_new_mean"] = sum(pn) / len(pn) if pn else float("nan")
    o["P_slow_new_p05"] = q(pn, 0.05); o["P_slow_new_p95"] = q(pn, 0.95)
    for i in (0, 1):
        o[f"pole_ticks{i}"] = pole[i]; o[f"xhat_min{i}"] = min(xmin[i]) if xmin[i] else None
        o[f"xhat_p05_over_med{i}"] = q(xmin[i], 0.05) / med(xmin[i]) if xmin[i] else None
        o[f"ratio_p05_{i}"] = q(rat[i], 0.05); o[f"ratio_p50_{i}"] = q(rat[i], 0.5); o[f"ratio_p95_{i}"] = q(rat[i], 0.95); o[f"ratio_n{i}"] = len(rat[i])
        o[f"Bx_p05_{i}"] = q(bx_now[i], 0.05); o[f"Bx_p50_{i}"] = q(bx_now[i], 0.5); o[f"Bx_p95_{i}"] = q(bx_now[i], 0.95)
    o["n_ticks"] = nt
    hl = [h for h in hoff if 5.0 <= h["t"] <= last - 2.0 and len(h["leg"]) == 2]
    if hl:
        for i in (0, 1):
            o[f"hoffB50_{i}"] = med(h["leg"][i]["B50"] for h in hl); o[f"hoff_dgq_{i}"] = med(h["leg"][i]["dgq"] for h in hl)
            o[f"pend_max{i}"] = med(h["leg"][i]["pend"] for h in hl)
            o[f"starve{i}"] = med(h["leg"][i]["starve"] for h in hl)
            sbv = [float(h["leg"][i]["sb"]) for h in hl if h["leg"][i]["sb"] not in ("-", "nan", "NaN", "inf")]
            o[f"spare_bind{i}"] = med(sbv)
            o[f"turns{i}"] = med(h["leg"][i]["n"] for h in hl)
    out.setdefault(r["arm"], []).append(o)
keys = []
for v in out.values():
    for o in v:
        for k in o:
            if k not in keys: keys.append(k)
arms = list(out)
print("field | " + " | ".join(f"{a} n={len(out[a])}" for a in arms))
for k in keys:
    cells = []
    for a in arms:
        xs = [o[k] for o in out[a] if o.get(k) is not None and o[k] == o[k]]
        cells.append(f"{st.median(xs):.4g} [{min(xs):.4g}, {max(xs):.4g}]" if xs else "-")
    print(f"{k} | " + " | ".join(cells))
