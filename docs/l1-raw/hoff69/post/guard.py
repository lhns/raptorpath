#!/usr/bin/env python3
"""Independent recompute of a plan-41d guard stage (G1 / G2) from the raw ledger and the per-row logs.
usage: guard.py <stage dir> <test arm name in ledger (CAND)> <kind: g1|g2>
Does not import the harness."""
import bisect
import json
import math
import os
import random
import re
import statistics
import sys

stage, kind = sys.argv[1], sys.argv[2]
LD = os.path.join(stage, "ld.log")
DIAG = os.path.join(stage, "diag-ld")
LONG = ("c2-100", "c8-100")
CELLS = ("c1s-400", "c1d-400", "c2-100", "c8-100")
EXPECT_SHA = {"BASE": "dd0655d1a871e1c6", "CAND": "cae42aff33f376d2"}

hdr_re = re.compile(r"^=== rep=(\d+) seed=(\d+) cell=(\S+) arm=(\S+) attempt=(\d+) .*? bytes=(\d+) arm_env='([^']*)' bin=(\S+) sha=(\S+)")
rows = []
cur = None
for ln in open(LD, encoding="utf-8", errors="replace"):
    m = hdr_re.match(ln)
    if m:
        cur = {"rep": int(m[1]), "seed": m[2], "cell": m[3], "arm": m[4], "attempt": int(m[5]), "bytes": int(m[6]), "env": m[7], "bin": m[8], "sha": m[9]}
        rows.append(cur)
        continue
    if cur is None:
        continue
    s = ln.strip()
    if s.startswith('{"bytes"') and '"summary":true' in s:
        cur["sum"] = json.loads(s)
    elif s.startswith("CPU:"):
        m = re.search(r"CPUSRV=([\d.]+)s CPUCLI=([\d.]+)s", s)
        cur["cpu_srv"], cur["cpu_cli"] = float(m[1]), float(m[2])
    elif s.startswith("COTENANT"):
        cur["cot"] = s
    elif s.startswith("IOPRESSURE"):
        cur["io"] = s
    elif s.startswith("RUNTIME"):
        cur["rt"] = s
    elif s.startswith("P38ROW"):
        cur["p38"] = json.loads(s[len("P38ROW "):])

print(f"rows parsed: {len(rows)}; attempts>1: {sum(1 for r in rows if r['attempt'] > 1)}")


def readlog(r, suf):
    p = os.path.join(DIAG, f"{r['cell']}@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r['attempt']}-{suf}")
    if not os.path.exists(p):
        return None
    return open(p, encoding="utf-8", errors="replace").read().splitlines()


def inorder_mean(cli):
    T, SRC, ACK = [], [], []
    for ln in cli:
        if not ln.startswith("[DIAG]"):
            continue
        mt = re.search(r" t=([\d.]+)s", ln)
        mc = re.search(r" cum=(\d+)/(\d+)/(\d+)", ln)
        if not (mt and mc):
            continue
        T.append(float(mt[1])); SRC.append(int(mc[1])); ACK.append(int(mc[3]))
    out = []
    for t, a in zip(T, ACK):
        if a <= 0:
            continue
        i = bisect.bisect_left(SRC, a)
        if i == 0:
            ts = T[0]
        elif i >= len(SRC):
            continue
        else:
            s0, s1 = SRC[i - 1], SRC[i]
            ts = T[i - 1] + (T[i] - T[i - 1]) * ((a - s0) / (s1 - s0) if s1 > s0 else 0)
        out.append(t - ts)
    return (sum(out) / len(out) if out else None), (T[-1] if T else 0.0)


def lagE(lines, side):
    best = None
    for ln in lines:
        if "[LAG] phase=xfer" in ln and f"side={side}" in ln and "[LAG] io" not in ln:
            m9, mn = re.search(r"p99_us=(\d+)", ln), re.search(r"min_us=(\d+)", ln)
            if m9 and mn:
                if side == "client" and "run=1" not in ln:
                    continue
                best = float(m9[1]) - float(mn[1])
                if side == "client":
                    return best
    return best      # server: the last obj line with data


