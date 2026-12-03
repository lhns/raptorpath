#!/usr/bin/env python3
"""bbr-scoring-audit, task 1: clause set v2 on stored pairs of identical (or decision-identical) arms.

Run from the repo root, after extracting nothing (it reads the ledgers' P38ROW / P69ROW lines only):

    python -I docs/derivations/bbr-scoring-audit/noise.py > docs/derivations/bbr-scoring-audit/noise.out

Scorer: tools/l1/place41b_score.py, blob 4e533e41, identical at main and at harness69c b93c019e (the 69c scorer
of record). This script calls its Pool, rank_scores, statistic_rank and resolution unchanged; it adds only (a) the
null distribution of the labelling min-p, to print the critical min-p of each pair, and (b) median ratios.
Paths printed are repo-relative.
"""
import hashlib
import json
import os
import random
import sys

sys.path.insert(0, os.path.join("tools", "l1"))
import place41b_score as pb  # noqa: E402

RAW = os.path.join("docs", "l1-raw")
G1 = os.path.join(RAW, "hoff69", "69a", "g1", "ld.log")
G2 = os.path.join(RAW, "hoff69", "69a", "g2", "ld.log")
G3 = os.path.join(RAW, "bbrrs69c", "69c1", "g3", "ld.log")
A69B = os.path.join(RAW, "hoff69", "69b", "a", "ld.log")
RT69B = os.path.join(RAW, "hoff69", "69b", "rt", "ld.log")
D69C = os.path.join(RAW, "bbrrs69c", "69c1", "d", "ld.log")
ALL4 = ("c1s-400", "c1d-400", "c2-100", "c8-100")
LONG = ("c2-100", "c8-100")


