#!/usr/bin/env python3
"""Plan 69: the hand-off gate on `bbr_rs` against main, step 2 (docs/derivations/reg-handoff-gate.md section 17 on branch sender-queue-law). The seat table, the stage tables, the row specs, the pins and the budgets; the row parser, the
witnesses and the scorers are s69_score.py, the 69b report is s69_report.py; the shell side (loopdiag_run_all.sh -> loopdiag_p69.sh, loopdiag_battery.sh) reads this file through the CLI below.

Sessions (LD_PLAN):  69a  stages G1 then G2, scored: plan 41d exactly (c1s, c1d, c2, c8 Bulk, --window-reliable, its order, seeds and relabelling), the seats rebound as plan 67g's G1 / G2 do:
                          B = the BASE seat (main, quinn's BBR) on the battery's BASE arm; the battery's CAND arm is the CAND seat (gate-step2): G1 = G (RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1),
                          G2 = Z (no arm env: quinn's BBR, no gate). LD_WITNESS69 = g1 | g2
                     69b  stages K, A, RT, L, P, REPORTED ONLY (no label, no verdict); BASE and CAND are 69a's binaries by sha (never built here), BASE-P is built here
                     69a / 69b with LD_REHEARSE=1: builds and tools tests, then the smoke of every stage, no battery (69a: one G row and one B row on each of c1s, c1d, c2, c8 with every witness read and all 22 clause fields non-null)
Battery plans:       41d (stages G1 / G2, LD_WITNESS69=g1|g2)   69bk (K)   69ba (A)   69brt (RT)   69bl (L)   69bp (P)

    plan69.py plan <plan> [smoke]            the 69b stage's table, `cell store arm seed rep` per line; plan 41d <g1|g2> [smoke]: the guard's table (smoke: one BASE and one CAND row on each of c1s, c1d, c2, c8 in G1; c2 only in G2)
    plan69.py count <plan> [smoke]           the number of rows it holds
    plan69.py armspec <plan> <cell> <arm>    `BYTES TIMEOUT_S HINT ENV...` (ENV tokens are KEY=VALUE); rc 1 on an unknown slot
    plan69.py seat <plan> <arm>              the seat whose binary the arm runs in the plan (B is BASE-P in L and P; on plan 41d: BASE and CAND are the arms)
    plan69.py strings <seat>                 `need <s>` / `forbid <s>` lines: the strings that identify the seat's binary (ABORT-SEAT)
    plan69.py pin <seat>                     the commit pin env name (LD_PIN_<SEAT>); required for a seat that is built, none has a default
    plan69.py seams [<G_ROWS69>]             the test seams that differ from the registered design, space separated; prints nothing when none is active (the envelope aborts ABORT-SEAM on any unless LD_TEST_SEAMS=1)
    plan69.py budget <69a|69b|69a-rehearsal|69b-rehearsal>   the registered worst-case seconds the session needs before LD_HARD
    plan69.py check <plan> <ledger>          rc 0 iff the battery finished and the ledger holds a row for every slot (and no other)
    plan69.py replace <plan> <ledger> <cell> <arm> <seed> <rep>   battery helper: prints the reason, rc 0 iff the slot's one row is a replaceable void and the stage's cap is not used up
    plan69.py stages <69a|69b>               the session's stage names in run order
    plan69.py stage-seats <stage>            the seats the stage runs (the battery checks each against its pin and strings)
    plan69.py block1n <plan>                 the rows of the stage's first block (the block-1 rule: after that many rows the first row of each arm must be LIVE with its witnesses)

Arms (section 17.1): B = BASE seat (BASE-P in L and P), no env; G = CAND seat, RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1; R4 = CAND seat, RWM_QUIC_CC=bbr_rs (the gate off; stage K only); Z = CAND seat, no env (stages G2, A, RT). RWM_GEN=0 RWM_DIAG=1 are the battery's base env on every
row, RWM_RTOBS=1 RWM_RDIAG=1 its instrument env (plan 41d's), so no arm env repeats them.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan68  # noqa: E402      # L and P are plan 68's LR and PC cells: their bytes, timeout, rate and rho = 1 env are read from there, not copied

C2, C8 = "c2-100", "c8-100"
SEEDS = ("42", "7")
N_GROUPS_K = 6            # stage K: 6 groups per cell x (B, G, R4) = 36 rows
N_GROUPS_A = 6            # stage A: 6 groups per cell x (B, G) = 24 rows
N_GROUPS_RT = 12          # stage RT: 12 pairs = 24 rows
N_GROUPS_L = 6            # stage L: 6 pairs = 12 rows
N_GROUPS_P = 6            # stage P: 6 pairs = 12 rows
MAX_REPLACED = 4          # plan 67's cap for every stage but R1 (the reported stages replace a precondition-witness void once, at most this many slots per stage)
BYTES_BIG, TIMEOUT_BIG = 600_000_000, 200
BYTES_RT, TIMEOUT_RT = 100_000_000, 150      # plan 64's stage R (plan64.BYTES_R / TIMEOUT_R)
REGISTERED = {"N_GROUPS_K": 6, "N_GROUPS_A": 6, "N_GROUPS_RT": 12, "N_GROUPS_L": 6, "N_GROUPS_P": 6, "G_ROWS69": 96}      # G_ROWS69 is loopdiag_p69.sh's (the shell passes it in)
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")
# LD_DEVSHM / LD_PROCFS / LD_LOCK_VM / LD_LOCK_RP / LD_TMPD redirect /dev/shm, /proc, the two operator locks and the per-row /tmp logs into a stub sandbox: a real session never sets them.

# ── seats (section 17.1). need / forbid are strings the release binary must (not) contain: ABORT-SEAT before any row. No seat has a default commit pin. ──
HOFF_GAUGE = "[HOFF] t="
PACER = ("RWM_PERF_RATE_MBIT", "offered-load pacing ACTIVE")
SEATS = {
    # BASE: unmodified main (no gate, no gauge, no pacer: "BASE prints no [HOFF]", section 17.1; the pacer was lost in the 6d2e379b squash)
    "BASE": {"tree": "BASE", "pin_env": "LD_PIN_BASE", "need": ("RWM_STORE",), "forbid": ("RWM_HOFF_GATE", HOFF_GAUGE, PACER[1])},
    # CAND: gate-step2 = handoff-gate merged with main; its perf.rs equals perf-knobs's, so it carries the pacer (L and P compare one load source)
    "CAND": {"tree": "CAND", "pin_env": "LD_PIN_CAND", "need": ("RWM_STORE", "RWM_HOFF_GATE", "RWM_QUIC_CC", HOFF_GAUGE, "[QCC] t=") + PACER, "forbid": ()},
    # BASEP: main plus perf-knobs (the pacer's two default-off knobs); never carries the gate or the gauge
    "BASEP": {"tree": "BASEP", "pin_env": "LD_PIN_BASEP", "need": ("RWM_STORE", "RWM_PERF_BURST") + PACER, "forbid": ("RWM_HOFF_GATE", HOFF_GAUGE)},
}
SEAT_ORDER = ("BASE", "CAND", "BASEP")
# section 17.1: BASE is main PINNED to the tree gate-step2 was merged on (3906ac6f, not "main at launch": main's tools and engine files have moved since). The envelope refuses any other BASE commit pin (ABORT-SEAT) unless the stub marker LD_TEST_SEAMS=1 is set.
PIN_PREFIX = {"BASE": "3906ac6f"}

# ── sessions and stages ──
STAGES = ("g1", "g2", "k", "a", "rt", "l", "p")
SESSION = {"69a": ("g1", "g2"), "69b": ("k", "a", "rt", "l", "p")}
SESSION_SEATS = {"69a": ("BASE", "CAND"), "69b": ("BASE", "CAND", "BASEP")}
STAGE_PLAN = {"g1": "41d", "g2": "41d", "k": "69bk", "a": "69ba", "rt": "69brt", "l": "69bl", "p": "69bp"}
STAGE_DIR = {s: s for s in STAGES}
PLANS_B = ("69bk", "69ba", "69brt", "69bl", "69bp")
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items() if k not in ("g1", "g2")}
STAGE_SEATS = {"g1": ("BASE", "CAND"), "g2": ("BASE", "CAND"), "k": ("BASE", "CAND"), "a": ("BASE", "CAND"), "rt": ("BASE", "CAND"), "l": ("BASEP", "CAND"), "p": ("BASEP", "CAND")}
STAGE_ARMS = {"k": ("B", "G", "R4"), "a": ("B", "G", "Z"), "rt": ("B", "G", "Z"), "l": ("B", "G"), "p": ("B", "G")}
STAGE_CELLS = {"k": (C2, C8), "a": (C2, C8), "rt": (C2,), "l": (C2,), "p": (C2,)}
STAGE_HINT = {"k": "bulk", "a": "auto", "rt": "realtime", "l": "realtime", "p": "auto"}
# plan 41d's arm names on stage G: BASE is the B arm, CAND the G arm
G_ARM_SEAT = {"BASE": "BASE", "CAND": "CAND"}
G_CAND_ENV = {"g1": ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"], "g2": []}      # the env of the battery's CAND arm per guard stage (G1: G, G2: Z); loopdiag_battery.sh holds the same two lines
G_CAND_ARM = {"g1": "G", "g2": "Z"}
ARM_ENV = {"B": [], "G": ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"], "R4": ["RWM_QUIC_CC=bbr_rs"], "Z": []}
GUARD_CELLS = ("c1s-400", "c1d-400", C2, C8)

# registered worst cases (section 17.2): the seconds the session needs before LD_HARD. 69a: LD_HARD = launch + 3 h; 69b: launch + 4 h. COMPUTED_S is the section's own arithmetic (builds, tests, smoke, rows x measured
# duration, replacement runs), kept beside the registered figure so a test asserts computed <= registered <= the hard offset; the rehearsal figures are this file's (section 17.2 is silent): builds + tools tests + the smoke.
BUDGET_S = {"69a": 10000, "69b": 12600, "69a-rehearsal": 4500, "69b-rehearsal": 4500}      # the rehearsal builds three seats (about 30 min), runs the tools tests (8 min) and every smoke; it is the same session for both tokens
COMPUTED_S = {"69a": 2 * (52 * 60 + 600) + 260,      # G1 and G2 52 min each, one replacement run (<= 4 slots, 10 min) per stage, installs and parser about 260 s: 7 700 s. Nothing is built (the rehearsal built), the tools tests are reused
              "69b": 260 + 2 * 36 * 65 + 36 * 30 + 24 * 75}   # installs 260 s, K and A 36 x 65 s, RT 36 x 30 s, L and P 24 x 75 s = 7 820 s (the replacement runs sit in the registered margin)
HARD_OFFSET_S = {"69a": 3 * 3600, "69b": 4 * 3600}
MIN_STAGE_S = 1800        # plan 67's truncation rule: a stage with less than this left before LD_HARD is not started
MIN_REPL_S = 900          # a replacement run with less than this left is not started

SMOKE_STAGE_ROWS = 1      # the 69b smoke: one row per arm of the stage (the rehearsal's criteria are s69_score.smoke)


def seat_of(plan_id, arm):
    """The seat whose binary an arm runs in a plan; None for an unknown (plan, arm). Plan 41d: the battery's arm names BASE / CAND."""
    if plan_id == "41d":
        return G_ARM_SEAT.get(arm)
    st = PLAN_STAGE.get(plan_id)
    if st is None or arm not in STAGE_ARMS[st]:
        return None
    if arm == "B":
        return STAGE_SEATS[st][0]
    return "CAND"


