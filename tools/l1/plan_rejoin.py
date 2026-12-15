#!/usr/bin/env python3
"""Plan rejoin: the VM guard of the leg-rejoin candidate (session rejoin-3; docs/derivations/rejoin-vm-guard-registration-2.md, the frozen first registration is rejoin-guard-frozen-a2's). Seats, stage
tables, draws, row specs, pins, the budget and the replacement rule. The row parsers, void rules, clauses and verdicts are s_rejoin.py (outage stages), s_rejoin_r.py (stage R) and s_rejoin_t.py (stage T);
the session envelope is loopdiag_rejoin.sh; the blackout is blackout_inject.py (RWM_BLACKOUT in perf_rwm_c.sh). No numpy here.

Session (LD_PLAN):  rejoin-3   stages T, R, O2, O2s, O1s, O1v in that order (T the tunnel, R the Realtime goodput stage, then the four outage stages); the other session names are dropped (the frozen tag keeps their harness)
                    LD_REHEARSE=1 with the token smokes every (stage, arm, cell) once and records the seats (AMENDMENT-REJOIN.txt, BINSHA.txt).
Battery plans:      rjR rjO2 rjO2s rjO1s rjO1v (rjO1h too in rejoin-7: O1s at 40 Mbit/s; one per table stage; the battery's RJ row path reads this file through the RJ* variables). Stage T is its own battery (tun_rj_battery.sh).
Seats:              B = accbe909, the flipped default without rejoin (no `[RJ]`, no tsend); M = rejoin-fix2 a151e9a8, the cumulative MIDDLE arm (reported only: prints `[RJ]` with cands / displaced, no tsend);
                    S = rejoin-fix3 ae4ec93d, the SCORED candidate (`[RJ]` and the T-send gauge). All prebuilt (LD_BIN_PREBUILT_<seat> / LD_BIN_SHA_<seat>), pairwise distinct, installed on equal-length paths. The registered shas are the REHEARSAL'S:
                    it records them in BINSHA.txt and a launch compares the shas it is given with that file (rehearsal-check). PIN_SHA stays empty (a tracked pin would change the tools manifest at launch and cost a tools-test
                    re-run: +600 s); it is only a test-seam hook, see below. Stage T runs seats B and S only (M never enters it).
Draws:              `random.Random(f"{DRAW_SEED}/{stage}")`: per stage one list of netem seeds (one per group, the group's rows share the seed: the arms are paired). Order and slots are the
                    stack's randomised design (plan_offbulk.random_order / slot_permutation, copied here), seeded by the registered ORDER_SEED: the arm order of group g is
                    `random.Random("rejoin-order:<ORDER_SEED>:<stage>:<g>")`'s shuffle of the group's registered arms, and each arm of the group runs a FRESH copy of its seat's binary in slot j of
                    `random.Random("rejoin-slot:<ORDER_SEED>:<stage>:<g>")`'s shuffle (a bijection per group). Both are pure functions of the seed. The tables are always drawn in full; a seam only slices them.
Jitter:             an outage row's onset and duration are seeded per (stage, rep) (plus the direction at O1s), NOT per arm: every arm of a group shares the phase, so a pair
                    differs by the seat alone (the replacement of a slot gets the same ones): onset = ONSET_S + uniform(0, ONSET_JITTER_S) from
                    Random(f"rejoin3-onset:{DRAW_SEED}:{stage}[:{dir} at o1s]:{rep}"), dur = D_LO[(stage, dir)] + uniform(0, D_SPAN[(stage, dir)]) from Random(f"rejoin3-dur:... same key"), both rounded to 0.01 s (every D_SPAN is 0 after the sim sweep: only the onset moves). The registered draw text
                    (and its sha) lists them per arm (equal within a group); armspec's BLACKOUT field and the scorer's spec_of read the same function.

    plan_rejoin.py plan <rjR|rjO2|rjO2s|rjO1s|rjO1v> [smoke]    `cell store arm seed rep group` per line     count <plan> [smoke]
    plan_rejoin.py slot <plan> <group> <arm> | slots <plan> <group>     the arm's binary slot j (one number) / `arm j` per arm of the group (the battery installs slot-<j>/raptorpath)
    plan_rejoin.py rehearsal-check <run dir> [session]   rc 0 iff the rehearsal's run dir holds every stage's REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt (all three seats) and REALTC-PASS (a launch refuses otherwise: ABORT-REHEARSAL-RJ)
    plan_rejoin.py armspec <plan> <cell> <arm> <seed> <rep>   `BYTES TIMEOUT_S HINT BLACKOUT ENV...` (BLACKOUT = <leg>:<dir>:<onset_s>:<dur_s>, `-` at stage R; ENV = KEY=VALUE tokens); rc 1 on an unknown slot
    plan_rejoin.py session-name                          the active session (RJ_SESSION=rejoin-4 selects registration 3's design, activate(); unset = rejoin-3)
    plan_rejoin.py seat <arm> | strings <seat> | pin-sha <seat> | stages <rejoin-3|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-dir <stage>
    plan_rejoin.py spec <plan> <arm> [rep]               `leg dir onset_s dur_s rho rtt_leg_ms` (what the scorer reads: the registered cell of the arm, the row's jittered onset and duration)
    plan_rejoin.py draw <stage|all>                      the realised seeds, orders and jitter, and `REJOIN-DRAW <stage> sha256=...` lines
    plan_rejoin.py budget <rejoin-3[-rehearsal]>         the worst-case seconds the session needs before LD_HARD (typical in `budget-report [session]`)      hard-offset <session>      reachable <session>
    plan_rejoin.py t-pairs [smoke]                       stage T's invocations (`seat S hint h`) and mixed pairs (`mixed <client> <server>`)
    plan_rejoin.py min-stage <stage>                     max(1800, the stage's WORST-case seconds + 600): a stage with less left before LD_HARD is not started (ABORT-BUDGET, rc 8)
    plan_rejoin.py replace <plan> <ledger> <cell> <arm> <seed> <rep>   battery helper: the reason, rc 0 iff the slot's one row is a void and the stage's cap is not used up
    plan_rejoin.py check <plan> <ledger>                 rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
    plan_rejoin.py seams                                 the test seams that differ from the registered design (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)

Arms. R (c2-100, Realtime, rho 1, 100 MB, no pacing, no blackout, timeout 150 s): BL = seat B with the legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0: stock BBR, gate off; the scored denominator), M = seat M, S = seat S (scored),
SL = seat S with the legacy override (the registration's B'); M and S run the shipped default (bbr_rs + the gate) with no env. O2 (c8, Realtime, rho 1): SR1 and MR1 (both scored: S is T-send's outage reading, M the rejoin decision), BR1 (reported); one blackout of leg 0 client-to-server (onset 20 s + jitter,
40 s). O2s (c8, Realtime, rho 1): S, M, B; 12 s. O1s (c2-100 single leg, `auto`): S-c2s, S-s2c, M-c2s, M-s2c, B-c2s, B-s2c; c2s 8 s (the knife-edge cell: the onset jitter alone moves its phase against the
server's 2 s tick), s2c 12 s (server deaths <= 1). O1v (c2-100 single leg, `auto`, the flip's outage-survival stage): S, M, B; c2s 27 s at N = 1. Every other arm than BL / SL
runs the flipped default (bbr_rs + the gate) with no controller or gate env. M is SCORED at every outage stage at full n like S (each seat has its own label: `REJOINSTAGE stage=<s> arm=M|S`); B rows are reported with the same numbers; B's death at O1v is a REPORTED reading (BASE-DEATH), never a clause or a void.
Pacing: RWM_PERF_RATE_MBIT = 6 offered load at the outage stages, the object sized to outlast onset + dur + 30 s (O2) / 75 s of data (O2s, O1s) / 90 s (O1v). Row seconds = data seconds + ROW_OVERHEAD_S (warm-up,
topology, drain, the injector's tail) + JITTER_SLIP_S. B rows may run to the row timeout (the leg stays dead on main), so the worst case prices every outage-stage B row at TIMEOUT_S + ROW_OVERHEAD_S. Stage R rows take R_ROW_S.
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SESSION_NAME = "rejoin-3"
C8, C2 = "c8-100", "c2-100"
PIN_SHA = {"B": "", "M": "", "S": ""}      # stays EMPTY in the tracked tree (ADR-less decision, coordinator 2026-12-05): the registered shas live in the rehearsal's BINSHA.txt, which a launch compares to its LD_BIN_SHA_<seat> (rehearsal_check); filling this would change the tools manifest after the rehearsal and re-run the tools tests at launch (+600 s, not in worst_s). Non-empty only in a test (the envelope still compares a given sha to it)
SEAT_ORDER = ("B", "M", "S")
T_SEATS = ("B", "S")      # stage T runs the two seats of the frozen tunnel stage: M never enters it
R_STAGE, R_PLAN = "r", "rjR"
OUTAGE_STAGES = ("o2", "o2s", "o1s", "o1v")
STAGES = (R_STAGE,) + OUTAGE_STAGES      # the TABLE stages (draws, plans, batteries); stage T has no table
T_STAGE, T_PLAN = "t", "rjT"      # the tunnel stage (vm-batch-1-registration.md 3.3's T on seats B and S): not a table stage, its own battery (tun_rj_battery.sh) and scorer (s_rejoin_t.py)
SESSION = {SESSION_NAME: (T_STAGE, R_STAGE) + OUTAGE_STAGES, "rejoin-4": ("o1v",), "rejoin-5": ("o1v",), "rejoin-6": ("o2",), "rejoin-7": ("o1s", "o1h")}      # the session's stage order (rejoin-4: registration 3, O1v alone on M under the owner's lines; rejoin-5: the rejoin-handshake rtt0 change, O1v alone, M against B; activate() below)
STAGE_PLAN = {"r": R_PLAN, "o2": "rjO2", "o2s": "rjO2s", "o1s": "rjO1s", "o1v": "rjO1v"}
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items()}      # the TABLE stages only: stage T has no table (T_PLAN is dispatched before this map is read)
STAGE_PLAN[T_STAGE] = T_PLAN
STAGE_DIR = {"r": "r", "o2": "o2", "o2s": "o2s", "o1s": "o1s", "o1v": "o1v", T_STAGE: T_STAGE}
STAGE_CELL = {"r": C2, "o2": C8, "o2s": C8, "o1s": C2, "o1v": C2}
STAGE_HINT = {"r": "realtime", "o2": "realtime", "o2s": "realtime", "o1s": "auto", "o1v": "auto"}
STAGE_ARMS = {"r": ("BL", "M", "S", "SL"), "o2": ("SR1", "MR1", "BR1"), "o2s": ("S", "M", "B"), "o1s": ("S-c2s", "S-s2c", "M-c2s", "M-s2c", "B-c2s", "B-s2c"), "o1v": ("S", "M", "B")}      # group 0's arms (the registered groups below are slices)

# ── the registered design (two-space constants: test_stubrun's fast mode shrinks them by source edit; `seams` reports a difference) ──
N_R = 12          # stage R groups (each carries all four arms)
N_O2_S1 = 12      # S at rho 1 (scored)
N_O2_M = 12       # M at rho 1 (scored: the rejoin decision, full n like S)
N_O2_B = 6        # B at rho 1 (reported)
N_O2S = 6         # S, M and B each
N_O1S_S = 6       # S per direction
N_O1S_M = 6       # M per direction (scored, full n like S)
N_O1S_B = 3       # B per direction
N_O1V_S = 6       # S (c2s only)
N_O1V_M = 6       # M (c2s only; scored, full n like S)
N_O1V_B = 3       # B (c2s only)
MIN_VALID_R = 10       # valid (S, BL) pairs of stage R below this: R reads NOT SHOWN, and REFUTED needs at least this many
MIN_VALID_O2 = 10      # valid S rows at rho 1 below this: O2 reads NOT SHOWN (the 4.4 rule: a minimum of valid rows per stage)
MIN_VALID_O2S = 5      # valid S rows of O2s
MIN_VALID_O1S = 5      # per direction
MIN_VALID_O1V = 5      # valid S rows of O1v
MAX_REPLACED = 2       # voided slots re-run once per stage (10 rows over the five table stages = the 1000 s replacement allowance)
REGISTERED = {"N_R": 12, "N_O2_S1": 12, "N_O2_M": 12, "N_O2_B": 6, "N_O2S": 6, "N_O1S_S": 6, "N_O1S_M": 6, "N_O1S_B": 3, "N_O1V_S": 6, "N_O1V_M": 6, "N_O1V_B": 3, "MIN_VALID_R": 10, "MIN_VALID_O2": 10, "MIN_VALID_O2S": 5,
              "MIN_VALID_O1S": 5, "MIN_VALID_O1V": 5, "ORDER_SEED": 7082, "DRAW_SEED": 20261207}
SCORED_ARMS = {"r": ("S",), "o2": ("SR1", "MR1"), "o2s": ("S", "M"), "o1s": ("S-c2s", "S-s2c", "M-c2s", "M-s2c"), "o1v": ("S", "M")}      # the scored arms (stage R's verdict is stage-level, s_rejoin_r.py: S against the BL denominator). At the outage stages each SEAT's scored arms give one label: M's is the rejoin decision, S's is T-send's outage reading; B arms are reported with the same numbers


def scored_arms(stage, seat):
    """The scored arms of one seat at a stage: what that seat's REJOINSTAGE label is computed over."""
    return tuple(a for a in SCORED_ARMS[stage] if arm_seat(a) == seat)
