#!/usr/bin/env python3
"""Plan rejoin: the outage stages of the leg-rejoin VM guard (docs/derivations/leg-rejoin-owner-loop.md 7.2 and 7.1, leg-liveness.md 8.1 "Return time per side" and 8.6,
guard-offbulk.md 7). Seats, stage tables, draws, row specs, pins, the budget and the replacement rule. The row parser, void rules, clauses and verdicts are s_rejoin.py; the
session envelope is loopdiag_rejoin.sh; the blackout is blackout_inject.py (RWM_BLACKOUT in perf_rwm_c.sh). No numpy here.

Session (LD_PLAN):  rejoin-1   stages O2, O2s, O1s    LD_REHEARSE=1 with the token smokes every (stage, arm, cell) once and records the seats (AMENDMENT-REJOIN.txt, BINSHA.txt).
Battery plans:      rjO2 rjO2s rjO1s (one per stage; the battery's RJ row path reads this file through the RJ* variables).
Seats:              B = main (v10, no `[RJ]` line), S = the candidate (v11, prints `[RJ]`). Both prebuilt (LD_BIN_PREBUILT_<seat> / LD_BIN_SHA_<seat>), installed on equal-length paths. The
                    padded control X rides the core stages, which are not this session. The registered shas are PIN_SHA below (empty until the registration fills them: a launch then
                    refuses, LD_TEST_SEAMS=1 waives it as in the seat calibration).
Draws:              `random.Random(DRAW_SEED)`: per stage one list of netem seeds (one per group, the group's rows share the seed: S and B are paired), and per group the arms' order
                    shuffled (the order is randomised per group, as in the stack and off-Bulk guards). The tables are always drawn in full; a seam only slices them.

    plan_rejoin.py plan <rjO2|rjO2s|rjO1s> [smoke]       `cell store arm seed rep` per line         count <plan> [smoke]
    plan_rejoin.py armspec <plan> <cell> <arm>           `BYTES TIMEOUT_S HINT BLACKOUT ENV...` (BLACKOUT = <leg>:<dir>:<onset_s>:<dur_s>, ENV = KEY=VALUE tokens); rc 1 on an unknown slot
    plan_rejoin.py seat <arm> | strings <seat> | pin-sha <seat> | stages <rejoin-1|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-dir <stage>
    plan_rejoin.py spec <plan> <arm>                     `leg dir onset_s dur_s rho rtt_leg_ms` (what the scorer reads: the registered cell of the arm)
    plan_rejoin.py draw <stage|all>                      the realised seeds and orders, and `REJOIN-DRAW <stage> sha256=...` lines
    plan_rejoin.py budget <rejoin-1|rejoin-1-rehearsal>  the worst-case seconds the session needs before LD_HARD (typical in `budget-report`)      hard-offset <session>
    plan_rejoin.py min-stage <stage>                     max(1800, the stage's seconds + 600): a stage with less left before LD_HARD is not started (ABORT-BUDGET, rc 8)
    plan_rejoin.py replace <plan> <ledger> <cell> <arm> <seed> <rep>   battery helper: the reason, rc 0 iff the slot's one row is a void and the stage's cap is not used up
    plan_rejoin.py check <plan> <ledger>                 rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
    plan_rejoin.py seams                                 the test seams that differ from the registered design (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)

Arms. O2 (c8, Realtime): SR1 = S at rho 1 (scored), SR99 = S at rho 0.99 (reported), BR1 = B at rho 1 (reported); one 40 s blackout of leg 0 client-to-server at 20 s. O2s (c8, Realtime,
rho 1): S, B; the same with 12 s. O1s (c2-100 single leg, `auto`): S-c2s, S-s2c, B-c2s, B-s2c; 12 s. rho = 1 is the harness default (`--window-reliable` at both ends), rho = 0.99 is
RWM_C_RELIABLE=0 (the Realtime preset's evicting seat).
Pacing: RWM_PERF_RATE_MBIT = 6 offered load, the object sized to outlast onset + dur + 30 s (O2) / 75 s of data (O2s, O1s). Row seconds = data seconds + ROW_OVERHEAD_S (warm-up,
topology, drain, the injector's tail). B rows may run to the row timeout (the leg stays dead on main), so the worst case prices every B row at TIMEOUT_S + ROW_OVERHEAD_S.
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SESSION_NAME = "rejoin-1"
C8, C2 = "c8-100", "c2-100"
PIN_SHA = {"B": "", "S": ""}      # filled by the registration (the v10 main build, the v11 candidate); empty = unregistered: a launch refuses, LD_TEST_SEAMS=1 waives
SEAT_ORDER = ("B", "S")
STAGES = ("o2", "o2s", "o1s")
SESSION = {SESSION_NAME: STAGES}
STAGE_PLAN = {"o2": "rjO2", "o2s": "rjO2s", "o1s": "rjO1s"}
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items()}
STAGE_DIR = {"o2": "o2", "o2s": "o2s", "o1s": "o1s"}
STAGE_CELL = {"o2": C8, "o2s": C8, "o1s": C2}
STAGE_HINT = {"o2": "realtime", "o2s": "realtime", "o1s": "auto"}
STAGE_ARMS = {"o2": ("SR1", "SR99", "BR1"), "o2s": ("S", "B"), "o1s": ("S-c2s", "S-s2c", "B-c2s", "B-s2c")}

# ── the registered design (two-space constants: test_stubrun's fast mode shrinks them by source edit; `seams` reports a difference) ──
N_O2_S1 = 12      # S at rho 1 (scored)
N_O2_S99 = 6      # S at rho 0.99 (reported)
N_O2_B = 6        # B at rho 1 (reported)
N_O2S = 6         # S and B each
N_O1S_S = 6       # S per direction
N_O1S_B = 3       # B per direction
MIN_VALID_O2 = 10      # valid S rows at rho 1 below this: O2 reads NOT SHOWN (the 4.4 rule: a minimum of valid rows per stage)
MIN_VALID_O2S = 5      # valid S rows of O2s
MIN_VALID_O1S = 5      # per direction
MAX_REPLACED = 2       # voided slots re-run once per stage (6 rows over the session = the 600 s replacement allowance)
REGISTERED = {"N_O2_S1": 12, "N_O2_S99": 6, "N_O2_B": 6, "N_O2S": 6, "N_O1S_S": 6, "N_O1S_B": 3, "MIN_VALID_O2": 10, "MIN_VALID_O2S": 5, "MIN_VALID_O1S": 5}
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")

# ── the blackout and the rows ──
PACE_MBIT = 6
TIMEOUT_S = 200
ROW_OVERHEAD_S = 15
DATA_S = {"o2": 110, "o2s": 75, "o1s": 75}
ONSET_S = 20
DUR_S = {"o2": 40, "o2s": 12, "o1s": 12}
LEG = 0
H_S = 6.0                   # the death horizon (the paper's T_dead), s
T_A_MS = 2000               # the dial's attempt period T_a, ms
TICK_S = 2.0                # the report tick the clauses count in
SCENARIO_ONE_WAY_MS = {"c2": 5, "c3": 20}      # lib.sh scenario_params (test_plan_rejoin pins it against lib.sh)
CELL_LEGS = {C8: ("c2", "c3"), C2: ("c2",)}
CELL_MODE = {C8: "dual", C2: "single"}


def rtt_leg_ms(cell, leg=LEG):
    return 2 * SCENARIO_ONE_WAY_MS[CELL_LEGS[cell][leg]]


def bytes_for(stage):
    return PACE_MBIT * 1_000_000 // 8 * DATA_S[stage]


def row_s(stage):
    return DATA_S[stage] + ROW_OVERHEAD_S


def timeout_row_s():
    return TIMEOUT_S + ROW_OVERHEAD_S


def arm_seat(arm):
    return arm[0] if arm and arm[0] in SEAT_ORDER else None


def arm_rho(arm):
    return "0.99" if arm == "SR99" else "1"


def arm_dir(stage, arm):
    if stage == "o1s":
        return arm.split("-", 1)[1]
    return "c2s"


def spec_of(stage, arm):
    """(leg, dir, onset_s, dur_s, rho, rtt_leg_ms) of an arm: what the row was run with and what the scorer reads."""
    onset, dur = float(ONSET_S), float(DUR_S[stage])
    return (LEG, arm_dir(stage, arm), onset, dur, arm_rho(arm), rtt_leg_ms(STAGE_CELL[stage]))


# ── draws: one seed per group (S and B paired), the arms' order per group shuffled ──
DRAW_SEED = 20261205


def _groups(stage):
    """[(group arms)] in group order: the arms each group carries, before the order shuffle."""
    if stage == "o2":
        return [[a for a, n in (("SR1", N_O2_S1), ("SR99", N_O2_S99), ("BR1", N_O2_B)) if g < n] for g in range(max(N_O2_S1, N_O2_S99, N_O2_B))]
    if stage == "o2s":
        return [["S", "B"] for _ in range(N_O2S)]
    n = max(N_O1S_S, N_O1S_B)
    return [[a for a, k in (("S-c2s", N_O1S_S), ("S-s2c", N_O1S_S), ("B-c2s", N_O1S_B), ("B-s2c", N_O1S_B)) if g < k] for g in range(n)]


def draw(stage):
    """-> [(group g, seed str, [arms in run order])]. The seeds and the shuffles are drawn from the REGISTERED group counts, never from the (possibly shrunk) ones, so a fast mode slices the same draw."""
    rng = random.Random(f"{DRAW_SEED}/{stage}")
    full = {"o2": [["SR1", "SR99", "BR1"] if g < 6 else ["SR1"] for g in range(12)], "o2s": [["S", "B"]] * 6,
            "o1s": [["S-c2s", "S-s2c", "B-c2s", "B-s2c"] if g < 3 else ["S-c2s", "S-s2c"] for g in range(6)]}[stage]
    seeds = rng.sample(range(100, 1000), len(full))
    out = []
    for g, arms in enumerate(full):
        order = list(arms)
        rng.shuffle(order)
        out.append((g, str(seeds[g]), order))
    reg = _groups(stage)
    return [(g, sd, [a for a in order if g < len(reg) and a in reg[g]]) for g, sd, order in out[:len(reg)]]


def draw_text(stage):
    return "".join(f"{stage} g{g} seed={sd} order={','.join(order)}\n" for g, sd, order in draw(stage))


def draw_sha(stage):
    return hashlib.sha256(draw_text(stage).encode()).hexdigest()


def table(stage):
    """[(cell, 'def', arm, seed, rep)] in run order: group by group, rep = g + 1."""
    return [(STAGE_CELL[stage], "def", a, sd, g + 1) for g, sd, order in draw(stage) for a in order]


def smoke_table(stage):
    """One row per (stage, arm, cell): the rehearsal's rows (seed of group 0)."""
    sd = draw(stage)[0][1]
    return [(STAGE_CELL[stage], "def", a, sd, 1) for a in STAGE_ARMS[stage]]


