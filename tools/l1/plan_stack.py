#!/usr/bin/env python3
"""Plan stack: our BBR stack (`bbr_rs` + the hand-off gate, arm S) against main, with gate-cpu's F1 and a same-binary control beside it
(docs/derivations/reg-bbr-stack-promotion.md sections 1, 2, 4, 6; the off-Bulk form docs/derivations/guard-offbulk.md). The seat table, the stage and arm tables, the row specs, the pins, the
budget; the row parser and witnesses are s_stack.py, the scorer stack_score.py, the envelope loopdiag_stack.sh. No registration file: every constant here is the registered one.

Sessions (LD_PLAN):  stack-1  stages G then C     stack-2  stages A R P     stack-3  stages L M DB DR     LD_REHEARSE=1 with any token smokes every stage of all three sessions.
Battery plans:      stG stC stA stR stP stM stL stDB stDR (one per stage; the battery's P69 row path reads this file through P69PY / P69SC / P69STR).
Seats:              BASE = main's release binary; BASE2 = a second install of the SAME artefact (stage G's B' arm); CAND = gate-cpu-up. Pins are registered sha256 values (PIN_SHA) and commit prefixes (PIN_PREFIX).
Arms:               B (BASE, no env)  B2 (BASE2; stage G, and stage A at c8 only)  R4 (CAND, RWM_QUIC_CC=bbr_rs alone, the gate off: stage R only, reported never scored)  Z (CAND, no env)  S (CAND, RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1)  F1 (S + RWM_HOFF_TIMER_WANTED=1)  Boff / Soff / F1off (stage D: B / S / F1 + the LD_DIAGS=off token).

    plan_stack.py plan <stX> [smoke]            `cell store arm seed rep group` per line (the smoke is group 0)     plan_stack.py count <stX> [smoke]
    plan_stack.py slot <stX> <group> <arm> | slots <stX> <group>     the binary slot of an arm in a group / an `<arm> <j>` line per arm (the battery installs a fresh copy of each arm's seat binary at <slot root>/slot-<j>/raptorpath)
    plan_stack.py armspec <stX> <cell> <arm>    `BYTES TIMEOUT_S HINT ENV...`, rc 1 on an unknown slot
    plan_stack.py seat <stX> <arm>              the seat whose binary the arm runs         plan_stack.py strings <seat>   `need <s>` / `forbid <s>` lines (ABORT-SEAT)
    plan_stack.py pin <seat> | pin-prefix <seat> | pin-ok <seat> <commit> | pin-sha <seat>     the commit pin env name / the registered prefixes / a prefix check (rc 0 ok) / the registered sha
    plan_stack.py stages <stack-N|all>          the session's stages in run order (lower case, the run-dir names)     stage-seats <stage> | session-seats | stage-plan <stage> | stage-hint <stage>
    plan_stack.py min-stage <stage> | min-repl | hard-offset <token> | budget-token <token[-rehearsal]> | budget   the registered seconds (budget prints the table and the row-bound worst case)
    plan_stack.py seams                         the test seams that differ from the registered design (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)
    plan_stack.py replace <stX> <ledger> <cell> <arm> <seed> <rep>   battery helper: the reason, rc 0 iff the slot's one row is a replaceable void and the stage's cap is not used up
    plan_stack.py check <stX> <ledger>          rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402
import plan_offbulk as po  # noqa: E402
import stage3_parse as sp  # noqa: E402

C2, C8, C1S, C1D = plan69.C2, plan69.C8, plan69.C1S, plan69.C1D
SEEDS = plan69.SEEDS
REGISTERED_GROUPS = 12                       # 12 + 12 per arm and cell (6 per seed), seeds 42 and 7
# LD_STACK_GROUPS: the stub run's fast mode, a test seam (the envelope aborts ABORT-SEAM on it without LD_TEST_SEAMS=1)
N_GROUPS = int(os.environ["LD_STACK_GROUPS"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_STACK_GROUPS") else REGISTERED_GROUPS
MAX_REPLACED = plan69.MAX_REPLACED
BYTES_C1, TIMEOUT_C1 = 400_000_000, 150     # stage G's c1s / c1d rows keep plan 41c's size (stage3_parse.CELL_SPEC) and timeout; c2 / c8 are plan 41d's 600 MB at timeout 200

# ── seats ──
# Strings of the real binaries (grep -aF): both hold `hand_bind=`, `[HOFF] t=`, RWM_HOFF_GATE, RWM_QUIC_CC, `[GATES] RWM_UNIFIED=`, owner_timer_wakes; only CAND holds RWM_HOFF_TIMER_WANTED and `timer_wanted=1 owner_nudges=`.
# `gate=on` / `gate=off` are NOT binary literals (log witnesses only). RWM_STORE is the battery's own preflight string on every seat.
COMMON_NEED = ("RWM_STORE", "hand_bind=", "[HOFF] t=", "RWM_HOFF_GATE", "RWM_QUIC_CC", "[GATES] RWM_UNIFIED=", "owner_timer_wakes")
CAND_ONLY = ("RWM_HOFF_TIMER_WANTED", "timer_wanted=1 owner_nudges=")
SEATS = {
    "BASE": {"pin_env": "LD_PIN_BASE", "need": COMMON_NEED, "forbid": CAND_ONLY},
    "BASE2": {"pin_env": None, "need": COMMON_NEED, "forbid": CAND_ONLY},      # no tree and no commit of its own: a second install of BASE's artefact
    "CAND": {"pin_env": "LD_PIN_CAND", "need": COMMON_NEED + CAND_ONLY, "forbid": ()},
}
SEAT_ORDER = ("BASE", "BASE2", "CAND")
BUILT_SEATS = ("BASE", "CAND")               # the rehearsal builds these; BASE2 is BASE's binary installed twice
# registered pins (reg-bbr-stack-promotion.md section 1; both built in Docker, rustc 1.100.1): main 48b687e8 (an identical binary at 1d3b4cd8) and gate-cpu-up 84417565
PIN_PREFIX = {"BASE": ("48b687e8", "1d3b4cd8"), "CAND": ("84417565",)}
PIN_SHA = {"BASE": "9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5", "BASE2": "9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5",
           "CAND": "ab8a051c625c459574b0dd930ad4433179b6a96d352b483c4b3350089dfd5ee7"}
# the one named exception to the duplicate-sha abort (BASE == CAND still aborts, as does BASE2 == CAND); a BASE2 that is not BASE's sha is an ABORT-SEAT
SAME_BINARY_PAIR = ("BASE", "BASE2")

# ── arms ──
DIAGS_OFF = plan69.DIAGS_OFF                 # the battery's own token LD_DIAGS=off (never a driver env)
S_ENV = ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"]
F1_ENV = S_ENV + ["RWM_HOFF_TIMER_WANTED=1"]
ARM_SEAT = {"B": "BASE", "B2": "BASE2", "Z": "CAND", "S": "CAND", "F1": "CAND", "R4": "CAND", "Boff": "BASE", "Soff": "CAND", "F1off": "CAND"}
ARM_KIND = {"B": "B", "B2": "B", "Z": "Z", "S": "S", "F1": "F1", "R4": "R4", "Boff": "B", "Soff": "S", "F1off": "F1"}
ARM_ENV = {"B": [], "B2": [], "Z": [], "S": list(S_ENV), "F1": list(F1_ENV), "R4": ["RWM_QUIC_CC=bbr_rs"], "Boff": [DIAGS_OFF], "Soff": S_ENV + [DIAGS_OFF], "F1off": F1_ENV + [DIAGS_OFF]}
DIAG_OFF_ARMS = ("Boff", "Soff", "F1off")

# ── stages ──
STAGES = ("G", "C", "A", "R", "P", "M", "L", "DB", "DR")
SESSION = {"stack-1": ("G", "C"), "stack-2": ("A", "R", "P"), "stack-3": ("L", "M", "DB", "DR")}      # M moved to session 3: stage A's B2 rows at c8 (+12 rows) and stage R's R4 rows (+12) would put stack-2 over LD_HARD with M
STAGE_ARMS = {"G": ("B", "B2", "Z", "S", "F1"), "C": ("B", "S"), "A": ("B", "B2", "Z", "S"), "R": ("B", "Z", "S", "R4"), "P": ("B", "Z", "S", "F1"), "M": ("B", "Z", "S"), "L": ("B", "S"),
              "DB": DIAG_OFF_ARMS, "DR": DIAG_OFF_ARMS}
CELL_ARMS = {("A", C2): ("B", "Z", "S")}      # stage A: the second BASE seat (B2) runs at c8 only; B2 against B there is the off-Bulk A/A, reported
STAGE_CELLS = {"G": (C1S, C1D, C2, C8), "C": (C1S, C1D), "A": (C2, C8), "R": (C2,), "P": (C2,), "M": (C2,), "L": (C2,), "DB": (C2,), "DR": (C2,)}
STAGE_HINT = {"G": "bulk", "C": "bulk", "A": "auto", "R": "realtime", "P": "auto", "M": "auto", "L": "realtime", "DB": "bulk", "DR": "realtime"}
CORE = ("A", "R", "P", "M")                   # the off-Bulk stages (witnesses: repair sent and used; rho echoes)
OFF_BULK = ("A", "R", "P", "M", "L", "DR")
PACED = ("P", "L")
SEAT_PRESENCE = {"G": ("BASE", "BASE2", "CAND"), "A": ("BASE", "BASE2", "CAND")}
PLAN_STAGE = {"st" + s: s for s in STAGES}
# The owner's supplement (reg-bbr-stack-promotion.md section 10): ONE group of stage C re-run once, session token stack-sup, plan id stCs = stage C's table restricted to seed 42 rep 4 (its group index
# and its binary slots are the original group's). It is not a session of the guard: it never enters `stages all`, the rehearsal or the budget table.
SUPPLEMENT = {"stack-sup": ("C",)}
SUP_PLAN, SUP_ROWS, SUP_HARD_OFFSET_S = "stCs", ("42", 4), 3600      # LD_HARD = launch + 1 h (owner, 2026-12-04)
PLAN_STAGE[SUP_PLAN] = "C"
STAGE_PLAN = {s: "st" + s for s in STAGES}


def stage_dir(stage):
    return stage.lower()


def stage_seats(stage):
    return SEAT_PRESENCE.get(stage, ("BASE", "CAND"))


def session_seats():
    return SEAT_ORDER


def stages(session):
    return list(SESSION.get(session) or SUPPLEMENT[session])


def all_stages():
    return [s for ss in SESSION.values() for s in ss]


def seat_of(plan_id, arm):
    st = PLAN_STAGE.get(plan_id)
    if st is None or arm not in STAGE_ARMS[st]:
        return None
    return ARM_SEAT[arm]


# ── tables ──
ORDER_SEED = 7071      # registered: the seed of every arm order and binary slot below


def cell_arms(stage, cell):
    """The arms the stage runs at the cell: the stage's arm tuple, less the arms CELL_ARMS names for the cell (stage A's c2 runs no B2)."""
    return CELL_ARMS.get((stage, cell), STAGE_ARMS[stage])


def table_groups(stage):
    """[(cell, "def", arm, seed, rep, group)] in run order. Group g = (seed SEEDS[g % 2], rep g // 2 + 1); a group runs every arm of the cell once per cell. The arm order of block (stage, g, cell) is a seeded
    shuffle (plan_offbulk.random_order, key "stack-order:<ORDER_SEED>:<stage>:<g>:<cell>") of the cell's arm tuple, the pair stages C and L included: no design balances the carry-over of a previous row, so
    none is claimed, and test_plan_stack prints the realised position and carry-over counts."""
    out = []
    for g in range(N_GROUPS):
        seed, rep = SEEDS[g % 2], g // 2 + 1
        for cell in STAGE_CELLS[stage]:
            for arm in po.random_order("stack-order", ORDER_SEED, stage, g, cell, cell_arms(stage, cell)):
                out.append((cell, "def", arm, seed, rep, g))
    return out


def table(stage):
    """[(cell, "def", arm, seed, rep)] in run order: table_groups without its group column (the ledger's slot key)."""
    return [r[:5] for r in table_groups(stage)]


def slot_map(stage, g):
    """{arm: slot j} of (stage, group g): the arm's index in random.Random("stack-slot:<ORDER_SEED>:<stage>:<g>").shuffle(range(len(STAGE_ARMS[stage]))), a bijection. Every arm of the group runs a FRESH copy of its
    seat's binary at <slot root>/slot-<j>/raptorpath, which the battery installs (and sha-checks) before the group's first row."""
    return po.slot_permutation("stack-slot", ORDER_SEED, stage, g, STAGE_ARMS[stage])


def smoke_table(stage):
    """One row per arm on every cell of the stage, seed 42 rep 1 (plan 69's smoke, per stage cell: G's c2 and c8 read hand_bind, b48 and the in-order delay, c1 rows the Bulk fields)."""
    return [(cell, "def", arm, "42", 1) for cell in STAGE_CELLS[stage] for arm in cell_arms(stage, cell)]


def plan_groups(plan_id):
    """table_groups of the plan's stage; the supplement plan keeps only its one (seed, rep) group, every row of it."""
    rows = table_groups(PLAN_STAGE[plan_id])
    return [r for r in rows if (str(r[3]), r[4]) == SUP_ROWS] if plan_id == SUP_PLAN else rows


def plan(plan_id, smoke=False):
    st = PLAN_STAGE.get(plan_id)
    if st is None:
        raise ValueError("unknown plan " + str(plan_id))
    return smoke_table(st) if smoke else [r[:5] for r in plan_groups(plan_id)]


def count_rows(plan_id, smoke=False):
    return len(plan(plan_id, smoke))


def expect_slots(plan_id):
    return {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan(plan_id)}


# ── row specs ──
def cell_spec(stage, cell):
    """-> (bytes, timeout, hint, env tokens) of the stage's cell rows, before the arm env."""
    hint = STAGE_HINT[stage]
    if stage == "G":
        if cell in (C1S, C1D):
            return BYTES_C1, TIMEOUT_C1, hint, []
        return plan69.BYTES_BIG, plan69.TIMEOUT_BIG, hint, []
    if stage == "C":
        return plan69.BYTES_C, plan69.TIMEOUT_C, hint, []      # plan69 stage c: 5 GB, the cell names keep their scenario
    if stage in ("A", "M", "R", "P", "L"):
        return po.cell_spec(stage)      # A / M: 600 MB (M with RWM_DELTA=0.05), R: Realtime 100 MB, P / L: plan 68's paced cells
    if stage == "DB":
        return plan69.BYTES_BIG, plan69.TIMEOUT_BIG, hint, []
    if stage == "DR":
        return plan69.BYTES_RT, plan69.TIMEOUT_RT, hint, []
    raise KeyError(stage)


def valid_slot(plan_id, cell, arm):
    st = PLAN_STAGE.get(plan_id)
    return st is not None and cell in STAGE_CELLS[st] and arm in cell_arms(st, cell)


def armspec(plan_id, cell, arm):
    """`BYTES TIMEOUT HINT ENV...`: the cell spec, then the arm's env (B none; S the controller and the gate; F1 S + the timer; the -off arms carry the LD_DIAGS=off token). None for an unknown slot."""
    if not valid_slot(plan_id, cell, arm):
        return None
    b, t, h, env = cell_spec(PLAN_STAGE[plan_id], cell)
    return (b, t, h, list(env) + ARM_ENV[arm])


def strings(seat):
    s = SEATS[seat]
    return [("need", x) for x in s["need"]] + [("forbid", x) for x in s["forbid"]]


def pin_ok(seat, commit):
    pre = PIN_PREFIX.get(seat)
    return bool(pre) and any(commit.startswith(p) for p in pre)


# ── budget (reg-bbr-stack-promotion.md section 6) ──
ROW_S = {"G": 30.5, "C": 65, "A": 80, "R": 30, "P": 75, "M": 80, "L": 75, "DB": 60, "DR": 30}      # seconds per row (C: see STAGE_FIXED_S)
STAGE_FIXED_S = {"G": 7325, "C": 3101}       # G: 41d's 2 930 s per 96 rows over 240 rows (the registered 7 325 s; 240 x 30.5 is 7 320); C: 69c2's measured 3 101 s for exactly this layout (48 rows at 5 GB)
INSTALL_S, REPL_S = 260, 600                 # per session / per stage (plan 69's allowance for the replacement run)
REHEARSAL_S = 4500
HARD_OFFSET_S = int(4.5 * 3600)              # LD_HARD = launch + 4.5 h
CAP_S = 5 * 3600
MIN_STAGE_S, MIN_REPL_S = plan69.MIN_STAGE_S, plan69.MIN_REPL_S      # plan 67's rule: no stage with under 1 800 s left; no replacement run with under 900 s
REGISTERED_BUDGET_S = {"stack-1": 11886, "stack-2": 13820, "stack-3": 10580}
ROW_BOUND_S = 215                            # the battery's own per-row bound (loopdiag_battery.sh LD_BLOCK_ROW_S default)


def n_rows(stage, groups=REGISTERED_GROUPS):
    return groups * sum(len(cell_arms(stage, c)) for c in STAGE_CELLS[stage])


def stage_seconds(stage, session=None):
    if session in SUPPLEMENT:      # the supplement's 4 rows of stage C at ROW_S["C"] (the whole stage's fixed seconds do not apply)
        return len(plan(SUP_PLAN)) * ROW_S[stage]
    return STAGE_FIXED_S.get(stage) or n_rows(stage) * ROW_S[stage]


def stage_budget_s(stage, session=None):
    """The stage's worst case with its replacement allowance: the seconds it may consume."""
    return stage_seconds(stage, session) + REPL_S


def session_budget_s(session):
    return INSTALL_S + sum(stage_budget_s(s) for s in SESSION[session])


def min_stage_s(stage, session=None):
    """The seconds left before LD_HARD under which the stage is not started: the stage's own budgeted seconds plus one replacement allowance, never below plan 67's 1 800 s (plan69.STAGE_MIN_S is not inherited:
    its `c` is 11 200 s and would never start after G)."""
    return int(max(MIN_STAGE_S, stage_budget_s(stage, session)))


def timeout_bound_s(stage):
    """Rows x the stage's per-row timeout (a row that runs to its timeout every time)."""
    return n_rows(stage) * max(cell_spec(stage, c)[1] for c in STAGE_CELLS[stage])


def row_bound_s(session):
    """-> (rows x the battery's per-row bound ROW_BOUND_S, rows x the cell timeout): the row-bound worst cases. REPORTED, never enforced: they may exceed the cap (a stage that hit its timeout on every row)."""
    rows = sum(n_rows(s) for s in SESSION[session])
    return rows * ROW_BOUND_S, sum(timeout_bound_s(s) for s in SESSION[session])


def budget_token(token):
    if token.endswith("-rehearsal"):
        return REHEARSAL_S
    if token in SUPPLEMENT:
        return INSTALL_S + sum(stage_budget_s(s, token) for s in SUPPLEMENT[token])
    return session_budget_s(token)


def budget_report():
    lines = []
    for sess in SESSION:
        lines.append(f"{sess}: stages {' '.join(SESSION[sess])} worst case {session_budget_s(sess)} s ({session_budget_s(sess) / 3600:.2f} h) LD_HARD offset {HARD_OFFSET_S} s cap {CAP_S} s")
        for s in SESSION[sess]:
            lines.append(f"  stage {s}: rows {n_rows(s)} seconds {stage_seconds(s)} + replacement {REPL_S} = {stage_budget_s(s)}; start threshold {min_stage_s(s)} s")
        rb, tb = row_bound_s(sess)
        lines.append(f"  row-bound worst case: rows x {ROW_BOUND_S} s = {rb} s; rows x cell timeout = {tb} s (reported, not enforced; cap {CAP_S} s)")
    lines.append(f"rehearsal {REHEARSAL_S} s")
    return lines


def seams():
    """The test seams active: plan69's env ones and a changed group count."""
    out = [k for k in plan69.SEAM_ENV if os.environ.get(k)]
    if N_GROUPS != REGISTERED_GROUPS:
        out.append(f"N_GROUPS={N_GROUPS}(registered {REGISTERED_GROUPS})")
    return out


# ── replacements (the battery helper) ──
REPLACEABLE = ("VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-NOREPAIR-RX", "VOID-RHO", "CONTAMINATED", "VOID-COTENANT", "VOID-ONDISK", "VOID-SHORT", "NO_DATA", "VOID-RC")
CRASH = ("VOID-RC", "NO_DATA")


def replaceable(status, arm):
    """A precondition-witness void is re-run once; a crash of an S, F1 or Z row (the CAND seat) is a finding and never replaced (A1: an S crash is never replaced), a crash of a BASE-seat row is."""
    if status in CRASH:
        return ARM_SEAT.get(arm) in ("BASE", "BASE2")
    return status in REPLACEABLE


def _rows(ledger):
    import s69_score
    return s69_score.rows_of([ledger])[0]


def slots(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], str(r["seed"]), str(r["rep"])), []).append(r)
    return d


