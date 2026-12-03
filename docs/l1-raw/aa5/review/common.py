# Fable's review of aa5-result 251b7081 (2026-12-03): copied unchanged below this line. Needs numpy. Arguments: see sys.argv below (HERE = this directory, T = tools/l1, LD5 / LD7 = docs/l1-raw/aa5/a/ld.log and docs/l1-raw/aa7/a/ld.log).
"""Review helpers (read-only): exact stratified rank-minp by enumeration (numpy), loaders with run order and per-row covariates."""
import itertools
import json
import math
import re
import numpy as np

CL5 = ["goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean", "coded_share"]


def load(ld):
    """Rows in ledger (= run) order with idx, start time (s since first row), load1, io_before."""
    rows, hdr = [], None
    t0 = None
    for ln in open(ld, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\r\n")
        if ln.startswith("=== rep="):
            m = re.search(r"(\d\d):(\d\d):(\d\d)$", ln)
            hdr = {"t": int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))}
        elif ln.startswith("COTENANT ") and hdr is not None:
            m = re.search(r"load=([\d.]+) ([\d.]+) ([\d.]+)", ln)
            hdr["load1"], hdr["load5"] = float(m.group(1)), float(m.group(2))
        elif ln.startswith("P69ROW "):
            r = json.loads(ln[7:])
            r.update({"h_" + k: v for k, v in (hdr or {}).items()})
            if t0 is None:
                t0 = r["h_t"]
            r["h_t"] -= t0
            r["idx"] = len(rows)
            r["seed"] = str(r["seed"])
            rows.append(r)
    return rows


def val(r, c):
    w = r.get("w69") or {}
    if c == "goodput":
        return r["mbps"]
    if c == "cpu_cli/GB":
        return w["cpu_cli_gb"]
    if c == "cpu_srv/GB":
        return w["cpu_srv_gb"]
    if c == "inorder_delay_mean":
        return w["inorder_mean_ms"]
    if c == "coded_share":
        return w["coded_share"]
    if c == "ldm2":
        return r["law"]["ldm[2]"]
    if c == "twin":
        return r.get("twin_share")
    if c == "twin_wrtt":
        return r.get("twin_share_wrtt")
    return r[c]


def midranks(v):
    v = np.asarray(v, float)
    o = np.argsort(v, kind="mergesort")
    rk = np.empty(len(v))
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[o[j + 1]] == v[o[i]]:
            j += 1
        rk[o[i:j + 1]] = 0.5 * (i + j) + 1
        i = j + 1
    return rk


class ExactPool:
    """All within-seed labellings of one pool (rows fixed). For each clause the rank sum of the CAND set over every labelling;
    two-sided p per labelling = min(1, 2 min(P(S>=s), P(S<=s))) over the exact null; min-p over clauses per labelling."""

    def __init__(self, rows, clauses, k_per_seed=None, vals=None):
        self.rows = rows
        self.clauses = clauses
        self.seeds = sorted({r["seed"] for r in rows})
        self.g = {s: [i for i, r in enumerate(rows) if r["seed"] == s] for s in self.seeds}
        self.k = k_per_seed or {s: len(self.g[s]) // 2 for s in self.seeds}
        self.combs = {s: [np.array(c) for c in itertools.combinations(range(len(self.g[s])), self.k[s])] for s in self.seeds}
        self.sums = {}   # clause -> list per seed of array(n_comb)
        self.scores = {}
        for c in clauses:
            sc = np.zeros(len(rows))
            per = []
            for s in self.seeds:
                v = [(vals[c][i] if vals else val(rows[i], c)) for i in self.g[s]]
                rk = midranks(v)
                for i, r in zip(self.g[s], rk):
                    sc[i] = r
                per.append(np.array([rk[cb].sum() for cb in self.combs[s]]))
            self.scores[c] = sc
            self.sums[c] = per
        # full null of each clause: sum over seeds (outer sums), flattened
        self.shape = tuple(len(self.combs[s]) for s in self.seeds)
        self.pl = {}
        for c in clauses:
            tot = self.sums[c][0]
            for a in self.sums[c][1:]:
                tot = np.add.outer(tot, a)
            tot = np.round(tot * 2).astype(np.int64).ravel()
            u, inv, cnt = np.unique(tot, return_inverse=True, return_counts=True)
            n = tot.size
            le = np.cumsum(cnt) / n
            ge = np.cumsum(cnt[::-1])[::-1] / n
            p2 = np.minimum(1.0, 2 * np.minimum(le, ge))
            self.pl[c] = (u, p2, p2[inv])
        self.minp = np.min(np.stack([self.pl[c][2] for c in clauses]), axis=0)
        self.sorted_minp = np.sort(self.minp)

    def p_of(self, cand_idx, c):
        s2 = int(round(2 * self.scores[c][list(cand_idx)].sum()))
        u, p2, _ = self.pl[c]
        j = np.searchsorted(u, s2)
        return float(p2[j])

    def score(self, cand_idx):
        """-> (pool p = share of labellings with min-p <= T, T, {clause: p})"""
        pc = {c: self.p_of(cand_idx, c) for c in self.clauses}
        T = min(pc.values())
        return self.cdf(T), T, pc

    def cdf(self, t):
        return float(np.searchsorted(self.sorted_minp, t + 1e-12, side="right")) / self.minp.size


def family_p(pools_T):
    """pools_T: list of (ExactPool, T_pool). Family min-p T = min T_pool; p = 1 - prod(1 - F_pool(T)) (independent relabelling per pool)."""
    T = min(t for _, t in pools_T)
    q = 1.0
    for ep, _ in pools_T:
        q *= 1.0 - ep.cdf(T)
    return 1.0 - q, T


def med(v):
    return float(np.median(np.asarray(v, float)))


def exact2(a, b):
    """Exact two-sided rank-sum p (unstratified), all C(n,k) labellings, via subset-sum DP on doubled midranks."""
    v = list(a) + list(b)
    rk = [int(round(2 * x)) for x in midranks(v)]
    n2 = len(b)
    obs = sum(rk[len(a):])
    dp = [dict() for _ in range(n2 + 1)]
    dp[0][0] = 1
    for r in rk:
        for j in range(n2, 0, -1):
            for s, c in list(dp[j - 1].items()):
                dp[j][s + r] = dp[j].get(s + r, 0) + c
    tot = sum(dp[n2].values())
    ge = sum(c for s, c in dp[n2].items() if s >= obs) / tot
    le = sum(c for s, c in dp[n2].items() if s <= obs) / tot
    return min(1.0, 2 * min(ge, le))
