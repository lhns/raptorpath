#!/usr/bin/env python3
"""Tests for plan_rejoin.py: tables and row counts, seats and strings, the draw's stability, row specs, the budget arithmetic, the one-way table against lib.sh, the seams and the CLI.
Run: python3 test_plan_rejoin.py"""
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
check("stages: o2 o2s o1s; the stage plans rjO2 / rjO2s / rjO1s", cli("stages", "rejoin-1") == (0, "o2 o2s o1s") and [cli("stage-plan", x)[1] for x in pr.STAGES] == ["rjO2", "rjO2s", "rjO1s"])
check("row counts: O2 24 (12 S rho 1 + 6 S rho 0.99 + 6 B), O2s 12, O1s 18 (S 6 + B 3 per direction)", [pr.count_rows(p) for p in ("rjO2", "rjO2s", "rjO1s")] == [24, 12, 18], [pr.count_rows(p) for p in ("rjO2", "rjO2s", "rjO1s")])
for p, want in (("rjO2", {"SR1": 12, "SR99": 6, "BR1": 6}), ("rjO2s", {"S": 6, "B": 6}), ("rjO1s", {"S-c2s": 6, "S-s2c": 6, "B-c2s": 3, "B-s2c": 3})):
    got = {}
    for _, _, a, _, _ in pr.plan(p):
        got[a] = got.get(a, 0) + 1
    check(f"{p}: per-arm counts {want}", got == want, got)
check("smoke tables: one row per (stage, arm, cell): 3 + 2 + 4", [pr.count_rows(p, True) for p in ("rjO2", "rjO2s", "rjO1s")] == [3, 2, 4])
check("every row of a group shares the group's netem seed (S and B paired), reps are 1..n", all(len({sd for _, _, _, sd, rp in pr.plan(p) if rp == k}) == 1 for p in ("rjO2", "rjO2s", "rjO1s") for k in range(1, 7)))
# ── draws ──
for st in pr.STAGES:
    check(f"draw {st}: stable across calls and processes (fixed seed), seeds distinct per group", pr.draw_text(st) == pr.draw_text(st) and cli("draw", st)[1].count("seed=") == len(pr.draw(st))
          and len({sd for _, sd, _ in pr.draw(st)}) == len(pr.draw(st)))
check("draw: the arm order is randomised per group (not the same order in every group)", len({tuple(o) for _, _, o in pr.draw("o2")}) > 1 and len({tuple(o) for _, _, o in pr.draw("o2s")}) > 1)
old = (pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B)
pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B = 3, 2, 1
shrunk = pr.draw("o2")
pr.N_O2_S1, pr.N_O2_S99, pr.N_O2_B = old
full = pr.draw("o2")
check("a shrunk table (fast mode) is a slice of the registered draw: same seeds, same relative order", [x[1] for x in shrunk] == [x[1] for x in full[:3]] and all([a for a in full[i][2] if a in shrunk[i][2]] == shrunk[i][2] for i in range(3)))
# ── specs ──
check("armspec o2 SR1: 82.5 MB at 6 Mbit (110 s of data), timeout 200, realtime, blackout 0:c2s:20:40, pacing env, no reliable override",
      cli("armspec", "rjO2", "c8-100", "SR1") == (0, "82500000 200 realtime 0:c2s:20:40 RWM_PERF_RATE_MBIT=6"), cli("armspec", "rjO2", "c8-100", "SR1"))