def replace_decision(plan_id, ledger, cell, arm, seed, rep):
    sl = slots(_rows(ledger))
    mine = sl.get((cell, arm, str(seed), str(rep)), [])
    done = sum(1 for v in sl.values() if len(v) > 1)
    if len(mine) == 1 and replaceable(mine[0]["status"], arm) and done < MAX_REPLACED:
        return mine[0]["status"]
    return None


def check_ledger(plan_id, ledger):
    rows = _rows(ledger)
    text = open(ledger, errors="replace").read()
    got = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = expect_slots(plan_id)
    ok = "LD-BATTERY-DONE" in text and got == want
    print(f"CHECK{plan_id} done={'LD-BATTERY-DONE' in text} slots={len(got & want)}/{len(want)} rows={len(rows)} extra={len(got - want)}")
    return 0 if ok else 1


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd in ("plan", "count"):
        smoke = len(a) > 1 and a[1] == "smoke"
        rows = plan(a[0], smoke)
        if cmd == "count":
            print(len(rows))
        else:
            for row in (rows if smoke else plan_groups(a[0])):
                print(" ".join(str(x) for x in (row + (0,) if smoke else row)))      # the sixth column is the group (the smoke rows are group 0): the battery installs the group's slots before its first row
        return 0
    if cmd in ("slot", "slots"):      # slot <stX> <group> <arm> -> j;  slots <stX> <group> -> an `<arm> <j>` line per arm of the stage
        sm = slot_map(PLAN_STAGE[a[0]], int(a[1]))
        if cmd == "slot":
            if a[2] not in sm:
                return 1
            print(sm[a[2]])
        else:
            for arm in STAGE_ARMS[PLAN_STAGE[a[0]]]:
                print(arm, sm[arm])
        return 0
    if cmd == "armspec":
        spec = armspec(a[0], a[1], a[2])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (plan {a[0]})")
            return 1
        print(spec[0], spec[1], spec[2], *spec[3])
        return 0
    if cmd == "seat":
        s = seat_of(a[0], a[1])
        print(s or "")
        return 0 if s else 1
    if cmd == "strings":
        for k, v in strings(a[0]):
            print(k, v)
        return 0
    if cmd == "pin":
        print(SEATS[a[0]]["pin_env"] or "")
        return 0
    if cmd == "pin-prefix":
        print(*PIN_PREFIX.get(a[0], ()))
        return 0
    if cmd == "pin-ok":
        return 0 if pin_ok(a[0], a[1]) else 1
    if cmd == "pin-sha":
        print(PIN_SHA[a[0]])
        return 0
    if cmd == "stages":
        print(*([stage_dir(s) for s in all_stages()] if a[0] == "all" else [stage_dir(s) for s in stages(a[0])]))
        return 0
    if cmd == "stage-seats":
        print(*stage_seats(a[0].upper()))
        return 0
    if cmd == "session-seats":
        print(*session_seats())
        return 0
    if cmd == "stage-plan":
        print(SUP_PLAN if len(a) > 1 and a[1] in SUPPLEMENT else STAGE_PLAN[a[0].upper()])      # stage-plan <stage> [session]
        return 0
    if cmd == "stage-hint":
        print(STAGE_HINT[a[0].upper()])
        return 0
    if cmd == "stage-dir":
        print(stage_dir(a[0]))
        return 0
    if cmd == "min-stage":
        print(min_stage_s(a[0].upper(), a[1] if len(a) > 1 else None))      # min-stage <stage> [session]
        return 0
    if cmd == "min-repl":
        print(MIN_REPL_S)
        return 0
    if cmd == "hard-offset":
        print(SUP_HARD_OFFSET_S if a and a[0] in SUPPLEMENT else HARD_OFFSET_S)
        return 0
    if cmd == "budget-token":
        print(budget_token(a[0]))
        return 0
    if cmd == "budget":
        print("\n".join(budget_report()))
        return 0
    if cmd == "seams":
        print(" ".join(seams()))
        return 0
    if cmd == "replace":
        why = replace_decision(a[0], a[1], a[2], a[3], a[4], a[5])
        if why is None:
            return 1
        print(why.lower())
        return 0
    if cmd == "check":
        return check_ledger(a[0], a[1])
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
