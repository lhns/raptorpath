#!/usr/bin/env python3
"""Independent recompute of a plan-69b stage from the raw ledger and per-row logs. usage: stage69b.py <stage dir> <k|a|rt|l|p>"""
import bisect
import itertools
import json
import os
import random
import re
import statistics
import sys

stage, st = sys.argv[1], sys.argv[2]
LD, DIAG = os.path.join(stage, "ld.log"), os.path.join(stage, "diag-ld")
SHA = {"BASE": "dd0655d1a871e1c6", "CAND": "cae42aff33f376d2", "BASEP": "3d4d1455ae0e2e25"}
ANSI = re.compile(r"\x1b\[[0-9;]*m")
hdr_re = re.compile(r"^=== rep=(\d+) seed=(\d+) cell=(\S+) arm=(\S+) attempt=(\d+) pipeline=(\S+) hint=(\S+) .*? bytes=(\d+) arm_env='([^']*)' bin=(\S+) sha=(\S+) (\S+)")
rows, cur = [], None
for ln in open(LD, encoding="utf-8", errors="replace"):
    m = hdr_re.match(ln)
    if m:
        cur = {"rep": int(m[1]), "seed": m[2], "cell": m[3], "arm": m[4], "attempt": int(m[5]), "hint": m[7], "bytes": int(m[8]), "env": m[9], "bin": m[10], "sha": m[11], "at": m[12]}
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
    elif s.startswith("P69ROW"):
        cur["p"] = json.loads(s[len("P69ROW "):])
    elif s.startswith("--- RWM-C perf"):
        cur["perf"] = s

print(f"stage {st}: rows {len(rows)}; attempts>1 {sum(1 for r in rows if r['attempt'] > 1)}; order of arms (first 12): {' '.join(r['arm'] for r in rows[:12])}")


def readlog(r, suf):
    p = os.path.join(DIAG, f"{r['cell']}@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r['attempt']}-{suf}")
    return [ANSI.sub("", x) for x in open(p, encoding="utf-8", errors="replace").read().splitlines()] if os.path.exists(p) else None


def diag_ticks(cli):
    out = []
    for ln in cli:
        if ln.startswith("[DIAG]"):
            mt, mc = re.search(r" t=([\d.]+)s", ln), re.search(r" cum=(\d+)/(\d+)/(\d+)", ln)
            if mt and mc:
                out.append((float(mt[1]), int(mc[1]), int(mc[2]), int(mc[3])))
    return out


def inorder_mean_ms(tk):
    T, SRC = [t[0] for t in tk], [t[1] for t in tk]
    out = []
    for t, _, _, a in tk:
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
    return 1e3 * sum(out) / len(out) if out else None


def cod_src(tk):
    late = [t for t in tk if t[0] >= 5.0]
    if len(late) < 2 or late[-1][1] == late[0][1]:
        return None
    return (late[-1][2] - late[0][2]) / (late[-1][1] - late[0][1])


def hoff(cli):
    """per client: gate tokens, fs_over total (all lines), and over t >= 2 s lines: per-path hand_bind mean / spare_bind mean / B max; the row value = max over paths."""
    gates, fso, nl = set(), 0, 0
    per = {}
    for ln in cli:
        if not ln.startswith("[HOFF]"):
            continue
        nl += 1
        mt = re.search(r" t=([\d.]+)s", ln)
        t = float(mt[1]) if mt else 0
        mg = re.search(r"\bgate=(\w+)", ln.split(" p0[")[0])
        if mg:
            gates.add(mg[1])
        for m in re.finditer(r"\bp(\d+)\[([^\]]*)\]", ln):
            body = m[2]
            mf = re.search(r"\bfs_over=(\d+)", body)
            if mf:
                fso += int(mf[1])
            if t < 2.0:
                continue
            d = per.setdefault(int(m[1]), {"hb": [], "sb": [], "bmax": []})
            mh, ms, mb = re.search(r"\bhand_bind=([\d.]+)", body), re.search(r"\bspare_bind=([\d.]+)", body), re.search(r"\bB=(\d+)/(\d+)/(\d+)", body)
            if mh: d["hb"].append(float(mh[1]))
            if ms: d["sb"].append(float(ms[1]))
            if mb: d["bmax"].append(int(mb[3]))
    mean = lambda v: sum(v) / len(v) if v else None      # noqa: E731
    mx = lambda v: max(v) if v else None      # noqa: E731
    vals = lambda k, f: [x for x in (f(d[k]) for d in per.values()) if x is not None]      # noqa: E731
    return {"gates": sorted(gates), "fs_over": fso, "n": nl, "hand_bind": mx(vals("hb", mean)), "spare_bind": mx(vals("sb", mean)), "B_max": mx(vals("bmax", mx)),
            "bmax_series": {i: d["bmax"] for i, d in per.items()}}


