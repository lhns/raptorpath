#!/usr/bin/env python3
"""Plan rejoin: the outage stages of the leg-rejoin VM guard (docs/derivations/leg-rejoin-owner-loop.md 7.2 and 7.1, leg-liveness.md 8.1 "Return time per side" and 8.6,
guard-offbulk.md 7). Seats, stage tables, draws, row specs, pins, the budget and the replacement rule. The row parser, void rules, clauses and verdicts are s_rejoin.py; the
session envelope is loopdiag_rejoin.sh; the blackout is blackout_inject.py (RWM_BLACKOUT in perf_rwm_c.sh). No numpy here.

Session (LD_PLAN):  rejoin-1   stages O2, O2s, O1s, O1v (the outage stages alone)    rejoin-2   stage T (the tunnel: transfers + the mixed-version refusals) then O2, O2s, O1s, O1v: the registered session B
                    LD_REHEARSE=1 with the token smokes every (stage, arm, cell) once and records the seats (AMENDMENT-REJOIN.txt, BINSHA.txt).
Battery plans:      rjO2 rjO2s rjO1s rjO1v (one per stage; the battery's RJ row path reads this file through the RJ* variables).
Seats:              B = main (v10, no `[RJ]` line), S = the candidate (v11, prints `[RJ]`). Both prebuilt (LD_BIN_PREBUILT_<seat> / LD_BIN_SHA_<seat>), installed on equal-length paths. The
                    padded control X rides the core stages, which are not this session. The registered shas are the REHEARSAL'S: it records them in BINSHA.txt and a launch compares the shas it is given with that file (rehearsal-check). PIN_SHA stays empty
                    (a tracked pin would change the tools manifest at launch and cost a tools-test re-run: +600 s); it is only a test-seam hook, see below.
Draws:              `random.Random(f"{DRAW_SEED}/{stage}")`: per stage one list of netem seeds (one per group, the group's rows share the seed: S and B are paired). Order and slots are the
                    stack's randomised design (plan_offbulk.random_order / slot_permutation, copied here), seeded by the registered ORDER_SEED: the arm order of group g is
                    `random.Random("rejoin-order:<ORDER_SEED>:<stage>:<g>")`'s shuffle of the group's registered arms, and each arm of the group runs a FRESH copy of its seat's binary in slot j of
                    `random.Random("rejoin-slot:<ORDER_SEED>:<stage>:<g>")`'s shuffle (a bijection per group). Both are pure functions of the seed. The tables are always drawn in full; a seam only slices them.

    plan_rejoin.py plan <rjO2|rjO2s|rjO1s|rjO1v> [smoke]       `cell store arm seed rep group` per line     count <plan> [smoke]
    plan_rejoin.py slot <plan> <group> <arm> | slots <plan> <group>     the arm's binary slot j (one number) / `arm j` per arm of the group (the battery installs slot-<j>/raptorpath)
    plan_rejoin.py rehearsal-check <run dir> [session]   rc 0 iff the rehearsal's run dir holds every stage's REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt and REALTC-PASS (a launch refuses otherwise: ABORT-REHEARSAL-RJ)
    plan_rejoin.py armspec <plan> <cell> <arm>           `BYTES TIMEOUT_S HINT BLACKOUT ENV...` (BLACKOUT = <leg>:<dir>:<onset_s>:<dur_s>, ENV = KEY=VALUE tokens); rc 1 on an unknown slot
    plan_rejoin.py seat <arm> | strings <seat> | pin-sha <seat> | stages <rejoin-1|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-dir <stage>
    plan_rejoin.py spec <plan> <arm>                     `leg dir onset_s dur_s rho rtt_leg_ms` (what the scorer reads: the registered cell of the arm)
    plan_rejoin.py draw <stage|all>                      the realised seeds and orders, and `REJOIN-DRAW <stage> sha256=...` lines
    plan_rejoin.py budget <rejoin-1|rejoin-2[-rehearsal]>  the worst-case seconds the session needs before LD_HARD (typical in `budget-report [session]`)      hard-offset <session>      reachable <session>
    plan_rejoin.py t-pairs [smoke]                       stage T's invocations (`seat S hint h`) and mixed pairs (`mixed <client> <server>`)
    plan_rejoin.py min-stage <stage>                     max(1800, the stage's WORST-case seconds + 600): a stage with less left before LD_HARD is not started (ABORT-BUDGET, rc 8)
    plan_rejoin.py replace <plan> <ledger> <cell> <arm> <seed> <rep>   battery helper: the reason, rc 0 iff the slot's one row is a void and the stage's cap is not used up
    plan_rejoin.py check <plan> <ledger>                 rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
    plan_rejoin.py seams                                 the test seams that differ from the registered design (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)

Arms. O2 (c8, Realtime): SR1 = S at rho 1 (scored), SR99 = S at rho 0.99 (REPORTED ONLY: no scored clause; there is no B arm at rho 0.99), BR1 = B at rho 1 (reported), SG = S at rho 1 with the
legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0: stock BBR, gate off; reported; the flip makes bbr_rs + the gate the shipped default, so every other arm runs it with no env); one 40 s blackout of leg 0 client-to-server at 20 s. O2s (c8, Realtime,
rho 1): S, B; the same with 12 s. O1s (c2-100 single leg, `auto`): S-c2s, S-s2c, B-c2s, B-s2c; 8 s c2s (at D = 12 = 2H the client's survival is controller-dependent), 12 s s2c. rho = 1 is the harness default (`--window-reliable` at both ends), rho = 0.99 is
RWM_C_RELIABLE=0 (the Realtime preset's evicting seat).
O1v (c2-100 single leg, `auto`, the flip's outage-survival stage): S, B; ONE 27 s c2s blackout at N = 1. Under the flip (bbr_rs + the hand-off gate by default) the sender's honest window fills during a one-way outage, PTO probes
back off, and the peer's 30 s idle timeout kills a session with no rejoin (B dies about 20-30 s after the outage start); with rejoin both ends die (H = 6 s) and swap and the transfer completes. B's death is a REPORTED
reading (BASE-DEATH), never a clause or a void. The row's seconds carry the outage (a stalled source slips by up to D: OUTAGE_SLIP_S).
Pacing: RWM_PERF_RATE_MBIT = 6 offered load, the object sized to outlast onset + dur + 30 s (O2) / 75 s of data (O2s, O1s) / 90 s (O1v: onset + 27 + 30 = 77 s). Row seconds = data seconds + ROW_OVERHEAD_S (warm-up,
topology, drain, the injector's tail). B rows may run to the row timeout (the leg stays dead on main), so the worst case prices every B row at TIMEOUT_S + ROW_OVERHEAD_S; SR99 (never completes) is priced there in the typical case too.
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SESSION_NAME = "rejoin-1"
C8, C2 = "c8-100", "c2-100"
PIN_SHA = {"B": "", "S": ""}      # stays EMPTY in the tracked tree (ADR-less decision, coordinator 2026-12-05): the registered shas live in the rehearsal's BINSHA.txt, which a launch compares to its LD_BIN_SHA_<seat> (rehearsal_check); filling this would change the tools manifest after the rehearsal and re-run the tools tests at launch (+600 s, not in worst_s). Non-empty only in a test (the envelope still compares a given sha to it)
SEAT_ORDER = ("B", "S")
STAGES = ("o2", "o2s", "o1s", "o1v")
T_STAGE, T_PLAN = "t", "rjT"      # the tunnel stage of session rejoin-2 (vm-batch-1-registration.md 3.3's T on seats B and S): not a table stage, its own battery (tun_rj_battery.sh) and scorer (s_rejoin_t.py)
SESSION2_NAME = "rejoin-2"
SESSION = {SESSION_NAME: STAGES, SESSION2_NAME: (T_STAGE,) + STAGES}      # rejoin-1 = the outage stages alone; rejoin-2 = stage T, then the same outage stages (the registered session B)
STAGE_PLAN = {"o2": "rjO2", "o2s": "rjO2s", "o1s": "rjO1s", "o1v": "rjO1v"}
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items()}      # the TABLE stages only: stage T has no table (T_PLAN is dispatched before this map is read)
STAGE_PLAN[T_STAGE] = T_PLAN
STAGE_DIR = {"o2": "o2", "o2s": "o2s", "o1s": "o1s", "o1v": "o1v", T_STAGE: T_STAGE}
STAGE_CELL = {"o2": C8, "o2s": C8, "o1s": C2, "o1v": C2}
STAGE_HINT = {"o2": "realtime", "o2s": "realtime", "o1s": "auto", "o1v": "auto"}
STAGE_ARMS = {"o2": ("SR1", "SR99", "BR1", "SG"), "o2s": ("S", "B"), "o1s": ("S-c2s", "S-s2c", "B-c2s", "B-s2c"), "o1v": ("S", "B")}

# ── the registered design (two-space constants: test_stubrun's fast mode shrinks them by source edit; `seams` reports a difference) ──
N_O2_S1 = 12      # S at rho 1 (scored)
N_O2_S99 = 6      # S at rho 0.99 (reported)
N_O2_B = 6        # B at rho 1 (reported)
N_O2_SG = 6       # S at rho 1 with the gate off, the legacy arm (reported)
N_O2S = 6         # S and B each
N_O1S_S = 6       # S per direction
N_O1S_B = 3       # B per direction
N_O1V_S = 6       # S (c2s only)
N_O1V_B = 3       # B (c2s only)
MIN_VALID_O2 = 10      # valid S rows at rho 1 below this: O2 reads NOT SHOWN (the 4.4 rule: a minimum of valid rows per stage)
MIN_VALID_O2S = 5      # valid S rows of O2s
MIN_VALID_O1S = 5      # per direction
MIN_VALID_O1V = 5      # valid S rows of O1v
MAX_REPLACED = 2       # voided slots re-run once per stage (6 rows over the session = the 600 s replacement allowance)
REGISTERED = {"N_O2_S1": 12, "N_O2_S99": 6, "N_O2_B": 6, "N_O2_SG": 6, "N_O2S": 6, "N_O1S_S": 6, "N_O1S_B": 3, "N_O1V_S": 6, "N_O1V_B": 3, "MIN_VALID_O2": 10, "MIN_VALID_O2S": 5, "MIN_VALID_O1S": 5, "MIN_VALID_O1V": 5, "ORDER_SEED": 7081, "DRAW_SEED": 20261205}
SCORED_ARMS = {"o2": ("SR1",), "o2s": ("S",), "o1s": ("S-c2s", "S-s2c"), "o1v": ("S",)}      # the ONLY scored arms; every other arm (SR99, BR1, SG, every B arm) is reported with the same numbers
GATE_ENV = "RWM_QUIC_CC=bbr RWM_HOFF_GATE=0"      # the arm SG's env: the REAL legacy override (stock BBR, gate off); every other arm runs the shipped default (bbr_rs + the gate) with no env
GATE_DEFAULT = "1"                # what every other arm's [GATES] line echoes for RWM_HOFF_GATE (the flipped default)
GATE_ARM = "0"                    # what SG's [GATES] line echoes
CC_DEFAULT = "bbr_rs"             # the controller every other arm echoes ("burst-robust BBR")
CC_ARM = "bbr"                    # SG's: quinn's stock BBR ("quinn congestion controller: BBR")
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")

# ── the blackout and the rows ──
PACE_MBIT = 6
TIMEOUT_S = 200
ROW_OVERHEAD_S = 15
DATA_S = {"o2": 110, "o2s": 75, "o1s": 75, "o1v": 90}
OUTAGE_SLIP_S = {"o1v": 27}      # row seconds the outage adds when priced: a 27 s c2s blackout may stall a back-pressured source for its whole length (the other stages sit inside ROW_OVERHEAD_S)
ONSET_S = 20
DUR_S = {("o2", "c2s"): 40, ("o2s", "c2s"): 12, ("o1s", "c2s"): 8, ("o1s", "s2c"): 12, ("o1v", "c2s"): 27.0}      # the ONE table: blackout seconds per (stage, direction)
LEG = 0
H_S = 6.0                   # the death horizon (the paper's T_dead), s
T_A_MS = 2000               # the dial's attempt period T_a, ms
TICK_S = 2.0                # the report tick the clauses count in
SCENARIO_ONE_WAY_MS = {"c2": 5, "c3": 20}      # lib.sh scenario_params (test_plan_rejoin pins it against lib.sh)
# The per-cell end table (sim, seed 301): which end's [RJ] shows the death, and which ends carry a swap (gen / swaps >= 1) because they have their own dial or an incoming. O2 / O2s: both ends die and swap
# (O2s c2s too: the client dies once the server's verdict ends the flow); O1s c2s: only the SERVER dies and it returns with NO swap (gen 0, swaps 0; the client prints no [RJ]); O1s s2c: the CLIENT dies and swaps,
# the server swaps with deaths 0 (reported only); O1v (c2s, D = 27 s): the client's liveness expires too, so BOTH ends die and swap (sim_rejoin t_outage_survival_at_n1_27s_and_22s_complete_under_the_default: deaths 1, gen 1 at each end).
def death_ends(stage, direction):
    return ("c", "s") if stage in ("o2", "o2s", "o1v") else (("s",) if direction == "c2s" else ("c",))


def swap_ends(stage, direction):
    return ("c", "s") if stage in ("o2", "o2s", "o1v") else (("c",) if direction == "s2c" else ())


CELL_LEGS = {C8: ("c2", "c3"), C2: ("c2",)}
CELL_MODE = {C8: "dual", C2: "single"}


def rtt_leg_ms(cell, leg=LEG):
    return 2 * SCENARIO_ONE_WAY_MS[CELL_LEGS[cell][leg]]


def dur_s(stage, direction):
    return DUR_S[(stage, direction)]


def stage_dirs(stage):
    return ("c2s", "s2c") if stage == "o1s" else ("c2s",)


def max_dur_s(stage):
    return max(dur_s(stage, d) for d in stage_dirs(stage))


def bytes_for(stage):
    return PACE_MBIT * 1_000_000 // 8 * DATA_S[stage]


def row_s(stage):
    return DATA_S[stage] + OUTAGE_SLIP_S.get(stage, 0) + ROW_OVERHEAD_S


def timeout_row_s():
    return TIMEOUT_S + ROW_OVERHEAD_S


def arm_seat(arm):
    return arm[0] if arm and arm[0] in SEAT_ORDER else None


def arm_rho(arm):
    return "0.99" if arm == "SR99" else "1"


def arm_scored(stage, arm):
    """True only for the registered scored arms (S at rho 1). SR99 is S at rho 0.99: reported, never scored; there is no B arm at rho 0.99."""
    return arm in SCORED_ARMS[stage]


def arm_env(stage, arm):
    """The arm's env tokens (KEY=VALUE): the pacer, RWM_C_RELIABLE=0 at rho 0.99, RWM_QUIC_CC=bbr RWM_HOFF_GATE=0 on the legacy-override arm SG. No other arm sets a controller or gate env (the flipped default)."""
    env = [f"RWM_PERF_RATE_MBIT={PACE_MBIT}"]
    if arm_rho(arm) != "1":
        env.append("RWM_C_RELIABLE=0")
    if arm == "SG":
        env.extend(GATE_ENV.split())
    return env


