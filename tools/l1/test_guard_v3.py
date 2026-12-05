#!/usr/bin/env python3
"""Tests for clause set v3 (status 41e; docs/derivations/reg-bbr-stack-promotion.md section 3.1): the clause lists, wire overhead as c2's free axis, the blind
clauses reported, the CPU trade rule at stage G (band S/B <= 1.12), v1 and v2 unchanged, and the stored 69a G1 / 69c1 G3 ledgers.

  A  clause sets: v3's scored and reported clauses per cell; v1 and v2 lists unchanged
  B  wire overhead: the harness's egress datagrams (all legs) per source datagram
  C  score_v3 on synthetic ledgers: PASS, TRADE, FAIL through the band, FAIL through a non-CPU clause, rule 16 at c2, the blind clauses
  D  the stored ledgers: v2 reproduces the registered labels (G1 0.0009, G3 0.0017); v3 read on the same rows (post hoc, never a registered label)

Run: python3 test_guard_v3.py   (D scores two real ledgers at 10 000 relabellings)"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import place38_parse as pp  # noqa: E402
import place41b_score as g  # noqa: E402

fails = 0
RAW = os.path.join(HERE, "..", "..", "docs", "l1-raw")


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:1500]) if not ok else ""))
    if not ok:
        fails += 1


def near(a, b, tol=1e-9):
    return a is not None and abs(a - b) <= tol


# ── A: clause sets ───────────────────────────────────────────────────────────────────────────────────────
names = lambda cell, cs="v1": [n for n, _, _ in g.clause_defs(cell, cs)]  # noqa: E731
V2 = {"c1s-400": ["goodput", "cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "lag_E_srv"],
      "c1d-400": ["goodput", "cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "lag_E_srv"],
      "c2-100": ["goodput", "cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "lag_E_srv", "inorder_delay_mean"],
      "c8-100": ["goodput", "cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "lag_E_srv", "inorder_delay_mean"]}
check("v2 is unchanged: 22 clauses, the same lists, keys and signs as status 41d", all(names(c, "v2") == V2[c] for c in V2)
      and sum(len(names(c, "v2")) for c in V2) == 22)
check("v1 is unchanged: 26 clauses (the start-up floor on every leg)", sum(len(names(c, "v1")) for c in V2) == 26)
V3 = {"c1s-400": ["goodput", "cpu_cli/GB", "lag_E_cli", "lag_E_srv"],
      "c1d-400": ["cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "lag_E_srv"],
      "c2-100": ["wire_overhead", "cpu_cli/GB", "cpu_srv/GB", "lag_E_cli", "inorder_delay_mean"],
      "c8-100": ["goodput", "cpu_cli/GB", "cpu_srv/GB", "lag_E_srv", "inorder_delay_mean"]}
check("v3 scores 18 clauses: wire overhead in place of c2 goodput (rule 16), the blind clauses out (c1s cpu_srv, c1d goodput, c2 lag_E_srv, c8 lag_E_cli)",
      all(names(c, "v3") == V3[c] for c in V3) and sum(len(names(c, "v3")) for c in V3) == 18, {c: names(c, "v3") for c in V3})
REP = {"c1s-400": ["cpu_srv/GB"], "c1d-400": ["goodput"], "c2-100": ["goodput", "lag_E_srv"], "c8-100": ["lag_E_cli"]}
check("v3's reported clauses: the four blind ones and c2 goodput (rule 16), each with its v2 key and sign",
      all([n for n, _, _ in g.reported_defs(c, "v3")] == REP[c] for c in REP)
      and all(d in g.clause_defs(c, "v2") for c in REP for d in g.reported_defs(c, "v3")), {c: g.reported_defs(c, "v3") for c in REP})
check("v1 and v2 report nothing extra (reported_defs is empty)", all(g.reported_defs(c, cs) == [] for c in V2 for cs in ("v1", "v2")))
check("wire overhead is one-sided, higher is worse, read as the row key wire_overhead", ("wire_overhead", "wire_overhead", 1) in g.clause_defs("c2-100", "v3"))
check("v3's trade clauses are the CPU clauses it scores (c1s cpu_srv is reported, so it is no trade clause), band 1.12",
      g.trade_defs("v3") == {"c1s-400": ["cpu_cli/GB"], "c1d-400": ["cpu_cli/GB", "cpu_srv/GB"], "c2-100": ["cpu_cli/GB", "cpu_srv/GB"], "c8-100": ["cpu_cli/GB", "cpu_srv/GB"]}
      and g.GUARD_SETS["v3"]["trade_band"] == 1.12 and "trade" not in g.GUARD_SETS["v2"], g.trade_defs("v3"))

# ── B: wire overhead ─────────────────────────────────────────────────────────────────────────────────────
r = {"dnf": False, "src": 1000, "truth_egress_p0": 600, "truth_egress_p1": 440}
check("wire overhead = the [TRUTH] egress datagrams summed over the cell's legs / the sender's source datagrams (c8: two legs)", near(g.value(r, "c8-100", "wire_overhead"), 1.04))
check("... over the cell's own legs only (c2: one leg)", near(g.value(dict(r, truth_egress_p0=1040), "c2-100", "wire_overhead"), 1.04))
check("... None when a leg's egress is missing, when src is 0 or absent, and on a DNF row (the pool ranks a DNF worst, never on a value)",
      g.value({"src": 1000, "truth_egress_p0": 600}, "c8-100", "wire_overhead") is None and g.value({"src": 0, "truth_egress_p0": 600}, "c2-100", "wire_overhead") is None
      and g.value({"truth_egress_p0": 600}, "c2-100", "wire_overhead") is None and g.value(dict(r, dnf=True), "c8-100", "wire_overhead") is None)


# ── C: score_v3 on synthetic ledgers ─────────────────────────────────────────────────────────────────────
def synth(seed=3, f=None, arms=("B", "S")):
    """A 96-row stage-G ledger: 12 + 12 per cell, 6 + 6 per seed. f: {(cell, clause): factor} on the second arm (clause names of v2, plus wire_overhead)."""
    rng = random.Random(seed)
    f = f or {}
    rows = []
    for cell, _ in g.CELLS_GUARD:
        long_ = cell in g.LONG_CELLS
        legs = pp.sp.N_LEGS[cell]
        for arm in arms:
            for sd in ("42", "7"):
                for rep in range(1, 7):
                    k = (lambda c: f.get((cell, c), 1.0)) if arm == arms[1] else (lambda c: 1.0)
                    src = 400000
                    r = {"cell": cell, "store": "def", "arm": arm, "seed": sd, "rep": rep, "status": "LIVE", "dnf": False, "rc": 0, "problems": [],
                         "mbps": rng.gauss(800, 1.0 if cell == "c2-100" else 8) * k("goodput"),      # c2: G1's B rows resolve 0.12-0.33 % (audit 1.4)
                         "cpu_cli": rng.gauss(4.0, 0.04) * k("cpu_cli/GB"), "cpu_srv": rng.gauss(5.0, 0.05) * k("cpu_srv/GB"),
                         "cli_lag_E": rng.gauss(900, 20) * k("lag_E_cli"), "srv_lag_E": rng.gauss(900, 20) * k("lag_E_srv"), "bytes": 600000000 if long_ else 400000000, "src": src}
                    wo = rng.gauss(1.038, 0.002) * k("wire_overhead")
                    for i in range(legs):
                        r[f"truth_egress_p{i}"] = src * wo / legs
                    if long_:
                        r["inorder_mean"], r["tick_span_s"] = rng.gauss(4000, 60) * k("inorder_delay_mean"), 48.0
                    rows.append(r)
    return rows


NP = 2000
CPU8 = {(c, x): 1.08 for c in ("c1s-400", "c1d-400", "c2-100", "c8-100") for x in ("cpu_cli/GB", "cpu_srv/GB")}


def run(rows):
    buf = []
    res = g.score_v3(rows, "B", "S", g.GUARD_DESIGN, out=buf.append, n_perm=NP, method="mc")      # the synthetic logic tests stay Monte Carlo (fast); section D reads the exact null
    return res, "\n".join(buf)


res, txt = run(synth())
check("an A/A ledger reads PASS under v3 (p > 0.05), 18 clauses in the family", res["label"] == "PASS" and res["p"] > 0.05 and res["n_clauses"] == 18 and "GATE-V3 PASS" in txt, (res["label"], res["p"], txt[-600:]))
res, txt = run(synth(f=CPU8))
check("CPU +8 % on every CPU clause, nothing else moved: the family fails, the family minus the CPU clauses passes, every CPU ratio <= 1.12: TRADE (to the owner)",
      res["label"] == "TRADE" and res["p"] <= 0.05 and res["p_minus_trade"] > 0.05 and all(1.05 < x <= 1.12 for x in res["trade_ratios"].values()) and "GATE-V3 TRADE" in txt,
      (res["label"], res["p"], res.get("p_minus_trade"), res.get("trade_ratios")))
res, txt = run(synth(f={**CPU8, ("c2-100", "cpu_srv/GB"): 1.15}))
check("one CPU clause at +15 % (outside the 1.12 band): FAIL, never TRADE; the line names the clause outside the band",
      res["label"] == "FAIL" and res["p_minus_trade"] > 0.05 and "c2-100 cpu_srv/GB" in res["outside_band"], (res["label"], res.get("outside_band")))
res, txt = run(synth(f={**CPU8, ("c2-100", "cpu_srv/GB"): 1.12}))
check("... and exactly at the band (S/B median 1.12 within rounding of the synthetic draw) the band test is <= (inclusive): the ratio decides, not the p",
      res["trade_ratios"][("c2-100", "cpu_srv/GB")] < 1.135 and (res["label"] == "TRADE") == all(x <= 1.12 for x in res["trade_ratios"].values()), (res["label"], res["trade_ratios"]))
res, txt = run(synth(f={**CPU8, ("c8-100", "goodput"): 0.95}))
check("CPU +8 % plus c8 goodput -5 % (a non-CPU clause): the family minus the CPU clauses fails too, so FAIL, never TRADE",
      res["label"] == "FAIL" and res["p_minus_trade"] <= 0.05 and res["argmin_minus_trade"] == ("c8-100", "goodput"), (res["label"], res.get("p_minus_trade"), res.get("argmin_minus_trade")))
res, txt = run(synth(f={("c2-100", "goodput"): 0.995}))
check("rule 16 at c2: goodput -0.5 % at the link ceiling (G1's reading) fails v2 but not v3 (c2 goodput is reported, wire overhead is the clause)",
      g.statistic_rank(synth(f={("c2-100", "goodput"): 0.995}), "B", "S", n_perm=NP, cells=g.CELLS_GUARD, clause_set="v2")["p"] <= 0.05 and res["label"] == "PASS"
      and "REPORTED c2-100 goodput" in txt, (res["label"], res["p"]))
res, txt = run(synth(f={("c2-100", "wire_overhead"): 1.01}))
check("wire overhead +1 % at c2 (more egress per source datagram): FAIL with argmin c2 wire_overhead", res["label"] == "FAIL" and res["argmin"] == ("c2-100", "wire_overhead"), (res["label"], res["argmin"]))
res, txt = run(synth(f={("c1d-400", "goodput"): 0.80, ("c8-100", "lag_E_cli"): 1.5}))
check("the blind clauses decide nothing (c1d goodput -20 %, c8 lag_E_cli +50 %: PASS) and are printed with their median ratio and unadjusted p",
      res["label"] == "PASS" and "REPORTED c1d-400 goodput" in txt and "REPORTED c8-100 lag_E_cli" in txt and res["reported"][("c1d-400", "goodput")]["p"] <= 0.05, (res["label"], txt[-900:]))
check("the v2 rank-minp of the same rows is printed beside (continuity, decides nothing)", "V2-CONTINUITY" in txt and res["p_v2"] is not None)
short = synth()
short[-1]["tick_span_s"] = 12.0
res, txt = run(short)
check("a LIVE long row under 30 s of ticks (v2's VOID-SHORT rule, kept by v3): NO VERDICT, never PASS", res["label"] == "NO VERDICT" and "GATE-V3 PASS" not in txt, (res["label"], txt[-400:]))
nowire = synth()
nowire[50]["src"] = None
res, txt = run(nowire)
check("a LIVE c2 row with no wire overhead reading (a neutral rank fill otherwise): NO VERDICT, the row named",
      res["label"] == "NO VERDICT" and any("wire_overhead" in x for x in res["unread"]), (res["label"], res.get("unread")))
dnf = synth(f=CPU8)
for r in dnf:
    if r["cell"] == "c8-100" and r["arm"] == "S" and r["seed"] == "7" and r["rep"] == 2:
        r["dnf"] = True
res, txt = run(dnf)
check("a DNF candidate row is the worst rank on every clause of its cell (listed); one DNF in 12 does not decide the family by itself: A1 (no DNF, absolute) is the stack scorer's clause",
      res["bad_rows"] == [("c8-100", "S", "7", 2, "DNF")] and "c8-100 S s7 r2 DNF" in txt and res["p_true"][("c8-100", "goodput")] < run(synth(f=CPU8))[0]["p_true"][("c8-100", "goodput")],
      (res["bad_rows"], res["p_true"][("c8-100", "goodput")]))
miss = [r for r in synth() if not (r["cell"] == "c1d-400" and r["arm"] == "S" and r["seed"] == "42" and r["rep"] == 3)]
res, txt = run(miss)
check("a slot with no live row (voided and not replaced: the row is gone from the pool) is an incomplete design: NO VERDICT, never PASS",
      res["label"] == "NO VERDICT" and "INCOMPLETE DESIGN" in txt and "c1d-400 S 11/12" in txt, (res["label"], txt[-500:]))
try:
    g.score_v3(synth(), "B", "S", None, out=lambda s: None, n_perm=50)
    nodesign = False
except ValueError:
    nodesign = True
check("score_v3 refuses a missing design (the 41d guard's rule: never a silent PASS on a short pool)", nodesign)
try:
    g.report_guard(synth(), print, g.GUARD_DESIGN, clause_set="v3")
    refused = False
except ValueError:
    refused = True
check("the 41d report path refuses v3 (it would print the v2 header and labels): v3 is read through score_v3 only", refused)

# ── E: the CPU band's resolution (identical-seat c8 shifts of aa5 / aa7): EDGE within it, RESOLVED outside, the label unchanged ──
check("v3 states the CPU resolution: client 0.023, server 0.06 (GUARD_SETS['v3']['trade_res'])", g.GUARD_SETS["v3"]["trade_res"] == {"cpu_cli/GB": 0.023, "cpu_srv/GB": 0.06} and "trade_res" not in g.GUARD_SETS["v2"])
tr = g.trade_reading
check("trade_reading: RESOLVED iff |ratio - 1.12| > res (either side of the band), EDGE within it, UNREAD without a ratio",
      tr(1.05, "cpu_cli/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "RESOLVED" and tr(1.10, "cpu_cli/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "EDGE" and tr(1.15, "cpu_cli/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "RESOLVED"
      and tr(1.09, "cpu_srv/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "EDGE" and tr(1.05, "cpu_srv/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "RESOLVED" and tr(None, "cpu_srv/GB", 1.12, g.GUARD_SETS["v3"]["trade_res"]) == "UNREAD")
res, txt = run(synth(f={**CPU8, ("c2-100", "cpu_srv/GB"): 1.10, ("c8-100", "cpu_cli/GB"): 1.11}))
line = [x for x in txt.splitlines() if "TRADE-RESOLUTION" in x]
check("score_v3 prints the resolution and tags every trade ratio: c2 cpu_srv at ~1.10 (0.02 from the band, res 0.06) EDGE, c8 cpu_cli ~1.11 EDGE, CPU +8 % elsewhere (0.04 from the band; client res 0.023) RESOLVED for the client clauses, EDGE for the server ones",
      len(line) == 1 and "cpu_cli/GB 0.023, cpu_srv/GB 0.06" in line[0] and "c2-100 cpu_srv/GB 1.1" in line[0] and res["trade_reading"][("c2-100", "cpu_srv/GB")] == "EDGE" and res["trade_reading"][("c8-100", "cpu_cli/GB")] == "EDGE"
      and res["trade_reading"][("c1s-400", "cpu_cli/GB")] == "RESOLVED" and res["trade_reading"][("c1d-400", "cpu_srv/GB")] == "EDGE", (line, res["trade_reading"]))
check("... and the label is unchanged by EDGE (still TRADE: every ratio inside the band)", res["label"] == "TRADE", (res["label"], res["trade_ratios"]))

# ── D: the stored ledgers ────────────────────────────────────────────────────────────────────────────────
G1 = os.path.join(RAW, "hoff69", "69a", "g1", "ld.log")
G3 = os.path.join(RAW, "bbrrs69c", "69c1", "g3")


def load(paths):
    rows, _ = pp.rows_of(paths)
    return pp.apply_replacements(rows)[0]


g1 = load([G1])
g3 = load([os.path.join(G3, "ld.log")])      # G3 replaced no slot (repl-slots.txt is empty): no repl.log exists
r1 = g.statistic_rank(g1, "BASE", "CAND", cells=g.CELLS_GUARD, clause_set="v2")
r3 = g.statistic_rank(g3, "BASE", "CAND", cells=g.CELLS_GUARD, clause_set="v2")
check("v2 reproduces 69a G1's registered label: p = 0.0009, 22 clauses (reg-handoff-gate.md 18.1)", near(r1["p"], 0.0009, 5e-5) and len(r1["p_true"]) == 22, r1["p"])
check("v2 reproduces 69c1 G3's registered label: p = 0.0017, argmin c8 (reg-bbrrs-alone.md 14)", near(r3["p"], 0.0017, 5e-5) and r3["argmin"][0] == "c8-100", (r3["p"], r3["argmin"]))
wo = lambda rows, arm: sorted(x for x in (g.value(r, "c2-100", "wire_overhead") for r in g.live(rows, "c2-100", arm)) if x is not None)  # noqa: E731
b, s = wo(g1, "BASE"), wo(g1, "CAND")
import offbulk_rows  # noqa: E402
pairs = [(g.value(r, r["cell"], "wire_overhead"), offbulk_rows.wire_overhead(r)) for r in g1 if r["cell"] in ("c2-100", "c8-100") and r["status"] == "LIVE"]
check("one wire overhead: place41b's reading equals offbulk_rows.wire_overhead (the off-Bulk P clause) on every live c2 and c8 row of G1, both legs at c8",
      len(pairs) == 48 and all(a is not None and a == b for a, b in pairs), [p for p in pairs if p[0] != p[1]][:3])
check("the draft's wire overhead dry run on G1's c2 rows reproduces: B median 1.038-1.039 with rows 1.035-1.074, the stack (G) 1.035-1.036; 12 rows each",
      len(b) == 12 and len(s) == 12 and 1.0375 <= g.med(b) <= 1.0395 and 1.034 <= b[0] and b[-1] <= 1.075 and 1.0345 <= g.med(s) <= 1.0365, (g.med(b), b[0], b[-1], g.med(s)))
buf = []
v3 = g.score_v3(g1, "BASE", "CAND", g.GUARD_DESIGN, out=buf.append)
buf1 = list(buf)
print("     (69a G1 under v3, post hoc: %s p = %.3e, minus the CPU clauses p = %s, CPU ratios %s)" % (v3["label"], v3["p"], v3.get("p_minus_trade"),
      {"%s %s" % k: round(x, 3) for k, x in v3["trade_ratios"].items()}))
check("69a G1 under v3 (post hoc, the draft's prediction for stage G): TRADE -- the CPU clauses carry the family, every CPU ratio inside 1.12",
      v3["label"] == "TRADE" and all(x <= 1.12 for x in v3["trade_ratios"].values()), (v3["label"], v3["p"], v3.get("p_minus_trade"), v3.get("argmin_minus_trade")))
rel = lambda a, b: a is not None and abs(a - b) <= 1e-4 * b  # noqa: E731
check("v3 reads the EXACT null (4 x 853 776 labellings): G1 family p = 1.9911e-5 (Monte Carlo at 10 000 read 6.0e-4), minus the CPU clauses 0.95885 (argmin c1d lag_E_srv), every clause p >= 1/853 776",
      v3["method"] == "exact" and rel(v3["p"], 1.99114e-5) and rel(v3["p_minus_trade"], 0.958850) and v3["argmin"] == ("c1s-400", "cpu_cli/GB") and v3["argmin_minus_trade"] == ("c1d-400", "lag_E_srv")
      and "EXACT null over all 3415104" in "\n".join(buf1) and min(v3["p_true"].values()) >= 1 / 853776 - 1e-12, (v3["p"], v3["p_minus_trade"]))
buf = []
v3c = g.score_v3(g3, "BASE", "CAND", g.GUARD_DESIGN, out=buf.append)
print("     (69c1 G3 under v3, post hoc: %s p = %.3e, argmin %s)" % (v3c["label"], v3c["p"], v3c["argmin"]))
check("69c1 G3 (bbr_rs alone) under v3 still FAILS, c8 in-order delay and c8 goodput both at the exact floor p = 1/853 776 (bbr-scoring-audit.md 0.5: it fails at every margin); family p = 1.7569e-5, minus the CPU clauses 1.1713e-5",
      v3c["label"] == "FAIL" and abs(v3c["p_true"][("c8-100", "inorder_delay_mean")] - 1 / 853776) < 1e-12 and abs(v3c["p_true"][("c8-100", "goodput")] - 1 / 853776) < 1e-12
      and rel(v3c["p"], 1.75689e-5) and rel(v3c["p_minus_trade"], 1.17126e-5), (v3c["label"], v3c["argmin"], v3c["p"], v3c["p_minus_trade"]))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