problems = []
for r in rows:
    c, s, d = readlog(r, "c.log"), readlog(r, "s.log"), readlog(r, "drv.out")
    if c is None or s is None:
        problems.append(("NOLOG", r["cell"], r["arm"], r["seed"], r["rep"]))
        continue
    r["raw_mbps"] = r["sum"]["mean_mbps"] if "sum" in r else None
    r["dnf"] = r["sum"].get("dnf") if "sum" in r else None
    gb = r["bytes"] / 1e9
    r["raw_cpu_cli_gb"], r["raw_cpu_srv_gb"] = r["cpu_cli"] / gb, r["cpu_srv"] / gb
    r["raw_inorder"], r["last_t"] = inorder_mean(c)
    r["raw_lag_cli"], r["raw_lag_srv"] = lagE(c, "client"), lagE(s, "server")
    for side, L in (("cli", c), ("srv", s)):
        r[f"brs_{side}"] = any("burst-robust BBR" in x for x in L)
        r[f"stock_{side}"] = any("quinn congestion controller: BBR" in x for x in L)
        r[f"gateon_{side}"] = sum(1 for x in L if x.startswith("[HOFF]") and " gate=on" in x)
        r[f"hoff_{side}"] = sum(1 for x in L if x.startswith("[HOFF]"))
        r[f"gateoff_{side}"] = sum(1 for x in L if x.startswith("[HOFF]") and " gate=on" not in x)
        r[f"anygateon_{side}"] = sum(1 for x in L if "gate=on" in x)
        r[f"qcc_{side}"] = sum(1 for x in L if x.startswith("[QCC]"))
        g = [x for x in L if "[GATES]" in x]
        mm = re.search(r"RWM_HOFF_GATE=(\S+)", g[0]) if g else None
        r[f"gates_hoff_{side}"] = mm[1] if mm else None
        mm = re.search(r"RWM_DIAG=(\S+)", g[0]) if g else None
        r[f"gates_diag_{side}"] = mm[1] if mm else None
    # fs_over and hand_bind per HOFF line on the client
    fso, hb = 0, []
    for x in c:
        if x.startswith("[HOFF]"):
            for m in re.finditer(r" fs_over=(\d+)", x):
                fso += int(m[1])
            for m in re.finditer(r" hand_bind=([\d.]+)", x):
                hb.append(float(m[1]))
    r["fs_over_sum"], r["hand_bind_mean"], r["hand_bind_pos"] = fso, (sum(hb) / len(hb) if hb else None), sum(1 for v in hb if v > 0)
    p = r["p38"]
    # compare raw against the P38ROW values the scorer consumed
    def close(a, b, tol=1e-6):
        return a is not None and b is not None and abs(a - b) <= tol * max(1.0, abs(b))
    if not close(r["raw_mbps"], p["mbps"]): problems.append(("MBPS", r["cell"], r["arm"], r["seed"], r["rep"], r["raw_mbps"], p["mbps"]))
    if not close(r["cpu_cli"], p["cpu_cli"]) or not close(r["cpu_srv"], p["cpu_srv"]): problems.append(("CPU", r["cell"], r["arm"], r["seed"], r["rep"]))
    if not close(r["raw_lag_cli"], p["cli_lag_E"]): problems.append(("LAGC", r["cell"], r["arm"], r["seed"], r["rep"], r["raw_lag_cli"], p["cli_lag_E"]))
    if not close(r["raw_lag_srv"], p["srv_lag_E"]): problems.append(("LAGS", r["cell"], r["arm"], r["seed"], r["rep"], r["raw_lag_srv"], p["srv_lag_E"]))
    if r["cell"] in LONG and not close(r["raw_inorder"] * 1000, p.get("inorder_mean"), 1e-6): problems.append(("INORDER", r["cell"], r["arm"], r["seed"], r["rep"], r["raw_inorder"], p.get("inorder_mean")))
    if p["status"] != "LIVE": problems.append(("STATUS", r["cell"], r["arm"], r["seed"], r["rep"], p["status"]))
    if not r["sha"] == EXPECT_SHA[r["arm"]] or not p["bin_sha"].startswith(EXPECT_SHA[r["arm"]]): problems.append(("SHA", r["cell"], r["arm"], r["seed"], r["rep"], r["sha"]))
    if r["dnf"]: problems.append(("DNF", r["cell"], r["arm"], r["seed"], r["rep"]))
    # witnesses
    want_env = {"g1": {"BASE": "", "CAND": "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1"}, "g2": {"BASE": "", "CAND": ""}}[kind][r["arm"]]
    if r["env"] != want_env: problems.append(("ENV", r["cell"], r["arm"], r["seed"], r["rep"], r["env"]))
    isG = kind == "g1" and r["arm"] == "CAND"
    if isG:
        if not (r["brs_cli"] and r["brs_srv"]) or r["stock_cli"] or r["stock_srv"]: problems.append(("CC-G", r["cell"], r["seed"], r["rep"], r["brs_cli"], r["brs_srv"], r["stock_cli"], r["stock_srv"]))
        if r["gateon_cli"] == 0 or r["gateoff_cli"] > 0: problems.append(("GATE-G-cli", r["cell"], r["seed"], r["rep"], r["gateon_cli"], r["gateoff_cli"]))
        if r["gateon_srv"] == 0 or r["gateoff_srv"] > 0: problems.append(("GATE-G-srv", r["cell"], r["seed"], r["rep"], r["gateon_srv"], r["gateoff_srv"]))
        if r["fs_over_sum"] > 0: problems.append(("FS_OVER", r["cell"], r["seed"], r["rep"], r["fs_over_sum"]))
        if r["cell"] in LONG and not (r["hand_bind_mean"] and r["hand_bind_mean"] > 0): problems.append(("INERT", r["cell"], r["seed"], r["rep"], r["hand_bind_mean"]))
        if r["gates_hoff_cli"] != "1": problems.append(("GATESECHO-G", r["cell"], r["seed"], r["rep"], r["gates_hoff_cli"], r["gates_hoff_srv"]))
    else:
        if not (r["stock_cli"] and r["stock_srv"]) or r["brs_cli"] or r["brs_srv"]: problems.append(("CC-off", r["cell"], r["arm"], r["seed"], r["rep"]))
        if r["anygateon_cli"] or r["anygateon_srv"]: problems.append(("GATEON-off", r["cell"], r["arm"], r["seed"], r["rep"], r["anygateon_cli"], r["anygateon_srv"]))
        if kind == "g2" and r["arm"] == "CAND" and (r["qcc_cli"] or r["qcc_srv"]): problems.append(("QCC-on-Z", r["cell"], r["seed"], r["rep"], r["qcc_cli"], r["qcc_srv"]))
        if r["arm"] == "CAND" and r["gates_hoff_cli"] not in ("0", "unset"): problems.append(("GATESECHO-Z", r["cell"], r["seed"], r["rep"], r["gates_hoff_cli"]))
    if r["gates_diag_cli"] != "1" or r["gates_diag_srv"] != "1": problems.append(("DIAG-echo", r["cell"], r["arm"], r["seed"], r["rep"], r["gates_diag_cli"], r["gates_diag_srv"]))
    if "before=0 after=0" not in r["cot"]: problems.append(("COTENANT", r["cell"], r["arm"], r["seed"], r["rep"], r["cot"][-60:]))
    m = re.search(r"full_avg10_before=([\d.]+) full_avg10_after=([\d.]+)", r["io"])
    r["io_max"] = max(float(m[1]), float(m[2]))
    if r["cell"] in LONG and r["last_t"] < 30: problems.append(("SHORT", r["cell"], r["arm"], r["seed"], r["rep"], r["last_t"]))
    nulls = [k for k in ("mbps", "cpu_cli", "cpu_srv", "cli_lag_E", "srv_lag_E") + (("inorder_mean",) if r["cell"] in LONG else ()) if p.get(k) is None]
    if nulls: problems.append(("NULL", r["cell"], r["arm"], r["seed"], r["rep"], nulls))