check("armspec o2 SR99: rho 0.99 is RWM_C_RELIABLE=0", cli("armspec", "rjO2", "c8-100", "SR99")[1].endswith("RWM_PERF_RATE_MBIT=6 RWM_C_RELIABLE=0"))
check("armspec o2s S: 56.25 MB (75 s), 12 s blackout", cli("armspec", "rjO2s", "c8-100", "S") == (0, "56250000 200 realtime 0:c2s:20:12 RWM_PERF_RATE_MBIT=6"))
check("armspec o1s: auto hint, the direction per arm", cli("armspec", "rjO1s", "c2-100", "S-s2c")[1] == "56250000 200 auto 0:s2c:20:12 RWM_PERF_RATE_MBIT=6" and cli("armspec", "rjO1s", "c2-100", "B-c2s")[1].split()[3] == "0:c2s:20:12")
check("armspec: an unknown arm or cell is rc 1 with UNKNOWN-ARM", cli("armspec", "rjO2", "c8-100", "S")[0] == 1 and "UNKNOWN-ARM" in cli("armspec", "rjO2", "c2-100", "SR1")[1])
check("every stage's data seconds cover onset + dur + 30 s (the object outlasts the blackout, so VOID-SHORT is a fault not a design)", all(pr.DATA_S[x] >= pr.ONSET_S + pr.DUR_S[x] + 30 for x in pr.STAGES) and pr.DATA_S["o2"] >= 110 and pr.DATA_S["o2s"] >= 75)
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
check("pin-sha: empty until the registration fills it (a launch then refuses unless LD_TEST_SEAMS=1)", cli("pin-sha", "S") == (0, "") and cli("pin-sha", "B") == (0, ""))
# ── budget ──
inst, rep = 260, 600
check("budget: typical = installs 260 + sum(rows x row seconds) + replacements 600 = 6560", pr.typical_s() == 260 + (24 * 125 + 12 * 90 + 18 * 90) + 600 == 6560, pr.typical_s())
bs = sum(1 for p in ("rjO2", "rjO2s", "rjO1s") for _, _, a, _, _ in pr.plan(p) if pr.arm_seat(a) == "B")
check("budget: worst prices every B row at the row timeout (215 s); 6 + 6 + 6 = 18 B rows", bs == 18 and pr.worst_s() == pr.typical_s() + 6 * (215 - 125) + 6 * (215 - 90) + 6 * (215 - 90), (bs, pr.worst_s()))
check("budget: worst case 8600 s fits inside LD_HARD = launch + 3 h (10800 s) with the rehearsal's own ledger", pr.worst_s() <= pr.HARD_OFFSET_S["rejoin-1"] and cli("hard-offset", "rejoin-1") == (0, "10800") and cli("budget", "rejoin-1") == (0, str(pr.worst_s())))
check("budget: the rehearsal = installs 260 + tools tests 600 + one row per (stage, arm, cell), 5 B rows at 215 s and 4 S rows at their row seconds (125 x2, 90 x2... ) = 2240, inside its 5400 s offset", pr.rehearsal_s() == 2240 and pr.rehearsal_s() <= pr.HARD_OFFSET_S["rejoin-1-rehearsal"], pr.rehearsal_s())
check("min-stage = max(1800, the stage's seconds + 600): o2 3600, o2s 1800, o1s 2220", [cli("min-stage", x)[1] for x in pr.STAGES] == ["3600", "1800", "2220"], [cli("min-stage", x)[1] for x in pr.STAGES])
rc, out = cli("budget-report")
check("budget-report lists the session and every stage", out.count("REJOIN-BUDGET") == 4 and "worst=8600" in out)
# ── seams ──
check("seams: none at the registered design; an env seam or a shrunk constant is named", cli("seams") == (0, "") and "LD_ROW_BYTES" in cli("seams", env={"LD_ROW_BYTES": "1"})[1])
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
# ── the generator's clean rows are the plan's rows (the stub's contract with the plan) ──
for st in pr.STAGES:
    for arm in pr.STAGE_ARMS[st]:
        r = g.make_row(st, arm)
        row, _ = s.analyse(st, arm, "101", "1", r["rc"], r["drv"], r["cli"], r["srv"], r["blk"])
        check(f"stub generator: a clean {st} {arm} row is VALID under the plan's own spec", row["status"] == "VALID", row["void_why"])
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
