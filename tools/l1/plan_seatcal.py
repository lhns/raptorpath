#!/usr/bin/env python3
"""Plan seatcal: the seat calibration (docs/derivations/seat-calibration-registration.md sections 1, 2, 4, 5, 8, 9): six copies K1..K6 of ONE binary at A c8 Auto, crossed with the position in the group.
The seat table, the K1 / K2 tables and their draws, the row specs, the pins, the budget, the whole-group replacement rule; the row parser and witnesses are s_seatcal.py, the Part 1 scorer seatcal_score.py,
the Part 2 record scorer seatcal_rescore.py, the envelope loopdiag_seatcal.sh, the battery's group loop seatcal_groups.sh. No numpy here.

Session (LD_PLAN):  seatcal-1  stages K1 then K2     LD_REHEARSE=1 with the token smokes both stages (one row per copy for K1, one per arm for K2) and records the seats.
Battery plans:      scK1 scK2 (one per stage; the battery's P69 row path reads this file through P69PY / P69SC / P69STR).
Seats:              K1..K6, six installs of the ONE file whose sha256 is PIN_SHA. K1's arms are the six copies (arm name = seat name); K2's arm B runs the K1 path and arm C the K2 path (K3..K6 unused in K2).
Draws:              `random.Random(20261204)`: K1 = for g in 0..11 a fresh [K1..K6] shuffled in place; K2 = then the list of six "BC" and six "CB" shuffled. The registered tables are always drawn in full (a
                    group-count seam only slices them), so the K2 draw never moves.

    plan_seatcal.py plan <scK> [smoke]            `cell store arm seed rep` per line        plan_seatcal.py count <scK> [smoke]       plan-g <scK> [smoke]   `g cell store arm seed rep` per line
    plan_seatcal.py armspec <scK> <cell> <arm>    `BYTES TIMEOUT_S HINT ENV...`, rc 1 on an unknown slot                          seat <scK> <arm> | strings <seat> | pin <seat> | pin-prefix <seat> | pin-ok <seat> <c> | pin-sha <seat>
    plan_seatcal.py draw <K1|K2|all>              the realised tables and `SEATCAL-DRAW <stage> sha256=...` lines                  group-step <scK> <g> [smoke]   `install` | `check` (the group's seat step)
    plan_seatcal.py same-binary-seats             the K seats (the named exception to the duplicate-sha abort)        stages <seatcal-1|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-hint <stage> | stage-dir <stage> | min-stage <stage> | min-repl | hard-offset <token> | budget-token <token[-rehearsal]> | budget
    plan_seatcal.py seams                         the test seams that differ from the registered design (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)
    plan_seatcal.py replace-group <scK> <ledger> <g>   battery helper: the reason, rc 0 iff the group holds a replaceable void, was not re-run yet and the stage's cap (2 groups) is not used up
    plan_seatcal.py check <scK> <ledger>          rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402
import plan_offbulk as po  # noqa: E402

C8 = plan69.C8
CELL = C8                                    # A c8 Auto: the off-Bulk A stage's cell spec
PIN_SHA = "e0207b507c97aed7e6fe8bbbc039168a3bfd640e95f1331c0c0995b6d3654f73"      # the S build (commit 2f473d83): the binary aa5 and aa7 ran (registration section 1)
REGISTERED_GROUPS = 12
# LD_SEATCAL_GROUPS: the stub run's fast mode, a test seam (the envelope aborts ABORT-SEAM on it without LD_TEST_SEAMS=1). It slices the registered draw; the re-install point is half the groups.
N_GROUPS = int(os.environ["LD_SEATCAL_GROUPS"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_SEATCAL_GROUPS") else REGISTERED_GROUPS
DRAW_SEED = 20261204
SEEDS = {"K1": ("42", "7"), "K2": ("43", "8")}      # seeds deliberately reused (section 2): K1 the A-stage seeds, K2 the confirmation's
MAX_RERUN_GROUPS = 2

SEAT_ORDER = ("K1", "K2", "K3", "K4", "K5", "K6")
COPIES = SEAT_ORDER
STAGES = ("K1", "K2")
SAME_BINARY_SEATS = SEAT_ORDER                # the NAMED exception to the duplicate-sha abort: the six K seats are one file by design (any other pair sharing a sha still aborts)
SESSION = {"seatcal-1": STAGES}
STAGE_ARMS = {"K1": COPIES, "K2": ("B", "C")}
ARM_SEAT = {**{c: c for c in COPIES}, "B": "K1", "C": "K2"}
STAGE_SEATS = {"K1": SEAT_ORDER, "K2": ("K1", "K2")}
STAGE_HINT = {"K1": "auto", "K2": "auto"}
PLAN_STAGE = {"sc" + s: s for s in STAGES}
STAGE_PLAN = {s: "sc" + s for s in STAGES}
NEED_STRINGS = ("RWM_STORE", po.binary_string("ldm<i>="))      # the S build prints ldm (the law gauge ldm[2]); the registered file holds both (the seat check greps the stem)


def stage_dir(stage):
    return stage.lower()


def stages(session):
    return list(SESSION[session])


def all_stages():
    return list(STAGES)


def stage_seats(stage):
    return STAGE_SEATS[stage]


def session_seats():
    return SEAT_ORDER


def seat_of(plan_id, arm):
    st = PLAN_STAGE.get(plan_id)
    if st is None or arm not in STAGE_ARMS[st]:
        return None
    return ARM_SEAT[arm]


# ── the draws (the registered tables, always drawn in full) ──
def draw_tables():
    """-> (K1 orders, K2 orders): K1 = 12 permutations of K1..K6, K2 = 12 orders `BC` / `CB` (six each)."""
    rng = random.Random(DRAW_SEED)
    k1 = []
    for _ in range(REGISTERED_GROUPS):
        lst = list(COPIES)
        rng.shuffle(lst)
        k1.append(lst)
    k2 = ["BC"] * 6 + ["CB"] * 6
    rng.shuffle(k2)
    return k1, [list(x) for x in k2]


_DRAW = None


def registered_orders(stage):
    global _DRAW
    if _DRAW is None:
        _DRAW = draw_tables()
    return _DRAW[0] if stage == "K1" else _DRAW[1]


def draw_text(stage):
    """The canonical text of the registered table (LF line ends): what the hash covers."""
    return "".join("%s g=%d seed=%s rep=%d order=%s\n" % (stage, g, SEEDS[stage][g % 2], g // 2 + 1, ",".join(o)) for g, o in enumerate(registered_orders(stage)))


def draw_sha(stage):
    return hashlib.sha256(draw_text(stage).encode()).hexdigest()


def draw_report(stage):
    """The realised table and its hash, the lines the ledger prints at session start."""
    lines = ["SEATCAL-TABLE " + ln for ln in draw_text(stage).splitlines()]
    return lines + [f"SEATCAL-DRAW {stage} sha256={draw_sha(stage)}"]


# ── tables ──
def reinstall_group():
    """The first group after the K1 re-install of all six copies (registered: group 6, the 7th)."""
    return N_GROUPS // 2


def install_of(g):
    """K1's install index of a group (0 before the re-install, 1 after)."""
    return 1 if g >= reinstall_group() else 0


