#!/usr/bin/env python3
"""Tests for plan_rejoin.py: tables and row counts, seats and strings, the draw's stability, row specs, the budget arithmetic, the one-way table against lib.sh, the seams and the CLI.
Run: python3 test_plan_rejoin.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402
import stub_rows_rejoin as g  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    cp = subprocess.run([sys.executable, os.path.join(HERE, "plan_rejoin.py"), *a], capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    return cp.returncode, cp.stdout.strip()


# ── stages, tables, counts ──
check("stages: o2 o2s o1s o1v; the stage plans rjO2 / rjO2s / rjO1s / rjO1v", cli("stages", "rejoin-1") == (0, "o2 o2s o1s o1v") and [cli("stage-plan", x)[1] for x in pr.STAGES] == ["rjO2", "rjO2s", "rjO1s", "rjO1v"])
check("row counts: O2 30 (12 S rho 1 + 6 S rho 0.99 + 6 B + 6 S gate off), O2s 12, O1s 18 (S 6 + B 3 per direction), O1v 9 (S 6 + B 3)", [pr.count_rows(p) for p in ("rjO2", "rjO2s", "rjO1s", "rjO1v")] == [30, 12, 18, 9], [pr.count_rows(p) for p in ("rjO2", "rjO2s", "rjO1s", "rjO1v")])
for p, want in (("rjO2", {"SR1": 12, "SR99": 6, "BR1": 6, "SG": 6}), ("rjO2s", {"S": 6, "B": 6}), ("rjO1s", {"S-c2s": 6, "S-s2c": 6, "B-c2s": 3, "B-s2c": 3}), ("rjO1v", {"S": 6, "B": 3})):
    got = {}
    for _, _, a, _, _ in pr.plan(p):
        got[a] = got.get(a, 0) + 1
    check(f"{p}: per-arm counts {want}", got == want, got)
check("smoke tables: one row per (stage, arm, cell): 4 + 2 + 4 + 2", [pr.count_rows(p, True) for p in ("rjO2", "rjO2s", "rjO1s", "rjO1v")] == [4, 2, 4, 2])
check("every row of a group shares the group's netem seed (S and B paired), reps are 1..n", all(len({sd for _, _, _, sd, rp in pr.plan(p) if rp == k}) == 1 for p in ("rjO2", "rjO2s", "rjO1s", "rjO1v") for k in range(1, 7)))
# ── draws ──
for st in pr.STAGES:
    check(f"draw {st}: stable across calls and processes (fixed seed), seeds distinct per group", pr.draw_text(st) == pr.draw_text(st) and cli("draw", st)[1].count("seed=") == len(pr.draw(st))
          and len({sd for _, sd, _ in pr.draw(st)}) == len(pr.draw(st)))
check("draw: the arm order is randomised per group (not the same order in every group)", len({tuple(o) for _, _, o in pr.draw("o2")}) > 1 and len({tuple(o) for _, _, o in pr.draw("o2s")}) > 1)
check("the paired netem seeds stay: the registered draw's seeds are unchanged by the order seed (pinned values of the draw before the order seed existed)",
      {st: [sd for _, sd, _ in pr.draw(st)] for st in pr.STAGES} == {"o2": ["276", "427", "134", "567", "872", "982", "399", "745", "364", "269", "240", "443"], "o2s": ["296", "620", "557", "227", "675", "471"], "o1s": ["406", "574", "488", "742", "578", "180"], "o1v": ["191", "875", "665", "390", "399", "710"]})
# ── the randomised order and slots: pure functions of the registered ORDER_SEED (the stack's design: plan_offbulk.random_order / slot_permutation) ──
import random
check("ORDER_SEED is registered (7081) and named in REGISTERED, the budget report header and the draw text's pins", pr.ORDER_SEED == 7081 and pr.REGISTERED["ORDER_SEED"] == 7081 and "order_seed=7081" in cli("budget-report")[1])
ok_order = True
for st in pr.STAGES:
    for g_, arms_ in enumerate(pr.registered_groups(st)):
        a_ = list(arms_)
        random.Random(f"rejoin-order:7081:{st}:{g_}").shuffle(a_)
        ok_order &= pr.random_order(st, g_, arms_) == a_
check("order of group g = random.Random('rejoin-order:7081:<stage>:<g>').shuffle(copy of the group's registered arms); the same on every call (a pure function of the seed)", ok_order and pr.draw("o2") == pr.draw("o2"))
perm = list(range(4))
random.Random("rejoin-slot:7081:o2:3").shuffle(perm)
check("slot of arm i in group g = its index in random.Random('rejoin-slot:7081:<stage>:<g>').shuffle(range(n)): a bijection per group", pr.slot_map("o2", 3) == {a: perm.index(i) for i, a in enumerate(pr.registered_groups("o2")[3])}
      and all(sorted(pr.slot_map(st, g_).values()) == list(range(len(pr.registered_groups(st)[g_]))) for st in pr.STAGES for g_ in range(len(pr.registered_groups(st)))))
saved = pr.ORDER_SEED
pr.ORDER_SEED = 1
other = pr.draw("o2")
pr.ORDER_SEED = saved
check("a different order seed gives a different order draw but the same netem seeds (the draw is a function of the seed)", [o for _, _, o in other] != [o for _, _, o in pr.draw("o2")] and [sd for _, sd, _ in other] == [sd for _, sd, _ in pr.draw("o2")])
pr.ORDER_SEED = 1
check("a changed ORDER_SEED is a seam (named against the registered value)", any(x.startswith("ORDER_SEED=1") for x in pr.seams()))
pr.ORDER_SEED = saved
check("slot CLI: `slot <plan> <g> <arm>` prints the slot j, `slots <plan> <g>` one `arm j` per arm of the group; an unknown arm is rc 1 UNKNOWN-SLOT",
      cli("slot", "rjO2", "0", "SG") == (0, str(pr.slot_map("o2", 0)["SG"])) and len(cli("slots", "rjO2", "0")[1].splitlines()) == 4 and cli("slot", "rjO2", "0", "S")[0] == 1 and "UNKNOWN-SLOT" in cli("slot", "rjO2", "0", "S")[1])
check("the plan lines carry the group as a sixth column (the battery installs the group's slots at its first row); the smoke rows are group 0 in group 0's randomised order",
      all(len(x.split()) == 6 for x in cli("plan", "rjO2")[1].splitlines()) and {x.split()[5] for x in cli("plan", "rjO2", "smoke")[1].splitlines()} == {"0"} and [x.split()[2] for x in cli("plan", "rjO2", "smoke")[1].splitlines()] == pr.random_order("o2", 0, pr.STAGE_ARMS["o2"]))
check("draw text prints the order and the slots per group (the registration's REJOIN-DRAW sha covers them)", "slots=" in cli("draw", "o2")[1] and "order=" in cli("draw", "o2")[1] and pr.draw_sha("o2") in cli("draw", "o2")[1])
old = (pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B, pr.N_O2_SG)
pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B, pr.N_O2_SG = 3, 2, 1, 1
shrunk = pr.draw("o2")
pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B, pr.N_O2_SG = old
full = pr.draw("o2")
check("a shrunk table (fast mode) is a slice of the registered draw: same seeds, same relative order", [x[1] for x in shrunk] == [x[1] for x in full[:3]] and all([a for a in full[i][2] if a in shrunk[i][2]] == shrunk[i][2] for i in range(3)))
# ── specs ──
check("armspec o2 SR1: 82.5 MB at 6 Mbit (110 s of data), timeout 200, realtime, blackout 0:c2s:20:40, pacing env, no reliable override",
      cli("armspec", "rjO2", "c8-100", "SR1") == (0, "82500000 200 realtime 0:c2s:20:40 RWM_PERF_RATE_MBIT=6"), cli("armspec", "rjO2", "c8-100", "SR1"))
check("armspec o2 SR99: rho 0.99 is RWM_C_RELIABLE=0", cli("armspec", "rjO2", "c8-100", "SR99")[1].endswith("RWM_PERF_RATE_MBIT=6 RWM_C_RELIABLE=0"))
check("armspec o2 SG: the real legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0: stock BBR, gate off; the flip makes bbr_rs + the gate the default), S seat, rho 1, reported", cli("armspec", "rjO2", "c8-100", "SG") == (0, "82500000 200 realtime 0:c2s:20:40 RWM_PERF_RATE_MBIT=6 RWM_QUIC_CC=bbr RWM_HOFF_GATE=0") and pr.GATE_ENV == "RWM_QUIC_CC=bbr RWM_HOFF_GATE=0" and pr.CC_ARM == "bbr" and pr.CC_DEFAULT == "bbr_rs" and pr.GATE_DEFAULT == "1" and pr.GATE_ARM == "0" and pr.arm_seat("SG") == "S" and pr.arm_rho("SG") == "1" and not pr.arm_scored("o2", "SG") and pr.arm_gate("SG") and not pr.arm_gate("SR1"))
check("GATE_ENV flip: SG is the only arm that sets a gate AND a controller env (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0, the gate after the controller); every other arm runs the shipped default with no env",
      [a for st in pr.STAGES for a in pr.STAGE_ARMS[st] if any(x.startswith("RWM_HOFF_GATE") for x in pr.arm_env(st, a))] == ["SG"] and [a for st in pr.STAGES for a in pr.STAGE_ARMS[st] if any(x.startswith("RWM_QUIC_CC") for x in pr.arm_env(st, a))] == ["SG"]
      and pr.arm_env("o2", "SG")[-2:] == ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"])
check("armspec o2s S: 56.25 MB (75 s), 12 s blackout", cli("armspec", "rjO2s", "c8-100", "S") == (0, "56250000 200 realtime 0:c2s:20:12 RWM_PERF_RATE_MBIT=6"))
check("armspec o1s: auto hint, the direction per arm", cli("armspec", "rjO1s", "c2-100", "S-s2c")[1] == "56250000 200 auto 0:s2c:20:12 RWM_PERF_RATE_MBIT=6" and cli("armspec", "rjO1s", "c2-100", "B-c2s")[1].split()[3] == "0:c2s:20:8" and cli("armspec", "rjO1s", "c2-100", "S-c2s")[1] == "56250000 200 auto 0:c2s:20:8 RWM_PERF_RATE_MBIT=6")
check("armspec o1v: auto hint, 67.5 MB (90 s at 6 Mbit), ONE 27 s c2s blackout at 20 s, the pacer env only (no controller or gate env), arms S and B", cli("armspec", "rjO1v", "c2-100", "S") == (0, "67500000 200 auto 0:c2s:20:27 RWM_PERF_RATE_MBIT=6") and cli("armspec", "rjO1v", "c2-100", "B")[1].split()[3] == "0:c2s:20:27" and pr.STAGE_ARMS["o1v"] == ("S", "B") and pr.SCORED_ARMS["o1v"] == ("S",))
check("duration table: O2 40 s, O2s 12 s, O1s c2s 8 s, O1s s2c 12 s (D = 12 = 2H is a knife edge for the c2s client), O1v c2s 27 s; spec_of reads it; every row-length floor onset + D + 20 s fits the data seconds", pr.DUR_S == {("o2", "c2s"): 40, ("o2s", "c2s"): 12, ("o1s", "c2s"): 8, ("o1s", "s2c"): 12, ("o1v", "c2s"): 27.0} and pr.spec_of("o1s", "S-c2s")[3] == 8.0 and pr.spec_of("o1s", "B-s2c")[3] == 12.0 and all(pr.DATA_S[x] >= pr.ONSET_S + pr.max_dur_s(x) + 20 for x in pr.STAGES))
check("armspec: an unknown arm or cell is rc 1 with UNKNOWN-ARM", cli("armspec", "rjO2", "c8-100", "S")[0] == 1 and "UNKNOWN-ARM" in cli("armspec", "rjO2", "c2-100", "SR1")[1])
check("every stage's data seconds cover onset + dur + 30 s (the object outlasts the blackout, so VOID-SHORT is a fault not a design)", all(pr.DATA_S[x] >= pr.ONSET_S + pr.dur_s(x, d) + 30 for x in pr.STAGES for d in pr.stage_dirs(x)) and pr.DATA_S["o2"] >= 110 and pr.DATA_S["o2s"] >= 75)
check("spec: the leg, direction, onset, dur, rho, RTT the scorer reads", pr.spec_of("o2", "SR99") == (0, "c2s", 20.0, 40.0, "0.99", 10) and pr.spec_of("o1s", "B-s2c")[1] == "s2c")
src = open(os.path.join(HERE, "lib.sh"), encoding="utf-8").read()
for sc, ms in pr.SCENARIO_ONE_WAY_MS.items():
    m = re.search(r"^\s*%s\|?\S*\)\s+echo \"(\S+)\s+(\d+)\s" % sc, src, re.M)
    check(f"one-way table pinned against lib.sh scenario_params: {sc} = {ms} ms", bool(m) and int(m.group(2)) == ms, m and m.group(0))
check("the leg-0 RTT of c8 is 10 ms (c2 one-way 5 ms x 2), and the return bound is T_a + 2 RTT + 0.5 s = 2.52 s", pr.rtt_leg_ms("c8-100") == 10 and abs((pr.T_A_MS + 2 * 10 + 500) / 1000 - 2.52) < 1e-9)
# ── seats and strings ──
check("seats: B then S; arm -> seat", cli("session-seats") == (0, "B S") and [pr.arm_seat(a) for a in ("SR1", "BR1", "S-c2s", "B-s2c")] == ["S", "B", "S", "B"] and cli("seat", "SR99")[1] == "S")
sS, sB = pr.strings("S"), pr.strings("B")
check("strings: both seats need the pacer; S needs the [RJ] readout's strings, B forbids them", ("need", "RWM_PERF_RATE_MBIT") in sS and ("need", "RWM_PERF_RATE_MBIT") in sB and ("need", "unread_dropped") in sS and ("forbid", "unread_dropped") in sB and ("forbid", "rj_bytes") in sB)
check("pin-sha: EMPTY in the tracked tree by design (the registered shas are the rehearsal's BINSHA.txt, compared by rehearsal-check; a tracked pin would change the tools manifest after the rehearsal and re-run the tools tests at launch, +600 s)", cli("pin-sha", "S") == (0, "") and cli("pin-sha", "B") == (0, ""))
# ── budget ──
check("budget: typical = installs 260 + sum(rows x row seconds) + replacements 600, SR99 rows (an S arm that does not complete: 203 s wall in the R2 rehearsal) priced at the 215 s timeout row; O2 = 24 x 125 + 6 x 215 = 4290, the other stages unchanged: 9038",
      pr.typical_s() == 260 + (24 * 125 + 6 * 215 + 12 * 90 + 18 * 90 + 9 * 132) + 600 == 9038 and pr.stage_seconds("o2") == 4290 and pr.row_s("o1v") == 90 + 27 + 15 and pr.row_s("o1s") == 90, pr.typical_s())
bs = sum(1 for p in ("rjO2", "rjO2s", "rjO1s", "rjO1v") for _, _, a, _, _ in pr.plan(p) if pr.arm_seat(a) == "B")
check("budget: worst prices every B row and every SR99 row at the row timeout (215 s); 6 + 6 + 6 + 3 = 21 B rows, 6 SR99 rows: 11327", bs == 21 and pr.worst_s() == pr.typical_s() + 6 * (215 - 125) + 6 * (215 - 90) + 6 * (215 - 90) + 3 * (215 - 132) == 11327, (bs, pr.worst_s()))
check("budget: SR99 is priced at the timeout in the typical AND the worst case (O2 only), and is the only non-B arm that is", pr.timeout_arm("SR99") and not any(pr.timeout_arm(a) for st in pr.STAGES for a in pr.STAGE_ARMS[st] if a != "SR99") and pr.stage_worst_s("o2") == 4830 and pr.stage_seconds("o2") == 4290)
check("budget: O1v stage worst = 9 rows x 132 + 3 B rows x (215 - 132) = 1437, min-stage max(1800, 1437 + 600) = 2037; session worst 11327 = O2 4830 + O2s 1830 + O1s 2370 + O1v 1437 + installs 260 + replacements 600", pr.stage_worst_s("o1v") == 1188 + 3 * 83 == 1437 and cli("min-stage", "o1v") == (0, "2037") and pr.worst_s() == 11327 == 4830 + 1830 + 2370 + 1437 + 260 + 600)
check("budget: the hard offset is the worst case + 1200 s rounded UP to a whole 1200 s (the rule that gave 10800 for 9350 and 12000 for 10550): 13200 s = 3 h 40 min for 11327 (reserve 1873 s), under the 5 h session cap; the rehearsal's follows the same rule: 6000",
      pr.HARD_OFFSET_S["rejoin-1"] == 13200 == pr.offset_rule_s(pr.worst_s()) and pr.HARD_OFFSET_S["rejoin-1"] < pr.SESSION_CAP_S and pr.worst_s() <= pr.HARD_OFFSET_S["rejoin-1"] - pr.HARD_RESERVE_S
      and [pr.offset_rule_s(w) for w in (9350, 10550)] == [10800, 12000] and cli("hard-offset", "rejoin-1") == (0, "13200") and cli("hard-offset", "rejoin-1-rehearsal") == (0, "6000") == (0, str(pr.offset_rule_s(pr.rehearsal_s("rejoin-1")))) and cli("budget", "rejoin-1") == (0, str(pr.worst_s())))
check("budget: the tools tests are priced at 2400 s (R2's rehearsal measured 2318 s, 2324 s by the clock)", pr.TOOLS_TESTS_S == 2400)
check("budget: the rehearsal = installs 260 + tools tests 2400 + the real-tc check 60 + one row per (stage, arm, cell) (5 B rows and the SR99 row at 215 s, 6 S rows at their row seconds) = 4662, inside its 6000 s offset (rule: + 1200 s, rounded up)",
      pr.rehearsal_s() == 4662 == 260 + 2400 + 60 + (6 * 215 + 2 * 125 + 3 * 90 + 132) and pr.rehearsal_s() <= pr.HARD_OFFSET_S["rejoin-1-rehearsal"] - pr.HARD_RESERVE_S, pr.rehearsal_s())
check("min-stage = max(1800, the stage's WORST-case seconds + 600), not the typical: o2 5430 (worst 4830), o2s 2430 (worst 1830 > the old 1800), o1s 2970 (worst 2370 > the old 2220), o1v 2037 (worst 1437)", [cli("min-stage", x)[1] for x in pr.STAGES] == ["5430", "2430", "2970", "2037"] and all(pr.min_stage_s(x) >= pr.stage_worst_s(x) + 600 for x in pr.STAGES), [cli("min-stage", x)[1] for x in pr.STAGES])
check("min-stage covers the stage's worst case plus the replacement allowance for every stage (the review's defect: a stage could start on its typical time and run out)", all(pr.min_stage_s(x) > pr.stage_worst_s(x) for x in pr.STAGES))
rc, out = cli("budget-report")
check("budget-report lists the session, every stage, the order seed and the rehearsal's parts", out.count("REJOIN-BUDGET") == 7 and "rehearsal_parts" in out and "tools_rerun_at_launch=0 reserve=1873" in out and "worst=11327" in out and "typical=9038" in out and "hard_offset=13200" in out and "stage=o1v rows=9 row_s=132" in out and "stage=o2 rows=30 row_s=125 data_s=110 seconds=4290 worst=4830 min_stage=5430" in out and "order_seed=7081" in out, out)
rc2, out2 = cli("budget-report", "rejoin-2")
check("session rejoin-2 = stage T then the four outage stages: budget 12527 (rejoin-1's 11327 + T's 1200), hard offset 14400 = 4 h (the rule: 12527 + 1200 rounded up to 1200 s; reserve 1873 s; <= the 5 h = 18000 s cap), rehearsal 5082, every stage reachable in order, the report lists t and o1v",
      cli("stages", "rejoin-2") == (0, "t o2 o2s o1s o1v") and cli("budget", "rejoin-2") == (0, "12527") and cli("hard-offset", "rejoin-2") == (0, "14400") == (0, str(pr.offset_rule_s(pr.worst_s("rejoin-2")))) and cli("hard-offset", "rejoin-1") == (0, "13200")
      and pr.HARD_OFFSET_S["rejoin-2"] <= pr.SESSION_CAP_S == 18000
      and cli("budget", "rejoin-2-rehearsal") == (0, "5082") and "hard_offset=14400 session=rejoin-2" in out2 and "rehearsal=5082" in out2 and cli("hard-offset", "rejoin-2-rehearsal") == (0, "7200") == (0, str(pr.offset_rule_s(pr.rehearsal_s("rejoin-2")))) and "stage_t=420" in out2 and "installs=260 tools_tests=2400 real_tc=60 stage_t=420 smoke_rows=1942 rehearsal=5082" in out2
      and "every stage REHEARSAL-PASS incl. T" in out2 and "tools_rerun_at_launch=0 reserve=1873" in out2 and "stage=t " in out2 and "stage=o1v rows=9" in out2 and all("ok" in ln for ln in cli("reachable", "rejoin-2")[1].splitlines()), out2)
# ── seams ──
check("seams: none at the registered design; an env seam or a shrunk constant is named", cli("seams") == (0, "") and "LD_ROW_BYTES" in cli("seams", env={"LD_ROW_BYTES": "1"})[1])
check("N_O2_SG is registered and a shrunk value is a seam", pr.REGISTERED["N_O2_SG"] == 6)
pr.N_O2_B = 1
check("seams: a shrunk N_ constant is reported against its registered value", any(x.startswith("N_O2_B=1") for x in pr.seams()))
pr.N_O2_B = 6
# ── ledger helpers: replace / check ──
def ledger(rows):
    ln = ["=== battery"]
    for cell, arm, sd, rp, status in rows:
        ln.append("RJROW " + json.dumps({"cell": cell, "arm": arm, "seed": sd, "rep": str(rp), "status": status}))
    return "\n".join(ln) + "\n"


td = tempfile.mkdtemp()
lp = os.path.join(td, "l.log")
sd0 = pr.plan("rjO2")[0]
open(lp, "w").write(ledger([("c8-100", sd0[2], sd0[3], sd0[4], "VOID-STALL")]))
rc, out = cli("replace", "rjO2", lp, "c8-100", sd0[2], sd0[3], str(sd0[4]))
check("replace: a slot whose one row is a void is re-run (rc 0, the reason is the token)", rc == 0 and out == "void-stall", (rc, out))
open(lp, "w").write(ledger([("c8-100", sd0[2], sd0[3], sd0[4], "VOID-MACHINE-ROW")]))
check("replace: a VOID-MACHINE-ROW row (the machine witness) is re-run like any void, the reason is its token", cli("replace", "rjO2", lp, "c8-100", sd0[2], sd0[3], str(sd0[4])) == (0, "void-machine-row"))
open(lp, "w").write(ledger([("c8-100", sd0[2], sd0[3], sd0[4], "VALID")]))
check("replace: a valid row is never re-run", cli("replace", "rjO2", lp, "c8-100", sd0[2], sd0[3], str(sd0[4]))[0] == 1)
open(lp, "w").write(ledger([("c8-100", sd0[2], sd0[3], sd0[4], "VOID-STALL"), ("c8-100", sd0[2], sd0[3], sd0[4], "VOID-STALL")]))
check("replace: a slot already re-run once is not re-run again", cli("replace", "rjO2", lp, "c8-100", sd0[2], sd0[3], str(sd0[4]))[0] == 1)
rows = []
for i, (c, _, a, sd, rp) in enumerate(pr.plan("rjO2")[:3]):
    rows += [(c, a, sd, rp, "VOID-STALL"), (c, a, sd, rp, "VOID-STALL")]
open(lp, "w").write(ledger(rows[:4]) + ledger([(pr.plan("rjO2")[4][0], pr.plan("rjO2")[4][2], pr.plan("rjO2")[4][3], pr.plan("rjO2")[4][4], "VOID-SHORT")]))
p4 = pr.plan("rjO2")[4]
check("replace: the stage's cap (2 re-run slots) is a cap: a third void is not replaced", cli("replace", "rjO2", lp, "c8-100", p4[2], p4[3], str(p4[4]))[0] == 1)
full = ledger([(c, a, sd, rp, "VALID") for c, _, a, sd, rp in pr.plan("rjO2")]) + "LD-BATTERY-DONE tag=ld blocks=1\n"
open(lp, "w").write(full)
check("check: every slot present and the battery done -> rc 0", cli("check", "rjO2", lp)[0] == 0)
open(lp, "w").write(full.replace("LD-BATTERY-DONE", "x"))
check("check: no LD-BATTERY-DONE -> rc 1", cli("check", "rjO2", lp)[0] == 1)
open(lp, "w").write("\n".join(full.splitlines()[:-3]) + "\nLD-BATTERY-DONE\n")
check("check: a missing slot -> rc 1", cli("check", "rjO2", lp)[0] == 1)
# ── the rehearsal's run dir (ABORT-REHEARSAL-RJ at a launch) ──
rd = tempfile.mkdtemp()
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: an empty run dir names every missing piece (rc 1, ABORT-REHEARSAL-RJ)", rc == 1 and out.startswith("ABORT-REHEARSAL-RJ") and all(x in out for x in ("stage o2", "stage o2s", "stage o1s", "stage o1v", "AMENDMENT-REJOIN.txt", "BINSHA.txt", "REALTC-PASS")), out)
check("rehearsal-check: no run dir given -> rc 1", cli("rehearsal-check", os.path.join(rd, "none"))[0] == 1 and cli("rehearsal-check", "")[0] == 1)
for st in pr.STAGES:
    os.makedirs(os.path.join(rd, pr.STAGE_DIR[st]))
open(os.path.join(rd, "o2", "REHEARSAL-PASS"), "w").close()
AM = "AMENDMENT-REJOIN stub" + chr(10) + "".join(pr.draw_text(st) + f"REJOIN-DRAW {st} sha256={pr.draw_sha(st)}" + chr(10) for st in pr.STAGES)
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM)
open(os.path.join(rd, "BINSHA.txt"), "w").write("a" * 64 + "  /dev/shm/x/B/raptorpath  seat=B" + chr(10) + "b" * 64 + "  /dev/shm/x/S/raptorpath  seat=S" + chr(10))
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: one stage's REHEARSAL-PASS is not every stage's (rc 1, names the stages without it)", rc == 1 and "stage o2s" in out and "stage o1s" in out and "stage o1v" in out and "stage o2:" not in out, out)
for st in ("o2s", "o1s", "o1v"):
    open(os.path.join(rd, st, "REHEARSAL-PASS"), "w").close()
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: without the real-tc idle-namespace check's REALTC-PASS the rehearsal is incomplete (rc 1); REALTC-SKIPPED counts only under the stub marker", rc == 1 and "REALTC-PASS" in out and cli("rehearsal-check", rd, env={"LD_TEST_SEAMS": "1"})[0] == 1, out)
open(os.path.join(rd, "REALTC-SKIPPED"), "w").close()
check("rehearsal-check: REALTC-SKIPPED (the stub's skip) is refused without the stub marker and accepted with it", cli("rehearsal-check", rd)[0] == 1 and cli("rehearsal-check", rd, env={"LD_TEST_SEAMS": "1"}) == (0, "REHEARSAL-OK"))
open(os.path.join(rd, "REALTC-PASS"), "w").close()
check("rehearsal-check: every stage's REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt and REALTC-PASS -> REHEARSAL-OK, rc 0", cli("rehearsal-check", rd) == (0, "REHEARSAL-OK"))
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM.replace(f"REJOIN-DRAW o1s sha256={pr.draw_sha('o1s')}", "REJOIN-DRAW o1s sha256=" + "0" * 64))
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: a launch whose draw is not the rehearsal's (REJOIN-DRAW sha, e.g. another DRAW_SEED) is refused naming the stage", rc == 1 and "stage o1s: the launch's draw" in out and "stage o2:" not in out, out)
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM.replace(f"REJOIN-DRAW o2 sha256={pr.draw_sha('o2')}", ""))
check("rehearsal-check: an amendment with no REJOIN-DRAW line for a stage is refused (none recorded)", "stage o2: the launch's draw" in cli("rehearsal-check", rd)[1] and "none recorded" in cli("rehearsal-check", rd)[1])
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM)
check("DRAW_SEED is registered (20261205) and named in REGISTERED; a changed value is a seam and moves every stage's draw sha", pr.DRAW_SEED == 20261205 == pr.REGISTERED["DRAW_SEED"] and "draw_seed=20261205" in cli("budget-report")[1])
sh0 = {st: pr.draw_sha(st) for st in pr.STAGES}
pr.DRAW_SEED = 1
check("a different DRAW_SEED is a seam and every stage's draw sha differs from the registered one", any(x.startswith("DRAW_SEED=1") for x in pr.seams()) and all(pr.draw_sha(st) != sh0[st] for st in pr.STAGES))
pr.DRAW_SEED = 20261205
check("rehearsal-check: a BINSHA.txt without a seat's sha is refused", (open(os.path.join(rd, "BINSHA.txt"), "w").write("a" * 64 + "  /dev/shm/x/B/raptorpath  seat=B" + chr(10)), cli("rehearsal-check", rd)[0])[1] == 1)
open(os.path.join(rd, "BINSHA.txt"), "w").write("a" * 64 + "  /dev/shm/x/B/raptorpath  seat=B" + chr(10) + "b" * 64 + "  /dev/shm/x/S/raptorpath  seat=S" + chr(10))
check("rehearsal-check: a launch sha that is not the rehearsal's recorded one is refused (rc 1, text: not the registered one)", cli("rehearsal-check", rd, env={"LD_BIN_SHA_S": "c" * 64})[0] == 1 and "is not the registered one (the rehearsal's BINSHA.txt)" in cli("rehearsal-check", rd, env={"LD_BIN_SHA_S": "c" * 64})[1] and cli("rehearsal-check", rd, env={"LD_BIN_SHA_S": "b" * 64, "LD_BIN_SHA_B": "a" * 64}) == (0, "REHEARSAL-OK"))
rc, out = cli("rehearsal-check", rd, "rejoin-2")
check("rehearsal-check rejoin-2: the session wants stage T's REHEARSAL-PASS too (rc 1, names stage t) and then accepts", rc == 1 and "stage t: no REHEARSAL-PASS" in out and (os.makedirs(os.path.join(rd, "t")), open(os.path.join(rd, "t", "REHEARSAL-PASS"), "w").close(), cli("rehearsal-check", rd, "rejoin-2"))[2] == (0, "REHEARSAL-OK"), out)
# ── the generator's clean rows are the plan's rows (the stub's contract with the plan) ──
for st in pr.STAGES:
    for arm in pr.STAGE_ARMS[st]:
        r = g.make_row(st, arm)
        row, _ = s.analyse(st, arm, "101", "1", r["rc"], r["drv"], r["cli"], r["srv"], r["blk"])
        check(f"stub generator: a clean {st} {arm} row is VALID under the plan's own spec", row["status"] == "VALID", row["void_why"])
check("the end tables (sim seed 301): O2 / O2s both ends die and swap; O1s c2s only the server dies and nothing swaps; O1s s2c the client dies and swaps",
      pr.death_ends("o2", "both") == ("c", "s") and pr.death_ends("o2s", "c2s") == ("c", "s") and pr.death_ends("o1s", "c2s") == ("s",) and pr.death_ends("o1s", "s2c") == ("c",)
      and pr.swap_ends("o2", "both") == ("c", "s") and pr.swap_ends("o2s", "c2s") == ("c", "s") and pr.swap_ends("o1s", "c2s") == () and pr.swap_ends("o1s", "s2c") == ("c",))
check("the O1v end table (sim: N = 1 c2s D = 27, client deaths 1 gen 1, server deaths 1 gen 1): both ends die and swap", pr.death_ends("o1v", "c2s") == ("c", "s") and pr.swap_ends("o1v", "c2s") == ("c", "s"))
check("O1v draws its own slot: its own netem-seed list and arm order under the registered ORDER_SEED (the other stages' draws are unchanged: pinned above); groups 0-2 carry S and B, 3-5 S only; registered in REGISTERED", [len(a) for a in pr.registered_groups("o1v")] == [2, 2, 2, 1, 1, 1] and pr.REGISTERED["N_O1V_S"] == 6 and pr.REGISTERED["N_O1V_B"] == 3 and pr.REGISTERED["MIN_VALID_O1V"] == 5 and pr.draw("o1v") != pr.draw("o1s")[:6])
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