def arm_gate(arm):
    return arm == "SG"


def arm_dir(stage, arm):
    if stage == "o1s":
        return arm.split("-", 1)[1]
    return "c2s"      # o2, o2s, o1v


def spec_of(stage, arm):
    """(leg, dir, onset_s, dur_s, rho, rtt_leg_ms) of an arm: what the row was run with and what the scorer reads."""
    d = arm_dir(stage, arm)
    onset, dur = float(ONSET_S), float(dur_s(stage, d))
    return (LEG, d, onset, dur, arm_rho(arm), rtt_leg_ms(STAGE_CELL[stage]))


# ── draws: one netem seed per group (S and B paired); the arm order and the binary slot per group are the stack's randomised design under ORDER_SEED ──
DRAW_SEED = 20261205
ORDER_SEED = 7081        # registered: the seed of every arm order and binary slot (REGISTERED["ORDER_SEED"]); a different value is a seam


def _groups(stage):
    """[(group arms)] in group order: the arms each group carries, before the order shuffle."""
    if stage == "o2":
        return [[a for a, n in (("SR1", N_O2_S1), ("SR99", N_O2_S99), ("BR1", N_O2_B), ("SG", N_O2_SG)) if g < n] for g in range(max(N_O2_S1, N_O2_S99, N_O2_B, N_O2_SG))]
    if stage == "o2s":
        return [["S", "B"] for _ in range(N_O2S)]
    if stage == "o1v":
        return [[a for a, k in (("S", N_O1V_S), ("B", N_O1V_B)) if g < k] for g in range(max(N_O1V_S, N_O1V_B))]
    n = max(N_O1S_S, N_O1S_B)
    return [[a for a, k in (("S-c2s", N_O1S_S), ("S-s2c", N_O1S_S), ("B-c2s", N_O1S_B), ("B-s2c", N_O1S_B)) if g < k] for g in range(n)]