print("PROBLEMS:", len(problems))
for p in problems:
    print("  ", p)
print("io full_avg10 max over rows:", max(r["io_max"] for r in rows), " rows with io>0:", sum(1 for r in rows if r["io_max"] > 0))
print("witness summary (test arm): hoff lines cli min/max", min(r["hoff_cli"] for r in rows if r["arm"] == "CAND"), max(r["hoff_cli"] for r in rows if r["arm"] == "CAND"),
      "; BASE hoff lines max", max(r["hoff_cli"] + r["hoff_srv"] for r in rows if r["arm"] == "BASE"),
      "; GATES RWM_HOFF_GATE echo on CAND cli:", sorted({str(r["gates_hoff_cli"]) for r in rows if r["arm"] == "CAND"}), "BASE cli:", sorted({str(r["gates_hoff_cli"]) for r in rows if r["arm"] == "BASE"}))
if kind == "g1":
    for cell in CELLS:
        g = [r for r in rows if r["arm"] == "CAND" and r["cell"] == cell]
        print(f"  G {cell}: hand_bind row-mean min {min(r['hand_bind_mean'] for r in g):.4f} med {statistics.median(r['hand_bind_mean'] for r in g):.4f}; fs_over sum {sum(r['fs_over_sum'] for r in g)}; hoff lines/row {min(r['hoff_cli'] for r in g)}-{max(r['hoff_cli'] for r in g)}")