EXPECT = {      # arm -> (seat, env regex, controller, gate)
    "k": {"B": ("BASE", r"^$", "bbr", False), "G": ("CAND", r"^RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1$", "bbr_rs", True), "R4": ("CAND", r"^RWM_QUIC_CC=bbr_rs$", "bbr_rs", False)},
    "a": {"B": ("BASE", r"^$", "bbr", False), "G": ("CAND", r"^RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1$", "bbr_rs", True), "Z": ("CAND", r"^$", "bbr", False)},
    "rt": {"B": ("BASE", r"^$|RWM_C_RELIABLE=1$", "bbr", False), "G": ("CAND", r"RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1", "bbr_rs", True), "Z": ("CAND", r"^$|RWM_C_RELIABLE=1$", "bbr", False)},
    "l": {"B": ("BASEP", r"RWM_PERF_RATE_MBIT=", "bbr", False), "G": ("CAND", r"RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1.*RWM_PERF_RATE_MBIT=|RWM_PERF_RATE_MBIT=.*RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1", "bbr_rs", True)},
    "p": {"B": ("BASEP", r"RWM_PERF_RATE_MBIT=70", "bbr", False), "G": ("CAND", r"RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1.*RWM_PERF_RATE_MBIT=70|RWM_PERF_RATE_MBIT=70.*RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1", "bbr_rs", True)},
}[st]
problems = []
envs = {}
for r in rows:
    c, s, d = readlog(r, "c.log"), readlog(r, "s.log"), readlog(r, "drv.out")
    tag = (r["cell"], r["arm"], r["seed"], r["rep"])
    if c is None or s is None:
        problems.append(("NOLOG",) + tag)
        continue
    seat, envre, cc, gate = EXPECT[r["arm"]]
    envs.setdefault(r["arm"], set()).add(r["env"])
    if not re.search(envre, r["env"]): problems.append(("ENV",) + tag + (r["env"],))
    if r["sha"] != SHA[seat] or not r["p"]["bin_sha"].startswith(SHA[seat]): problems.append(("SHA",) + tag + (r["sha"],))
    for side, L in (("cli", c), ("srv", s)):
        brs, stock = any("burst-robust BBR" in x for x in L), any("quinn congestion controller: BBR" in x for x in L)
        if (cc == "bbr_rs") != brs or (cc == "bbr") != stock: problems.append(("CC-" + side,) + tag + (brs, stock))
        on = sum(1 for x in L if "gate=on" in x)
        hl = sum(1 for x in L if x.startswith("[HOFF]"))
        if gate and (on == 0 or on != hl): problems.append(("GATE-" + side,) + tag + (on, hl))
        if not gate and on: problems.append(("GATEON-" + side,) + tag + (on,))
        wr = None
        for x in L:
            m = re.search(r"window_reliable: (true|false)", x)
            if m: wr = m[1]
        r["wr_" + side] = wr
        g = [x for x in L if "[GATES]" in x]
        for key in ("RWM_HOFF_GATE", "RWM_DIAG", "RWM_RTOBS", "RWM_RDIAG", "RWM_PERF_RATE_MBIT", "RWM_C_RELIABLE"):
            mm = re.search(key + r"=(\S+)", g[0]) if g else None
            r[f"e_{key}_{side}"] = mm[1] if mm else None
        r["qcc_" + side] = sum(1 for x in L if x.startswith("[QCC]"))
    if st in ("rt", "l") and not (r["wr_cli"] == "true" and r["wr_srv"] == "true"): problems.append(("RHO",) + tag + (r["wr_cli"], r["wr_srv"]))
    if r["arm"] == "Z" and (r["qcc_cli"] or r["qcc_srv"]): problems.append(("QCC-on-Z",) + tag)
    if r["e_RWM_DIAG_cli"] != "1" or r["e_RWM_DIAG_srv"] != "1": problems.append(("DIAGECHO",) + tag)
    want_gate_echo = "1" if gate else None
    if gate and r["e_RWM_HOFF_GATE_cli"] != "1": problems.append(("HOFFECHO",) + tag + (r["e_RWM_HOFF_GATE_cli"],))
    if not gate and r["e_RWM_HOFF_GATE_cli"] not in (None, "0", "unset"): problems.append(("HOFFECHO-off",) + tag + (r["e_RWM_HOFF_GATE_cli"],))
    tk = diag_ticks(c)
    h = hoff(c)
    r["h"] = h
    r["mbps"] = r["sum"]["mean_mbps"] if "sum" in r else None
    if "sum" not in r or r["sum"].get("dnf"): problems.append(("DNF/NOSUM",) + tag)
    gb = r["bytes"] / 1e9
    r["cpu_cli_gb"], r["cpu_srv_gb"] = r["cpu_cli"] / gb, r["cpu_srv"] / gb
    r["inorder"] = inorder_mean_ms(tk)
    r["cod_src"] = cod_src(tk)
    r["coded_share"] = None if r["cod_src"] is None else r["cod_src"] / (1 + r["cod_src"])
    r["cod_last"] = tk[-1][2] if tk else None
    r["hand_bind"], r["spare_bind"], r["B_max"], r["fs_over"] = h["hand_bind"], h["spare_bind"], h["B_max"], h["fs_over"]
    if gate and h["fs_over"] > 0: problems.append(("FS_OVER-STOP",) + tag + (h["fs_over"],))
    if st == "a" and r["arm"] == "G" and not (h["hand_bind"] and h["hand_bind"] > 0): problems.append(("INERT",) + tag)
    if st == "a" and r["arm"] in ("B", "Z") and not (r["cod_last"] and r["cod_last"] > 0): problems.append(("NOREPAIR",) + tag)
    if "before=0 after=0" not in r["cot"]: problems.append(("COTENANT",) + tag)
    p, w = r["p"], r["p"]["w69"]
    if p["status"] != "LIVE" or p.get("void69") or p.get("stop69"): problems.append(("STATUS",) + tag + (p["status"], p.get("void69"), p.get("stop69")))
    close = lambda a, b, tol=1e-6: (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol * max(1.0, abs(b)))      # noqa: E731
    for mine, theirs, nm in ((r["mbps"], p["mbps"], "mbps"), (r["cpu_cli_gb"], w.get("cpu_cli_gb"), "cpu_cli_gb"), (r["cpu_srv_gb"], w.get("cpu_srv_gb"), "cpu_srv_gb"), (r["inorder"], w.get("inorder_mean_ms"), "inorder"),
                             (r["cod_src"], w.get("cod_src"), "cod_src"), (r["coded_share"], w.get("coded_share"), "coded_share"), (r["hand_bind"], w.get("hand_bind"), "hand_bind"),
                             (r["spare_bind"], w.get("spare_bind"), "spare_bind"), (r["B_max"], w.get("B_max"), "B_max")):
        if not close(mine, theirs):
            problems.append(("MISMATCH-" + nm,) + tag + (mine, theirs))
    m = re.search(r"full_avg10_before=([\d.]+) full_avg10_after=([\d.]+)", r["io"])
    r["io_max"] = max(float(m[1]), float(m[2]))