def registered_groups(stage):
    """The REGISTERED group compositions (never the shrunk constants): what the seeds, orders and slots are drawn from, so a fast mode slices the same draw."""
    return {"o2": [["SR1", "SR99", "BR1", "SG"] if g < 6 else ["SR1"] for g in range(12)], "o2s": [["S", "B"]] * 6,
            "o1s": [["S-c2s", "S-s2c", "B-c2s", "B-s2c"] if g < 3 else ["S-c2s", "S-s2c"] for g in range(6)],
            "o1v": [["S", "B"] if g < 3 else ["S"] for g in range(6)]}[stage]


def random_order(stage, g, arms):
    """The arm order of group g: the arm tuple (copied) shuffled by random.Random(f"rejoin-order:{ORDER_SEED}:{stage}:{g}") (plan_offbulk.random_order's rule, prefix rejoin-order)."""
    a = list(arms)
    random.Random(f"rejoin-order:{ORDER_SEED}:{stage}:{g}").shuffle(a)
    return a


def slot_permutation(stage, g, arms):
    """{arm: slot j} of group g: j = the arm's index in random.Random(f"rejoin-slot:{ORDER_SEED}:{stage}:{g}")'s shuffle of range(len(arms)) (a bijection; plan_offbulk.slot_permutation's rule)."""
    perm = list(range(len(arms)))
    random.Random(f"rejoin-slot:{ORDER_SEED}:{stage}:{g}").shuffle(perm)
    return {arm: perm.index(i) for i, arm in enumerate(arms)}