def plan(plan_id, smoke=False):
    st = PLAN_STAGE[plan_id]
    return smoke_table(st) if smoke else table(st)


def count_rows(plan_id, smoke=False):
    return len(plan(plan_id, smoke))


def expect_slots(plan_id, smoke=False):
    return {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan(plan_id, smoke)}


def valid_slot(plan_id, cell, arm):
    st = PLAN_STAGE.get(plan_id)
    return st is not None and cell == STAGE_CELL[st] and arm in STAGE_ARMS[st]


def armspec(plan_id, cell, arm):
    """`BYTES TIMEOUT HINT BLACKOUT ENV...`: the row's size, timeout, hint, blackout spec and arm env."""
    if not valid_slot(plan_id, cell, arm):
        return None
    st = PLAN_STAGE[plan_id]
    leg, d, onset, dur, rho, _ = spec_of(st, arm)
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else bytes_for(st)
    env = [f"RWM_PERF_RATE_MBIT={PACE_MBIT}"]
    if rho != "1":
        env.append("RWM_C_RELIABLE=0")
    return (nbytes, TIMEOUT_S, STAGE_HINT[st], f"{leg}:{d}:{onset:g}:{dur:g}", env)


# ── seats ──
NEED_COMMON = ("RWM_PERF_RATE_MBIT", "offered-load pacing ACTIVE")      # the pacer is in both seats: without it every row finishes in seconds and reads VOID-SHORT
RJ_STRINGS = ("unread_dropped", "rj_bytes")                              # the `[RJ]` readout's format (transport/quic.rs rejoin_readout)


