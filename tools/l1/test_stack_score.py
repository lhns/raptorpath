#!/usr/bin/env python3
"""The stack guard's scorer (stack_score.py) and the stack row parser (s_stack.py) on synthetic and stub-generated rows: stub G rows reach score_v3 with 18 clauses and nothing unread; the absolute clauses A1, A2 and A8
under form 5.2's four-case rule (four cases each); the core family with held cells; the combination precedence; GUARD-BLIND; a partial session reads NO VERDICT; the witness mutants of the parser.

Run: python3 test_stack_score.py   (a few stub-driver rows are generated in a temp dir)"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import copy
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_STACK_GROUPS", "LD_TEST_SEAMS"):      # a stub run exports the fast-mode seam: these tests pin the registered design
    os.environ.pop(_k, None)
import offbulk_family as fam  # noqa: E402
import place41b_score as pb  # noqa: E402
import plan_stack as ps  # noqa: E402
import stack_score as ss  # noqa: E402
import stub_rows_stack as stub  # noqa: E402

fails = 0
NP = 1000


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


quiet = lambda *_: None      # noqa: E731

# ── the parser's witnesses (the three registered red mutants, the scrub mutant, one clean row of every arm) ──
good = {a: stub.stub_row("stG", "c2-100", a) for a in ("B", "B2", "Z", "S", "F1")}
check("a clean stub row of every G arm reads LIVE with every witness", all(r["status"] == "LIVE" and not r["problems"] for r in good.values()), {a: (r["status"], r["problems"]) for a, r in good.items()})
check("rows carry the fields the scorers read (goodput, CPU, lags, bytes, in-order delay, tick span, src, [TRUTH] egress, b48 at G c2, hand_bind and timer_wanted on S / F1)",
      all(good["S"].get(k) is not None for k in ("mbps", "cpu_cli", "cpu_srv", "cli_lag_E", "srv_lag_E", "bytes", "inorder_mean", "tick_span_s", "src", "truth_egress_p0")) and good["S"]["b48"]["r2b"] == 0.0
      and good["S"]["hand_bind"] > 0 and good["F1"]["timer_wanted"] and not good["S"]["timer_wanted"] and good["F1"]["wakes_gb"] is not None)
r = stub.stub_row("stG", "c2-100", "S", bad="noecho")
check("red mutant 1: an S row without the bbr_rs echo -> VOID-WITNESS", r["status"] == "VOID-WITNESS", (r["status"], r["problems"]))
r = stub.stub_row("stG", "c2-100", "S", bad="inert")
check("red mutant 2: an S row with hand_bind 0 at G c2 -> VOID-INERT", r["status"] == "VOID-INERT", (r["status"], r["problems"]))
r = stub.stub_row("stG", "c2-100", "F1", bad="notimer")
check("red mutant 3: an F1 row without RWM_HOFF_TIMER_WANTED in [GATES] -> VOID-WITNESS", r["status"] == "VOID-WITNESS" and any("TIMER_WANTED" in p for p in r["problems"]), (r["status"], r["problems"]))
r = stub.stub_row("stG", "c2-100", "S", bad="leaktimer")
r2 = stub.stub_row("stG", "c2-100", "Z", extra_env={"RWM_HOFF_TIMER_WANTED": "1"})
r3 = stub.stub_row("stG", "c2-100", "B", extra_env={"RWM_HOFF_TIMER_WANTED": "1"})
check("scrub mutant: a TIMER_WANTED=1 that reaches an S or Z row (a shell export the scrub missed) voids it; BASE never prints the token so cannot carry it",
      r["status"] == "VOID-WITNESS" and r2["status"] == "VOID-WITNESS" and r3["status"] == "LIVE", (r["status"], r2["status"], r3["status"]))
r = stub.stub_row("stG", "c2-100", "S", bad="fsover")
check("fs_over > 0 on an S row is a STOP reading", bool(r["stop69"]), r["stop69"])
for st, cell, arm in (("stA", "c2-100", "S"), ("stR", "c2-100", "B"), ("stP", "c2-100", "F1"), ("stM", "c2-100", "S")):
    r = stub.stub_row(st, cell, arm)
    check(f"{st} {arm}: off-Bulk row LIVE with repair and rho witnesses", r["status"] == "LIVE", (r["status"], r["problems"]))
r = stub.stub_row("stA", "c2-100", "B", extra_env={"RWM_C_RELIABLE": "0"})
check("an off-Bulk row with rho < 1 (window_reliable false) -> VOID-RHO", r["status"] == "VOID-RHO", (r["status"], r["problems"]))
for arm in ("Boff", "Soff", "F1off"):
    r = stub.stub_row("stDB", "c2-100", arm)
    check(f"stage D {arm}: LIVE with no [DIAG] / [HOFF] line, both CPU fields and the controller echo", r["status"] == "LIVE" and not r["w69"]["n_diag"] and not r["w69"]["n_hoff"] and r["cpu_cli"] and r["cpu_srv"], (r["status"], r["problems"]))
r = stub.stub_row("stDB", "c2-100", "Soff", bad="nooffecho")
check("stage D: a diagnostics-off row without the controller echo reads VOID-WITNESS (the smoke aborts on it)", r["status"] == "VOID-WITNESS", (r["status"], r["problems"]))
r = stub.stub_row("stG", "c2-100", "S", extra_env={"RWM_QUIC_CC": "bbr"})
check("an S row that echoes quinn's BBR (env not applied) is VOID-WITNESS", r["status"] == "VOID-WITNESS", (r["status"], r["problems"]))

# ── stub G rows into score_v3: 18 clauses, nothing unread ──
rows = []
rng = random.Random(5)
for cell in ("c1s-400", "c1d-400", "c2-100", "c8-100"):
    for arm in ("B", "S"):
        base = stub.stub_row("stG", cell, arm)
        for sd in ("42", "7"):
            for rep in range(1, 7):
                x = copy.deepcopy(base)
                x["seed"], x["rep"] = sd, rep
                for k in ("mbps", "cpu_cli", "cpu_srv", "cli_lag_E", "srv_lag_E", "inorder_mean"):
                    if x.get(k) is not None:
                        x[k] *= 1 + rng.gauss(0, 0.005)
                rows.append(x)
res = pb.score_v3(rows, "B", "S", pb.GUARD_DESIGN, out=quiet, n_perm=NP)
check("parsed stub G rows go into score_v3: 18 scored clauses, unread empty", res["n_clauses"] == 18 and not res["unread"], (res["n_clauses"], res["unread"]))


# ── synthetic ledgers ──
def mk(cell, arm, sd, rep, stage="G", **kw):
    long_ = cell in ("c2-100", "c8-100")
    r = {"cell": cell, "store": "def", "arm": arm, "seed": sd, "rep": rep, "status": "LIVE", "dnf": False, "rc": 0, "problems": [], "stage": stage, "mbps": 800.0, "cpu_cli": 4.0, "cpu_srv": 5.0,
         "cli_lag_E": 900.0, "srv_lag_E": 900.0, "bytes": 600000000 if long_ else 400000000, "src": 400000, "truth_egress_p0": 415000, "inorder_mean": 4000.0, "tick_span_s": 48.0,
         "b48": {"r2b": 0.0}, "hand_bind": 0.6 if arm in ("S", "F1") else 0.1, "timer_wanted": arm == "F1",
         "plc_p0": 0.02, "truth_loss_p0": 0.02, "truth_lost_p0": 5000, "truth_egress_p1": 415000}
    r.update(kw)
    return r


def noisy(rows, seed=1, rel=0.004):
    rg = random.Random(seed)
    for r in rows:
        for k in ("mbps", "cpu_cli", "cpu_srv", "cli_lag_E", "srv_lag_E", "inorder_mean", "truth_egress_p0"):
            r[k] *= 1 + rg.gauss(0, rel)
    return rows


def ledger(stage, cells, arms, f=None, n=6):
    f = f or {}
    rows = []
    for cell in cells:
        for arm in arms:
            for sd in ("42", "7"):
                for rep in range(1, n + 1):
                    r = mk(cell, arm, sd, rep, stage)
                    for k, fac in (f.get((cell, arm)) or {}).items():
                        r[k] = r[k] * fac
                    rows.append(r)
    return noisy(rows)


GC = ("c1s-400", "c1d-400", "c2-100", "c8-100")


def cell_rows(stage, cell, bkw=None, skw=None, n=12):
    rows = []
    for arm, kw in (("B", bkw or {}), ("S", skw or {})):
        for i in range(n):
            rows.append(mk(cell, arm, "42" if i % 2 == 0 else "7", i // 2 + 1, stage, **dict((k, v(i) if callable(v) else v) for k, v in kw.items())))
    return rows


def absr(stage, rows):
    return ss.absolute({stage: rows}, owed={}, out=quiet)


# ── A1: every row completes ──
d1 = absr("R", cell_rows("R", "c2-100"))
check("A1 case 1: both arms complete -> nothing", not d1["fail"] and not d1["held"], d1)
d1 = absr("R", cell_rows("R", "c2-100", skw={"dnf": lambda i: i == 3}))
check("A1 case 2: an S row DNF, B complete -> ABS-FAIL", d1["fail"] == ["A1 R/c2-100"] and not d1["held"], d1)
d1 = absr("R", cell_rows("R", "c2-100", bkw={"status": lambda i: "VOID-RC" if i == 3 else "LIVE"}))
check("A1 case 3: a B crash, S complete -> a finding on main, the cell is HELD (S still read), no ABS-FAIL", not d1["fail"] and "R/c2-100" in d1["held"], d1)
d1 = absr("R", cell_rows("R", "c2-100", bkw={"dnf": lambda i: i == 3}, skw={"status": lambda i: "NO_DATA" if i == 5 else "LIVE"}))
check("A1 case 4: both fail -> a defect finding, the cell is HELD, no ABS-FAIL", not d1["fail"] and "R/c2-100" in d1["held"], d1)

# ── A2: R2b per row, median <= 0.05 and no row > 0.25, at G c2 / c8 and C ──
d2 = absr("G", cell_rows("G", "c2-100"))
check("A2 case 1: both arms collapse-free -> nothing", not d2["fail"] and not d2["held"], d2)
d2 = absr("G", cell_rows("G", "c2-100", skw={"b48": lambda i: {"r2b": 0.4 if i == 2 else 0.0}}))
check("A2 case 2: one S row at R2b 0.4 (> 0.25), B clean -> ABS-FAIL", d2["fail"] == ["A2 G/c2-100"], d2)
d2 = absr("G", cell_rows("G", "c2-100", bkw={"b48": lambda i: {"r2b": 0.4 if i < 7 else 0.0}}))
check("A2 case 3: B's median R2b above 0.05 (the latched-minimum defect), S clean -> HELD, no ABS-FAIL", not d2["fail"] and "G/c2-100" in d2["held"], d2)
d2 = absr("G", cell_rows("G", "c2-100", bkw={"b48": lambda i: {"r2b": 0.3 if i == 0 else 0.0}}, skw={"b48": lambda i: {"r2b": 0.3 if i == 1 else 0.0}}))
check("A2 case 4: both have a row above 0.25 -> a defect finding, HELD, no ABS-FAIL", not d2["fail"] and "G/c2-100" in d2["held"], d2)
d2 = absr("G", cell_rows("G", "c2-100", skw={"b48": None}))
check("A2: an S row with R2b unread cannot exclude a collapse: it fails the clause", d2["fail"] == ["A2 G/c2-100"], d2)
d2 = absr("G", cell_rows("G", "c1s-400", skw={"b48": lambda i: {"r2b": 0.4}}))
check("A2 is read at G c2 / c8 and C only: R2b is ignored at G c1s", not d2["fail"], d2)


# ── A8: T-loss fed / truth in [0.90, 1.10] ──
def loss(ratio_b_out=False, ratio_s_out=False, nb=12, ns=12):
    kb = {"plc_p0": lambda i: 0.0260 if (ratio_b_out and i < nb) else 0.02}
    ks = {"plc_p0": lambda i: 0.0260 if (ratio_s_out and i < ns) else 0.02}
    return cell_rows("G", "c2-100", bkw=kb, skw=ks)


d8 = absr("G", loss())
check("A8 case 1: both arms in [0.90, 1.10] -> nothing", not d8["fail"] and not d8["held"], d8)
d8 = absr("G", loss(ratio_s_out=True, ns=3))
check("A8 case 2: S out of band on several rows, B in band -> ABS-FAIL", d8["fail"] == ["A8 G/c2-100"], d8)
d8 = absr("G", loss(ratio_b_out=True, nb=12))
check("A8 case 3: B out of band, S in band -> a finding on main, HELD, no ABS-FAIL", not d8["fail"] and "G/c2-100" in d8["held"], d8)
d8 = absr("G", loss(ratio_b_out=True, ratio_s_out=True, nb=3, ns=3))
check("A8 case 4: both out of band -> a defect finding, HELD, no ABS-FAIL", not d8["fail"] and "G/c2-100" in d8["held"], d8)
rows8 = loss()
for r in rows8:
    r["truth_lost_p0"] = 200
d8 = absr("G", rows8)
check("A8: under the 1 000-datagram floor the legs pool, read once, and an under-floor pool is UNREAD-LOWCOUNT: the cell is held, never passed", "G/c2-100" in d8["held"] and not d8["fail"], d8)
one = loss(ratio_s_out=True, ns=1)
d8 = ss.absolute({"G": one}, owed={}, out=quiet)
check("A8: ONE S row out of band does not fail (the scorer's own rule needs a second reading): HOLD-CONFIRM", d8["verdict"] == "HOLD-CONFIRM" and not d8["fail"], d8)

# ── combination, precedence ──
check("combine: PASS only if every part passes; TRADE if one reads TRADE and none fails; a FAIL or ABS-FAIL wins; a missing part is NO VERDICT",
      ss.combine([("a", "PASS"), ("b", "PASS")]) == "PASS" and ss.combine([("a", "TRADE"), ("b", "PASS")]) == "TRADE" and ss.combine([("a", "TRADE"), ("b", "FAIL")]) == "FAIL"
      and ss.combine([("a", "ABS-FAIL"), ("b", "FAIL")]) == "ABS-FAIL" and ss.combine([("a", "PASS"), ("b", "NO VERDICT")]) == "NO VERDICT" and ss.combine([("a", "UNSCOREABLE"), ("b", "PASS")]) == "NO VERDICT"
      and ss.combine([("a", "HOLD-CONFIRM"), ("b", "NO VERDICT")]) == "HOLD-CONFIRM" and ss.combine([("a", "PASS-AFTER-CONFIRMATION")]) == "PASS" and ss.combine([("a", "GUARD-BLIND"), ("b", "TRADE")]) == "GUARD-BLIND")

# ── the G ledger with one S DNF but CPU in band: score_v3 reads TRADE, the label is ABS-FAIL through A1 ──
cpu = {(c, "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08} for c in GC}
g = ledger("G", GC, ("B", "S"), f=cpu)
a = ss.score_session({"G": g}, n_perm=NP, owed={}, out=quiet)
gl = dict(a["parts"])["G v3"]
check("G ledger, CPU +8 % on every CPU clause and nothing else: score_v3 reads TRADE (a clean row set)", gl == "TRADE", gl)
dn = [r for r in g if r["cell"] == "c2-100" and r["arm"] == "S"][0]
dn["dnf"] = True
lines = []
a = ss.score_session({"G": g}, n_perm=NP, owed={}, out=lines.append)
gl2 = dict(a["parts"])["G v3"]
check("the same ledger with one S DNF: the label is ABS-FAIL through A1 whatever G's own part reads (a DNF is the worst rank on every clause: the exact null may read FAIL where the Monte Carlo read TRADE), and the text carries the line", gl2 in ("TRADE", "PASS", "FAIL") and a["label"] == "ABS-FAIL"
      and any("STACK-LABEL ABS-FAIL" in x for x in lines) and "A1 G/c2-100" in a["absolute"]["fail"], (gl2, a["label"], a["absolute"]["fail"]))

# ── the core family with held cells ──
CC = {"A": ("c2-100", "c8-100"), "R": ("c2-100",), "P": ("c2-100",), "M": ("c2-100",)}


def core_ledger(f=None):
    f = f or {}
    st = {}
    for s, cells in CC.items():
        arms = ("B", "Z", "S", "F1") if s == "P" else ("B", "Z", "S")
        st[s] = ledger(s, cells, arms, f={(c, a): v for (s_, c, a), v in f.items() if s_ == s})
        if s == "A":      # stage A's second BASE seat runs at c8 only
            st[s] += ledger(s, ("c8-100",), ("B2",), f={(c, a): v for (s_, c, a), v in f.items() if s_ == s})
    return st


stages = core_ledger()
lines = []
a = ss.score_session({"A": stages["A"], "R": stages["R"], "P": stages["P"], "M": stages["M"]}, n_perm=NP, owed={}, out=lines.append)
cr = a["core"]["res"]
check("an A/A core: A c8 is a held (veto) pool and A c2 / R / P / M are scored; no ACTS is ever supplied", cr.stage_cells[("A", "c8-100")]["role"] == "veto" and cr.stage_cells[("A", "c2-100")]["role"] == "scored"
      and cr.stage_cells[("R", "c2-100")]["role"] == "scored" and a["core"]["verdict"] == "PASS" and not cr.acts, (a["core"]["verdict"], {k: v["role"] for k, v in cr.stage_cells.items()}))
check("the session text carries CALIBRATION-AFTER, A3-A7 NOT-BUILT and a STACK-LABEL line, and an absent G / C reads NO VERDICT, never PASS",
      any("CALIBRATION-AFTER" in x for x in lines) and any("A3-A7 NOT-BUILT" in x for x in lines) and lines[-1].startswith("STACK-LABEL") and a["label"] == "NO VERDICT", (lines[-1:], a["label"]))
stages = core_ledger({("A", "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08}, ("R", "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08}, ("P", "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08}, ("M", "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08}})
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("core: CPU +8 % on S at every core cell and nothing else -> TRADE (every ratio inside 1.12)", a["core"]["verdict"] == "TRADE", (a["core"]["verdict"], a["core"]["res"].fired))
stages = core_ledger({("A", "c2-100", "S"): {"cpu_cli": 1.15, "cpu_srv": 1.15}})
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("core: CPU +15 % at A c2 (outside the band): never TRADE; the family fails and waits for its confirmation run (HOLD-CONFIRM) -- G has none, the core prints it", a["core"]["verdict"] == "HOLD-CONFIRM" and a["label"] == "HOLD-CONFIRM", (a["core"]["verdict"], a["label"]))
stages = core_ledger({("R", "c2-100", "S"): {"mbps": 0.9}})
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("core: R c2 goodput -10 % is a family clause (not a trade): HOLD-CONFIRM", a["core"]["verdict"] == "HOLD-CONFIRM", a["core"]["verdict"])
# a held cell from the absolute clauses vetoes at the core
stages = core_ledger()
for r in stages["A"]:
    if r["cell"] == "c2-100" and r["arm"] == "B" and r["rep"] == 1 and r["seed"] == "42":
        r["status"] = "VOID-RC"
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("a B crash at A c2 (a finding on main, S complete) holds the cell: it vetoes at the core", a["core"]["res"].stage_cells[("A", "c2-100")]["role"] == "veto" and "A/c2-100" in a["absolute"]["held"], (a["core"]["res"].stage_cells[("A", "c2-100")]["role"]))

# ── GUARD-BLIND, partial sessions ──
sl = ledger("G", GC, ("B", "S", "F1"))
for r in sl:
    if r["arm"] in ("S", "F1"):
        r["hand_bind"] = 0.0
        r["timer_wanted"] = False
lines = []
a = ss.score_session({"G": sl}, n_perm=NP, owed={}, out=lines.append)
check("a silent gate (no S row with hand_bind > 0): GUARD-BLIND gate sets the label's part; a silent F1 is printed and changes nothing", any(l.startswith("GUARD-BLIND gate") for l in lines) and any(l.startswith("GUARD-BLIND F1") for l in lines)
      and ("gate member", "GUARD-BLIND") in a["parts"] and not any(n == "F1" for n, _ in a["parts"]), a["parts"])
sl = ledger("G", GC, ("B", "B2", "Z", "S", "F1"))
for r in sl:
    if r["arm"] == "F1":
        r["timer_wanted"] = False
lines = []
a = ss.score_session({"G": sl}, n_perm=NP, owed={}, out=lines.append)
check("a silent F1 alone changes no part: the label stays what G and the rest read", ("gate member", "GUARD-BLIND") not in a["parts"] and any(l.startswith("GUARD-BLIND F1") for l in lines), a["parts"])
check("G rows with B2, Z, F1 report B2-vs-B and Z-vs-B at v2 and F1-vs-S medians (reported, deciding nothing)", any("REPORTED B2-vs-B" in l and "v2 rank-minp" in l for l in lines) and any("REPORTED F1-vs-S" in l for l in lines), [l for l in lines if "REPORTED" in l][:4])

# ── the exact null, the CPU resolution and B2 against B at A c8 ──
stages = core_ledger({("A", "c2-100", "S"): {"cpu_cli": 1.10, "cpu_srv": 1.10}, ("R", "c2-100", "S"): {"cpu_cli": 1.03, "cpu_srv": 1.03}})
lines = []
a = ss.score_session(stages, n_perm=NP, owed={}, out=lines.append)
fm = a["core"]["res"].family
check("the stack scorer scores the core family on the exact null (method exact, the labellings counted, n_perm ignored)", fm["method"] == "exact" and fm["n_perm"] >= 924 * 924 and any(l.startswith("CORE-FAMILY") and "null=exact" in l for l in lines), (fm["method"], fm["n_perm"]))
tl = [l for l in lines if l.startswith("CORE-TRADE-RESOLUTION")]
tag = lambda stage, clause: next((l for l in tl if l.startswith(f"CORE-TRADE-RESOLUTION {stage}/c2-100 {clause} ")), "")      # noqa: E731
check("every core trade clause prints its CPU resolution: A c2 at S/B ~1.10 is EDGE (0.02 from the band), R c2 at ~1.03 RESOLVED; the label is not changed by it",
      len(tl) == 8 and ": EDGE " in tag("A", "cpu_cli/GB") and ": EDGE " in tag("A", "cpu_srv/GB") and ": RESOLVED " in tag("R", "cpu_cli/GB") and ": RESOLVED " in tag("R", "cpu_srv/GB") and a["core"]["verdict"] == "TRADE", (tl, a["core"]["verdict"]))
check("B2 against B at A c8 is reported beside the core (exact null, identity variant, per clause) and decides nothing: an A/A reads IDENTICAL, the core verdict unchanged",
      a["core"]["b2"] is not None and a["core"]["b2"]["verdict"] == "IDENTICAL" and any(l.startswith("REPORTED B2-vs-B A/c8-100 (") and "exact null" in l and "decides nothing" in l for l in lines)
      and any(l.startswith("REPORTED B2-vs-B A/c8-100 goodput ") for l in lines), [l for l in lines if "B2-vs-B" in l][:3])
stages_b2 = core_ledger()
for r in stages_b2["A"]:
    if r["arm"] == "B2":
        r["cpu_cli"] *= 1.3
        r["cpu_srv"] *= 1.3
lines = []
a2 = ss.score_session(stages_b2, n_perm=NP, owed={}, out=lines.append)
check("a B2 that differs from B (client and server CPU +30 % at A c8) is reported as such (not IDENTICAL) and the label is the core's, as without B2", a2["core"]["b2"]["verdict"] != "IDENTICAL" and a2["core"]["verdict"] == "PASS"
      and a2["label"] == ss.score_session(core_ledger(), n_perm=NP, owed={}, out=quiet)["label"], (a2["core"]["b2"], a2["core"]["verdict"], a2["label"]))
lines = []
ss.score_session({s: v for s, v in core_ledger().items() if s != "A"}, n_perm=NP, owed={}, out=lines.append)
check("without stage A rows there is nothing to report (no crash)", not any("B2-vs-B A/c8-100 (" in l for l in lines))
gl = []
ss.stage_g(ledger("G", GC, ("B", "S")), NP, gl.append)
check("stage G is read on the exact null by default (the v3 header names it); the registered v2 continuity line stays Monte Carlo", any("the EXACT null over all" in l for l in gl) and any("V2-CONTINUITY" in l for l in gl), gl[:2])

# ── stage R: the R4 arm (bbr_rs alone, gate off), the reported per-row readings, the named owner trade (Realtime goodput, lower band 0.98) ──
import s_stack as sk  # noqa: E402

r = stub.stub_row("stR", "c2-100", "R4")
check("R4 row (bbr_rs echo, [GATES] without RWM_HOFF_GATE=1, [HOFF] gate=off): LIVE, no hand_bind requirement", r["status"] == "LIVE" and not r["problems"] and not r["stop69"], (r["status"], r["problems"]))
r = stub.stub_row("stR", "c2-100", "R4", extra_env={"RWM_HOFF_GATE": "1"})
check("red: an R4 row whose gate switch leaked (RWM_HOFF_GATE=1 in [GATES], gate=on under DIAG) is VOID-WITNESS", r["status"] == "VOID-WITNESS" and any("RWM_HOFF_GATE=1" in p for p in r["problems"]) and any("gate=on" in p for p in r["problems"]), (r["status"], r["problems"]))
r = stub.stub_row("stR", "c2-100", "R4", extra_env={"RWM_QUIC_CC": "bbr"})
check("red: an R4 row without the bbr_rs echo is VOID-WITNESS", r["status"] == "VOID-WITNESS" and any("cc-echo" in p for p in r["problems"]), (r["status"], r["problems"]))
r = stub.stub_row("stR", "c2-100", "R4", extra_env={"RWM_HOFF_TIMER_WANTED": "1"})
check("red: the F1 timer switch reaching an R4 row is VOID-WITNESS (scrubbed as on B)", r["status"] == "VOID-WITNESS", (r["status"], r["problems"]))


def tick_lines(n, src_per_s=100, cod_per_s=10, ack_per_s=90):
    return [f"[DIAG] t={t}.0s cum={src_per_s * t}/{cod_per_s * t}/{ack_per_s * t}" for t in range(1, n + 1)]


rr = sk.r_readings(tick_lines(12))
check("r_readings on a synthetic tick series (100 src, 10 cod, 90 acked per second, ticks 1..12 s): sent / acked at 2 s and 5 s, the 5-11 s rate, the whole-row coded share",
      rr == {"src_t2": 200.0, "ack_t2": 180.0, "src_t5": 500.0, "ack_t5": 450.0, "src_rate_5_11": 100.0, "coded_share_whole": 120 / 1320}, rr)
rr = sk.r_readings(["[DIAG] t=1.5s cum=150/15/135", "[DIAG] t=2.5s cum=250/25/225", "[DIAG] t=6.0s cum=600/60/540"])
check("r_readings interpolates linearly between ticks (2 s lies between 1.5 and 2.5) and reads None, never 0, beyond the last tick (no 11 s tick: no rate) or before the first",
      rr["src_t2"] == 200.0 and rr["ack_t2"] == 180.0 and rr["src_t5"] is not None and rr["src_rate_5_11"] is None and sk.r_readings(["[DIAG] t=3.0s cum=300/30/270"])["src_t2"] is None, rr)
rr = sk.r_readings([])
check("r_readings on a row with no [DIAG] ticks: every field None", all(v is None for v in rr.values()) and set(rr) == set(ss.R_READINGS), rr)
rr = sk.r_readings(["[DIAG] t=1.0s cum=100/50/90", "[DIAG] t=2.0s cum=200/100/180"])
check("the whole-row coded share counts start-up repair: cod / (cod + src) over the last tick = 1/3 on a row with 50 coded per 100 source from t = 0", abs(rr["coded_share_whole"] - 100 / 300) < 1e-12, rr)
for arm in ("B", "Z", "S", "R4"):
    r = stub.stub_row("stR", "c2-100", arm)
    check(f"stage R {arm} stub row: every reported reading is non-null", set(r["r_read"]) == set(ss.R_READINGS) and all(v is not None for v in r["r_read"].values()), r.get("r_read"))
check("only stage R rows carry r_read", "r_read" not in stub.stub_row("stA", "c2-100", "S") and "r_read" not in stub.stub_row("stG", "c2-100", "S"))

# the stack scorer prints the readings per arm and R4/B, S/R4 per clause
st_r = core_ledger()
rows_r = st_r["R"] + ledger("R", ("c2-100",), ("R4",))
for x in rows_r:
    x["r_read"] = {k: 1000.0 + (3 if x["arm"] == "R4" else 0) for k in ss.R_READINGS}
lines = []
ss.reported_r(rows_r, lines.append)
check("reported_r prints, per arm (B, Z, S, R4) and per reading, n / median / range, and R4/B and S/R4 per clause with the cell medians",
      sum(1 for x in lines if x.startswith("REPORTED R-READ")) == 4 * len(ss.R_READINGS) and any(x.startswith("REPORTED R-READ R4 src_t2 n=12/12 median 1003 range 1003..1003") for x in lines)
      and any(x.startswith("REPORTED R4/B R/c2-100 goodput ") for x in lines) and any(x.startswith("REPORTED S/R4 R/c2-100 cpu_cli/GB ") for x in lines) and sum(1 for x in lines if "R4/B" in x) == 7, lines[:3])
lines = []
ss.reported_r(st_r["R"], lines.append)
check("without R4 rows: one line says so, nothing is computed", lines[-1] == "REPORTED R4-vs-B / S-vs-R4: no R4 rows")
lines = []
a = ss.score_session(core_ledger(), n_perm=NP, owed={}, out=lines.append)
check("score_session carries the R4 readings and R4's rows never enter the core family (S against B only): the A/A verdict stays PASS and no R4 clause is scored", any(x.startswith("REPORTED R4/B") for x in lines) is False and a["core"]["verdict"] == "PASS", a["core"]["verdict"])
st4 = core_ledger()
st4["R"] = st4["R"] + ledger("R", ("c2-100",), ("R4",), f={("c2-100", "R4"): {"mbps": 0.5}})
for x in st4["R"]:
    if x["arm"] == "R4":
        x["r_read"] = {k: 1.0 for k in ss.R_READINGS}
lines = []
a = ss.score_session(st4, n_perm=NP, owed={}, out=lines.append)
check("an R4 with half the goodput changes no verdict (reported, never scored) and is printed R4/B", a["core"]["verdict"] == "PASS" and any(x.startswith("REPORTED R4/B R/c2-100 goodput") and "ratio=0.5" in x for x in lines), a["core"]["verdict"])

# the named owner trade: R c2 goodput S/B >= 0.98 (a lower band, goodput is higher-is-better)
check("the core trade list carries R c2 goodput with the lower band 0.95 (the owner, 2026-12-04) and its owner name", ss.REALTIME_GOODPUT in ss.CORE_TRADE and ss.REALTIME_GOODPUT[3] == 0.95 and ss.REALTIME_GOODPUT[5] == "Realtime goodput, owner 2026-12-04")
stages = core_ledger({("R", "c2-100", "S"): {"mbps": 0.96}})
lines = []
a = ss.score_session(stages, n_perm=NP, owed={}, out=lines.append)
fm = a["core"]["res"].family
check("R c2 goodput S/B 0.96 (inside the 0.95 band) is the only failure: the family fails, minus the trade it reads clean, the label is TRADE and names 'Realtime goodput, owner 2026-12-04'",
      a["core"]["verdict"] == "TRADE" and fm["trade_ok"] and fm["trade_names"] == ["Realtime goodput, owner 2026-12-04"] and any(x.startswith("CORE-TRADE-NAMED Realtime goodput, owner 2026-12-04") for x in lines)
      and not any(x.startswith("named owner trade:") for x in lines), (a["core"]["verdict"], fm.get("p"), fm.get("p_minus_trade"), fm.get("trade"), [x for x in lines if "TRADE" in x]))
stages = core_ledger({("R", "c2-100", "S"): {"mbps": 0.93}})
lines = []
a = ss.score_session(stages, n_perm=NP, owed={}, out=lines.append)
fm = a["core"]["res"].family
check("R c2 goodput S/B 0.93 (below 0.95) is not a trade: the family's own rule stands (HOLD-CONFIRM, FAIL once confirmed) and the line 'named owner trade: Realtime goodput below 0.95' is printed",
      a["core"]["verdict"] in ("HOLD-CONFIRM", "FAIL") and not fm["trade_ok"] and any(x.startswith("named owner trade: Realtime goodput below 0.95") for x in lines) and not any(x.startswith("CORE-TRADE-NAMED") for x in lines), (a["core"]["verdict"], [x for x in lines if "owner" in x]))
stages = core_ledger({("R", "c2-100", "S"): {"mbps": 0.96}, ("A", "c2-100", "S"): {"cpu_cli": 1.30}})
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("goodput inside the band plus a failure that is no trade (client CPU +30 % at A c2, outside 1.12): not TRADE", a["core"]["verdict"] != "TRADE" and not a["core"]["res"].family["trade_ok"], a["core"]["verdict"])
stages = core_ledger({("A", "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08}, ("R", "c2-100", "S"): {"mbps": 0.99}})
a = ss.score_session(stages, n_perm=NP, owed={}, out=quiet)
check("goodput S/B 0.99 and CPU +8 %: every trade ratio inside its band, the label TRADE", a["core"]["verdict"] == "TRADE", a["core"]["verdict"])

# ── the owner's PROMOTE rule (2026-12-04) ──
def decision(fcore=None, fg=None, dnf_c=False):
    st = core_ledger(fcore)
    st.pop("M")
    st["G"] = ledger("G", GC, ("B", "S"), f=fg or {})
    st["C"] = ledger("C", ("c1s-400", "c1d-400"), ("B", "S"))
    for r in st["C"]:      # the A2 exposure witness: a latched minimum and ProbeRtt on every S row (stage C)
        r["b48"] = {"r2b": 0.0, "legs": [{"active_n": 5}], "qcc": [{"qmin_us_last": 300, "qrn_last": 3}]}
    if dnf_c:
        [r for r in st["C"] if r["arm"] == "S"][0]["dnf"] = True
    return st


cpu8 = {(s, "c2-100", "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08} for s in ("A", "P")}      # A c8 is a veto pool with no CPU trade clause: CPU moves only where it is a trade
lines = []
a = ss.score_session(decision({**cpu8, ("R", "c2-100", "S"): {"mbps": 0.96}}, {(c, "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08} for c in GC}), n_perm=NP, owed={}, out=lines.append)
check("PROMOTE yes: sessions 1 and 2 (G C A R P) read TRADE with CPU +8 % and Realtime goodput 0.96, every row finished, no collapse", a["promote"] and a["label"] == "TRADE" and any(x.startswith("PROMOTE yes") for x in lines),
      (a["label"], a["promote_why"], a["parts"], [x for x in lines if "HOLD" in x or "FAIL" in x][:6]))
a = ss.score_session(decision({("R", "c2-100", "S"): {"mbps": 0.93}}), n_perm=NP, owed={}, out=quiet)
check("PROMOTE no: Realtime goodput 0.93 < 0.95", not a["promote"] and any("R/c2-100 goodput" in x for x in a["promote_why"]), a["promote_why"])
a = ss.score_session(decision({("A", "c2-100", "S"): {"cpu_cli": 1.15}}), n_perm=NP, owed={}, out=quiet)
check("PROMOTE no: client CPU +15 % at A c2 (> 1.12)", not a["promote"] and any("A/c2-100 cpu_cli/GB" in x for x in a["promote_why"]), a["promote_why"])
a = ss.score_session(decision(dnf_c=True), n_perm=NP, owed={}, out=quiet)
check("PROMOTE no: an S row that does not finish (a DNF at C)", not a["promote"] and any("S does not finish" in x for x in a["promote_why"]), a["promote_why"])
st = decision()
st["M"] = core_ledger()["M"]
a = ss.score_session(st, n_perm=NP, owed={}, out=quiet)
check("PROMOTE no when a session-3 stage is mixed in (the decision reads sessions 1 and 2 only), and no when a decision stage is missing",
      not a["promote"] and any("session-3" in x for x in a["promote_why"]) and not ss.score_session({"G": decision()["G"]}, n_perm=NP, owed={}, out=quiet)["promote"], a["promote_why"])

check("the CPU clauses PROMOTE reads: G's v3 trade clauses (no c1s cpu_srv) and A / R / P c2, both CPU clauses; never M, never A c8",
      set(ss.promote_cpu_clauses({"G": decision()["G"]})) == {("G", c, k) for c in GC for k in ("cpu_cli/GB", "cpu_srv/GB") if (c, k) != ("c1s-400", "cpu_srv/GB")}
      | {(s, "c2-100", k) for s in "ARP" for k in ("cpu_cli/GB", "cpu_srv/GB")}, ss.promote_cpu_clauses({"G": decision()["G"]}))
lines = []
a = ss.score_session(decision({("A", "c2-100", "S"): {"cpu_cli": 1.13}}), n_perm=NP, owed={}, out=lines.append)
check("EDGE above the cap: client CPU 1.13 at A c2 is within the identical-seat shift (0.023) of 1.12, but its point estimate is above: no PROMOTE",
      not a["promote"] and any(x.startswith("PROMOTE-EDGE A/c2-100 cpu_cli/GB") and "outside" in x for x in lines), a["promote_why"])
lines = []
a = ss.score_session(decision({("A", "c2-100", "S"): {"cpu_cli": 1.11}}), n_perm=NP, owed={}, out=lines.append)
check("EDGE below the cap: client CPU 1.11 at A c2 counts inside on its point estimate; the session-3 reporting line is printed",
      not any("cpu_cli" in x for x in a["promote_why"]) and any(x.startswith("PROMOTE-EDGE A/c2-100 cpu_cli/GB") and "inside" in x for x in lines) and any(x.startswith("SESSION-3 reported only") for x in lines), a["promote_why"])

# the confirmation run is an input: none given -> a family fail reads HOLD-CONFIRM (PROMOTE no); a registered run that clears -> PASS-AFTER-CONFIRMATION
st = decision({("A", "c2-100", "S"): {"cpu_cli": 1.30}})
a = ss.score_session(st, n_perm=NP, owed={}, out=quiet)
check("no confirmation given: a family fail reads HOLD-CONFIRM and PROMOTE names the label", a["core"]["verdict"] == "HOLD-CONFIRM" and any(x.startswith("label HOLD-CONFIRM") for x in a["promote_why"]), (a["core"]["verdict"], a["promote_why"]))
a = ss.score_session(st, n_perm=NP, owed={}, out=quiet, confirm={"p": 0.5})
check("a registered confirmation run that clears: the core reads PASS-AFTER-CONFIRMATION, the label no longer blocks PROMOTE (the CPU reading still does)",
      a["core"]["verdict"] == "PASS-AFTER-CONFIRMATION" and not any(x.startswith("label") for x in a["promote_why"]) and any("cpu_cli" in x for x in a["promote_why"]), (a["core"]["verdict"], a["promote_why"]))
one = loss(ratio_s_out=True, ns=1)
check("A8, one S row out of band: no confirmation -> HOLD-CONFIRM; confirmation clear -> PASS; seen again -> ABS-FAIL",
      ss.absolute({"G": one}, owed={}, out=quiet)["verdict"] == "HOLD-CONFIRM" and ss.absolute({"G": one}, owed={}, out=quiet, confirm={"abs": {"G/c2-100": False}})["verdict"] == "PASS"
      and ss.absolute({"G": one}, owed={}, out=quiet, confirm={"abs": {"G/c2-100": True}})["verdict"] == "ABS-FAIL")

# ── before scoring (Fable's review of 1bb3b7ac): mut.py's mutations, each reads NO VERDICT / no PROMOTE where the scorer used to read TRADE and PROMOTE yes ──
import copy  # noqa: E402
import plan_stack as ps  # noqa: E402


def base_dec():
    return decision({**cpu8, ("R", "c2-100", "S"): {"mbps": 0.96}}, {(c, "S"): {"cpu_cli": 1.08, "cpu_srv": 1.08} for c in GC})


def sess(st, **kw):
    lines = []
    a = ss.score_session(st, n_perm=NP, owed={}, out=lines.append, **kw)
    return a, lines


a, _ = sess(base_dec())
check("M0 control: the base decision ledger reads TRADE, PROMOTE yes", a["label"] == "TRADE" and a["promote"], (a["label"], a["promote_why"], a["parts"]))
# 4 / 6: the ledger against the plan
full = [{"cell": c, "arm": ar, "seed": sd, "rep": int(rp), "status": "LIVE"} for c, ar, sd, rp in ps.expect_slots("stP")]
check("ledger_check: a full P ledger with LD-BATTERY-DONE has no problem", ss.ledger_check("P", full, "LD-BATTERY-DONE tag=ld") == [], ss.ledger_check("P", full, "LD-BATTERY-DONE"))
cut = [r for r in full if r["rep"] <= 5]
pr = ss.ledger_check("P", cut, "")
check("M4 ledger_check: P cut at 10 groups and no LD-BATTERY-DONE -> both named", any(x.startswith("cut:") for x in pr) and any("LD-BATTERY-DONE" in x for x in pr), pr)
vd = copy.deepcopy(full)
vd[0]["status"] = "VOID-WITNESS"
check("ledger_check: a slot ending in an unreplaced void is incomplete", any(x.startswith("incomplete:") for x in ss.ledger_check("P", vd, "LD-BATTERY-DONE")), ss.ledger_check("P", vd, "LD-BATTERY-DONE"))
a, _ = sess(base_dec(), ledger_problems={"P": pr})
check("M4: a cut decision stage -> NO VERDICT, PROMOTE no", a["label"] == "NO VERDICT" and not a["promote"], (a["label"], a["promote_why"]))
# 5: the A2 exposure witness at C
st = base_dec()
for r in st["C"]:
    r["b48"] = {"r2b": 0.0, "qcc": [{"qrn_last": 0, "qmin_us_last": 90000}]}
a, lines = sess(st)
check("M9: C's S rows never exposed (qmin 90 ms, qrn 0) -> EXPOSURE NOT-EXPOSED, NO VERDICT, PROMOTE no", a["label"] == "NO VERDICT" and not a["promote"] and any(x.startswith("EXPOSURE C/") and "NOT-EXPOSED" in x for x in lines), (a["label"], a["parts"]))
# 7: STOP read from the rows
st = base_dec()
[r for r in st["G"] if r["arm"] == "S" and r["cell"] == "c2-100"][0]["stop69"] = ["fs_over=7"]
a, lines = sess(st)
check("M3: an S row with stop69 (fs_over) and no --stops -> the STOP is read from the rows, PASS withheld, PROMOTE no", a["label"] == "NO VERDICT" and not a["promote"] and any(x.startswith("STOP read from the rows") for x in lines), (a["label"], a["parts"]))
# 8: an unread held pool
st = base_dec()
for r in st["A"]:
    if r["arm"] == "S" and r["cell"] == "c8-100" and r["rep"] <= 2:
        r["status"] = "VOID-INERT"
a, lines = sess(st)
check("M5c: A c8 with 8 live S rows (< 10) -> HELD-UNREAD, NO VERDICT, PROMOTE no", a["label"] == "NO VERDICT" and not a["promote"] and any(x.startswith("HELD-UNREAD A/c8-100") for x in lines), (a["label"], a["parts"]))
# 9: A1 / A2 over every S row run
st = base_dec()
x = [r for r in st["G"] if r["arm"] == "S" and r["cell"] == "c8-100"][0]
v = copy.deepcopy(x)
v["dnf"] = True
st["G"].insert(0, v)
a, _ = sess(st)
check("M6: an S DNF superseded by a later row in the same slot -> A1 ABS-FAIL, PROMOTE no", a["label"] == "ABS-FAIL" and not a["promote"] and "A1 G/c8-100" in a["absolute"]["fail"], (a["label"], a["absolute"]["fail"]))
st = base_dec()
x = [r for r in st["C"] if r["arm"] == "S" and r["cell"] == "c1s-400"][0]
v = copy.deepcopy(x)
v["status"] = "VOID-WITNESS"
v["b48"] = dict(v["b48"], r2b=0.6)
st["C"].insert(st["C"].index(x), v)
a, _ = sess(st)
check("M2: a collapsed S row (R2b 0.6) voided by a witness, then replaced -> A2 still reads it: ABS-FAIL, PROMOTE no", a["label"] == "ABS-FAIL" and not a["promote"] and "A2 C/c1s-400" in a["absolute"]["fail"], (a["label"], a["absolute"]["fail"]))
# 10: P or R missing
for miss in ("P", "R"):
    st = base_dec()
    st.pop(miss)
    a, _ = sess(st)
    check(f"M7: {miss} missing -> STACK-LABEL NO VERDICT, PROMOTE no", a["label"] == "NO VERDICT" and not a["promote"], (a["label"], a["parts"]))
# lower: the exact null on an empty pool
try:
    pb.exact_minp([{"key": "x", "groups": {"42": []}, "k": {"42": 0}, "true": [], "clauses": [("goodput", "one")], "scores": {"goodput": []}}])
    ok = False
except pb.EmptyPool:
    ok = True
except Exception:      # noqa: BLE001
    ok = False
check("exact_minp on an empty pool raises EmptyPool (the scorer reads NO VERDICT), never IndexError", ok)
# lower: bin_sha against PIN_SHA
check("sha_check: a row whose bin_sha is not its seat's PIN_SHA is named; a matching one is not",
      ss.sha_check([{"cell": "c2-100", "arm": "S", "seed": "42", "rep": 1, "bin_sha": ps.PIN_SHA["CAND"]}]) == [] and len(ss.sha_check([{"cell": "c2-100", "arm": "B", "seed": "42", "rep": 1, "bin_sha": ps.PIN_SHA["CAND"]}])) == 1)

print("FAILS", fails)
sys.exit(1 if fails else 0)