def slot_map(stage, g):
    """{arm: slot j} of group g over the group's REGISTERED arms (the battery installs a fresh copy of each arm's seat binary at <slot root>/slot-<j>/raptorpath before the group's first row)."""
    return slot_permutation(stage, g, registered_groups(stage)[g])


def draw(stage):
    """-> [(group g, seed str, [arms in run order])]. The seeds are drawn from random.Random(f"{DRAW_SEED}/{stage}") and the orders from the ORDER_SEED, both over the REGISTERED groups, so a fast mode slices the same draw."""
    full = registered_groups(stage)
    rng = random.Random(f"{DRAW_SEED}/{stage}")
    seeds = rng.sample(range(100, 1000), len(full))
    reg = _groups(stage)
    return [(g, str(seeds[g]), [a for a in random_order(stage, g, full[g]) if a in reg[g]]) for g in range(len(reg))]


def draw_text(stage):
    return "".join(f"{stage} g{g} seed={sd} order={','.join(order)} slots={','.join(f'{a}:{j}' for a, j in sorted(slot_map(stage, g).items(), key=lambda x: x[1]))}\n" for g, sd, order in draw(stage))


def draw_sha(stage):
    return hashlib.sha256(draw_text(stage).encode()).hexdigest()


def table_groups(stage):
    """[(cell, 'def', arm, seed, rep, group)] in run order: group by group, rep = g + 1."""
    return [(STAGE_CELL[stage], "def", a, sd, g + 1, g) for g, sd, order in draw(stage) for a in order]