def rows_of(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            for tag in ("P38ROW ", "P69ROW "):
                if ln.startswith(tag):
                    out.append(json.loads(ln[len(tag):]))
    return out


_cache = {}


def arm_rows(path, arm, cells):
    if path not in _cache:
        _cache[path] = rows_of(path)
    rs = [r for r in _cache[path] if r["arm"] == arm and r["cell"] in cells]
    slots = [(r["cell"], r["seed"], r["rep"]) for r in rs]
    assert len(slots) == len(set(slots)), f"replacement rows present in {path} {arm}: handle them first"
    return rs


def labelled(rs, label):
    out = []
    for r in rs:
        r = dict(r)
        r["arm"], r["store"] = label, r.get("store") or "def"
        out.append(r)
    return out


def null_minp(rows, cells, n_perm=pb.N_PERM, seed=pb.RNG_SEED):
    """statistic_rank's own loop (same RNG stream and draws), keeping every labelling's min-p."""
    import bisect
    pools = [pb.Pool(rows, c, "BASE", "CAND", with_crash=True, clause_set="v2") for c in cells]
    sc = {p.cell: pb.rank_scores(p) for p in pools}
    keys = [(p.cell, n) for p in pools for n, _, _ in p.defs]
    S = {k: [] for k in keys}
    rng = random.Random(seed)
    for _ in range(n_perm):
        for p in pools:
            sel = p.draw(rng)
            for n, _, _ in p.defs:
                S[(p.cell, n)].append(sum(sc[p.cell][n][i] for i in sel))
    S_true = {(p.cell, n): sum(sc[p.cell][n][i] for i in p.true) for p in pools for n, _, _ in p.defs}
    N1 = n_perm + 1
    pk = {}
    for k in keys:
        allv = sorted(S[k] + [S_true[k]])
        pk[k] = {v: (N1 - bisect.bisect_left(allv, v)) / N1 for v in set(allv)}
    mins = sorted(min(pk[k][S[k][i]] for k in keys) for i in range(n_perm))
    # critical min-p: the largest null min-p value v whose share (min-p <= v) stays <= 0.05
    crit = 0.0
    for v in sorted(set(mins)):
        if (bisect.bisect_right(mins, v) + 1) / N1 <= pb.P_PASS:      # + 1: the true labelling, as the gate counts it
            crit = v
        else:
            break
    return crit


def ratios(rows, cells):
    out = {}
    for c in cells:
        for n, k, _ in pb.clause_defs(c, "v2"):
            b = [pb.value(r, c, k) for r in rows if r["cell"] == c and r["arm"] == "BASE"]
            t = [pb.value(r, c, k) for r in rows if r["cell"] == c and r["arm"] == "CAND"]
            mb, mt = pb.med(b), pb.med(t)
            out[(c, n)] = (mt / mb) if (mb and mt is not None) else None
    return out


def score(name, base, cand, cells, grade, both=False):
    rows = labelled(base, "BASE") + labelled(cand, "CAND")
    res = pb.statistic_rank(rows, "BASE", "CAND", cells=[(c, "def") for c in cells], clause_set="v2")
    crit = null_minp(rows, cells)
    tol = {(r["cell"], r["clause"]): r for r in pb.resolution(rows, "BASE", cells=[(c, "def") for c in cells], clause_set="v2")}
    rat = ratios(rows, cells)
    rev = None
    if both:
        rrows = labelled(cand, "BASE") + labelled(base, "CAND")
        rev = pb.statistic_rank(rrows, "BASE", "CAND", cells=[(c, "def") for c in cells], clause_set="v2")
    print(f"PAIR {name}  [{grade}]  n per cell " + " ".join(f"{c}:{sum(1 for r in base if r['cell'] == c)}+{sum(1 for r in cand if r['cell'] == c)}" for c in cells))
    print(f"  family clauses {len(res['p_true'])}  family p {res['p']:.4f}  min-p {res['T_true']:.4f} at {res['argmin'][0]} {res['argmin'][1]}  "
          f"critical min-p (5 % of the null) {crit:.4f}" + (f"  | reversed: family p {rev['p']:.4f} min-p {rev['T_true']:.4f} at {rev['argmin'][0]} {rev['argmin'][1]}" if rev else ""))
    print("  CLAUSE cell clause | CAND/BASE median | p (CAND worse) | p (reversed) | tol (§21) | q95|x| of BASE splits | flags@0.05 | below crit")
    for k, p in res["p_true"].items():
        t = tol[k]
        pr = rev["p_true"][k] if rev else None
        r = rat[k]
        flag = "FLAG" if p <= 0.05 or (pr is not None and pr <= 0.05) else "-"
        below = "BELOW" if p <= crit or (pr is not None and pr <= crit) else "-"
        print(f"  CLAUSE {k[0]} {k[1]:<18} | {('%.4f' % r) if r else '-':>7} | {p:.4f} | {('%.4f' % pr) if pr is not None else '   -  '} | "
              f"{t['tol']:.4f} | {('%.4f' % t['q95']) if t['q95'] is not None else '-'} | {flag} | {below}")
    print("")
    return res


def margin(name, base, cand, cells):
    """The same test with a margin: every CAND value is moved toward better by its clause's tolerance (the session's
    s21 tol from `resolution`), so a clause can only flag when CAND is worse than BASE by more than that tolerance.
    Costs (sign +1): value / (1 + tol). Goodput (sign -1): value / (1 - tol)."""
    tol = {(r["cell"], r["clause"]): r["tol"] for r in pb.resolution(labelled(base, "BASE"), "BASE", cells=[(c, "def") for c in cells], clause_set="v2")}
    shifted = []
    for r in labelled(cand, "CAND"):
        r = dict(r)
        for n, k, sg in pb.clause_defs(r["cell"], "v2"):
            if r.get(k) is not None:
                r[k] = r[k] / (1 + tol[(r["cell"], n)]) if sg > 0 else r[k] / (1 - tol[(r["cell"], n)])
        shifted.append(r)
    rows = labelled(base, "BASE") + shifted
    res = pb.statistic_rank(rows, "BASE", "CAND", cells=[(c, "def") for c in cells], clause_set="v2")
    crit = null_minp(rows, cells)
    print(f"MARGIN {name}: family p {res['p']:.4f}  min-p {res['T_true']:.4f} at {res['argmin'][0]} {res['argmin'][1]}  critical min-p {crit:.4f}")
    for k, p in res["p_true"].items():
        if p <= 0.05:
            print(f"  MARGIN-CLAUSE {k[0]} {k[1]:<18} tol {tol[k]:.4f}  p {p:.4f}" + ("  BELOW" if p <= crit else ""))
    print("")


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    h = hashlib.sha1()
    with open(os.path.join("tools", "l1", "place41b_score.py"), "rb") as f:
        data = f.read()
    h.update(b"blob %d\0" % len(data) + data)
    print(f"SCORER tools/l1/place41b_score.py git blob {h.hexdigest()[:8]} (b93c019e: 4e533e41); N_PERM {pb.N_PERM} seed {pb.RNG_SEED}; clause set v2")
    print("")
    print("== reproduction: the registered scores (must equal host-score.txt) ==")
    score("69a G1: B vs G (bbr_rs + gate)", arm_rows(G1, "BASE", ALL4), arm_rows(G1, "CAND", ALL4), ALL4, "scored, reproduced")
    score("69a G2: B vs Z (both arms off)", arm_rows(G2, "BASE", ALL4), arm_rows(G2, "CAND", ALL4), ALL4, "scored, reproduced; decision-identical, other binary")
    score("69c1 G3: B vs R4 (bbr_rs alone)", arm_rows(G3, "BASE", ALL4), arm_rows(G3, "CAND", ALL4), ALL4, "scored, reproduced")
    print("== interleaved pairs, other binary, decision-identical (Z = CAND binary with both arms off) ==")
    score("69c1 G3: B vs Z (c2, c8)", arm_rows(G3, "BASE", LONG), arm_rows(G3, "Z", LONG), LONG, "interleaved; decision-identical", both=True)
    score("69a G2: B vs Z, c2 + c8 only (same 12 clauses as G3's Z)", arm_rows(G2, "BASE", LONG), arm_rows(G2, "CAND", LONG), LONG, "interleaved; decision-identical", both=True)
    score("69b A (Auto): B vs Z", arm_rows(A69B, "B", LONG), arm_rows(A69B, "Z", LONG), LONG, "interleaved, 6+6, Auto; decision-identical", both=True)
    score("69b RT (Realtime rho=1): B vs Z", arm_rows(RT69B, "B", ("c2-100",)), arm_rows(RT69B, "Z", ("c2-100",)), ("c2-100",), "interleaved, Realtime; decision-identical", both=True)
    score("69c1 D (Realtime, DIAG off): Boff vs Zoff", arm_rows(D69C, "Boff", ("c2-100",)), arm_rows(D69C, "Zoff", ("c2-100",)), ("c2-100",), "interleaved, Realtime, diagnostics off; decision-identical", both=True)
    score("69c1 D (Realtime, DIAG on): Bon vs Zon", arm_rows(D69C, "Bon", ("c2-100",)), arm_rows(D69C, "Zon", ("c2-100",)), ("c2-100",), "interleaved, Realtime, diagnostics on; decision-identical", both=True)
    print("== same binary (BASE dd0655d1, main 3906ac6f), NOT interleaved: drift is confounded with the label ==")
    score("69a: G1's B vs G2's B (same session, consecutive stages)", arm_rows(G1, "BASE", ALL4), arm_rows(G2, "BASE", ALL4), ALL4, "same binary, same session, stage order", both=True)
    score("69a G1's B vs 69c1 G3's B (other session)", arm_rows(G1, "BASE", ALL4), arm_rows(G3, "BASE", ALL4), ALL4, "same binary, cross-session", both=True)
    score("69a G2's B vs 69c1 G3's B (other session)", arm_rows(G2, "BASE", ALL4), arm_rows(G3, "BASE", ALL4), ALL4, "same binary, cross-session", both=True)
    print("== same binary (CAND cae42aff, both arms off), NOT interleaved ==")
    score("69a G2's Z vs 69c1 G3's Z (c2, c8; other session)", arm_rows(G2, "CAND", LONG), arm_rows(G3, "Z", LONG), LONG, "same binary, cross-session", both=True)
    print("== margin: CAND moved toward better by each clause's tolerance (an equivalence-style reading; reported, post hoc) ==")
    margin("69a G1: B vs G (bbr_rs + gate)", arm_rows(G1, "BASE", ALL4), arm_rows(G1, "CAND", ALL4), ALL4)
    margin("69c1 G3: B vs R4 (bbr_rs alone)", arm_rows(G3, "BASE", ALL4), arm_rows(G3, "CAND", ALL4), ALL4)
    margin("69a G2: B vs Z (both arms off)", arm_rows(G2, "BASE", ALL4), arm_rows(G2, "CAND", ALL4), ALL4)
    print("== BASE resolution across the three 12-row B samples (q95 |x| of half-per-seed splits; blind = q95 > tol) ==")
    for name, path in (("69a G1 B", G1), ("69a G2 B", G2), ("69c1 G3 B", G3)):
        rows = labelled(arm_rows(path, "BASE", ALL4), "BASE")
        for r in pb.resolution(rows, "BASE", cells=[(c, "def") for c in ALL4], clause_set="v2"):
            print(f"  RES {name:<10} {r['cell']} {r['clause']:<18} q95 {r['q95']:.4f} tol {r['tol']:.4f} {'BLIND' if r['q95'] > r['tol'] else 'ok'}")


if __name__ == "__main__":
    main()