GATE_ENV = "RWM_QUIC_CC=bbr RWM_HOFF_GATE=0"      # the legacy arms' env (stage R: BL and SL): the REAL legacy override (stock BBR, gate off); every other arm runs the shipped default (bbr_rs + the gate) with no env
LEGACY_ARMS = ("BL", "SL")
GATE_DEFAULT = "1"                # what every other arm's [GATES] line echoes for RWM_HOFF_GATE (the flipped default)
GATE_ARM = "0"                    # what the legacy arms' [GATES] line echoes
CC_DEFAULT = "bbr_rs"             # the controller every other arm echoes ("burst-robust BBR")
CC_ARM = "bbr"                    # the legacy arms': quinn's stock BBR ("quinn congestion controller: BBR")
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")

# ── the blackout and the rows ──
PACE_MBIT = 6
PACE_MBIT_AT = {}      # per-stage pacing override (Mbit/s); empty outside rejoin-7 (o1h: 40)
O1_STAGES = ("o1s", "o1h")      # the stages whose arms carry a direction suffix (o1h exists in rejoin-7 only: activate())
TIMEOUT_S = 200
ROW_OVERHEAD_S = 15
JITTER_SLIP_S = 2      # an outage row's seconds the jitter adds when priced (the onset moves by up to 2 s; the data seconds already cover the latest one)
R_BYTES = 100_000_000
R_TIMEOUT_S = 150
R_ROW_S = 30           # a stage R row, typical and worst (plan 64's / the stack registration's measured stage R row, `R: 30`)
DATA_S = {"o2": 110, "o2s": 75, "o1s": 75, "o1v": 90}
OUTAGE_SLIP_S = {"o1v": 27}      # row seconds the outage adds when priced: a 27 s c2s blackout may stall a back-pressured source for its whole length (the other stages sit inside ROW_OVERHEAD_S)
ONSET_S = 20
ONSET_JITTER_S = 2.0
# the ONE table: blackout duration seconds per (stage, direction) = D_LO + uniform(0, D_SPAN). The sim sweep set every D_SPAN to 0: the onset jitter alone spreads the restore phase against the attempt grid; the machinery stays so a span can be put back.
D_LO = {("o2", "c2s"): 40.0, ("o2s", "c2s"): 12.0, ("o1s", "c2s"): 8.0, ("o1s", "s2c"): 12.0, ("o1v", "c2s"): 27.0}
D_SPAN = {("o2", "c2s"): 0.0, ("o2s", "c2s"): 0.0, ("o1s", "c2s"): 0.0, ("o1s", "s2c"): 0.0, ("o1v", "c2s"): 0.0}
LEG = 0
H_S = 6.0                   # the death horizon (the paper's T_dead), s
T_A_MS = 2000               # the dial's attempt period T_a, ms
TICK_S = 2.0                # the report tick the clauses count in
SCENARIO_ONE_WAY_MS = {"c2": 5, "c3": 20}      # lib.sh scenario_params (test_plan_rejoin pins it against lib.sh)
# The per-cell end table (sim, seed 301): which end's [RJ] shows the death, and which ends carry a swap (gen / swaps >= 1) because they have their own dial or an incoming. O2 / O2s: both ends die and swap
# (O2s c2s too: the client dies once the server's verdict ends the flow); O1s c2s: only the SERVER dies and it returns with NO swap (gen 0, swaps 0; the client prints no [RJ]); O1s s2c: the CLIENT dies and swaps,
# the server swaps with deaths 0 (reported only); O1v (c2s, D = 25-27 s): the client's liveness expires too, so BOTH ends die and swap or revive (sim_rejoin t_outage_survival_at_n1_27s_and_22s_complete_under_the_default: deaths 1, gen 1 at each end).
def death_ends(stage, direction):
    return ("c", "s") if stage in ("o2", "o2s", "o1v") else (("s",) if direction == "c2s" else ("c",))