def table(stage):
    """[(cell, 'def', arm, seed, rep)] in run order (table_groups without its group column)."""
    return [r[:5] for r in table_groups(stage)]


def smoke_table_groups(stage):
    """One row per (stage, arm, cell): the rehearsal's rows (seed of group 0), in group 0's randomised order; every arm of the stage is in group 0."""
    sd = draw(stage)[0][1]
    return [(STAGE_CELL[stage], "def", a, sd, 1, 0) for a in random_order(stage, 0, STAGE_ARMS[stage])]


def smoke_table(stage):
    return [r[:5] for r in smoke_table_groups(stage)]


def plan(plan_id, smoke=False):
    st = PLAN_STAGE[plan_id]
    return smoke_table(st) if smoke else table(st)


def plan_groups(plan_id, smoke=False):
    st = PLAN_STAGE[plan_id]
    return smoke_table_groups(st) if smoke else table_groups(st)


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
    env = arm_env(st, arm)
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


# ── stage T (vm-batch-1-registration.md 3.3 on seats B and S; rejoin registration 3): the tunnel itself ──
# Transfer rows: cell c2, hints auto and realtime, seats B and S, ONE tunnel bring-up per (seat, hint) with 5 transfers of 100 MB at seed 42 (tun_bulk.sh: kernel TCP inside the tunnel, `raptorpath run` on both ends).
# Mixed-version rows: B as client against S as server and S as client against B as server, one tunnel attempt each (tun_bulk.sh with RWM_BIN_SRV): neither tunnel comes up and the refusal is read from the logs.
T_CELL, T_HINTS, T_REPS, T_BYTES, T_SEED = C2, ("auto", "realtime"), 5, 100_000_000, 42
T_SMOKE_HINTS, T_SMOKE_REPS = ("auto",), 1
T_MIXED = (("B", "S"), ("S", "B"))      # (client seat, server seat)
T_MIX_BYTES, T_MIX_REPS = 1_000_000, 1
T_WORST_S = 1200                         # the registered stage-T seconds (guard-offbulk.md 7 T_S = 1200; vm-batch-1 3.3); the mixed bring-ups (3 attempts of ~25 s each) are inside it
T_SMOKE_S = 420                          # one invocation per seat at auto (REPS 1) and the two mixed pairs: 2 x ~60 s + 2 x ~100 s, with the topology cycles
# What a refusal reads as: the engine's own handshake text (protocol.rs Handshake::deserialize), `[RJ] ... refused=N` on the v11 end when printed. The version numbers are the two wire versions in play.
T_REFUSAL_RE = r"protocol version mismatch: expected (10|11), got (10|11)"