print("arm envs:", {a: sorted(v) for a, v in envs.items()})
print("PROBLEMS:", len(problems))
for p in problems[:60]:
    print("  ", p)
print("io full_avg10 max:", max(r["io_max"] for r in rows), "rows io_high flagged:", sum(1 for r in rows if r["p"].get("io_high")))
print("echo sets: RWM_HOFF_GATE cli", {a: sorted({str(r["e_RWM_HOFF_GATE_cli"]) for r in rows if r["arm"] == a}) for a in EXPECT},
      " RATE cli", {a: sorted({str(r["e_RWM_PERF_RATE_MBIT_cli"]) for r in rows if r["arm"] == a}) for a in EXPECT},
      " wr cli/srv", {a: sorted({(r["wr_cli"], r["wr_srv"]) for r in rows if r["arm"] == a}) for a in EXPECT})
print("fs_over total per arm:", {a: sum(r["fs_over"] for r in rows if r["arm"] == a) for a in EXPECT}, " HOFF lines/row per arm:", {a: (min(r["h"]["n"] for r in rows if r["arm"] == a), max(r["h"]["n"] for r in rows if r["arm"] == a)) for a in EXPECT})

READ = {"k": ["mbps", "cpu_cli_gb", "cpu_srv_gb", "inorder"], "a": ["mbps", "inorder", "coded_share", "cod_src", "hand_bind", "cpu_cli_gb", "cpu_srv_gb"], "rt": ["mbps", "inorder", "coded_share", "cod_src", "cpu_cli_gb", "cpu_srv_gb"],
        "l": ["cod_src", "inorder", "B_max", "mbps", "hand_bind"], "p": ["spare_bind", "coded_share", "mbps", "inorder", "hand_bind"]}[st]