def swap_ends(stage, direction):
    """The ends asked a swap (or a revival where the scorer accepts one). O1s c2s (amendment 1): the client, asked ONLY if it died (the scorer drops it otherwise): its verdict falls in
    (t_e + 2 s, t_e + 6 s] when the old connection has not revived first, and then it dials."""
    return ("c", "s") if stage in ("o2", "o2s", "o1v") else ("c",)


CELL_LEGS = {C8: ("c2", "c3"), C2: ("c2",)}
CELL_MODE = {C8: "dual", C2: "single"}


def rtt_leg_ms(cell, leg=LEG):
    return 2 * SCENARIO_ONE_WAY_MS[CELL_LEGS[cell][leg]]


def stage_dirs(stage):
    return tuple(dict.fromkeys(arm_dir(stage, a) for a in STAGE_ARMS[stage]))      # the directions the stage's arms carry (o1s: both in rejoin-3, c2s alone in rejoin-7)


def dur_max_s(stage, direction):
    return D_LO[(stage, direction)] + D_SPAN[(stage, direction)]


def max_dur_s(stage):
    return max(dur_max_s(stage, d) for d in stage_dirs(stage))


def jitter(stage, arm, rep):
    """-> (onset_s, dur_s) of the row of (stage, arm, rep), rounded to 0.01 s: ONSET_S + uniform(0, ONSET_JITTER_S) and D_LO + uniform(0, D_SPAN) from seeded generators, a pure function of (DRAW_SEED, stage, arm, rep)
    (the replacement of a slot is the same row slot, so it gets the same ones; the netem seed is not part of it)."""
    d = arm_dir(stage, arm)
    if HS_SESSION and stage == "o1v":      # rejoin-5: the onset is drawn on the attempt grid's phase (see HS_ONSET), D fixed
        u = random.Random(f"rejoin5-onset:{DRAW_SEED}:o1v:{rep}").random()
        lo, span = HS_ONSET[0] if int(rep) <= HS_CLEAN_N else HS_ONSET[1]
        return round(lo + span * u, 2), round(D_LO[(stage, d)] + D_SPAN[(stage, d)], 2)
    key = f"{stage}:{d}" if stage in O1_STAGES else stage      # the phase belongs to the group: every arm of (stage, rep) gets the same onset (o1s: per direction, its two directions are two rows of a group)
    u_on = random.Random(f"rejoin3-onset:{DRAW_SEED}:{key}:{rep}").uniform(0, ONSET_JITTER_S)
    u_d = random.Random(f"rejoin3-dur:{DRAW_SEED}:{key}:{rep}").uniform(0, D_SPAN[(stage, d)])
    return round(ONSET_S + u_on, 2), round(D_LO[(stage, d)] + u_d, 2)