def t_pairs(smoke=False):
    """[(seat, hint)] of the transfer invocations in run order (seats alternate inside each hint, B first), then the mixed pairs [(client, server)]."""
    return [(s, h) for h in (T_SMOKE_HINTS if smoke else T_HINTS) for s in SEAT_ORDER], list(T_MIXED)


# ── budget (guard-offbulk.md 7 shape) ──
INSTALL_S = 260
REPLACEMENT_S = 600
TOOLS_TESTS_S = 2400      # the tools tests' wall in the R2 rehearsal: 2 318 s (parsers rc=0 wall=2318s), 2 324 s by the clock; R1b 2 327 s
REAL_TC_CHECK_S = 60      # the rehearsal's real-tc idle-namespace check (a 1 s blackout on an idle pair, loopdiag_rejoin.sh rj_realtc_check): topology up and down included


def n_rows(stage, smoke=False):
    return len(smoke_table(stage)) if smoke else len(table(stage))


def timeout_arm(arm):
    """SR99 (rho 0.99, a reported S arm) never completes: the receiver abandons seqs inside the outage and the perf client waits to the row timeout (203 s wall in the R2 rehearsal against SR1's 113 s).
    It is priced at the timeout in the typical and the worst case alike; B rows only in the worst case (they run to the timeout only where the leg stays dead on main)."""
    return arm == "SR99"


def stage_seconds(stage):
    """Typical: S and B rows nominal, SR99 rows at the row timeout."""
    return sum(timeout_row_s() if timeout_arm(a) else row_s(stage) for _, _, a, _, _ in table(stage))


def stage_worst_s(stage):
    """The stage's worst case: S rows nominal, every B row and SR99 row at the row timeout (the leg stays dead on main)."""
    return sum(timeout_row_s() if (timeout_arm(a) or arm_seat(a) == "B") else row_s(stage) for _, _, a, _, _ in table(stage))


def _stage_typical(stage):
    return T_WORST_S if stage == T_STAGE else stage_seconds(stage)


def _stage_worst(stage):
    return T_WORST_S if stage == T_STAGE else stage_worst_s(stage)


def typical_s(session=SESSION_NAME):
    return INSTALL_S + sum(_stage_typical(s) for s in SESSION[session]) + REPLACEMENT_S


def worst_s(session=SESSION_NAME):
    return INSTALL_S + sum(_stage_worst(s) for s in SESSION[session]) + REPLACEMENT_S


def rehearsal_s(session=SESSION_NAME):
    """One row per (stage, arm, cell), B rows at the timeout, the installs, the tools tests and the real-tc check; stage T one invocation per seat and the two mixed pairs."""
    t = INSTALL_S + TOOLS_TESTS_S + REAL_TC_CHECK_S
    for s in SESSION[session]:
        if s == T_STAGE:
            t += T_SMOKE_S
            continue
        for _, _, a, _, _ in smoke_table(s):
            t += timeout_row_s() if (timeout_arm(a) or arm_seat(a) == "B") else row_s(s)
    return t


HARD_RESERVE_S = 1200      # the hard offset's reserve over the worst case: 20 min (a slow install or a late replacement before LD_HARD cuts a stage)
HARD_QUANTUM_S = 1200      # and the offset is a whole number of 20 min (rejoin-1 13 200 s = 3 h 40 min: worst 11 327 + 1 200 rounded up; rejoin-2 14 400 s = 4 h: worst 12 527 + 1 200 rounded up)
SESSION_CAP_S = 5 * 3600   # the VM session cap the offset must stay under
HARD_OFFSET_S = {SESSION_NAME: 13200, SESSION_NAME + "-rehearsal": 6000, SESSION2_NAME: 14400, SESSION2_NAME + "-rehearsal": 7200}      # constants (a fast mode's shrunk rows must not move them); test_plan_rejoin asserts each equals offset_rule_s() of its registered worst case (the rehearsals' too: 4662 -> 6000, 5082 -> 7200)