def stage_seats(stage):
    return STAGE_SEATS[stage]


def stages(session):
    return list(SESSION[session])


def _rot(arms, k):
    k %= len(arms)
    return list(arms[k:]) + list(arms[:k])


def table(stage):
    """[(cell, store, arm, seed, rep)] in run order. Group g = (seed SEEDS[g % 2], rep g // 2 + 1); a group runs every arm of the stage once per cell, the arm order rotated by (g + cell index) so no arm owns a position
    and the cells alternate inside a group (a cell is not read at one time of the session)."""
    n = {"k": N_GROUPS_K, "a": N_GROUPS_A, "rt": N_GROUPS_RT, "l": N_GROUPS_L, "p": N_GROUPS_P}[stage]
    out = []
    for g in range(n):
        seed, rep = SEEDS[g % 2], g // 2 + 1
        for ci, cell in enumerate(STAGE_CELLS[stage]):
            for arm in _rot(STAGE_ARMS[stage], g + ci):
                out.append((cell, "def", arm, seed, rep))
    return out


def smoke_table(stage):
    """One row per arm of the stage on its first cell, seed 42 rep 1 (the rehearsal's rows)."""
    return [(STAGE_CELLS[stage][0], "def", arm, "42", 1) for arm in STAGE_ARMS[stage]]