def bytes_for(stage):
    return R_BYTES if stage == R_STAGE else pace_mbit(stage) * 1_000_000 // 8 * DATA_S[stage]


def pace_mbit(stage):
    return PACE_MBIT_AT.get(stage, PACE_MBIT)


def row_s(stage):
    if stage == R_STAGE:
        return R_ROW_S
    return DATA_S[stage] + OUTAGE_SLIP_S.get(stage, 0) + ROW_OVERHEAD_S + JITTER_SLIP_S


def timeout_row_s():
    return TIMEOUT_S + ROW_OVERHEAD_S


def arm_seat(arm):
    return arm[0] if arm and arm[0] in SEAT_ORDER else None


def arm_rho(arm):
    return "1"      # rho 1 everywhere (the harness default `--window-reliable`); the rho 0.99 arm of the first registration is dropped


def arm_scored(stage, arm):
    """True only for the registered scored arms (S at rho 1). M and B arms are reported, and stage R's S is scored at the stage level (s_rejoin_r.py)."""
    return arm in SCORED_ARMS[stage]


def arm_env(stage, arm):
    """The arm's env tokens (KEY=VALUE): the pacer at the outage stages (none at stage R: it runs unpaced), and the legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0) on the stage R arms BL and SL. No other arm sets a
    controller or gate env (the flipped default)."""
    env = [] if stage == R_STAGE else [f"RWM_PERF_RATE_MBIT={pace_mbit(stage)}"]
    if arm_gate(arm):
        env.extend(GATE_ENV.split())
    return env


def arm_gate(arm):
    return arm in LEGACY_ARMS


def arm_dir(stage, arm):
    if stage in O1_STAGES:
        return arm.split("-", 1)[1]
    return "c2s"      # o2, o2s, o1v


def spec_of(stage, arm, rep):
    """(leg, dir, onset_s, dur_s, rho, rtt_leg_ms) of an outage row: what the row was run with and what the scorer reads (the onset and duration are the row's own: jitter(stage, arm, rep))."""
    d = arm_dir(stage, arm)
    onset, dur = jitter(stage, arm, rep)
    return (LEG, d, onset, dur, arm_rho(arm), rtt_leg_ms(STAGE_CELL[stage]))


# ── draws: one netem seed per group (the arms of a group are paired); the arm order and the binary slot per group are the stack's randomised design under ORDER_SEED ──
DRAW_SEED = 20261207
ORDER_SEED = 7082        # registered: the seed of every arm order and binary slot (REGISTERED["ORDER_SEED"]); a different value is a seam


def _groups(stage):
    """[(group arms)] in group order: the arms each group carries, before the order shuffle."""
    if stage == "r":
        return [list(STAGE_ARMS["r"]) for _ in range(N_R)]
    if stage == "o2":
        return [[a for a, n in (("SR1", N_O2_S1), ("MR1", N_O2_M), ("BR1", N_O2_B)) if g < n] for g in range(max(N_O2_S1, N_O2_M, N_O2_B))]
    if stage == "o2s":
        return [list(STAGE_ARMS["o2s"]) for _ in range(N_O2S)]
    if stage == "o1v":
        return [[a for a, k in (("S", N_O1V_S), ("M", N_O1V_M), ("B", N_O1V_B)) if g < k] for g in range(max(N_O1V_S, N_O1V_M, N_O1V_B))]
    if OW_SESSION:      # rejoin-7: both arms in every group, at both stages
        return [[a for a, k in (("M-c2s", N_OW_M), ("B-c2s", N_OW_B)) if g < k] for g in range(max(N_OW_M, N_OW_B))]
    n = max(N_O1S_S, N_O1S_M, N_O1S_B)
    return [[a for a, k in (("S-c2s", N_O1S_S), ("S-s2c", N_O1S_S), ("M-c2s", N_O1S_M), ("M-s2c", N_O1S_M), ("B-c2s", N_O1S_B), ("B-s2c", N_O1S_B)) if g < k] for g in range(n)]


def registered_groups(stage):
    """The REGISTERED group compositions (never the shrunk constants): what the seeds, orders and slots are drawn from, so a fast mode slices the same draw."""
    if FO_SESSION and stage == "o2":      # rejoin-6: every group carries both arms
        return [["MR1", "BR1"] for _ in range(12)]
    if OW_SESSION and stage in O1_STAGES:      # rejoin-7: every group carries both arms
        return [["M-c2s", "B-c2s"] for _ in range(12)]
    return {"r": [["BL", "M", "S", "SL"]] * 12, "o2": [["SR1", "MR1", "BR1"] if g < 6 else ["SR1", "MR1"] for g in range(12)], "o2s": [["S", "M", "B"]] * 6,
            "o1s": [["S-c2s", "S-s2c", "M-c2s", "M-s2c", "B-c2s", "B-s2c"] if g < 3 else ["S-c2s", "S-s2c", "M-c2s", "M-s2c"] for g in range(6)],
            "o1v": O1V_GROUPS}[stage]