def strings(seat):
    out = [("need", s) for s in NEED_COMMON]
    out += [("need" if seat == "S" else "forbid", s) for s in RJ_STRINGS]
    return out


def pin_sha(seat):
    return PIN_SHA[seat]


def stages(session):
    if session == "all":
        return list(STAGES)
    return list(SESSION[session])


def stage_seats(stage):
    return SEAT_ORDER


def session_seats():
    return SEAT_ORDER


# ── budget (guard-offbulk.md 7 shape) ──
INSTALL_S = 260
REPLACEMENT_S = 600
TOOLS_TESTS_S = 600


def n_rows(stage, smoke=False):
    return len(smoke_table(stage)) if smoke else len(table(stage))


def stage_seconds(stage):
    return n_rows(stage) * row_s(stage)


def stage_worst_s(stage):
    """The stage's worst case: S rows nominal, every B row at the row timeout (the leg stays dead on main)."""
    nb = sum(1 for _, _, a, _, _ in table(stage) if arm_seat(a) == "B")
    return stage_seconds(stage) + nb * (timeout_row_s() - row_s(stage))


def typical_s():
    return INSTALL_S + sum(stage_seconds(s) for s in STAGES) + REPLACEMENT_S


def worst_s():
    return INSTALL_S + sum(stage_worst_s(s) for s in STAGES) + REPLACEMENT_S


def rehearsal_s():
    """One row per (stage, arm, cell), B rows at the timeout, the installs and the tools tests."""
    t = INSTALL_S + TOOLS_TESTS_S
    for s in STAGES:
        for _, _, a, _, _ in smoke_table(s):
            t += timeout_row_s() if arm_seat(a) == "B" else row_s(s)
    return t