def groups(stage, n=None):
    """[(g, seed, rep, [arms])] in run order."""
    n = N_GROUPS if n is None else n
    return [(g, SEEDS[stage][g % 2], g // 2 + 1, list(registered_orders(stage)[g])) for g in range(n)]


def group_of(stage, seed, rep):
    """The group index of a slot: seed 42 / 43 on even groups, 7 / 8 on odd, rep g // 2 + 1."""
    return 2 * (int(rep) - 1) + SEEDS[stage].index(str(seed))


def table(stage):
    """[(cell, "def", arm, seed, rep)] in run order: group by group, each group's arms in its registered order."""
    return [(CELL, "def", arm, seed, rep) for _, seed, rep, arms in groups(stage) for arm in arms]


def plan_g(stage, smoke=False):
    """[(g, cell, "def", arm, seed, rep)]: the table with its group index (the smoke is one group, in plain order)."""
    if smoke:
        return [(0, c, s, a, sd, rp) for c, s, a, sd, rp in smoke_table(stage)]
    return [(g, CELL, "def", arm, seed, rep) for g, seed, rep, arms in groups(stage) for arm in arms]


def smoke_table(stage):
    """One row per copy (K1) / per arm (K2), group 0's seed and rep, plain order."""
    return [(CELL, "def", arm, SEEDS[stage][0], 1) for arm in STAGE_ARMS[stage]]


def plan(plan_id, smoke=False):
    st = PLAN_STAGE.get(plan_id)
    if st is None:
        raise ValueError("unknown plan " + str(plan_id))
    return smoke_table(st) if smoke else table(st)


def count_rows(plan_id, smoke=False):
    return len(plan(plan_id, smoke))


def expect_slots(plan_id, smoke=False):
    return {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan(plan_id, smoke)}


def group_step(plan_id, g, smoke=False):
    """`install` or `check`: K2 installs both files fresh before EVERY group; K1 installs all six at group 0 and again at the re-install group; the smoke installs once."""
    st = PLAN_STAGE[plan_id]
    if smoke:
        return "install"
    if st == "K2":
        return "install"
    return "install" if g in (0, reinstall_group()) else "check"


# ── row specs ──
def cell_spec(stage):
    """-> (bytes, timeout, hint, env tokens): the off-Bulk A stage's cell, with the wire sampler on EVERY row (as in aa5; the sampler is the same load on all of them)."""
    b, t, h, env = po.cell_spec("A")
    return b, t, h, list(env) + ["RWM_WIRE_SAMPLE=1"]


def valid_slot(plan_id, cell, arm):
    st = PLAN_STAGE.get(plan_id)
    return st is not None and cell == CELL and arm in STAGE_ARMS[st]


def armspec(plan_id, cell, arm):
    if not valid_slot(plan_id, cell, arm):
        return None
    return cell_spec(PLAN_STAGE[plan_id])


def strings(seat):
    return [("need", x) for x in NEED_STRINGS]


def pin_ok(seat, commit):
    return False      # every seat is prebuilt from the one pinned file: there is no commit pin


# ── budget (registration section 8) ──
ROW_S = 80                                   # the form's convention (58 s measured at A c8: aa5, naa7)
ROWS = {"K1": 72, "K2": 24}
INSTALL_S, TOOLS_S, REPL_S = 260, 700, 600   # section 8: install, the tools tests, and 1 200 s of replacement allowance over the two stages (600 s each)
REHEARSAL_S = 4500
HARD_OFFSET_S = 3 * 3600
CAP_S = 5 * 3600
MIN_STAGE_S, MIN_REPL_S = plan69.MIN_STAGE_S, plan69.MIN_REPL_S


def n_rows(stage, groups_=REGISTERED_GROUPS):
    return groups_ * len(STAGE_ARMS[stage])


def stage_seconds(stage):
    return n_rows(stage) * ROW_S


def stage_budget_s(stage):
    return stage_seconds(stage) + REPL_S


def session_budget_s(session):
    return INSTALL_S + TOOLS_S + sum(stage_budget_s(s) for s in SESSION[session])


def min_stage_s(stage):
    return int(max(MIN_STAGE_S, stage_budget_s(stage)))


def budget_token(token):
    if token.endswith("-rehearsal"):
        return REHEARSAL_S
    return session_budget_s(token)


def budget_report():
    lines = []
    for sess in SESSION:
        lines.append(f"{sess}: stages {' '.join(SESSION[sess])} worst case {session_budget_s(sess)} s ({session_budget_s(sess) / 3600:.2f} h) LD_HARD offset {HARD_OFFSET_S} s cap {CAP_S} s")
        for s in SESSION[sess]:
            lines.append(f"  stage {s}: rows {n_rows(s)} x {ROW_S} s = {stage_seconds(s)} + replacement {REPL_S} = {stage_budget_s(s)}; start threshold {min_stage_s(s)} s")
        lines.append(f"  install {INSTALL_S} s + tools tests {TOOLS_S} s; at the measured 58 s a row the session is {INSTALL_S + TOOLS_S + 2 * REPL_S + 96 * 58} s")
    lines.append(f"rehearsal {REHEARSAL_S} s")
    return lines


def seams():
    out = [k for k in plan69.SEAM_ENV if os.environ.get(k)]
    if N_GROUPS != REGISTERED_GROUPS:
        out.append(f"N_GROUPS={N_GROUPS}(registered {REGISTERED_GROUPS})")
    return out


# ── ledger rows: attempts, final rows, replacement ──
REPLACEABLE = ("VOID-WITNESS", "VOID-INERT", "VOID-SHORT", "CONTAMINATED", "VOID-COTENANT", "VOID-ONDISK")
CRASH = ("VOID-RC", "NO_DATA")      # a crash row is a finding and is never replaced


class Unscoreable(Exception):
    pass


def row_group(stage, r):
    return int(r["sc_group"]) if r.get("sc_group") is not None else group_of(stage, r["seed"], r["rep"])


def row_attempt(r):
    return int(r.get("sc_attempt") or 1)


def by_group(stage, rows):
    """{g: {attempt: {arm: row}}} (a repeated arm inside one attempt keeps the later row)."""
    out = {}
    for r in rows:
        if r.get("arm") not in STAGE_ARMS[stage]:
            continue
        out.setdefault(row_group(stage, r), {}).setdefault(row_attempt(r), {})[r["arm"]] = r
    return out


def rerun_groups(stage, rows):
    return sorted(g for g, at in by_group(stage, rows).items() if len(at) > 1)


def final_rows(stage, rows, require_live=True):
    """The scored table: for each of the stage's groups its LAST COMPLETE attempt (one row per arm), never a mix of a voided run with a truncated re-run, in group order then the stage's arm order (not the run order).
    Raises Unscoreable: a group with no complete attempt, more than MAX_RERUN_GROUPS re-run groups, a row of the final attempt that is not LIVE (a crash is a finding, a void left standing is a void)."""
    bg = by_group(stage, rows)
    arms = STAGE_ARMS[stage]
    if len(rerun_groups(stage, rows)) > MAX_RERUN_GROUPS:
        raise Unscoreable(f"{len(rerun_groups(stage, rows))} re-run groups (cap {MAX_RERUN_GROUPS})")
    out = []
    for g in range(N_GROUPS):
        done = [a for a, d in sorted(bg.get(g, {}).items(), reverse=True) if set(d) == set(arms)]
        if not done:
            raise Unscoreable(f"group {g} has no complete attempt")
        d = bg[g][done[0]]
        for arm in arms:
            r = d[arm]
            if require_live and (r.get("status") != "LIVE" or r.get("dnf")):
                raise Unscoreable(f"group {g} arm {arm}: {r.get('status')}{' (a crash is a finding, never replaced)' if r.get('status') in CRASH else ''}")
            out.append(r)
    return out


def _rows(ledger):
    import s69_score
    return s69_score.rows_of([ledger])[0]


def replace_group_decision(plan_id, ledger, g):
    """The reason (the first replaceable status) when group g's rows so far are one attempt holding a replaceable void and no crash, and fewer than MAX_RERUN_GROUPS groups were re-run; else None."""
    st = PLAN_STAGE[plan_id]
    rows = _rows(ledger)
    bg = by_group(st, rows)
    attempts = bg.get(int(g), {})
    if len(attempts) != 1 or len(rerun_groups(st, rows)) >= MAX_RERUN_GROUPS:
        return None
    sts = [r.get("status") for r in next(iter(attempts.values())).values()]
    if any(s in CRASH for s in sts):
        return None
    return next((s for s in sts if s in REPLACEABLE), None)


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
        rows = plan(a[0], len(a) > 1 and a[1] == "smoke")
        if cmd == "count":
            print(len(rows))
        else:
            for c, s, ar, sd, rp in rows:
                print(f"{c} {s} {ar} {sd} {rp}")
        return 0
    if cmd == "plan-g":
        for g, c, s, ar, sd, rp in plan_g(PLAN_STAGE[a[0]], len(a) > 1 and a[1] == "smoke"):
            print(f"{g} {c} {s} {ar} {sd} {rp}")
        return 0
    if cmd == "group-step":
        print(group_step(a[0], int(a[1]), len(a) > 2 and a[2] == "smoke"))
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
        print("")      # no commit pin: every seat is a prebuilt install of the one pinned file
        return 0
    if cmd == "pin-prefix":
        print("")
        return 0
    if cmd == "pin-ok":
        return 1
    if cmd == "pin-sha":
        print(PIN_SHA)
        return 0
    if cmd == "draw":
        for st in (all_stages() if a[0] == "all" else [a[0]]):
            print("\n".join(draw_report(st)))
        return 0
    if cmd == "stages":
        print(*[stage_dir(s) for s in (all_stages() if a[0] == "all" else stages(a[0]))])
        return 0
    if cmd == "stage-seats":
        print(*stage_seats(a[0].upper()))
        return 0
    if cmd == "same-binary-seats":
        print(*SAME_BINARY_SEATS)
        return 0
    if cmd == "session-seats":
        print(*session_seats())
        return 0
    if cmd == "stage-plan":
        print(STAGE_PLAN[a[0].upper()])
        return 0
    if cmd == "stage-hint":
        print(STAGE_HINT[a[0].upper()])
        return 0
    if cmd == "stage-dir":
        print(stage_dir(a[0]))
        return 0
    if cmd == "min-stage":
        print(min_stage_s(a[0].upper()))
        return 0
    if cmd == "min-repl":
        print(MIN_REPL_S)
        return 0
    if cmd == "hard-offset":
        print(HARD_OFFSET_S)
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
    if cmd == "replace":      # the generic per-slot helper: this design re-runs whole groups only (replace-group)
        return 1
    if cmd == "replace-group":
        why = replace_group_decision(a[0], a[1], a[2])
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