O1V_GROUPS = [["S", "M", "B"] if g < 3 else ["S", "M"] for g in range(6)]      # the registered O1v groups (rejoin-4 replaces them: activate())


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
    seeds = hs_seeds() if (HS_SESSION and stage == "o1v") else random.Random(f"{DRAW_SEED}/{stage}").sample(range(100, 1000), len(full))
    reg = _groups(stage)
    return [(g, str(seeds[g]), [a for a in random_order(stage, g, full[g]) if a in reg[g]]) for g in range(len(reg))]


HS_PH_ORIGIN = 18.89      # rejoin-5: on the stored rejoin-4 rows the restore's phase on the client's attempt grid is (onset - 18.89) mod T_a, within +-0.03 s
HS_ONSET = ((21.00, 0.30), (20.00, 2.0))      # (onset base, span) of the clean groups / the early groups: onsets 21.00-21.30 put the phase in about 0.11-0.41 s, where the two ladders differ most
HS_CLEAN_N = 8      # groups 0-7 take clean netem seeds (no drop among the first 20 skbs after the restore), groups 8-11 early ones
R0_BASE = 0.333      # quinn's initial_rtt: BASE's rtt0
T_A_S = T_A_MS / 1000.0


def hs_ladder(r0):
    """The client's Initial probe ladder in seconds after an attempt's start: PTO0 = 3 r0, doubling: 3 r0 (2^j - 1) for j = 1, 2, ... while below T_a (BASE r0 = 0.333: [0.999])."""
    out, j = [], 1
    while 3 * r0 * (2 ** j - 1) < T_A_S:
        out.append(3 * r0 * (2 ** j - 1))
        j += 1
    return out


def hs_wait(ph, r0):
    """W(ph, r0): the wait from the restore to the completion of the attempt pending at it, which started ph before: its first rung at or after ph, else the next attempt (started at T_a) completes at once.
    The attempt's own start (0) counts too: a negative ph (the attempt started after the restore) waits -ph, its Initial goes at once."""
    return min(x for x in [0.0] + hs_ladder(r0) + [T_A_S] if x >= ph) - ph


def hs_ph_pred(onset):
    return round((onset - HS_PH_ORIGIN) % T_A_S, 3)


_PRIOR = {}


def prior_o1v_seeds():
    """The O1v seeds rejoin-3's and rejoin-4's draws used (computed from those sessions' draws; the active session is restored)."""
    if not _PRIOR:
        cur = SESSION_NAME
        for sess in ("rejoin-3", "rejoin-4"):
            activate(sess)
            _PRIOR[sess] = {int(sd) for _, sd, _ in draw("o1v")}
        activate(cur)
    return set().union(*_PRIOR.values())


def hs_seeds():
    """rejoin-5's group seeds: the first 8 clean, then the first 4 early seeds of random.Random(f"{DRAW_SEED}/o1v").sample(range(100, 1000), 900), prior sessions' seeds excluded."""
    import netem_ge
    prior = prior_o1v_seeds()
    clean, early = [], []
    for sd in random.Random(f"{DRAW_SEED}/o1v").sample(range(100, 1000), 900):
        if sd in prior:
            continue
        (clean if netem_ge.drops(sd, NETEM_EARLY_K) == [] else early).append(sd)
    return [str(x) for x in clean[:HS_CLEAN_N] + early[:len(registered_groups("o1v")) - HS_CLEAN_N]]


NETEM_EARLY_K = 20      # registration 3, section 4: the skbs after the restore that the rejoin's handshake can meet (reported: `burst=` per row)
NETEM_PRINT_N = 60      # the draw text prints the seed's drop indices among this many skbs after the restore (any window can be read from it)


def netem_early(seed, n=None):
    """The c2s link's drop indices among the first n skbs after the restore (netem re-seeds on the restore's `tc qdisc change`: netem_ge.py)."""
    import netem_ge
    return netem_ge.drops(int(seed), NETEM_PRINT_N if n is None else n)


def jitter_text(stage, g, order):
    """The group's jitter as the draw text prints it: `arm:onset/dur` per arm in run order (rep = g + 1); stage R has no blackout."""
    if stage == R_STAGE:
        return "-"
    return ",".join(f"{a}:{jitter(stage, a, g + 1)[0]:.2f}/{jitter(stage, a, g + 1)[1]:.2f}" for a in order)


def hs_text(g, sd):
    """rejoin-5's draw text per group: the class, the netem pattern after the restore, the predicted phase and the two ladders' waits at it (W_cand12 at r0 = 12 ms)."""
    ph = hs_ph_pred(jitter("o1v", "M", g + 1)[0])
    return f" class={'clean' if g < HS_CLEAN_N else 'early'} netem_after_restore[{NETEM_PRINT_N}]={','.join(map(str, netem_early(sd))) or '-'} ph_pred={ph:.3f} W_cand12={hs_wait(ph, 0.012):.3f} W_base={hs_wait(ph, R0_BASE):.3f}"


def draw_text(stage):
    early = (lambda sd: f" netem_after_restore[{NETEM_PRINT_N}]={','.join(map(str, netem_early(sd))) or '-'}") if (OWNER_LINES and stage != R_STAGE) else (lambda sd: "")      # rejoin-4 only: the rejoin-3 draw text (and its sha) is unchanged
    return "".join(f"{stage} g{g} seed={sd} order={','.join(order)} slots={','.join(f'{a}:{j}' for a, j in sorted(slot_map(stage, g).items(), key=lambda x: x[1]))} jitter={jitter_text(stage, g, order)}{hs_text(g, sd) if (HS_SESSION and stage == 'o1v') else early(sd)}\n" for g, sd, order in draw(stage))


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


def fmt_s(x):
    """A spec number the way the RWM_BLACKOUT field prints it (0.01 s resolution, no trailing zeros)."""
    return f"{round(x, 2):g}"