PAIRS = {"k": [("R4", "B"), ("G", "R4"), ("G", "B")], "a": [("Z", "B"), ("G", "B")], "rt": [("Z", "B"), ("G", "B")], "l": [("G", "B")], "p": [("G", "B")]}[st]


def perm_p(a, b, n=20000, seed=11):
    """two-sided permutation p on the difference of medians (labels shuffled within the pooled rows)."""
    rng = random.Random(seed)
    obs = abs(statistics.median(a) - statistics.median(b))
    pool = a + b
    hits = 0
    for _ in range(n):
        rng.shuffle(pool)
        if abs(statistics.median(pool[:len(a)]) - statistics.median(pool[len(a):])) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


def ranksum_p(a, b, n=20000, seed=12):
    """two-sided permutation p on the rank sum of a in the pool."""
    pool = a + b
    order = sorted(range(len(pool)), key=lambda i: pool[i])
    rk = [0.0] * len(pool)
    j = 0
    while j < len(order):
        k = j
        while k + 1 < len(order) and pool[order[k + 1]] == pool[order[j]]:
            k += 1
        for t in range(j, k + 1):
            rk[order[t]] = (j + k) / 2 + 1
        j = k + 1
    mu = len(a) * (len(pool) + 1) / 2
    obs = abs(sum(rk[:len(a)]) - mu)
    rng = random.Random(seed)
    idx = list(range(len(pool)))
    hits = 0
    for _ in range(n):
        rng.shuffle(idx)
        if abs(sum(rk[i] for i in idx[:len(a)]) - mu) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


for cell in sorted({r["cell"] for r in rows}):
    print(f"\nCELL {cell}")
    for k in READ:
        v = {a: [r[k] for r in rows if r["cell"] == cell and r["arm"] == a and r.get(k) is not None] for a in EXPECT}
        line = f"  {k:12s} " + "  ".join(f"{a}: n={len(x)} med={statistics.median(x):.4f} [{min(x):.4f}..{max(x):.4f}]" if x else f"{a}: n=0" for a, x in v.items())
        print(line)
        for num, den in PAIRS:
            if v[num] and v[den]:
                mn, md = statistics.median(v[num]), statistics.median(v[den])
                print(f"      {num}/{den} = {mn / md if md else float('nan'):.4f}  (abs diff {mn - md:+.4f})  rank-sum p(two-sided) = {ranksum_p(v[num], v[den]):.4f}")
    if st == "l":
        for r in rows:
            if r["cell"] == cell and r["arm"] == "G":
                print(f"   G s{r['seed']} r{r['rep']} B_max={r['B_max']} (lines with B max >= 4: {sum(1 for x in r['h']['bmax_series'].get(0, []) if x >= 4)} of {len(r['h']['bmax_series'].get(0, []))}; >=5: {sum(1 for x in r['h']['bmax_series'].get(0, []) if x >= 5)}) hand_bind={r['hand_bind']} fs_over={r['fs_over']} cod_src={r['cod_src']:.4f}")
    if st == "k":
        for a in EXPECT:
            print(f"   {a} goodput rows:", " ".join(f"s{r['seed']}r{r['rep']}:{r['mbps']:.3f}" for r in rows if r["cell"] == cell and r["arm"] == a))
