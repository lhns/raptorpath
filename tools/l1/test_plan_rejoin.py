#!/usr/bin/env python3
"""Tests for plan_rejoin.py (session rejoin-3): tables and row counts, seats and strings, the draw's stability, the seeded jitter, row specs, the budget arithmetic, the one-way table against lib.sh, the seams and the CLI.
Run: python3 test_plan_rejoin.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import random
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
TABLE_PLANS = ("rjR", "rjO2", "rjO2s", "rjO1s", "rjO1v")
OUTAGE_PLANS = TABLE_PLANS[1:]


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    cp = subprocess.run([sys.executable, os.path.join(HERE, "plan_rejoin.py"), *a], capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    return cp.returncode, cp.stdout.strip()


# ── stages, tables, counts ──
check("session rejoin-3: stages t r o2 o2s o1s o1v in that order; the table stages and their plans rjR / rjO2 / rjO2s / rjO1s / rjO1v; the old session names are gone (rejoin-4, registration 3, is selected by RJ_SESSION: test_s_rejoin_reg3.py)", cli("stages", "rejoin-3") == (0, "t r o2 o2s o1s o1v") and [cli("stage-plan", x)[1] for x in pr.STAGES] == list(TABLE_PLANS)
      and cli("stage-plan", "t") == (0, "rjT") and list(pr.SESSION) == ["rejoin-3", "rejoin-4", "rejoin-5", "rejoin-6", "rejoin-7"] and cli("stages", "all") == (0, "r o2 o2s o1s o1v"))
check("row counts: R 48 (12 groups x BL, M, S, SL), O2 30 (12 S + 12 M + 6 B), O2s 18 (6 each), O1s 30 (S 6, M 6, B 3 per direction), O1v 15 (S 6 + M 6 + B 3); M is scored at full n like S; SR99 and SG are dropped", [pr.count_rows(p) for p in TABLE_PLANS] == [48, 30, 18, 30, 15], [pr.count_rows(p) for p in TABLE_PLANS])
for p, want in (("rjR", {"BL": 12, "M": 12, "S": 12, "SL": 12}), ("rjO2", {"SR1": 12, "MR1": 12, "BR1": 6}), ("rjO2s", {"S": 6, "M": 6, "B": 6}), ("rjO1s", {"S-c2s": 6, "S-s2c": 6, "M-c2s": 6, "M-s2c": 6, "B-c2s": 3, "B-s2c": 3}), ("rjO1v", {"S": 6, "M": 6, "B": 3})):
    got = {}
    for _, _, a, _, _ in pr.plan(p):
        got[a] = got.get(a, 0) + 1
    check(f"{p}: per-arm counts {want}", got == want, got)
check("groups: O2 groups 0-5 carry SR1 + MR1 + BR1 and 6-11 SR1 + MR1; O1s groups 0-2 all six arms and 3-5 the S and M arms; O1v groups 0-2 S + M + B and 3-5 S + M; every R group all four arms",
      [len(a) for a in pr.registered_groups("o2")] == [3] * 6 + [2] * 6 and [len(a) for a in pr.registered_groups("o1s")] == [6] * 3 + [4] * 3 and [len(a) for a in pr.registered_groups("o1v")] == [3] * 3 + [2] * 3 and all(len(a) == 4 for a in pr.registered_groups("r"))
      and all(pr.registered_groups(st)[0] == list(pr.STAGE_ARMS[st]) for st in pr.STAGES))
check("smoke tables: one row per (stage, arm, cell): 4 + 3 + 3 + 6 + 3", [pr.count_rows(p, True) for p in TABLE_PLANS] == [4, 3, 3, 6, 3])
check("every row of a group shares the group's netem seed (the arms are paired), reps are 1..n", all(len({sd for _, _, _, sd, rp in pr.plan(p) if rp == k}) == 1 for p in TABLE_PLANS for k in range(1, 7)))
# ── draws ──
for st in pr.STAGES:
    check(f"draw {st}: stable across calls and processes (fixed seed), seeds distinct per group", pr.draw_text(st) == pr.draw_text(st) and cli("draw", st)[1].count("seed=") == len(pr.draw(st))
          and len({sd for _, sd, _ in pr.draw(st)}) == len(pr.draw(st)))
check("draw: the arm order is randomised per group (not the same order in every group)", all(len({tuple(o) for _, _, o in pr.draw(st)}) > 1 for st in ("r", "o2", "o2s")))
check("the registered netem seeds of the draw are pinned (DRAW_SEED 20261207: random.Random('<seed>/<stage>').sample(range(100, 1000), groups)); the order seed does not move them",
      {st: [sd for _, sd, _ in pr.draw(st)] for st in pr.STAGES} == {'r': ['159', '999', '275', '178', '678', '171', '476', '285', '947', '460', '491', '463'], 'o2': ['366', '796', '339', '262', '988', '315', '492', '577', '883', '528', '947', '530'],
                                                                      'o2s': ['304', '979', '196', '579', '414', '155'], 'o1s': ['715', '897', '737', '809', '169', '808'], 'o1v': ['859', '534', '662', '744', '790', '694']})
# ── the randomised order and slots: pure functions of the registered ORDER_SEED (the stack's design: plan_offbulk.random_order / slot_permutation) ──
check("ORDER_SEED is registered (7082) and named in REGISTERED, the budget report header and the draw text's pins", pr.ORDER_SEED == 7082 and pr.REGISTERED["ORDER_SEED"] == 7082 and "order_seed=7082" in cli("budget-report", "rejoin-3")[1])
ok_order = True
for st in pr.STAGES:
    for g_, arms_ in enumerate(pr.registered_groups(st)):
        a_ = list(arms_)
        random.Random(f"rejoin-order:7082:{st}:{g_}").shuffle(a_)
        ok_order &= pr.random_order(st, g_, arms_) == a_
check("order of group g = random.Random('rejoin-order:7082:<stage>:<g>').shuffle(copy of the group's registered arms); the same on every call (a pure function of the seed)", ok_order and pr.draw("o2") == pr.draw("o2"))
perm = list(range(3))
random.Random("rejoin-slot:7082:o2:3").shuffle(perm)
check("slot of arm i in group g = its index in random.Random('rejoin-slot:7082:<stage>:<g>').shuffle(range(n)): a bijection per group", pr.slot_map("o2", 3) == {a: perm.index(i) for i, a in enumerate(pr.registered_groups("o2")[3])}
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
      cli("slot", "rjO2", "0", "MR1") == (0, str(pr.slot_map("o2", 0)["MR1"])) and len(cli("slots", "rjO2", "0")[1].splitlines()) == 3 and cli("slot", "rjO2", "0", "S")[0] == 1 and "UNKNOWN-SLOT" in cli("slot", "rjO2", "0", "S")[1]
      and cli("slot", "rjR", "11", "SL")[0] == 0 and len(cli("slots", "rjR", "0")[1].splitlines()) == 4)
check("the plan lines carry the group as a sixth column (the battery installs the group's slots at its first row); the smoke rows are group 0 in group 0's randomised order",
      all(len(x.split()) == 6 for x in cli("plan", "rjO2")[1].splitlines()) and {x.split()[5] for x in cli("plan", "rjO2", "smoke")[1].splitlines()} == {"0"} and [x.split()[2] for x in cli("plan", "rjO2", "smoke")[1].splitlines()] == pr.random_order("o2", 0, pr.STAGE_ARMS["o2"])
      and [x.split()[2] for x in cli("plan", "rjR", "smoke")[1].splitlines()] == pr.random_order("r", 0, pr.STAGE_ARMS["r"]))
check("draw text prints the order, the slots and the jitter per group (the registration's REJOIN-DRAW sha covers them)", all(x in cli("draw", "o2")[1] for x in ("slots=", "order=", "jitter=")) and pr.draw_sha("o2") in cli("draw", "o2")[1] and "jitter=-" in cli("draw", "r")[1])
old = (pr.N_O2_S1, pr.N_O2_M, pr.N_O2_B)
pr.N_O2_S1, pr.N_O2_M, pr.N_O2_B = 3, 2, 1
shrunk = pr.draw("o2")
pr.N_O2_S1, pr.N_O2_M, pr.N_O2_B = old
full = pr.draw("o2")
check("a shrunk table (fast mode) is a slice of the registered draw: same seeds, same relative order", [x[1] for x in shrunk] == [x[1] for x in full[:3]] and all([a for a in full[i][2] if a in shrunk[i][2]] == shrunk[i][2] for i in range(3)))
# ── the jitter: seeded per row, deterministic in (stage, arm, rep) ──
RANGES = {("o2", "c2s"): (40, 40), ("o2s", "c2s"): (12, 12), ("o1s", "c2s"): (8, 8), ("o1s", "s2c"): (12, 12), ("o1v", "c2s"): (27, 27)}
check("jitter: the duration table D_LO / D_SPAN (the ONE table): o2 40, o2s 12, o1s c2s 8, o1s s2c 12, o1v 27, every span 0 (the sim sweep: only the onset jitter moves); the onset 20 + 2",
      pr.D_LO == {("o2", "c2s"): 40.0, ("o2s", "c2s"): 12.0, ("o1s", "c2s"): 8.0, ("o1s", "s2c"): 12.0, ("o1v", "c2s"): 27.0} and all(v == 0.0 for v in pr.D_SPAN.values()) and len(pr.D_SPAN) == 5
      and pr.ONSET_S == 20 and pr.ONSET_JITTER_S == 2.0)
ok_rng = ok_round = ok_exact = True
for st in pr.OUTAGE_STAGES:
    for arm in pr.STAGE_ARMS[st]:
        d = pr.arm_dir(st, arm)
        for rep in range(1, 13):
            on, du = pr.jitter(st, arm, rep)
            ok_rng &= 20 <= on <= 22 and RANGES[(st, d)][0] <= du <= RANGES[(st, d)][1]
            ok_round &= abs(on * 100 - round(on * 100)) < 1e-6 and abs(du * 100 - round(du * 100)) < 1e-6
            key = f"{st}:{d}" if st == "o1s" else st
            u_on = random.Random(f"rejoin3-onset:20261207:{key}:{rep}").uniform(0, 2)
            u_d = random.Random(f"rejoin3-dur:20261207:{key}:{rep}").uniform(0, pr.D_SPAN[(st, d)])
            ok_exact &= on == round(20 + u_on, 2) and du == round(pr.D_LO[(st, d)] + u_d, 2)
check("jitter: onset in [20, 22], duration in [D_LO, D_LO + D_SPAN] for every (stage, arm, rep), rounded to 0.01 s", ok_rng and ok_round)
check("jitter: the formula is onset = 20 + Random('rejoin3-onset:<DRAW_SEED>:<stage>[:<dir> at o1s]:<rep>').uniform(0, 2), dur = D_LO + Random('rejoin3-dur:...').uniform(0, D_SPAN) (a pure function of the registered seed)", ok_exact)
check("jitter: deterministic in (stage, arm, rep): the same call gives the same pair, the replacement of a slot (same stage, arm, rep) gets the same one, the netem seed is not an input; o1s c2s duration is exactly 8",
      pr.jitter("o2", "SR1", 3) == pr.jitter("o2", "SR1", 3) and pr.armspec("rjO2", "c8-100", "SR1", "111", 3) == pr.armspec("rjO2", "c8-100", "SR1", "999", 3) and all(pr.jitter("o1s", a, r)[1] == 8.0 for a in ("S-c2s", "M-c2s", "B-c2s") for r in range(1, 7)))
check("jitter: it varies across reps (>= 10 distinct onsets of 12) and is the SAME for every arm of a group (keyed on (stage, rep), at o1s plus the direction): all arms of (o2, 3) and of (o1s, c2s, 2) share one onset, the two o1s directions do not",
      len({pr.jitter("o2", "SR1", r) for r in range(1, 13)}) >= 10 and len({pr.jitter("o2", a, 3) for a in pr.STAGE_ARMS["o2"]}) == 1 and len({pr.jitter("o2s", a, 1) for a in ("S", "M", "B")}) == 1
      and len({pr.jitter("o1s", a, 2) for a in ("S-c2s", "M-c2s", "B-c2s")}) == 1 and len({pr.jitter("o1s", a, 2) for a in ("S-s2c", "M-s2c", "B-s2c")}) == 1 and pr.jitter("o1s", "S-c2s", 2)[0] != pr.jitter("o1s", "S-s2c", 2)[0])
dsv, j_a = pr.DRAW_SEED, pr.jitter("o2", "SR1", 1)
pr.DRAW_SEED = 1
j_b = pr.jitter("o2", "SR1", 1)
pr.DRAW_SEED = dsv
check("jitter: a different DRAW_SEED moves it; spec_of carries the row's own onset and duration and armspec's BLACKOUT field the same two numbers at 0.01 s",
      j_a != j_b and pr.spec_of("o2", "SR1", 4)[2:4] == pr.jitter("o2", "SR1", 4) and cli("armspec", "rjO2", "c8-100", "SR1", "366", "4")[1].split()[3] == "0:c2s:%s:%s" % tuple(f"{x:g}" for x in pr.jitter("o2", "SR1", 4)))
sd_ = pr.D_SPAN[("o2", "c2s")]
pr.D_SPAN[("o2", "c2s")] = 3.0
sha_j = pr.draw_sha("o2")
pr.D_SPAN[("o2", "c2s")] = sd_
check("the jitter is part of the registered draw: changing the duration table changes the o2 draw sha (the rehearsal registers the jitter with the draws)", sha_j != pr.draw_sha("o2") and "jitter=SR1:" in pr.draw_text("o2"))
# ── specs ──
def blk(stage, arm, rep):
    on, du = pr.jitter(stage, arm, rep)
    return f"0:{pr.arm_dir(stage, arm)}:{on:g}:{du:g}"


check("armspec o2 SR1: 82.5 MB at 6 Mbit (110 s of data), timeout 200, realtime, the row's jittered blackout, pacing env only, no reliable override",
      cli("armspec", "rjO2", "c8-100", "SR1", "366", "1") == (0, "82500000 200 realtime " + blk("o2", "SR1", 1) + " RWM_PERF_RATE_MBIT=6"), cli("armspec", "rjO2", "c8-100", "SR1", "366", "1"))
check("armspec: the rep argument selects the row's jitter (rep 1 and rep 2 differ), the seed argument does not; the 5-argument form is what the battery calls",
      cli("armspec", "rjO2", "c8-100", "SR1", "366", "2")[1] != cli("armspec", "rjO2", "c8-100", "SR1", "366", "1")[1] and cli("armspec", "rjO2", "c8-100", "SR1", "5", "2") == cli("armspec", "rjO2", "c8-100", "SR1", "366", "2"))
check("armspec CLI: seed and rep are required (rc 2 without them: a battery call that dropped the rep would give every row rep 1's jitter)", cli("armspec", "rjO2", "c8-100", "SR1")[0] == 2 and cli("armspec", "rjO2", "c8-100", "SR1", "366")[0] == 2 and cli("armspec", "rjO2", "c8-100", "SR1", "366", "1")[0] == 0)
check("armspec o2 MR1 and BR1: the same row with the other seat; M and B rows have the pacer env only; SR99 and SG are dropped arms (rc 1)", cli("armspec", "rjO2", "c8-100", "MR1", "366", "1")[1].endswith("RWM_PERF_RATE_MBIT=6") and cli("armspec", "rjO2", "c8-100", "BR1", "366", "1")[1].split()[3] == blk("o2", "BR1", 1)
      and pr.arm_seat("MR1") == "M" and pr.arm_seat("BR1") == "B" and cli("armspec", "rjO2", "c8-100", "SR99", "1", "1")[0] == 1 and cli("armspec", "rjO2", "c8-100", "SG", "1", "1")[0] == 1 and cli("armspec", "rjO2", "c8-100", "MR1", "366", "1")[1].split()[3] == cli("armspec", "rjO2", "c8-100", "SR1", "366", "1")[1].split()[3])
check("armspec o2s S: 56.25 MB (75 s), 12 s blackout at the jittered onset", cli("armspec", "rjO2s", "c8-100", "S", "304", "1") == (0, "56250000 200 realtime " + blk("o2s", "S", 1) + " RWM_PERF_RATE_MBIT=6"))
check("armspec o1s: auto hint, the direction per arm; c2s is 8 s, s2c 12 s",
      cli("armspec", "rjO1s", "c2-100", "S-s2c", "715", "2")[1] == "56250000 200 auto " + blk("o1s", "S-s2c", 2) + " RWM_PERF_RATE_MBIT=6" and cli("armspec", "rjO1s", "c2-100", "B-c2s", "715", "2")[1].split()[3].endswith(":8") and cli("armspec", "rjO1s", "c2-100", "M-c2s", "715", "1")[1].split()[3].startswith("0:c2s:2"))
check("armspec o1v: auto hint, 67.5 MB (90 s at 6 Mbit), ONE c2s blackout 27 s at the jittered onset, the pacer env only (no controller or gate env), arms S, M and B (S and M scored)",
      cli("armspec", "rjO1v", "c2-100", "S", "859", "1") == (0, "67500000 200 auto " + blk("o1v", "S", 1) + " RWM_PERF_RATE_MBIT=6") and pr.STAGE_ARMS["o1v"] == ("S", "M", "B") and pr.SCORED_ARMS["o1v"] == ("S", "M") and pr.jitter("o1v", "S", 1)[1] == 27.0)
check("armspec stage R: 100 MB, timeout 150 s, realtime, NO blackout (`-`) and NO pacing env; BL and SL carry the legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0) after nothing else; M and S carry no env at all",
      cli("armspec", "rjR", "c2-100", "BL", "159", "1") == (0, "100000000 150 realtime - RWM_QUIC_CC=bbr RWM_HOFF_GATE=0") and cli("armspec", "rjR", "c2-100", "SL", "159", "1") == (0, "100000000 150 realtime - RWM_QUIC_CC=bbr RWM_HOFF_GATE=0")
      and cli("armspec", "rjR", "c2-100", "M", "159", "1") == (0, "100000000 150 realtime -") and cli("armspec", "rjR", "c2-100", "S", "159", "1") == (0, "100000000 150 realtime -") and pr.GATE_ENV == "RWM_QUIC_CC=bbr RWM_HOFF_GATE=0")
check("legacy env: only BL and SL set a gate AND a controller env (the gate after the controller); no other arm of any stage does",
      [(st, a) for st in pr.STAGES for a in pr.STAGE_ARMS[st] if any(x.startswith("RWM_HOFF_GATE") for x in pr.arm_env(st, a))] == [("r", "BL"), ("r", "SL")] and [(st, a) for st in pr.STAGES for a in pr.STAGE_ARMS[st] if any(x.startswith("RWM_QUIC_CC") for x in pr.arm_env(st, a))] == [("r", "BL"), ("r", "SL")]
      and pr.arm_env("r", "BL") == ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"] and not any(x.startswith("RWM_PERF_RATE_MBIT") for a in pr.STAGE_ARMS["r"] for x in pr.arm_env("r", a))
      and pr.CC_ARM == "bbr" and pr.CC_DEFAULT == "bbr_rs" and pr.GATE_DEFAULT == "1" and pr.GATE_ARM == "0" and pr.arm_gate("BL") and pr.arm_gate("SL") and not pr.arm_gate("S"))
check("stage R arms: seats B, M, S, S by the first letter; BL is the only B arm, S (scored) and SL (reported) the S arms; the outage stages score S and M (scored_arms by seat), B only reports", [pr.arm_seat(a) for a in ("BL", "M", "S", "SL")] == ["B", "M", "S", "S"]
      and pr.SCORED_ARMS == {"r": ("S",), "o2": ("SR1", "MR1"), "o2s": ("S", "M"), "o1s": ("S-c2s", "S-s2c", "M-c2s", "M-s2c"), "o1v": ("S", "M")} and pr.arm_scored("r", "S") and not pr.arm_scored("r", "SL") and not any(pr.arm_scored(st, a) for st in pr.OUTAGE_STAGES for a in pr.STAGE_ARMS[st] if pr.arm_seat(a) == "B")
      and pr.scored_arms("o1s", "M") == ("M-c2s", "M-s2c") and pr.scored_arms("o2", "S") == ("SR1",) and pr.scored_arms("o1v", "B") == ())
check("armspec: an unknown arm or cell is rc 1 with UNKNOWN-ARM", cli("armspec", "rjO2", "c8-100", "S", "1", "1")[0] == 1 and "UNKNOWN-ARM" in cli("armspec", "rjO2", "c2-100", "SR1", "1", "1")[1] and cli("armspec", "rjR", "c8-100", "S", "1", "1")[0] == 1)
check("every stage's data seconds cover the latest onset + the longest duration + 30 s (the object outlasts the blackout, so VOID-SHORT is a fault not a design)", all(pr.DATA_S[x] >= pr.ONSET_S + pr.ONSET_JITTER_S + pr.max_dur_s(x) + 30 for x in pr.OUTAGE_STAGES) and pr.DATA_S["o2"] >= 110 and pr.DATA_S["o2s"] >= 75)
check("spec: the leg, direction, onset, dur, rho, RTT the scorer reads (rho is 1 on every arm)", pr.spec_of("o2", "SR1", 1) == (0, "c2s", *pr.jitter("o2", "SR1", 1), "1", 10) and pr.spec_of("o1s", "B-s2c", 2)[1] == "s2c" and all(pr.arm_rho(a) == "1" for st in pr.STAGES for a in pr.STAGE_ARMS[st]))
src = open(os.path.join(HERE, "lib.sh"), encoding="utf-8").read()
for sc, ms in pr.SCENARIO_ONE_WAY_MS.items():
    m = re.search(r"^\s*%s\|?\S*\)\s+echo \"(\S+)\s+(\d+)\s" % sc, src, re.M)
    check(f"one-way table pinned against lib.sh scenario_params: {sc} = {ms} ms", bool(m) and int(m.group(2)) == ms, m and m.group(0))
check("the leg-0 RTT of c8 is 10 ms (c2 one-way 5 ms x 2), and the return bound is T_a + 2 RTT + 0.5 s = 2.52 s", pr.rtt_leg_ms("c8-100") == 10 and abs((pr.T_A_MS + 2 * 10 + 500) / 1000 - 2.52) < 1e-9)
# ── seats and strings ──
check("seats: B, M, S in that order; arm -> seat; T runs B and S only", cli("session-seats") == (0, "B M S") and [pr.arm_seat(a) for a in ("SR1", "MR1", "BR1", "S-c2s", "M-s2c", "B-s2c", "BL", "M", "SL")] == ["S", "M", "B", "S", "M", "B", "B", "M", "S"] and cli("seat", "MR1")[1] == "M"
      and cli("stage-seats", "t") == (0, "B S") and cli("stage-seats", "r") == (0, "B M S") and pr.PIN_SHA == {"B": "", "M": "", "S": ""})
sS, sM, sB = pr.strings("S"), pr.strings("M"), pr.strings("B")
check("strings: every seat needs the pacer; M and S need the [RJ] readout's strings (unread_dropped, rj_bytes, displaced:), B forbids them; only S needs the T-send token (tsend=x), B and M forbid it",
      all(("need", x) in sx for sx in (sS, sM, sB) for x in ("RWM_PERF_RATE_MBIT", "offered-load pacing ACTIVE")) and all(("need", x) in sx for sx in (sS, sM) for x in ("unread_dropped", "rj_bytes", "displaced:")) and all(("forbid", x) in sB for x in ("unread_dropped", "rj_bytes", "displaced:"))
      and ("need", "tsend=x") in sS and ("forbid", "tsend=x") in sM and ("forbid", "tsend=x") in sB and not any(x.startswith(" ") for _, x in sS))
check("the three seats are distinct by their identity strings alone (no two seats have the same need / forbid set)", len({tuple(pr.strings(x)) for x in "BMS"}) == 3)
check("pin-sha: EMPTY in the tracked tree by design (the registered shas are the rehearsal's BINSHA.txt, compared by rehearsal-check; a tracked pin would change the tools manifest after the rehearsal and re-run the tools tests at launch, +600 s)", all(cli("pin-sha", x) == (0, "") for x in "BMS"))
# ── budget ──
check("budget: the row seconds: outage rows = data + slip + overhead 15 + jitter slip 2 (o2 127, o2s 92, o1s 92, o1v 90 + 27 + 17 = 134), a stage R row 30 typical and worst, a B row and an SR99 row at the timeout (215) in the worst case; replacements 600",
      [pr.row_s(x) for x in pr.STAGES] == [30, 127, 92, 92, 134] and pr.JITTER_SLIP_S == 2 and pr.ROW_OVERHEAD_S == 15 and pr.timeout_row_s() == 215 and pr.R_ROW_S == 30 and pr.REPLACEMENT_S == 600 and pr.INSTALL_S == 260 and pr.MIN_STAGE_RESERVE_S == 600, pr.typical_s())
check("budget: typical = installs 260 + T 1200 + R 1440 + O2 3810 + O2s 1656 + O1s 2760 + O1v 2010 + replacements 600 = 13736", pr.typical_s() == 13736 == 260 + 1200 + 1440 + 3810 + 1656 + 2760 + 2010 + 600 and pr.stage_seconds("o2") == 3810, pr.typical_s())
bs = sum(1 for p in OUTAGE_PLANS for _, _, a, _, _ in pr.plan(p) if pr.arm_seat(a) == "B")
bs = sum(1 for p in OUTAGE_PLANS for _, _, a, _, _ in pr.plan(p) if pr.arm_seat(a) == "B")
bs = sum(1 for p in OUTAGE_PLANS for _, _, a, _, _ in pr.plan(p) if pr.arm_seat(a) == "B")
check("budget: worst prices every OUTAGE-stage B row at the row timeout (215 s; stage R's BL row stays 30 s): 21 B rows; 15983 = 260 + 1200 + 1440 + 4338 + 2394 + 3498 + 2253 + 600",
      bs == 21 and pr.worst_s() == 15983 == 260 + 1200 + 1440 + 4338 + 2394 + 3498 + 2253 + 600 and [pr.stage_worst_s(x) for x in pr.STAGES] == [1440, 4338, 2394, 3498, 2253], (bs, pr.worst_s()))
check("budget: min-stage = max(1800, the stage's WORST seconds + 600): r 2040, o2 4938, o2s 2994, o1s 4098, o1v 2853, t 1800", [cli("min-stage", x)[1] for x in ("t",) + pr.STAGES] == ["1800", "2040", "4938", "2994", "4098", "2853"] and all(pr.min_stage_s(x) >= pr.stage_worst_s(x) + 600 for x in pr.STAGES))
check("budget: the hard offset is the worst case + 1200 s rounded UP to a whole 600 s: 17400 s = 4 h 50 min for 15983 (reserve 1417 s), 600 s under the 5 h session cap; the rehearsal's follows the same rule: 8400",
      pr.HARD_QUANTUM_S == 600 and pr.HARD_RESERVE_S == 1200 and pr.HARD_OFFSET_S == {"rejoin-3": 17400, "rejoin-3-rehearsal": 8400, "rejoin-4": 5400, "rejoin-4-rehearsal": 5400, "rejoin-5": 5400, "rejoin-5-rehearsal": 6000, "rejoin-6": 5400, "rejoin-6-rehearsal": 6000, "rejoin-7": 6600, "rejoin-7-rehearsal": 6000} and pr.HARD_OFFSET_S["rejoin-3"] == pr.offset_rule_s(pr.worst_s()) and pr.SESSION_CAP_S - pr.HARD_OFFSET_S["rejoin-3"] == 600 and pr.worst_s() <= pr.HARD_OFFSET_S["rejoin-3"] - pr.HARD_RESERVE_S
      and [pr.offset_rule_s(w) for w in (9350, 10550, 15983)] == [10800, 12000, 17400] and cli("hard-offset", "rejoin-3") == (0, "17400") and cli("hard-offset", "rejoin-3-rehearsal") == (0, "8400") == (0, str(pr.offset_rule_s(pr.rehearsal_s()))) and cli("budget", "rejoin-3") == (0, str(pr.worst_s())))
check("budget: the tools tests are priced at 3940 s = 2314 s measured (R2 rehearsal) x 1.70 (CI's wall growth, an assumption)", pr.TOOLS_TESTS_S == 3940 and abs(3940 - 2314 * 1.70) < 10)
check("budget: the rehearsal = installs 260 + tools tests 3940 + the real-tc check 60 + stage T's smoke 420 + one row per (stage, arm, cell) (R 4 x 30, the outage B rows at 215) = 6949, inside its 8400 s offset",
      pr.rehearsal_s() == 6949 == 260 + 3940 + 60 + 420 + 4 * 30 + (127 * 2 + 215) + (92 * 2 + 215) + (92 * 4 + 215 * 2) + (134 * 2 + 215) and cli("budget", "rejoin-3-rehearsal") == (0, "6949") and pr.rehearsal_s() <= pr.HARD_OFFSET_S["rejoin-3-rehearsal"] - pr.HARD_RESERVE_S and pr.HARD_OFFSET_S["rejoin-3-rehearsal"] == 8400, pr.rehearsal_s())
check("every stage is reachable in order in the worst case of the ones before it (reachable: each stage's left >= its min-stage)", all("ok" in ln for ln in cli("reachable", "rejoin-3")[1].splitlines()) and len(cli("reachable", "rejoin-3")[1].splitlines()) == 6)
rc, out = cli("budget-report", "rejoin-3")
check("budget-report lists the session, every stage, the order seed and the rehearsal's parts", out.count("REJOIN-BUDGET") == 9 and "rehearsal_parts" in out and "tools_rerun_at_launch=0 reserve=1417" in out and "worst=15983" in out and "typical=13736" in out and "hard_offset=17400" in out and "rehearsal=6949" in out
      and "stage=o1v rows=15 row_s=134" in out and "stage=r rows=48 row_s=30" in out and "stage=o2 rows=30 row_s=127 data_s=110 seconds=3810 worst=4338 min_stage=4938" in out and "order_seed=7082 draw_seed=20261207" in out and "stage=t " in out and "stage_t=420" in out and "smoke_rows=2269" in out, out)
# ── seams ──
check("seams: none at the registered design; an env seam or a shrunk constant is named", cli("seams") == (0, "") and "LD_ROW_BYTES" in cli("seams", env={"LD_ROW_BYTES": "1"})[1])
check("every N_ constant is registered and a shrunk value is a seam", all(pr.REGISTERED[k] == getattr(pr, k) for k in pr.REGISTERED) and {"N_R", "N_O2_M", "N_O1S_M", "N_O1V_M", "MIN_VALID_R"} <= set(pr.REGISTERED) and "N_O2_SG" not in pr.REGISTERED and "N_O2_S99" not in pr.REGISTERED
      and (pr.REGISTERED["N_O2_M"], pr.REGISTERED["N_O1S_M"], pr.REGISTERED["N_O1V_M"]) == (12, 6, 6))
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
sdr = pr.plan("rjR")[0]
open(lp, "w").write(ledger([("c2-100", sdr[2], sdr[3], sdr[4], "VOID-WITNESS")]))
check("replace works for stage R rows too (VOID-WITNESS is a replaceable void)", cli("replace", "rjR", lp, "c2-100", sdr[2], sdr[3], str(sdr[4])) == (0, "void-witness"))
for plan_id in ("rjO2", "rjR"):
    full = ledger([(c, a, sd, rp, "VALID") for c, _, a, sd, rp in pr.plan(plan_id)]) + "LD-BATTERY-DONE tag=ld blocks=1\n"
    open(lp, "w").write(full)
    check(f"check {plan_id}: every slot present and the battery done -> rc 0", cli("check", plan_id, lp)[0] == 0)
    open(lp, "w").write(full.replace("LD-BATTERY-DONE", "x"))
    check(f"check {plan_id}: no LD-BATTERY-DONE -> rc 1", cli("check", plan_id, lp)[0] == 1)
    open(lp, "w").write("\n".join(full.splitlines()[:-3]) + "\nLD-BATTERY-DONE\n")
    check(f"check {plan_id}: a missing slot -> rc 1", cli("check", plan_id, lp)[0] == 1)
# ── the rehearsal's run dir (ABORT-REHEARSAL-RJ at a launch) ──
rd = tempfile.mkdtemp()
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: an empty run dir names every missing piece (rc 1, ABORT-REHEARSAL-RJ), stage t and r included", rc == 1 and out.startswith("ABORT-REHEARSAL-RJ") and all(x in out for x in ("stage t", "stage r", "stage o2", "stage o2s", "stage o1s", "stage o1v", "AMENDMENT-REJOIN.txt", "BINSHA.txt", "REALTC-PASS")), out)
check("rehearsal-check: no run dir given -> rc 1", cli("rehearsal-check", os.path.join(rd, "none"))[0] == 1 and cli("rehearsal-check", "")[0] == 1)
for st in ("t",) + pr.STAGES:
    os.makedirs(os.path.join(rd, pr.STAGE_DIR[st]))
open(os.path.join(rd, "o2", "REHEARSAL-PASS"), "w").close()
AM = "AMENDMENT-REJOIN stub" + chr(10) + "".join(pr.draw_text(st) + f"REJOIN-DRAW {st} sha256={pr.draw_sha(st)}" + chr(10) for st in pr.STAGES)
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM)
SH3 = "a" * 64 + "  /dev/shm/x/B/raptorpath  seat=B" + chr(10) + "c" * 64 + "  /dev/shm/x/M/raptorpath  seat=M" + chr(10) + "b" * 64 + "  /dev/shm/x/S/raptorpath  seat=S" + chr(10)
open(os.path.join(rd, "BINSHA.txt"), "w").write(SH3)
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: one stage's REHEARSAL-PASS is not every stage's (rc 1, names the stages without it)", rc == 1 and all(f"stage {x}:" in out for x in ("t", "r", "o2s", "o1s", "o1v")) and "stage o2:" not in out, out)
for st in ("t", "r", "o2s", "o1s", "o1v"):
    open(os.path.join(rd, pr.STAGE_DIR[st], "REHEARSAL-PASS"), "w").close()
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: without the real-tc idle-namespace check's REALTC-PASS the rehearsal is incomplete (rc 1); REALTC-SKIPPED counts only under the stub marker", rc == 1 and "REALTC-PASS" in out and cli("rehearsal-check", rd, env={"LD_TEST_SEAMS": "1"})[0] == 1, out)
open(os.path.join(rd, "REALTC-SKIPPED"), "w").close()
check("rehearsal-check: REALTC-SKIPPED (the stub's skip) is refused without the stub marker and accepted with it", cli("rehearsal-check", rd)[0] == 1 and cli("rehearsal-check", rd, env={"LD_TEST_SEAMS": "1"}) == (0, "REHEARSAL-OK"))
open(os.path.join(rd, "REALTC-PASS"), "w").close()
check("rehearsal-check: every stage's REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt (three seats) and REALTC-PASS -> REHEARSAL-OK, rc 0", cli("rehearsal-check", rd) == (0, "REHEARSAL-OK"))
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM.replace(f"REJOIN-DRAW o1s sha256={pr.draw_sha('o1s')}", "REJOIN-DRAW o1s sha256=" + "0" * 64))
rc, out = cli("rehearsal-check", rd)
check("rehearsal-check: a launch whose draw is not the rehearsal's (REJOIN-DRAW sha, e.g. another DRAW_SEED or another jitter table) is refused naming the stage", rc == 1 and "stage o1s: the launch's draw" in out and "stage o2:" not in out, out)
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM.replace(f"REJOIN-DRAW r sha256={pr.draw_sha('r')}", ""))
check("rehearsal-check: an amendment with no REJOIN-DRAW line for a stage (R included) is refused (none recorded)", "stage r: the launch's draw" in cli("rehearsal-check", rd)[1] and "none recorded" in cli("rehearsal-check", rd)[1])
open(os.path.join(rd, "AMENDMENT-REJOIN.txt"), "w").write(AM)
check("DRAW_SEED is registered (20261207) and named in REGISTERED; a changed value is a seam and moves every stage's draw sha", pr.DRAW_SEED == 20261207 == pr.REGISTERED["DRAW_SEED"] and "draw_seed=20261207" in cli("budget-report", "rejoin-3")[1])
sh0 = {st: pr.draw_sha(st) for st in pr.STAGES}
pr.DRAW_SEED = 1
check("a different DRAW_SEED is a seam and every OUTAGE stage's draw sha differs from the registered one (stage R's differs through its seeds)", any(x.startswith("DRAW_SEED=1") for x in pr.seams()) and all(pr.draw_sha(st) != sh0[st] for st in pr.STAGES))
pr.DRAW_SEED = 20261207
check("rehearsal-check: a BINSHA.txt without a seat's sha (M included) is refused", (open(os.path.join(rd, "BINSHA.txt"), "w").write(SH3.splitlines()[0] + chr(10) + SH3.splitlines()[2] + chr(10)), cli("rehearsal-check", rd))[1][0] == 1
      and "seat M: BINSHA.txt holds no sha for it" in cli("rehearsal-check", rd)[1])
open(os.path.join(rd, "BINSHA.txt"), "w").write(SH3)
check("rehearsal-check: a launch sha that is not the rehearsal's recorded one (any of the three seats) is refused (rc 1, text: not the registered one)",
      all(cli("rehearsal-check", rd, env={f"LD_BIN_SHA_{x}": "e" * 64})[0] == 1 and "is not the registered one (the rehearsal's BINSHA.txt)" in cli("rehearsal-check", rd, env={f"LD_BIN_SHA_{x}": "e" * 64})[1] for x in "BMS")
      and cli("rehearsal-check", rd, env={"LD_BIN_SHA_S": "b" * 64, "LD_BIN_SHA_B": "a" * 64, "LD_BIN_SHA_M": "c" * 64}) == (0, "REHEARSAL-OK"))
# ── the generator's clean rows are the plan's rows (the stub's contract with the plan) ──
for st in pr.OUTAGE_STAGES:
    for arm in pr.STAGE_ARMS[st]:
        r = g.make_row(st, arm)
        row, _ = s.analyse(st, arm, "101", "1", r["rc"], r["drv"], r["cli"], r["srv"], r["blk"])
        check(f"stub generator: a clean {st} {arm} row is VALID under the plan's own spec (the row's jittered onset and duration)", row["status"] == "VALID", row["void_why"])
check("the end tables (sim seed 301): O2 / O2s both ends die and swap; O1s c2s only the server dies and nothing swaps; O1s s2c the client dies and swaps",
      pr.death_ends("o2", "both") == ("c", "s") and pr.death_ends("o2s", "c2s") == ("c", "s") and pr.death_ends("o1s", "c2s") == ("s",) and pr.death_ends("o1s", "s2c") == ("c",)
      and pr.swap_ends("o2", "both") == ("c", "s") and pr.swap_ends("o2s", "c2s") == ("c", "s") and pr.swap_ends("o1s", "c2s") == ("c",) and pr.swap_ends("o1s", "s2c") == ("c",))
check("the O1v end table (sim: N = 1 c2s, client deaths 1 gen 1, server deaths 1 gen 1): both ends die and swap (or revive: the scorer's clause)", pr.death_ends("o1v", "c2s") == ("c", "s") and pr.swap_ends("o1v", "c2s") == ("c", "s"))
check("O1v draws its own slot: its own netem-seed list and arm order under the registered ORDER_SEED; groups 0-2 carry S, M and B, 3-5 S and M; registered in REGISTERED", [len(a) for a in pr.registered_groups("o1v")] == [3, 3, 3, 2, 2, 2] and pr.REGISTERED["N_O1V_S"] == 6 and pr.REGISTERED["N_O1V_B"] == 3
      and pr.REGISTERED["N_O1V_M"] == 6 and pr.REGISTERED["MIN_VALID_O1V"] == 5 and pr.draw("o1v") != pr.draw("o1s")[:6])
E5 = {"RJ_SESSION": "rejoin-5"}
check("session rejoin-5 through the CLI (RJ_SESSION): session-name, stages o1v, seats B M, the budget 4076 / 4588 s (the tools tests priced at 4000 s) with the hard offsets 5400 s and 6000 s (the rehearsal), the registered draw sha and the 12 groups of M and B",
      cli("session-name", env=E5) == (0, "rejoin-5") and cli("stages", "rejoin-5", env=E5) == (0, "o1v") and cli("session-seats", env=E5) == (0, "B M") and cli("budget", "rejoin-5", env=E5) == (0, "4076") and cli("budget", "rejoin-5-rehearsal", env=E5) == (0, "4588")
      and cli("hard-offset", "rejoin-5") == (0, "5400") and cli("hard-offset", "rejoin-5-rehearsal") == (0, "6000") and cli("count", "rjO1v", env=E5) == (0, "24")
      and cli("draw", "o1v", env=E5)[1].endswith("REJOIN-DRAW o1v sha256=a37280f5af8fc8d43ffd01cee5c2e8598943a58479d97b689695fd7d5fd1f832") and cli("seams", env=E5) == (0, ""), cli("budget", "rejoin-5", env=E5))
check("rejoin-3 stays the default without RJ_SESSION (draw sha a1906380) and rejoin-4 under it (18936cce)", cli("draw", "o1v")[1].endswith("a190638092e6d84cb651c5a0b17d6749d784a4ac8ab23ca944b9a1beb268920c") and cli("draw", "o1v", env={"RJ_SESSION": "rejoin-4"})[1].split("sha256=")[1].startswith("18936cce"))
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