def g_table(stage, smoke=False):
    """Stage G1 / G2 (plan 41d's table): the smoke is one BASE and one CAND row on each of c1s, c1d, c2 and c8 (section 17.7 item 6; G2: c2 only, the Z row)."""
    import place38_parse as pp
    if not smoke:
        return list(pp.plan41c())
    cells = GUARD_CELLS if stage == "g1" else (C2,)
    return [(c, "def", a, "42", 1) for c in cells for a in ("BASE", "CAND")]


def plan(plan_id, smoke=False):
    st = PLAN_STAGE.get(plan_id)
    if st is None:
        raise ValueError("unknown plan " + str(plan_id))
    return smoke_table(st) if smoke else table(st)


def cell_spec(stage):
    """-> (bytes, timeout, hint, env tokens) of the stage's cell rows (L and P read plan 68's LR and PC cells)."""
    hint = STAGE_HINT[stage]
    if stage in ("k", "a"):
        return BYTES_BIG, TIMEOUT_BIG, hint, []
    if stage == "rt":
        return BYTES_RT, TIMEOUT_RT, hint, []        # plan 64's stage R: Realtime at rho = 1 (perf_rwm_c.sh's default RWM_C_RELIABLE=1: --window-reliable), no env
    code = "LR" if stage == "l" else "PC"
    env = []
    if plan68.CELLS[code][6]:
        env.append("RWM_C_RELIABLE=1")
    env.append("RWM_PERF_RATE_MBIT=" + plan68.rate_token("B" + code))
    return plan68.arm_bytes(C2, "B" + code), plan68.arm_timeout(C2, "B" + code), hint, env


