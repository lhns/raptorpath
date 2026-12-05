#!/usr/bin/env python3
"""Registration options of the off-Bulk family scorer (stack-session work): `null: exact | mc` (the permutation null of the family), `gauges_in_family: yes` (the law / identity gauge as a family clause,
under the confirmation rule instead of the immediate NOT-IDENTICAL), `order: randomised <seed>` (parsed here, built in plan_offbulk / loopdiag_offbulk.sh). Defaults leave today's output unchanged.
Run: python3 test_offbulk_options.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
BASE, CAND = "a" * 40, "b" * 40


def reg_text(extra=""):
    return ("## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)\n- Variant: law; change: x; fixes: n; ledger rows: E15; default-off arm: no\n"
            f"- BASE: main {BASE} (merge base); CAND: {CAND}; engine tree: {'c' * 64}\n- Law gauge: token g= ; \"ran\" condition > 0 on each arm; direction CAND vs BASE up\n"
            "- Stages: core A, R, P, M\n- Trade clauses: none\n- Absolute clauses: held cells A c8 (E06); fixes an owed input? no\n" + extra)


# ---- the registration fields ---------------------------------------------------------------------------------------------------------------------------
r0 = po.parse_registration(reg_text())
check("defaults: null mc, no randomised order, gauges not in the family", r0["null"] == "mc" and r0["order_seed"] is None and r0["gauges_in_family"] is False, (r0.get("null"), r0.get("order_seed"), r0.get("gauges_in_family")))
r1 = po.parse_registration(reg_text("- null: exact\n- order: randomised 7071\n- gauges_in_family: yes\n"))
check("`null: exact`, `order: randomised 7071`, `gauges_in_family: yes` parse", r1["null"] == "exact" and r1["order_seed"] == 7071 and r1["gauges_in_family"] is True, (r1["null"], r1["order_seed"], r1["gauges_in_family"]))
bad = []
for extra in ("- null: bogus\n", "- order: randomised\n", "- order: cyclic 5\n", "- gauges_in_family: maybe\n"):
    try:
        po.parse_registration(reg_text(extra))
        bad.append(extra)
    except ValueError:
        pass
check("a bad null, order or gauges_in_family value is refused", not bad, bad)


# ---- the synthetic stage (test_offbulk.synth, trimmed) --------------------------------------------------------------------------------------------------
def synth(cell, arms, n=12, shift=None, seed=1, law=None):
    rng = random.Random(seed)
    base = [{"mbps": 80 + rng.random(), "cpu_cli": 20 + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + 5 * rng.random(), "coded_share": 0.2 + 0.001 * rng.random(), "src": 500000, "cod": 90000,
             "tr": 0.025 + 0.0002 * rng.random()} for _ in range(n)]
    rows = []
    for arm in arms:
        for i, b in enumerate(base):
            m = (shift or {}).get(arm, {})
            r = {"arm": arm, "cell": cell, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": b["mbps"] * m.get("mbps", 1), "cpu_cli": b["cpu_cli"] * m.get("cpu_cli", 1),
                 "cpu_srv": b["cpu_srv"] * m.get("cpu_srv", 1), "inorder_mean": b["inorder_mean"], "coded_share": b["coded_share"], "src": b["src"], "cod": b["cod"], "truth_loss_p0": b["tr"], "plc_p0": b["tr"],
                 "truth_lost_p0": 15000, "truth_egress_p0": 600000, "w67": {"rr_med": 0.2}}
            if law is not None:
                r["law"] = {"g": law.get(arm, 1.0) + 0.01 * i}
            rows.append(r)
    return rows


LAW = {"token": "g=", "ran": "> 0", "direction": "up", "base_reading": None}
REG = {"variant": "law", "base_arm": "B", "cand_arm": "C", "law": LAW, "trade": [], "readouts": {}, "fixes_input": None, "base_commit": "a" * 40, "cand_commit": "b" * 40, "default_off": None, "extensions": []}
ARMS = ("B", "C")
CPU30 = {"C": {"cpu_cli": 1.3, "cpu_srv": 1.3}}


def run(reg=None, stages=None, n_perm=1000, **kw):
    return fam.score_guard(dict(REG, **(reg or {})), stages, owed=kw.pop("owed", OWED), n_perm=n_perm, **kw)


# ---- `null` --------------------------------------------------------------------------------------------------------------------------------------------
GA = {"B": 1.0, "C": 5.0}
st_ = {"A": synth("c2-100", ARMS, law=GA, shift={"C": {"cpu_cli": 1.02}}, seed=4)}
d = run(stages=st_)
FROZEN = {"p": 0.02097902097902098, "T": 0.005994005994005994}
check("the default null is Monte Carlo and unchanged (frozen family p and min-p at n_perm 1000)", FROZEN["p"] is not None and d.family["p"] == FROZEN["p"] and d.family["T_true"] == FROZEN["T"] and d.family["method"] == "mc" and d.family["n_perm"] == 1000,
      (d.family["p"], d.family["T_true"]))
e = run(reg={"null": "exact"}, stages=st_)
check("`null: exact` scores the family on the exact null (853 776 labellings of the 12 + 12 pool), n_perm ignored; the clause p's are lattice values k / 853 776",
      e.family["method"] == "exact" and e.family["n_perm"] == 924 * 924 and all(abs(c["p"] * 924 * 924 - round(c["p"] * 924 * 924)) < 1e-6 for c in e.clauses) and abs(e.family["p"] - d.family["p"]) < 0.5, (e.family["method"], e.family["n_perm"], e.family["p"], d.family["p"]))
e2 = run(reg={"null": "exact"}, stages=st_, n_perm=7)
check("... and does not depend on n_perm", e2.family["p"] == e.family["p"] and e2.family["T_true"] == e.family["T_true"])
conf = run(reg={"null": "exact"}, stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30)}, confirm={"rows": {"A": synth("c2-100", ARMS, law=GA, shift=CPU30, seed=9)}})
check("the confirmation run of the argmin pool uses the same null", conf.family["method"] == "exact" and conf.family["confirm"] <= 1e-5 and conf.verdict == "FAIL", (conf.family["confirm"], conf.verdict))

# ---- `gauges_in_family` --------------------------------------------------------------------------------------------------------------------------------
IDN = {"variant": "identity"}
moved = {"A": synth("c2-100", ARMS, law=GA)}
res0 = run(reg=IDN, stages=moved)
check("identity + a moved gauge, default: NOT-IDENTICAL at once (the gauge_moved path)", res0.verdict == "NOT-IDENTICAL" and not any(c["clause"] == "law-gauge" for c in res0.clauses), (res0.verdict, res0.fired))
res1 = run(reg=dict(IDN, gauges_in_family=True), stages=moved)
gc = [c for c in res1.clauses if c["clause"] == "law-gauge"]
check("... with gauges_in_family the gauge is a two-sided clause of the pool, the argmin, and the verdict is HOLD-CONFIRM (the confirmation rule), not NOT-IDENTICAL",
      res1.verdict == "HOLD-CONFIRM" and len(gc) == 1 and gc[0]["sided"] == "two" and res1.family["argmin"][1] == "law-gauge" and res1.family["p"] <= 0.05, (res1.verdict, res1.fired, res1.family["argmin"], [c["clause"] for c in res1.clauses]))
res2 = run(reg=dict(IDN, gauges_in_family=True), stages=moved, confirm={"rows": {"A": synth("c2-100", ARMS, law=GA, seed=9)}})
check("... NOT-IDENTICAL only after a confirmation run in which the gauge moves again", res2.verdict == "NOT-IDENTICAL" and res2.family["confirm"] <= 0.05, (res2.verdict, res2.family["confirm"]))
res3 = run(reg=dict(IDN, gauges_in_family=True), stages=moved, confirm={"rows": {"A": synth("c2-100", ARMS, law={"B": 1.0, "C": 1.0}, seed=9)}})
check("... and the confirmation that does not move the gauge clears it: IDENTICAL", res3.verdict == "IDENTICAL" and res3.family["confirm"] > 0.05, (res3.verdict, res3.family["confirm"]))
res4 = run(reg=dict(IDN, gauges_in_family=True), stages={"A": synth("c2-100", ARMS, law={"B": 1.0, "C": 1.0})})
check("identity, gauge unmoved, option on: IDENTICAL", res4.verdict == "IDENTICAL", (res4.verdict, res4.fired))
# law variant: one-sided against the predicted direction
l_ok = run(reg={"gauges_in_family": True}, stages=moved)
lg = [c for c in l_ok.clauses if c["clause"] == "law-gauge"]
check("law variant, direction up, the gauge moves UP as predicted: a one-sided clause, p near 1, ACTS unchanged, PASS", len(lg) == 1 and lg[0]["sided"] == "one" and lg[0]["p"] > 0.9 and l_ok.verdict == "PASS" and l_ok.acts, (l_ok.verdict, lg))
l_bad = run(reg={"gauges_in_family": True}, stages={"A": synth("c2-100", ARMS, law={"B": 5.0, "C": 1.0})})
lb = [c for c in l_bad.clauses if c["clause"] == "law-gauge"]
check("... and a move DOWN, against the prediction, is worse: the clause fails the family (HOLD-CONFIRM, argmin the gauge)", lb and lb[0]["p"] <= 0.01 and l_bad.family["argmin"][1] == "law-gauge" and l_bad.verdict == "HOLD-CONFIRM", (l_bad.verdict, l_bad.fired, lb))
l_dn = run(reg={"gauges_in_family": True, "law": dict(LAW, direction="down")}, stages={"A": synth("c2-100", ARMS, law={"B": 5.0, "C": 1.0})})
check("... direction down reads the mirror image: a move down is as predicted (ACTS, PASS)", l_dn.verdict == "PASS" and l_dn.acts, (l_dn.verdict, l_dn.fired))
# default unchanged on an existing-style fixture
dflt = run(stages=moved)
check("the default (option absent) output is unchanged: no gauge clause, law variant PASS with ACTS", dflt.verdict == "PASS" and not any(c["clause"] == "law-gauge" for c in dflt.clauses) and dflt.family["n_clauses"] == 4, (dflt.verdict, dflt.family["n_clauses"]))
# a trade band is an upper band on a lower-is-better clause and a LOWER band on a higher-is-better one (goodput)
ti = fam.trade_inside
check("trade_inside: CPU clauses are upper bands (ratio <= band), goodput a lower band (ratio >= band); an unread ratio is outside",
      ti(1.10, ("A", "c2-100", "cpu_cli/GB", 1.12)) and not ti(1.13, ("A", "c2-100", "cpu_cli/GB", 1.12)) and ti(0.98, ("R", "c2-100", "goodput", 0.98)) and ti(1.0, ("R", "c2-100", "goodput", 0.98))
      and not ti(0.979, ("R", "c2-100", "goodput", 0.98)) and not ti(None, ("R", "c2-100", "goodput", 0.98)) and not ti(None, ("A", "c2-100", "cpu_cli/GB", 1.12)))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
