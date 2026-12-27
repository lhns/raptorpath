#!/usr/bin/env python3
"""Plan brake-dial: the VM guard of the turn-from-the-dial candidate S0 (docs/derivations/reg-brake-dial.md; design turn-brake-dial.md). Seats, stage tables, draws, row specs, pins, the budget and the
replacement rule. The row parser, void rules, clauses and decision are s_brake_dial.py; the session envelope is loopdiag_brake_dial.sh; the stub rows stub_rows_brake_dial.py. No numpy.
Shaped on plan_rejoin.py (same ledger, same battery path: loopdiag_battery.sh runs these plans as PRJ plans with this module and s_brake_dial.py in place of plan_rejoin.py / s_rejoin.py).

Session (LD_PLAN):  brake-dial-1   stages IA, IR, MA, MR, Irho in that order (the HARD line's cheap stages first, the DNF stage last). LD_REHEARSE=1 smokes every (stage, arm) once and records the seats
                    (AMENDMENT-BD.txt, BINSHA.txt).
Battery plans:      bdIA bdIR bdMA bdMR bdIrho (one per stage); every stage is cell c2-100.
Seats:              B = BASE, main's release binary (7258b32d); P = a second install of the SAME artefact (the same-binary A/A, arm Bp); S = CAND, brake-dial's release binary (merge commit fe94e23b). All prebuilt
                    (LD_BIN_PREBUILT_<seat> / LD_BIN_SHA_<seat>); P defaults to B's file and sha and must BE B's sha, S must differ from both; installed on equal-length paths. PIN_SHA stays EMPTY in the tracked
                    tree (rejoin's convention): the rehearsal records the shas in BINSHA.txt and a launch compares the shas it is given with that file (rehearsal-check).
Draws:              `random.Random(f"{DRAW_SEED}/{stage}")`: per stage one list of netem seeds (one per group, the group's arms share it: paired). The arm order of group g is
                    `random.Random("bd-order:<ORDER_SEED>:<stage>:<g>")`'s shuffle of the group's arms and each arm runs a FRESH copy of its seat's binary in slot j of `random.Random("bd-slot:...")`'s
                    shuffle (a bijection per group): plan_rejoin's rule with its own prefixes. Pure functions of the two registered seeds.

    plan_brake_dial.py plan <bdIA|bdIR|bdMA|bdMR|bdIrho> [smoke]   `cell store arm seed rep group` per line      count <plan> [smoke]
    plan_brake_dial.py slot <plan> <group> <arm> | slots <plan> <group>       the arm's binary slot / `arm j` per arm of the group
    plan_brake_dial.py armspec <plan> <cell> <arm> <seed> <rep>   `BYTES TIMEOUT_S HINT BLACKOUT ENV...` (BLACKOUT is always `-`: no outage here; rc 1 on an unknown slot)
    plan_brake_dial.py seat <arm> | strings <seat> | pin-sha <seat> | stages <brake-dial-1|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-dir <stage> | session-name
    plan_brake_dial.py draw <stage|all>     the realised seeds, orders and slots, and `BD-DRAW <stage> sha256=...` lines
    plan_brake_dial.py budget <brake-dial-1[-rehearsal]> | budget-report | hard-offset <session> | min-stage <stage> | reachable <session>
    plan_brake_dial.py rehearsal-check <run dir> [session] | seams | replace <plan> <ledger> <cell> <arm> <seed> <rep> | check <plan> <ledger>
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SESSION_NAME = "brake-dial-1"
C2 = "c2-100"
SEAT_ORDER = ("B", "P", "S")
PIN_SHA = {"B": "", "P": "", "S": ""}      # EMPTY in the tracked tree (rejoin's convention): the registered shas live in the rehearsal's BINSHA.txt and are compared at the launch (rehearsal_check)
SAME_BINARY_PAIR = ("B", "P")      # the one named exception to the duplicate-sha abort: P must BE B's sha
ARM_SEAT = {"B": "B", "Bp": "P", "S": "S"}      # Bp = the B-prime arm (seat P)
STAGES = ("ia", "ir", "ma", "mr", "irho")      # the session's stage order
SESSION = {SESSION_NAME: STAGES}
STAGE_PLAN = {"ia": "bdIA", "ir": "bdIR", "ma": "bdMA", "mr": "bdMR", "irho": "bdIrho"}
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items()}
STAGE_DIR = {s: s for s in STAGES}
STAGE_LABEL = {"ia": "IA", "ir": "IR", "ma": "MA", "mr": "MR", "irho": "Irho"}
STAGE_CELL = {s: C2 for s in STAGES}
STAGE_HINT = {"ia": "auto", "ir": "realtime", "ma": "auto", "mr": "realtime", "irho": "realtime"}
STAGE_ARMS = {"ia": ("B", "Bp", "S"), "ir": ("B", "Bp", "S"), "ma": ("B", "S"), "mr": ("B", "S"), "irho": ("B", "S")}
STAGE_BYTES = {"ia": 600_000_000, "ir": 100_000_000, "ma": 600_000_000, "mr": 100_000_000, "irho": 100_000_000}
STAGE_TIMEOUT_S = {"ia": 200, "ir": 150, "ma": 200, "mr": 150, "irho": 150}      # plan69.TIMEOUT_BIG (Auto 600 MB), TIMEOUT_RT (Realtime 100 MB); Irho = plan_rejoin's stage-R timeout (the DNF row runs to it)
STAGE_ENV = {"ia": (), "ir": (), "ma": ("RWM_DELTA=5",), "mr": ("RWM_DELTA=5",), "irho": ("RWM_C_RELIABLE=0",)}      # RWM_C_RELIABLE=0: perf_rwm_c.sh drops --window-reliable (rho < 1: Realtime's EVICT preset; plan 59's precedent)
STAGE_RHO = {"ia": "1", "ir": "1", "ma": "1", "mr": "1", "irho": "<1"}
STAGE_DELTA = {"ia": None, "ir": None, "ma": "5", "mr": "5", "irho": None}      # None = the named point (no RWM_DELTA)
# The echo `turn from the dial` (net/mod.rs info!): turn= and pack_hold_us= each S row must print, per stage (reg-brake-dial.md section 3 and 4)
ECHO_WANT = {"ia": (64, 0), "ir": (1, 1000), "irho": (1, 1000), "ma": (8, 500), "mr": (8, 500)}
HARD_STAGES = ("ia", "ir", "irho")      # the HARD line's stages (the named points do not move)
SCORED_STAGES = ("ma", "mr")            # the scored in-between

# ── the registered design (two-space constants: the stub run shrinks them by source edit; `seams` reports a difference) ──
N_GROUPS = {"ia": 12, "ir": 12, "ma": 12, "mr": 12, "irho": 12}      # n = 12 per arm and cell
MIN_VALID = 10          # valid rows of an arm below this: the stage reads NOT SHOWN
MAX_REPLACED = 2        # voided slots re-run once, per stage
DRAW_SEED = 20261209
ORDER_SEED = 9091
REGISTERED = {"N_GROUPS": 12, "MIN_VALID": 10, "ORDER_SEED": 9091, "DRAW_SEED": 20261209}      # literals: a changed constant above is reported by `seams`
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")

# ── budget (reg-brake-dial.md section 5) ──
ROW_OVERHEAD_S = 15
ROW_S = {"ia": 80, "ir": 30, "ma": 80, "mr": 30, "irho": STAGE_TIMEOUT_S["irho"] + ROW_OVERHEAD_S}      # reg-bbr-stack-promotion.md section 6's measured Auto c2 600 MB and Realtime c2 100 MB rows; Irho never completes: priced at its per-row bound (timeout + overhead)
INSTALL_S = 260
REPLACEMENT_S = 600          # per stage (two replaced rows at most, the dearest 2 x 165 s)
TOOLS_TESTS_S = 3300         # the rehearsal's tools tests (rejoin-4's figure: an ASSUMPTION for this tree, not measured here)
MIN_STAGE_RESERVE_S = 600
HARD_RESERVE_S = 1200
HARD_QUANTUM_S = 600
SESSION_CAP_S = 5 * 3600
HARD_OFFSET_S = {SESSION_NAME: 15600, SESSION_NAME + "-rehearsal": 6000}      # constants; test_plan_brake_dial asserts each equals offset_rule_s() of its worst case


def offset_rule_s(worst):
    """The worst case plus HARD_RESERVE_S, rounded UP to a multiple of HARD_QUANTUM_S (plan_rejoin's rule)."""
    return -(-(worst + HARD_RESERVE_S) // HARD_QUANTUM_S) * HARD_QUANTUM_S


def arm_seat(arm):
    return ARM_SEAT.get(arm)


def stage_seats(stage):
    return tuple(dict.fromkeys(ARM_SEAT[a] for a in STAGE_ARMS[stage]))      # in SEAT_ORDER: B, P (where Bp runs), S


def session_seats():
    return SEAT_ORDER


def stages(session):
    return list(STAGES) if session == "all" else list(SESSION[session])


def arm_env(stage, arm):
    return list(STAGE_ENV[stage])


# ── draws ──
def random_order(stage, g, arms):
    a = list(arms)
    random.Random(f"bd-order:{ORDER_SEED}:{stage}:{g}").shuffle(a)
    return a


def slot_permutation(stage, g, arms):
    perm = list(range(len(arms)))
    random.Random(f"bd-slot:{ORDER_SEED}:{stage}:{g}").shuffle(perm)
    return {arm: perm.index(i) for i, arm in enumerate(arms)}


def slot_map(stage, g):
    return slot_permutation(stage, g, STAGE_ARMS[stage])


def draw(stage):
    """-> [(group g, seed str, [arms in run order])]: seeds from Random(f"{DRAW_SEED}/{stage}") over the REGISTERED 12 groups (a fast mode slices the same draw), orders from the ORDER_SEED."""
    seeds = random.Random(f"{DRAW_SEED}/{stage}").sample(range(100, 1000), REGISTERED["N_GROUPS"])
    return [(g, str(seeds[g]), random_order(stage, g, STAGE_ARMS[stage])) for g in range(N_GROUPS[stage])]


def draw_text(stage):
    return "".join(f"{stage} g{g} seed={sd} order={','.join(order)} slots={','.join(f'{a}:{j}' for a, j in sorted(slot_map(stage, g).items(), key=lambda x: x[1]))}\n" for g, sd, order in draw(stage))


def draw_sha(stage):
    return hashlib.sha256(draw_text(stage).encode()).hexdigest()


def table_groups(stage):
    """[(cell, 'def', arm, seed, rep, group)] in run order: group by group, rep = g + 1."""
    return [(STAGE_CELL[stage], "def", a, sd, g + 1, g) for g, sd, order in draw(stage) for a in order]


def table(stage):
    return [r[:5] for r in table_groups(stage)]


def smoke_table_groups(stage):
    """One row per arm of the stage: group 0's seed, in group 0's randomised order."""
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


def expect_slots(plan_id):
    return {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan(plan_id)}


def valid_slot(plan_id, cell, arm):
    st = PLAN_STAGE.get(plan_id)
    return st is not None and cell == STAGE_CELL[st] and arm in STAGE_ARMS[st]


def armspec(plan_id, cell, arm, seed=None, rep=1):
    """`BYTES TIMEOUT HINT BLACKOUT ENV...` (the rejoin battery's five fields; BLACKOUT is `-`)."""
    if not valid_slot(plan_id, cell, arm):
        return None
    st = PLAN_STAGE[plan_id]
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else STAGE_BYTES[st]
    return (nbytes, STAGE_TIMEOUT_S[st], STAGE_HINT[st], "-", arm_env(st, arm))


# ── seats: the strings the binaries must and must not hold (grep -aF) ──
COMMON_NEED = ("RWM_STORE", "[HOFF] t=", "hand_bind=", "spare_bind=", "RWM_DELTA", "burst-robust BBR")
CAND_ONLY = ("turn from the dial", "full_share=")      # net/mod.rs echo and the [HOFF] full reading: CAND's diff against main


def strings(seat):
    return [("need", s) for s in COMMON_NEED] + [("need" if seat == "S" else "forbid", s) for s in CAND_ONLY]


def pin_sha(seat):
    return PIN_SHA[seat]


# ── budget ──
def n_rows(stage):
    return len(STAGE_ARMS[stage]) * N_GROUPS[stage]


def stage_seconds(stage):
    """Worst case = typical: the row costs are the registered per-row figures (the DNF rows at their bound)."""
    return n_rows(stage) * ROW_S[stage]


def stage_budget_s(stage):
    return stage_seconds(stage) + REPLACEMENT_S


def worst_s(session=SESSION_NAME):
    return INSTALL_S + sum(stage_budget_s(s) for s in SESSION[session])


def smoke_s(stage):
    return len(STAGE_ARMS[stage]) * ROW_S[stage]


def rehearsal_s(session=SESSION_NAME):
    return INSTALL_S + TOOLS_TESTS_S + sum(smoke_s(s) for s in SESSION[session])


def min_stage_s(stage):
    """max(1800, the stage's worst-case seconds + one replacement allowance): a stage with less left before LD_HARD is not started (ABORT-BUDGET, rc 8)."""
    return max(1800, stage_seconds(stage) + MIN_STAGE_RESERVE_S)


def reachable(session):
    """-> [(stage, seconds left at its start in the worst case, its min-stage)]: every earlier stage at its worst case, the replacement allowances NOT yet spent."""
    left, out = HARD_OFFSET_S[session] - INSTALL_S, []
    for s in SESSION[session]:
        out.append((s, left, min_stage_s(s)))
        left -= stage_seconds(s)
    return out


def split_token(token):
    reh = token.endswith("-rehearsal")
    s = token[: -len("-rehearsal")] if reh else token
    if s not in SESSION:
        raise KeyError(f"unknown session {s}")
    return s, reh


def budget(token):
    s, reh = split_token(token)
    return rehearsal_s(s) if reh else worst_s(s)


def budget_report(session=SESSION_NAME):
    w = worst_s(session)
    lines = [f"BD-BUDGET installs={INSTALL_S} replacements_per_stage={REPLACEMENT_S} worst={w} rehearsal={rehearsal_s(session)} hard_offset={HARD_OFFSET_S[session]} cap={SESSION_CAP_S} session={session}"]
    for s in SESSION[session]:
        lines.append(f"BD-BUDGET stage={s} rows={n_rows(s)} row_s={ROW_S[s]} seconds={stage_seconds(s)} with_replacements={stage_budget_s(s)} min_stage={min_stage_s(s)}")
    lines.append(f"BD-BUDGET order_seed={ORDER_SEED} draw_seed={DRAW_SEED}")
    lines.append(f"BD-BUDGET rehearsal_parts installs={INSTALL_S} tools_tests={TOOLS_TESTS_S} smoke_rows={sum(smoke_s(s) for s in SESSION[session])} rehearsal={rehearsal_s(session)}")
    return lines


def rehearsal_draws(run_dir):
    try:
        return [ln.strip() for ln in open(os.path.join(run_dir, "AMENDMENT-BD.txt"), errors="replace") if ln.startswith("BD-DRAW ")]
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


def rehearsal_check(run_dir, session=SESSION_NAME):
    """-> [problems]: every stage's REHEARSAL-PASS, AMENDMENT-BD.txt, BINSHA.txt, and the launch's draw equal to the rehearsal's recorded one."""
    bad = []
    if not run_dir or not os.path.isdir(run_dir):
        return [f"no rehearsal run dir ({run_dir or 'LD_REHEARSAL_RUN unset'})"]
    for s in SESSION[session]:
        if not os.path.exists(os.path.join(run_dir, STAGE_DIR[s], "REHEARSAL-PASS")):
            bad.append(f"stage {s}: no REHEARSAL-PASS in {os.path.join(run_dir, STAGE_DIR[s])}")
    for f in ("AMENDMENT-BD.txt", "BINSHA.txt"):
        if not os.path.exists(os.path.join(run_dir, f)):
            bad.append(f"no {f}")
    if os.path.exists(os.path.join(run_dir, "AMENDMENT-BD.txt")):
        have = rehearsal_draws(run_dir)
        for s in SESSION[session]:
            want = f"BD-DRAW {s} sha256={draw_sha(s)}"
            if want not in have:
                bad.append(f"stage {s}: the launch's draw ({want}) is not the rehearsal's ({'; '.join(x for x in have if x.split()[1] == s) or 'none recorded'})")
    return bad


def seams():
    out = [k for k in SEAM_ENV if os.environ.get(k)]
    cur = globals()
    out += [f"N_GROUPS[{s}]={n}(registered {REGISTERED['N_GROUPS']})" for s, n in cur["N_GROUPS"].items() if n != REGISTERED["N_GROUPS"]]
    out += [f"{k}={cur[k]}(registered {v})" for k, v in REGISTERED.items() if k != "N_GROUPS" and cur[k] != v]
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
    """Battery helper: the slot's rows so far are exactly one, it is a void (VOID-*), and fewer than the stage's cap of slots hold two rows -> print the reason, rc 0; else rc 1."""
    import s_rejoin
    sl = slot_rows(s_rejoin.rows_of(ledger))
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
        if len(a) < 5:
            print("usage: armspec <plan> <cell> <arm> <seed> <rep>")
            return 2
        spec = armspec(a[0], a[1], a[2], a[3], a[4])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (plan {a[0]})")
            return 1
        import l1common as lc
        refusal = lc.rho_seat_refusal(f"plan {a[0]} arm {a[2]} at {a[1]}", spec[4])
        if refusal:
            print(refusal, file=sys.stderr)
            return 2
        print(spec[0], spec[1], spec[2], spec[3], *spec[4])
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
        print("REHEARSAL-OK" if not bad else "ABORT-REHEARSAL-BD " + "; ".join(bad))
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
            print(f"BD-DRAW {s} sha256={draw_sha(s)}")
        return 0
    if cmd == "session-name":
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
    if cmd == "reachable":
        for s, left, mn in reachable(a[0]):
            print(f"{s} left={left} min={mn} {'ok' if left >= mn else 'SHORT'}")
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
