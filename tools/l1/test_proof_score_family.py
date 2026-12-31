#!/usr/bin/env python3
"""Tests for the family-wise reading of tools/soak/proof_score.py (registration reg-triangle-proof section 5: the declared 95 % is the
level of the PROOF, so every test that can stop it is one family and Holm-Bonferroni steps down over it, alpha = 0.05).
Simulation: two IDENTICAL machines, the 13 cells at n = 6 per arm, reading R, noise on every metric. Each test at 95 % alone stops a
true-SAME proof (a LOSES or TRADE verdict on some scored cell) about one run in five; under the family it stops at most alpha = 0.05.
Exit code = number of failures. Run: python -I test_proof_score_family.py"""
import functools
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hermetic  # noqa: E402,F401
sys.path.insert(0, os.path.join(HERE, "..", "soak"))
import proof_score as ps  # noqa: E402

ps.t975 = functools.lru_cache(maxsize=None)(ps.t975)
ps.tq = functools.lru_cache(maxsize=None)(ps.tq)
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"), flush=True)
    fails += 0 if ok else 1


def sim_rows(rng, n=6):
    rows = {}
    for cell, spec in ps.CELLS.items():
        sd_u = 0.3 if spec["preset"] == "realtime" else 0.03
        rs = []
        for i in range(n):
            for arm in "AB":
                m = {"ln_gp": 4.0 + rng.gauss(0, 0.03), "ln_d_mean": 3.5 + rng.gauss(0, 0.03), "ln_ping_p50": 3.0 + rng.gauss(0, 0.02),
                     "sigma": 1.0, "u": rng.gauss(0, sd_u)}
                rs.append({"arm": arm, "block": "s1", "pass": f"pass{i:02d}{arm}", "row": "D4", "m": m})
        rows[cell] = rs
    return rows


def stopped(rows, family):
    fam = ps.holm(ps.family_tests(rows, "R", {})) if family else None
    res = [ps.score_cell(c, rows[c], "R", {}, fam) for c in ps.CELLS]
    return any(r["scored"] and r["verdict"] in ("LOSES", "TRADE") for r in res)


rng = random.Random(20261230)
REPS = 300
legacy = fam = 0
for _ in range(REPS):
    rows = sim_rows(rng)
    legacy += stopped(rows, False)
    fam += stopped(rows, True)
check(f"identical arms, each test at 95 % alone: a false LOSES/TRADE in {legacy}/{REPS} runs (about one in five, above 10 %)", legacy / REPS > 0.10, legacy)
check(f"identical arms, Holm over the family: {fam}/{REPS} false stops, at most alpha = 0.05 (plus simulation slack)", fam / REPS <= 0.05 + 0.03, fam)

# the family is listed explicitly: 13 cells, scored under R, one test per clause that can stop the proof
rows = sim_rows(random.Random(1))
keys = sorted(k for k, _ in ps.family_tests(rows, "R", {}))
exp = []
for c, sp in ps.CELLS.items():
    if sp["R"]:
        exp += [(c, cl) for cl in (sp["clauses"] or ps.CLAUSES[sp["preset"]])]
check(f"the family has {len(exp)} tests: every scored cell x clause (C1, C5 lose tests; C2, C3, C4 rail tests)", keys == sorted(exp), (len(keys), len(exp)))

# power is kept: a real loss still stops, a real rail break still trades
rows = sim_rows(random.Random(2))
for r in rows["AU-S-r"]:
    if r["arm"] == "B":
        r["m"]["u"] -= 0.5; r["m"]["ln_gp"] -= 0.2  # U and goodput well below A
fam_ = ps.holm(ps.family_tests(rows, "R", {}))
v = ps.score_cell("AU-S-r", rows["AU-S-r"], "R", {}, fam_)
check("a real U loss and a goodput break (-0.2 ln) are still caught under the family", v["verdict"] == "LOSES" and v["clauses"]["C4"][0] == "broken", v)
# Holm itself: the textbook example
h = ps.holm([(("a", "C1"), 0.001), (("b", "C1"), 0.012), (("c", "C1"), 0.02), (("d", "C1"), 0.30)])
check("Holm step-down: p 0.001, 0.012, 0.02, 0.30 at 0.05 reject the first three, not the fourth", h["rejected"] == {("a", "C1"), ("b", "C1"), ("c", "C1")}, h)
m = ps.family_size("R")
check("family size is 36 under reading R", m == 36, m)
check("n rule at the family level: AU-H-r goodput (sd 0.0311, df 10) needs 27 per arm, against 11 at 95 % alone",
      ps.n_for(0.0311, 10, ps.GP_RAIL) == 11 and ps.n_for(0.0311, 10, ps.GP_RAIL, m) == 27, (ps.n_for(0.0311, 10, ps.GP_RAIL), ps.n_for(0.0311, 10, ps.GP_RAIL, m)))
sys.exit(fails)