def valid_slot(plan_id, cell, arm):
    st = PLAN_STAGE.get(plan_id)
    return st is not None and cell in STAGE_CELLS[st] and arm in STAGE_ARMS[st]


def armspec(plan_id, cell, arm):
    """`BYTES TIMEOUT HINT ENV...`: the stage's cell spec, then the arm's env (B none; G the bbr_rs controller and the gate; R4 the controller alone). None for an unknown slot (stage G is plan 41d's own table)."""
    if not valid_slot(plan_id, cell, arm):
        return None
    b, t, h, env = cell_spec(PLAN_STAGE[plan_id])
    return (b, t, h, list(env) + ARM_ENV[arm])


def count_rows(plan_id):
    return len(plan(plan_id))


def expect_slots(plan_id):
    return {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan(plan_id)}


def block1_n(plan_id):
    """Rows of the first block: the first group of the stage (one row per arm per cell)."""
    st = PLAN_STAGE.get(plan_id)
    return 0 if st is None else len(STAGE_ARMS[st]) * len(STAGE_CELLS[st])


def replace_cap(plan_id):
    return MAX_REPLACED


# a status the battery re-runs once (the stage-wide cap above): a precondition witness failure of a 69b row. fs_over > 0 (a STOP), a DNF, a crash and VOID-SEAT (a wrong binary) are never replaced.
REPLACEABLE = ("VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-RHO", "CONTAMINATED", "VOID-COTENANT", "VOID-ONDISK", "VOID-SHORT", "NO_DATA")
NODATA_KEPT = ("CAND",)      # a crashed G or R4 row is a candidate crash, a finding; a crashed B row (the baseline) is replaced


def replaceable(status, arm, plan_id="69bk"):
    seat = seat_of(plan_id, arm)
    return status in REPLACEABLE and not (status == "NO_DATA" and seat in NODATA_KEPT)


def slot_rows(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], str(r["seed"]), str(r["rep"])), []).append(r)
    return d


def replace(plan_id, ledger, cell, arm, seed, rep):
    """Battery helper: the slot's rows so far are exactly one, it is a replaceable void, and fewer than the cap of slots hold two rows -> print the reason, rc 0; else rc 1."""
    import s69_score
    rows = s69_score.rows_of([ledger])[0]
    sl = slot_rows(rows)
    mine = sl.get((cell, arm, str(seed), str(rep)), [])
    done = sum(1 for v in sl.values() if len(v) > 1)
    if len(mine) == 1 and replaceable(mine[0]["status"], arm, plan_id) and done < replace_cap(plan_id):
        print(mine[0]["status"].lower())
        return 0
    return 1


def seams(g_rows=None):
    """The active test seams: the env ones (non-empty) and every constant of REGISTERED that is not its registered value (G_ROWS69 is the shell's, passed in; None = not asked)."""
    out = [k for k in SEAM_ENV if os.environ.get(k)]
    cur = dict(globals(), G_ROWS69=g_rows)
    out += [f"{k}={cur[k]}(registered {v})" for k, v in REGISTERED.items() if cur[k] is not None and int(cur[k]) != v]
    return out


def check(plan_id, path):
    import s69_score
    rows = s69_score.rows_of([path])[0]
    t = open(path, errors="replace").read()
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
        if a[0] == "41d":
            rows = g_table(a[1], len(a) > 2 and a[2] == "smoke")
        else:
            rows = plan(a[0], len(a) > 1 and a[1] == "smoke")
        if cmd == "count":
            print(len(rows))
        else:
            for c, s, ar, sd, rp in rows:
                print(f"{c} {s} {ar} {sd} {rp}")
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
        s = SEATS[a[0]]
        for x in s["need"]:
            print("need", x)
        for x in s["forbid"]:
            print("forbid", x)
        return 0
    if cmd == "pin":
        print(SEATS[a[0]]["pin_env"])
        return 0
    if cmd == "pin-prefix":
        print(PIN_PREFIX.get(a[0], ""))
        return 0
    if cmd == "seams":
        print(" ".join(seams(int(a[0]) if a and a[0].isdigit() else None)))
        return 0
    if cmd == "budget":
        print(BUDGET_S[a[0]])
        return 0
    if cmd == "block1n":
        print(block1_n(a[0]))
        return 0
    if cmd == "stages":
        print(*stages(a[0]))
        return 0
    if cmd == "stage-seats":
        print(*stage_seats(a[0]))
        return 0
    if cmd == "check":
        return check(a[0], a[1])
    if cmd == "replace":
        return replace(a[0], a[1], a[2], a[3], a[4], a[5])
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