# ── values, medians ──
DEFS = [("goodput", "raw_mbps", -1), ("cpu_cli/GB", "raw_cpu_cli_gb", 1), ("cpu_srv/GB", "raw_cpu_srv_gb", 1), ("lag_E_cli", "raw_lag_cli", 1), ("lag_E_srv", "raw_lag_srv", 1)]
def defs(cell):
    return DEFS + ([("inorder_delay_mean", "raw_inorder", 1)] if cell in LONG else [])

print("\nMEDIANS (raw recompute): cell clause BASE CAND ratio  x(worse-signed)")
for cell in CELLS:
    for n, k, sg in defs(cell):
        b = statistics.median(r[k] for r in rows if r["cell"] == cell and r["arm"] == "BASE")
        c = statistics.median(r[k] for r in rows if r["cell"] == cell and r["arm"] == "CAND")
        print(f"  {cell:8s} {n:20s} BASE={b:10.4f} CAND={c:10.4f} ratio={c / b:7.4f}  x={sg * (c - b) / b * 100:+7.2f} %")


def midranks(vals):
    idx = sorted(range(len(vals)), key=lambda i: vals[i])
    out = [0.0] * len(vals)
    j = 0
    while j < len(idx):
        k = j
        while k + 1 < len(idx) and vals[idx[k + 1]] == vals[idx[j]]:
            k += 1
        for t in range(j, k + 1):
            out[idx[t]] = (j + k) / 2 + 1
        j = k + 1
    return out


def minp(seed, n_perm=10000, same_stream=True):
    pools = []
    for cell in CELLS:
        pr = [r for r in rows if r["cell"] == cell and r["arm"] == "BASE"] + [r for r in rows if r["cell"] == cell and r["arm"] == "CAND"]
        seeds = sorted({r["seed"] for r in pr})
        groups = {s: [i for i, r in enumerate(pr) if r["seed"] == s] for s in seeds}
        true = [i for i, r in enumerate(pr) if r["arm"] == "CAND"]
        k = {s: sum(1 for i in true if pr[i]["seed"] == s) for s in seeds}
        sc = {}
        for n, key, sg in defs(cell):
            v = [0.0] * len(pr)
            for s, idxs in groups.items():
                for i, rk in zip(idxs, midranks([sg * pr[i][key] for i in idxs])):
                    v[i] = rk
            sc[n] = v
        pools.append((cell, seeds, groups, true, k, sc))
    keys = [(c, n) for c, *_rest, sc in pools for n in sc]
    S = {k: [] for k in keys}
    rng = random.Random(seed)
    for _ in range(n_perm):
        for cell, seeds, groups, true, k, sc in pools:
            sel = []
            for s in seeds:
                sel += rng.sample(groups[s], k[s])
            for n, v in sc.items():
                S[(cell, n)].append(sum(v[i] for i in sel))
    St = {(cell, n): sum(v[i] for i in true) for cell, _, _, true, _, sc in pools for n, v in sc.items()}
    N1 = n_perm + 1
    pk = {}
    for k in keys:
        allv = sorted(S[k] + [St[k]])
        pk[k] = {v: (N1 - bisect.bisect_left(allv, v)) / N1 for v in set(allv)}
    pt = {k: pk[k][St[k]] for k in keys}
    T = min(pt.values())
    hits = 1 + sum(1 for i in range(n_perm) if min(pk[k][S[k][i]] for k in keys) <= T + 1e-12)
    return hits / N1, T, pt, St


p, T, pt, St = minp(4141)
print(f"\nRANK-MINP seed 4141 N=10000: p={p:.4f}  min-p(true)={T:.5f} at {min(pt, key=pt.get)}")
for k in pt:
    print(f"   {k[0]:8s} {k[1]:20s} S={St[k]:6.1f} p={pt[k]:.4f}")
ps = []
for sd in (1, 2, 3, 7, 42, 1234, 99991, 2026):
    pp_, T_, _, _ = minp(sd)
    ps.append(pp_)
    print(f"   seed {sd}: p={pp_:.4f} min-p(true)={T_:.5f}")
print(f"   other-seed p range {min(ps):.4f}-{max(ps):.4f}")
pp_, T_, _, _ = minp(555, n_perm=100000)
print(f"   seed 555 N=100000: p={pp_:.5f} min-p(true)={T_:.6f}")