def offset_rule_s(worst):
    """The rule behind HARD_OFFSET_S: the worst case plus HARD_RESERVE_S, rounded UP to a multiple of HARD_QUANTUM_S (a harness number the owner confirms)."""
    return -(-(worst + HARD_RESERVE_S) // HARD_QUANTUM_S) * HARD_QUANTUM_S


def split_token(token):
    """`rejoin-2-rehearsal` -> ("rejoin-2", True)."""
    reh = token.endswith("-rehearsal")
    s = token[: -len("-rehearsal")] if reh else token
    if s not in SESSION:
        raise KeyError(f"unknown session {s}")
    return s, reh


def budget(token):
    s, reh = split_token(token)
    return rehearsal_s(s) if reh else worst_s(s)


def min_stage_s(stage):
    """max(1800, the stage's WORST-case seconds (B and SR99 rows at the row timeout) + 600): a stage never starts on its typical time (O2 typical 4290 / worst 4830, O2s 1080 / 1830, O1s 1620 / 2370, O1v 1188 / 1437 -> 2037)."""
    return max(1800, _stage_worst(stage) + REPLACEMENT_S)


def reachable(session):
    """-> [(stage, seconds left at its start in the worst case, its min-stage)]: every earlier stage at its worst case, the installs spent, the replacement allowance NOT yet spent. A stage whose min-stage exceeds what is left is not
    startable in order (the session would read TRUNCATED on a design that cannot finish), which the registration's offset must prevent."""
    left, out = HARD_OFFSET_S[session] - INSTALL_S, []
    for s in SESSION[session]:
        out.append((s, left, min_stage_s(s)))
        left -= _stage_worst(s)
    return out


def budget_report(session=SESSION_NAME):
    lines = [f"REJOIN-BUDGET installs={INSTALL_S} replacements={REPLACEMENT_S} typical={typical_s(session)} worst={worst_s(session)} rehearsal={rehearsal_s(session)} hard_offset={HARD_OFFSET_S[session]} session={session}"]
    for s in SESSION[session]:
        if s == T_STAGE:
            lines.append(f"REJOIN-BUDGET stage={s} invocations={len(t_pairs()[0])} mixed={len(T_MIXED)} seconds={T_WORST_S} worst={T_WORST_S} min_stage={min_stage_s(s)}")
        else:
            lines.append(f"REJOIN-BUDGET stage={s} rows={n_rows(s)} row_s={row_s(s)} data_s={DATA_S[s]} seconds={stage_seconds(s)} worst={stage_worst_s(s)} min_stage={min_stage_s(s)}")
    lines.append(f"REJOIN-BUDGET order_seed={ORDER_SEED} draw_seed={DRAW_SEED}")
    lines.append(f"REJOIN-BUDGET rehearsal_parts installs={INSTALL_S} tools_tests={TOOLS_TESTS_S} real_tc={REAL_TC_CHECK_S} stage_t={T_SMOKE_S if T_STAGE in SESSION[session] else 0} "
                 f"smoke_rows={rehearsal_s(session) - INSTALL_S - TOOLS_TESTS_S - REAL_TC_CHECK_S - (T_SMOKE_S if T_STAGE in SESSION[session] else 0)} rehearsal={rehearsal_s(session)} "
                 f"needs={'every stage REHEARSAL-PASS incl. T' if T_STAGE in SESSION[session] else 'every stage REHEARSAL-PASS'} tools_rerun_at_launch=0 reserve={HARD_OFFSET_S[session] - worst_s(session)}")
    return lines


def rehearsal_check(run_dir, session=SESSION_NAME):
    """-> [problems] ([] = the rehearsal's run dir is complete): every stage's of the session REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt and REALTC-PASS. A launch without them is ABORT-REHEARSAL-RJ."""
    bad = []
    if not run_dir or not os.path.isdir(run_dir):
        return [f"no rehearsal run dir ({run_dir or 'LD_REHEARSAL_RUN unset'})"]
    for s in SESSION[session]:
        if not os.path.exists(os.path.join(run_dir, STAGE_DIR[s], "REHEARSAL-PASS")):
            bad.append(f"stage {s}: no REHEARSAL-PASS in {os.path.join(run_dir, STAGE_DIR[s])}")
    for f in ("AMENDMENT-REJOIN.txt", "BINSHA.txt"):
        if not os.path.exists(os.path.join(run_dir, f)):
            bad.append(f"no {f}")
    if not (os.path.exists(os.path.join(run_dir, "REALTC-PASS")) or (os.environ.get("LD_TEST_SEAMS") == "1" and os.path.exists(os.path.join(run_dir, "REALTC-SKIPPED")))):
        bad.append("no REALTC-PASS (the real-tc idle-namespace check did not pass; REALTC-SKIPPED counts only under the stub marker)")
    for s in SESSION[session]:      # the draws are registered by the rehearsal (AMENDMENT-REJOIN.txt REJOIN-DRAW lines): a launch whose draw differs (DRAW_SEED, ORDER_SEED, the tables) is not the registered one
        if s == T_STAGE:
            continue
        want = f"REJOIN-DRAW {s} sha256={draw_sha(s)}"
        if os.path.exists(os.path.join(run_dir, "AMENDMENT-REJOIN.txt")) and want not in rehearsal_draws(run_dir):
            bad.append(f"stage {s}: the launch's draw ({want}) is not the rehearsal's ({'; '.join(x for x in rehearsal_draws(run_dir) if x.split()[1] == s) or 'none recorded'})")
    return bad


def rehearsal_draws(run_dir):
    """The `REJOIN-DRAW <stage> sha256=...` lines of the rehearsal's AMENDMENT-REJOIN.txt."""
    try:
        return [ln.strip() for ln in open(os.path.join(run_dir, "AMENDMENT-REJOIN.txt"), errors="replace") if ln.startswith("REJOIN-DRAW ")]
    except OSError:
        return []


def rehearsal_shas(run_dir):
    """{seat: sha} the rehearsal recorded (BINSHA.txt lines `<sha>  <path>  seat=<S>`)."""
    out = {}
    try:
        for ln in open(os.path.join(run_dir, "BINSHA.txt"), errors="replace"):
            parts = ln.split()
            if len(parts) >= 3 and parts[-1].startswith("seat="):
                out[parts[-1][5:]] = parts[0]
    except OSError:
        pass
    return out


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
            for c, s, ar, sd, rp, gr in plan_groups(a[0], smoke):
                print(f"{c} {s} {ar} {sd} {rp} {gr}")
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
    if cmd == "slot":
        j = slot_map(PLAN_STAGE[a[0]], int(a[1])).get(a[2])
        if j is None:
            print(f"UNKNOWN-SLOT {a[2]} group {a[1]} (plan {a[0]})")
            return 1
        print(j)
        return 0
    if cmd == "slots":
        for arm, j in sorted(slot_map(PLAN_STAGE[a[0]], int(a[1])).items(), key=lambda x: x[1]):
            print(arm, j)
        return 0
    if cmd == "rehearsal-check":
        bad = rehearsal_check(a[0] if a else "", a[1] if len(a) > 1 else SESSION_NAME)
        shas = rehearsal_shas(a[0]) if a and not bad else {}
        for seat in SEAT_ORDER:
            given = os.environ.get(f"LD_BIN_SHA_{seat}", "")
            if a and not bad and not shas.get(seat):
                bad.append(f"seat {seat}: BINSHA.txt holds no sha for it")
            elif shas and given and shas.get(seat) != given:
                bad.append(f"seat {seat}: the launch's sha {given[:16]} is not the registered one (the rehearsal's BINSHA.txt) {str(shas.get(seat))[:16]}")
        print("REHEARSAL-OK" if not bad else "ABORT-REHEARSAL-RJ " + "; ".join(bad))
        return 0 if not bad else 1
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
        print("\n".join(budget_report(a[0] if a else SESSION_NAME)))
        return 0
    if cmd == "t-reps":
        print(T_SMOKE_REPS if a and a[0] == "smoke" else T_REPS)
        return 0
    if cmd == "t-bytes":
        print(T_MIX_BYTES if a and a[0] == "mixed" else T_BYTES)
        return 0
    if cmd == "t-seed":
        print(T_SEED)
        return 0
    if cmd == "t-cell":
        print(T_CELL)
        return 0
    if cmd == "t-refusal-re":
        print(T_REFUSAL_RE)
        return 0
    if cmd == "reachable":      # `<stage> left=<s> min=<s> ok|SHORT` per stage in order: every stage startable in the worst case of the ones before it
        for s, left, mn in reachable(a[0]):
            print(f"{s} left={left} min={mn} {'ok' if left >= mn else 'SHORT'}")
        return 0
    if cmd == "t-pairs":      # `seat <S> hint <h>` per transfer invocation, then `mixed <client> <server>` per mixed pair
        inv, mix = t_pairs(len(a) > 0 and a[0] == "smoke")
        for s, h in inv:
            print("seat", s, "hint", h)
        for c, sv in mix:
            print("mixed", c, sv)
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