def armspec(plan_id, cell, arm, seed=None, rep=1):
    """`BYTES TIMEOUT HINT BLACKOUT ENV...`: the row's size, timeout, hint, blackout spec and arm env. The blackout carries the row's jittered onset and duration (jitter(stage, arm, rep): the netem seed is part of the
    call for the record, not of the draw); stage R has none (BLACKOUT `-`: the battery sets no RWM_BLACKOUT)."""
    if not valid_slot(plan_id, cell, arm):
        return None
    st = PLAN_STAGE[plan_id]
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else bytes_for(st)
    env = arm_env(st, arm)
    if st == R_STAGE:
        return (nbytes, R_TIMEOUT_S, STAGE_HINT[st], "-", env)
    leg, d, onset, dur, rho, _ = spec_of(st, arm, rep)
    return (nbytes, TIMEOUT_S, STAGE_HINT[st], f"{leg}:{d}:{fmt_s(onset)}:{fmt_s(dur)}", env)


# ── seats ──
NEED_COMMON = ("RWM_PERF_RATE_MBIT", "offered-load pacing ACTIVE")      # the pacer is in every seat: without it every outage row finishes in seconds and reads VOID-SHORT
RJ_STRINGS = ("unread_dropped", "rj_bytes", "displaced:")                # the `[RJ]` readout's format (transport/quic.rs rejoin_readout; `displaced:` is the rejoin-fix2 gauge)
TSEND_STRING = "tsend=x"                                                # the T-send `[SPAN]` gauge's token (control/tsend.rs token(): ` tsend=x<x>/h<ms>/s<ms>`); no leading space: the envelope reads the strings with `read`, which strips it
SEAT_HAS_RJ = {"B": False, "M": True, "S": True}
SEAT_HAS_TSEND = {"B": False, "M": False, "S": True}


OW_STRINGS = ("dead_tx:",)      # rejoin-7: the [RJ] readout's DEAD-close gauge (rel-oneway-gap); BASE (main) prints none
FO_STRINGS = ("stall_mean_us=",)      # rejoin-6: the stalled-leg term's gauge on the `[ETA] site=sender` line (net/eta.rs); BASE prints none
HS_STRINGS = ("hs_rtt0:", "rejoin QUIC handshake")      # rejoin-5: the candidate's [RJ] gauge and log line; BASE (main) holds neither


def strings(seat):
    out = [("need", s) for s in NEED_COMMON]
    out += [("need" if (SEAT_HAS_RJ[seat] or ((HS_SESSION or FO_SESSION or OW_SESSION) and seat == "B")) else "forbid", s) for s in RJ_STRINGS]
    if FO_SESSION:
        out += [("need" if seat == "M" else "forbid", s) for s in FO_STRINGS]
    if OW_SESSION:
        out += [("need" if seat == "M" else "forbid", s) for s in OW_STRINGS]
    if HS_SESSION:
        out += [("need" if seat == "M" else "forbid", s) for s in HS_STRINGS]
    out += [("need" if (SEAT_HAS_TSEND[seat] or HS_SESSION or FO_SESSION or OW_SESSION) else "forbid", TSEND_STRING)]      # rejoin-5: both seats are main-based and carry T-send
    return out


def pin_sha(seat):
    return PIN_SHA[seat]


def stages(session):
    if session == "all":
        return list(STAGES)
    return list(SESSION[session])


def stage_seats(stage):
    return T_SEATS if stage == T_STAGE else SEAT_ORDER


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
    return [(s, h) for h in (T_SMOKE_HINTS if smoke else T_HINTS) for s in T_SEATS], list(T_MIXED)


# ── budget (guard-offbulk.md 7 shape) ──
INSTALL_S = 260
REPLACEMENT_S = 600       # registration 1's allowance: six replaced rows over the session (two slots per outage stage plus one in stage R)
TOOLS_TESTS_S = 3940      # 2 314 s measured in the R2 rehearsal (parsers wall) x 1.70, the growth of CI's wall (16.7 -> 28.4 min) taken as the tools tests' growth: an ASSUMPTION, not measured on the VM
REAL_TC_CHECK_S = 60      # the rehearsal's real-tc idle-namespace check (a 1 s blackout on an idle pair, loopdiag_rejoin.sh rj_realtc_check): topology up and down included


def n_rows(stage, smoke=False):
    return len(smoke_table(stage)) if smoke else len(table(stage))


def _row_cost(stage, arm, worst):
    """One row's seconds: row_s, except an outage-stage B row in the worst case (the leg stays dead on main: it runs to the row timeout). Stage R rows are R_ROW_S in both."""
    if worst and stage != R_STAGE and arm_seat(arm) == "B" and BASE_DIES:
        return timeout_row_s()
    return row_s(stage)


def stage_seconds(stage):
    """Typical: every row nominal."""
    return sum(_row_cost(stage, a, False) for _, _, a, _, _ in table(stage))


def stage_worst_s(stage):
    """The stage's worst case: every outage-stage B row at the row timeout (the leg stays dead on main)."""
    return sum(_row_cost(stage, a, True) for _, _, a, _, _ in table(stage))


def _stage_typical(stage):
    return T_WORST_S if stage == T_STAGE else stage_seconds(stage)


def _stage_worst(stage):
    return T_WORST_S if stage == T_STAGE else stage_worst_s(stage)


def typical_s(session=SESSION_NAME):
    return INSTALL_S + sum(_stage_typical(s) for s in SESSION[session]) + REPLACEMENT_S


def worst_s(session=SESSION_NAME):
    return INSTALL_S + sum(_stage_worst(s) for s in SESSION[session]) + REPLACEMENT_S


def rehearsal_s(session=SESSION_NAME):
    """One row per (stage, arm, cell), outage-stage B rows at the timeout, the installs, the tools tests and the real-tc check; stage T one invocation per seat and the two mixed pairs."""
    t = INSTALL_S + TOOLS_TESTS_S + REAL_TC_CHECK_S
    for s in SESSION[session]:
        if s == T_STAGE:
            t += T_SMOKE_S
            continue
        t += sum(_row_cost(s, a, True) for _, _, a, _, _ in smoke_table(s))
    return t