HARD_OFFSET_S = {SESSION_NAME: 3 * 3600, SESSION_NAME + "-rehearsal": 5400}


def budget(token):
    return rehearsal_s() if token.endswith("-rehearsal") else worst_s()


def min_stage_s(stage):
    return max(1800, stage_seconds(stage) + 600)


def budget_report():
    lines = [f"REJOIN-BUDGET installs={INSTALL_S} replacements={REPLACEMENT_S} typical={typical_s()} worst={worst_s()} rehearsal={rehearsal_s()} hard_offset={HARD_OFFSET_S[SESSION_NAME]}"]
    for s in STAGES:
        lines.append(f"REJOIN-BUDGET stage={s} rows={n_rows(s)} row_s={row_s(s)} data_s={DATA_S[s]} seconds={stage_seconds(s)} worst={stage_worst_s(s)} min_stage={min_stage_s(s)}")
    return lines


# ── seams ──
def seams():
    out = [k for k in SEAM_ENV if os.environ.get(k)]
    cur = globals()
    out += [f"{k}={cur[k]}(registered {v})" for k, v in REGISTERED.items() if int(cur[k]) != v]
    return out


# ── the ledger side ──
def replace_cap(plan_id):
    return MAX_REPLACED


def slot_rows(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], str(r["seed"]), str(r["rep"])), []).append(r)
    return d


def replace(plan_id, ledger, cell, arm, seed, rep):
    """Battery helper: the slot's rows so far are exactly one, it is a void (a status of VOID-*), and fewer than the stage's cap of slots hold two rows -> print the reason, rc 0; else rc 1."""
    import s_rejoin
    rows = s_rejoin.rows_of(ledger)
    sl = slot_rows(rows)
    mine = sl.get((cell, arm, str(seed), str(rep)), [])
    done = sum(1 for v in sl.values() if len(v) > 1)
    if len(mine) == 1 and mine[0]["status"].startswith("VOID") and done < replace_cap(plan_id):
        print(mine[0]["status"].lower())
        return 0
    return 1


def check(plan_id, ledger):
    import s_rejoin
    rows = s_rejoin.rows_of(ledger)
    t = open(ledger, errors="replace").read()
    got = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = expect_slots(plan_id)
    ok = "LD-BATTERY-DONE" in t and got == want
    print(f"CHECK{plan_id} done={'LD-BATTERY-DONE' in t} slots={len(got & want)}/{len(want)} rows={len(rows)} extra={len(got - want)}")
    return 0 if ok else 1


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd in ("plan", "count"):
        smoke = len(a) > 1 and a[1] == "smoke"
        if cmd == "count":
            print(count_rows(a[0], smoke))
        else:
            for c, s, ar, sd, rp in plan(a[0], smoke):
                print(f"{c} {s} {ar} {sd} {rp}")
        return 0
    if cmd == "armspec":
        spec = armspec(a[0], a[1], a[2])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (plan {a[0]})")
            return 1
        print(spec[0], spec[1], spec[2], spec[3], *spec[4])
        return 0
    if cmd == "spec":
        print(*spec_of(PLAN_STAGE[a[0]], a[1]))
        return 0
    if cmd == "seat":
        s = arm_seat(a[0])
        print(s or "")
        return 0 if s else 1
    if cmd == "strings":
        for kind, s in strings(a[0]):
            print(kind, s)
        return 0
    if cmd == "pin-sha":
        print(pin_sha(a[0]))
        return 0
    if cmd == "draw":
        for s in (STAGES if a[0] == "all" else (a[0],)):
            sys.stdout.write(draw_text(s))
            print(f"REJOIN-DRAW {s} sha256={draw_sha(s)}")
        return 0
    if cmd == "stages":
        print(*stages(a[0]))
        return 0
    if cmd == "stage-seats":
        print(*stage_seats(a[0].lower()))
        return 0
    if cmd == "session-seats":
        print(*session_seats())
        return 0
    if cmd == "stage-plan":
        print(STAGE_PLAN[a[0].lower()])
        return 0
    if cmd == "stage-dir":
        print(STAGE_DIR[a[0].lower()])
        return 0
    if cmd in ("budget", "budget-token"):
        print(budget(a[0]))
        return 0
    if cmd == "budget-report":
        print("\n".join(budget_report()))
        return 0
    if cmd == "hard-offset":
        print(HARD_OFFSET_S[a[0]])
        return 0
    if cmd == "min-stage":
        print(min_stage_s(a[0].lower()))
        return 0
    if cmd == "seams":
        print(" ".join(seams()))
        return 0
    if cmd == "check":
        return check(a[0], a[1])
    if cmd == "replace":
        return replace(a[0], a[1], a[2], a[3], a[4], a[5])
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