MIN_STAGE_RESERVE_S = 600   # the replacement allowance a stage keeps on top of its worst case before it may start (was REPLACEMENT_S when that was 600; it is its own number now)
HARD_RESERVE_S = 1200      # the hard offset's reserve over the worst case: 20 min (a slow install or a late replacement before LD_HARD cuts a stage)
HARD_QUANTUM_S = 600       # and the offset is a whole number of 10 min (rejoin-3 17 400 s = 4 h 50 min: worst 15 983 + 1 200 rounded up; under the 5 h cap by 600 s)
SESSION_CAP_S = 5 * 3600   # the VM session cap the offset must stay under
HARD_OFFSET_S = {SESSION_NAME: 17400, SESSION_NAME + "-rehearsal": 8400, "rejoin-4": 5400, "rejoin-4-rehearsal": 5400, "rejoin-5": 5400, "rejoin-5-rehearsal": 6000, "rejoin-6": 5400, "rejoin-6-rehearsal": 6000, "rejoin-7": 6600, "rejoin-7-rehearsal": 6000}      # constants (a fast mode's shrunk rows must not move them); test_plan_rejoin asserts each equals offset_rule_s() of its registered worst case (the rehearsal's too: 7164 -> 8400)


def offset_rule_s(worst):
    """The rule behind HARD_OFFSET_S: the worst case plus HARD_RESERVE_S, rounded UP to a multiple of HARD_QUANTUM_S (a harness number the owner confirms)."""
    return -(-(worst + HARD_RESERVE_S) // HARD_QUANTUM_S) * HARD_QUANTUM_S


def split_token(token):
    """`rejoin-3-rehearsal` -> ("rejoin-3", True)."""
    reh = token.endswith("-rehearsal")
    s = token[: -len("-rehearsal")] if reh else token
    if s not in SESSION:
        raise KeyError(f"unknown session {s}")
    if s != SESSION_NAME:      # the tables are the ACTIVE session's (activate): pricing another session with them would be wrong
        raise KeyError(f"session {s} is not the active one ({SESSION_NAME}): set RJ_SESSION={s}")
    return s, reh


def budget(token):
    s, reh = split_token(token)
    return rehearsal_s(s) if reh else worst_s(s)


def min_stage_s(stage):
    """max(1800, the stage's WORST-case seconds (outage-stage B rows at the row timeout) + 600): a stage never starts on its typical time."""
    return max(1800, _stage_worst(stage) + MIN_STAGE_RESERVE_S)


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
            lines.append(f"REJOIN-BUDGET stage={s} rows={n_rows(s)} row_s={row_s(s)} data_s={DATA_S.get(s, 0)} seconds={stage_seconds(s)} worst={stage_worst_s(s)} min_stage={min_stage_s(s)}")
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
    for s in SESSION[session]:      # the draws are registered by the rehearsal (AMENDMENT-REJOIN.txt REJOIN-DRAW lines): a launch whose draw differs (DRAW_SEED, ORDER_SEED, the tables, the jitter) is not the registered one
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


# ── the session: rejoin-3 (registration 2) by default; rejoin-4 (registration 3) when RJ_SESSION=rejoin-4 (the envelope exports it for LD_PLAN=rejoin-4 and hands it to every battery) ──
OWNER_LINES = False      # rejoin-4: the owner's rejoin lines of 2026-12-08 decide O1v (s_rejoin.py: per-row hard clauses, the stage's median return from the logged recovery stamp)
REJOIN4 = {      # registration 3 (docs/derivations/rejoin-vm-guard-registration-3.md): O1v alone, seat M scored at n = 12, B reported on groups 0-5, fresh draws
    "SESSION_NAME": "rejoin-4", "SEAT_ORDER": ("B", "M"), "N_O1V_S": 0, "N_O1V_M": 12, "N_O1V_B": 6, "MIN_VALID_O1V": 10, "DRAW_SEED": 20261208, "ORDER_SEED": 8082,
    "O1V_GROUPS": [["M", "B"] if g < 6 else ["M"] for g in range(12)], "TOOLS_TESTS_S": 3300, "OWNER_LINES": True}
BASE_DIES = True      # rejoin-3 / rejoin-4: main has no rejoin, a B row may run to the row timeout (priced so); rejoin-5: main rejoins
HS_SESSION = False      # rejoin-5: the rejoin-handshake rtt0 change (leg-rejoin-owner-loop.md 3.9): its draw, onsets, budget and the scorer's handshake readings
REJOIN5 = {      # session rejoin-5: O1v alone, M = CAND (rtt0 handshake) scored at n = 12 against B = BASE (main, which rejoins) reported at n = 12; every group carries both arms
    "SESSION_NAME": "rejoin-5", "SEAT_ORDER": ("B", "M"), "N_O1V_S": 0, "N_O1V_M": 12, "N_O1V_B": 12, "MIN_VALID_O1V": 10, "DRAW_SEED": 202612085, "ORDER_SEED": 8085,
    "O1V_GROUPS": [["M", "B"] for g in range(12)], "TOOLS_TESTS_S": 4000, "OWNER_LINES": True, "BASE_DIES": False, "HS_SESSION": True}
FO_SESSION = False      # rejoin-6: the stalled-leg term (rel-failover, place-defect-auto-leg-dark): stage O2 at the Auto hint, leg 0 c2s 27 s, M = CAND against B = main, both rejoin; the clause is the recovery time (s_rejoin.fo_row)
REJOIN6 = {      # session rejoin-6: O2 alone at Auto, M = CAND (the stalled-leg term) scored at n = 12 against B = BASE (main) reported at n = 12
    "SESSION_NAME": "rejoin-6", "SEAT_ORDER": ("B", "M"), "N_O2_S1": 0, "N_O2_M": 12, "N_O2_B": 12, "MIN_VALID_O2": 10, "DRAW_SEED": 202612157, "ORDER_SEED": 8157,
    "TOOLS_TESTS_S": 4000, "BASE_DIES": False, "FO_SESSION": True}
OW_SESSION = False      # rejoin-7: the acceptor's DEAD close (rel-oneway-gap): stages O1s and O1h (c2-100 single leg, Auto, c2s 8 s), M = CAND against B = main, both rejoin; the clauses are the recovery time and the DEAD-close witness (s_rejoin.ow_row)
N_OW_M = 12      # rejoin-7: M-c2s groups per stage (scored)
N_OW_B = 12      # rejoin-7: B-c2s groups per stage (reported)
MIN_VALID_O1H = 5
REJOIN7 = {      # session rejoin-7: O1s (6 Mbit/s) and O1h (40 Mbit/s), M-c2s scored at n = 12 per stage against B-c2s reported at n = 12; every group carries both arms
    "SESSION_NAME": "rejoin-7", "SEAT_ORDER": ("B", "M"), "MIN_VALID_O1S": 10, "MIN_VALID_O1H": 10, "DRAW_SEED": 202612167, "ORDER_SEED": 8167,
    "TOOLS_TESTS_S": 4000, "BASE_DIES": False, "OW_SESSION": True, "OWNER_LINES": True}
_SESSION_KEYS = tuple(REJOIN4) + ("OW_SESSION", "N_OW_M", "N_OW_B", "MIN_VALID_O1S", "MIN_VALID_O1H", "OUTAGE_STAGES", "STAGES", "STAGE_PLAN", "PLAN_STAGE", "STAGE_DIR", "STAGE_CELL", "DATA_S", "D_SPAN", "PACE_MBIT_AT") + ("STAGE_ARMS", "SCORED_ARMS", "REGISTERED", "BASE_DIES", "HS_SESSION", "FO_SESSION", "STAGE_HINT", "D_LO", "N_O2_S1", "N_O2_M", "N_O2_B", "MIN_VALID_O2")
_BASE = {}


def activate(session):
    """Set the module's registered design to `session`'s (rejoin-3 = the defaults above; rejoin-4 = REJOIN4). Idempotent; any other session name is an error."""
    import copy
    g = globals()
    if not _BASE:
        _BASE.update({k: copy.deepcopy(g[k]) for k in _SESSION_KEYS})
    for k, v in _BASE.items():
        g[k] = copy.deepcopy(v)
    if session == "rejoin-3":
        return
    if session not in ("rejoin-4", "rejoin-5", "rejoin-6", "rejoin-7"):
        raise KeyError(f"unknown session {session}")
    for k, v in {"rejoin-4": REJOIN4, "rejoin-5": REJOIN5, "rejoin-6": REJOIN6, "rejoin-7": REJOIN7}[session].items():
        g[k] = copy.deepcopy(v)
    if session == "rejoin-6":
        g["STAGE_ARMS"] = dict(g["STAGE_ARMS"], o2=("MR1", "BR1"))
        g["SCORED_ARMS"] = dict(g["SCORED_ARMS"], o2=("MR1",))
        g["STAGE_HINT"] = dict(g["STAGE_HINT"], o2="auto")
        g["D_LO"][("o2", "c2s")] = 27.0      # the leg stays dark 27 s (the host test cuts 12 s; the VM cell is the O1v duration at N = 2)
        g["REGISTERED"] = dict(g["REGISTERED"], N_O2_S1=0, N_O2_M=12, N_O2_B=12, MIN_VALID_O2=10, DRAW_SEED=g["DRAW_SEED"], ORDER_SEED=g["ORDER_SEED"])
        return
    if session == "rejoin-7":
        g["OUTAGE_STAGES"] = ("o1s", "o1h")      # o1h exists in this session only
        g["STAGES"] = g["OUTAGE_STAGES"]
        g["STAGE_PLAN"] = {"o1s": "rjO1s", "o1h": "rjO1h", T_STAGE: T_PLAN}
        g["PLAN_STAGE"] = {"rjO1s": "o1s", "rjO1h": "o1h"}
        g["STAGE_DIR"] = dict(g["STAGE_DIR"], o1h="o1h")
        g["STAGE_CELL"] = dict(g["STAGE_CELL"], o1h=C2)
        g["STAGE_HINT"] = dict(g["STAGE_HINT"], o1h="auto")
        g["DATA_S"] = dict(g["DATA_S"], o1h=75)
        g["D_LO"][("o1h", "c2s")] = 8.0
        g["D_SPAN"][("o1h", "c2s")] = 0.0
        g["PACE_MBIT_AT"] = {"o1h": 40}
        g["STAGE_ARMS"] = dict(g["STAGE_ARMS"], o1s=("M-c2s", "B-c2s"), o1h=("M-c2s", "B-c2s"))
        g["SCORED_ARMS"] = dict(g["SCORED_ARMS"], o1s=("M-c2s",), o1h=("M-c2s",))
        g["REGISTERED"] = dict(g["REGISTERED"], N_OW_M=12, N_OW_B=12, MIN_VALID_O1S=10, MIN_VALID_O1H=10, DRAW_SEED=g["DRAW_SEED"], ORDER_SEED=g["ORDER_SEED"])
        return
    g["STAGE_ARMS"] = dict(g["STAGE_ARMS"], o1v=("M", "B"))
    g["SCORED_ARMS"] = dict(g["SCORED_ARMS"], o1v=("M",))
    g["REGISTERED"] = dict(g["REGISTERED"], N_O1V_S=0, N_O1V_M=12, N_O1V_B=g["N_O1V_B"], MIN_VALID_O1V=10, DRAW_SEED=g["DRAW_SEED"], ORDER_SEED=g["ORDER_SEED"])


activate(os.environ.get("RJ_SESSION") or "rejoin-3")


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
        if len(a) < 5:      # the row's seed and rep are part of the call: without the rep every row would silently get rep 1's jitter
            print("usage: armspec <plan> <cell> <arm> <seed> <rep>")
            return 2
        spec = armspec(a[0], a[1], a[2], a[3], a[4])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (plan {a[0]})")
            return 1
        print(spec[0], spec[1], spec[2], spec[3], *spec[4])
        return 0
    if cmd == "spec":
        print(*spec_of(PLAN_STAGE[a[0]], a[1], a[2] if len(a) > 2 else 1))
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
        sess = a[1] if len(a) > 1 else SESSION_NAME
        bad = rehearsal_check(a[0] if a else "", sess)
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
    if cmd == "session-name":      # the active session (RJ_SESSION, default rejoin-3): the envelope refuses a launch whose LD_PLAN differs
        print(SESSION_NAME)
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
