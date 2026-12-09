#!/usr/bin/env python3
"""Plan vm-knee: the reported-only VM measurement of the repair knee and the Auto delay direction (docs/derivations/vm-knee-plan.md). Seat, stage tables, draws, row specs, pins, the budget and the replacement rule.
The row parser, void rules and readings are s_vm_knee.py; the session envelope is loopdiag_vm_knee.sh; the stub rows stub_rows_vm_knee.py. No numpy. Nothing here is scored: no clause, no label, no merge decision.
Shaped on plan_brake_dial.py (same ledger, same battery path: loopdiag_battery.sh runs these plans as PRJ plans with this module and s_vm_knee.py in place of plan_rejoin.py / s_rejoin.py).

Session (LD_PLAN):  vm-knee-1   stages KR, AD, KA in that order (the Realtime knee first, the Auto direction second). LD_REHEARSE=1 smokes every (stage, arm) once and records the seat (AMENDMENT-KN.txt, BINSHA.txt).
Battery plans:      knKR knAD knKA (one per stage); every stage is cell c2-100, rho = 1 (the harness default --window-reliable), RWM_DELTA unset.
Seat:               ONE seat, T = the measurement binary: branch fixa-delay-check (merged with brake-dial-frozen: brake-dial plus the research seams RWM_TEST_TURN, RWM_TEST_NO_BRAKE, RWM_TEST_R_CAP and the per-kind bytes gauge
                    `[HOFF] kc= kb=`), built release WITH `--features test-seams` (the research seams are compiled out otherwise). It is a measurement binary, never a candidate. Prebuilt (LD_BIN_PREBUILT_T /
                    LD_BIN_SHA_T); every arm is a fresh copy of T in its slot. PIN_SHA stays EMPTY in the tracked tree (rejoin's convention): the rehearsal records the sha in BINSHA.txt and a launch compares the sha it is
                    given with that file (rehearsal-check). The rehearsal also checks that a capped row honours its cap (the witness of a build with the seams in it).
Arms:               KR, KA: the repair-cap arms r02 r04 r06 r08 r10 r12 (env RWM_TEST_R_CAP=<cap>) and rN (no cap: the env is unset); KA also runs RWM_EMIT_BATCH=0 (one-symbol emission) in every arm. AD: t64 (the shipped
                    turn, no env), t1 (RWM_EMIT_BATCH=0, uncapped) and t1c02 (RWM_EMIT_BATCH=0 with RWM_TEST_R_CAP=0.02: one-symbol emission at t64's repair).
Draws:              `random.Random(f"{DRAW_SEED}/{stage}")`: per stage one list of netem seeds (one per group, the group's arms share it: paired). The arm order of group g is `random.Random("kn-order:<ORDER_SEED>:<stage>:<g>")`'s
                    shuffle of the group's arms and each arm runs a FRESH copy of T in slot j of `random.Random("kn-slot:...")`'s shuffle (a bijection per group). Pure functions of the two registered seeds.

    plan_vm_knee.py plan <knKR|knAD|knKA> [smoke]   `cell store arm seed rep group` per line      count <plan> [smoke]
    plan_vm_knee.py slot <plan> <group> <arm> | slots <plan> <group>       the arm's binary slot / `arm j` per arm of the group
    plan_vm_knee.py armspec <plan> <cell> <arm> <seed> <rep>   `BYTES TIMEOUT_S HINT BLACKOUT ENV...` (BLACKOUT is always `-`; rc 1 on an unknown slot)
    plan_vm_knee.py seat-line <built sha>   the rehearsal's KN-SEAT line
    plan_vm_knee.py seat <arm> | strings <seat> | pin-sha <seat> | stages <vm-knee-1|all> | stage-seats <stage> | session-seats | stage-plan <stage> | stage-dir <stage> | session-name
    plan_vm_knee.py draw <stage|all>     the realised seeds, orders and slots, and `KN-DRAW <stage> sha256=...` lines
    plan_vm_knee.py budget <vm-knee-1[-rehearsal]> | budget-report | hard-offset <session> | min-stage <stage> | reachable <session>
    plan_vm_knee.py rehearsal-check <run dir> [session] | seams | replace <plan> <ledger> <cell> <arm> <seed> <rep> | check <plan> <ledger>
"""
import hashlib
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SESSION_NAME = "vm-knee-1"
C2 = "c2-100"
SEAT_ORDER = ("T",)
PIN_SHA = {"T": ""}      # EMPTY in the tracked tree (rejoin's convention): the registered sha lives in the rehearsal's BINSHA.txt and is compared at the launch (rehearsal_check)
STAGES = ("kr", "ad", "ka")      # the session's stage order
SESSION = {SESSION_NAME: STAGES}
STAGE_PLAN = {"kr": "knKR", "ad": "knAD", "ka": "knKA"}
PLAN_STAGE = {v: k for k, v in STAGE_PLAN.items()}
STAGE_DIR = {s: s for s in STAGES}
STAGE_LABEL = {"kr": "KR", "ad": "AD", "ka": "KA"}
STAGE_CELL = {s: C2 for s in STAGES}
STAGE_HINT = {"kr": "realtime", "ad": "auto", "ka": "auto"}
CAPS = {"r02": 0.02, "r04": 0.04, "r06": 0.06, "r08": 0.08, "r10": 0.10, "r12": 0.12, "rN": None}      # arm -> RWM_TEST_R_CAP (None: unset)
CAP_ARMS = tuple(CAPS)
AD_CAPS = {"t1c02": 0.02}      # AD's capped arm -> RWM_TEST_R_CAP
AD_ARMS = ("t64", "t1", "t1c02")
ONE_SYMBOL_AD = ("t1", "t1c02")      # AD's arms with RWM_EMIT_BATCH=0
STAGE_ARMS = {"kr": CAP_ARMS, "ka": CAP_ARMS, "ad": AD_ARMS}
ARM_SEAT = {a: "T" for a in CAP_ARMS + AD_ARMS}      # every arm runs seat T (a fresh copy of it in its slot)
STAGE_BYTES = {"kr": 100_000_000, "ka": 100_000_000, "ad": 600_000_000}
STAGE_TIMEOUT_S = {"kr": 150, "ka": 150, "ad": 200}      # plan69.TIMEOUT_RT (Realtime 100 MB; Auto 100 MB the same), TIMEOUT_BIG (Auto 600 MB)
STAGE_ENV = {"kr": (), "ka": ("RWM_EMIT_BATCH=0",), "ad": ()}      # the stage's env, every arm; the arm's own env follows (arm_env)
ARM_ENV = {"t64": (), "t1": ("RWM_EMIT_BATCH=0",), "t1c02": ("RWM_EMIT_BATCH=0",)}
# Seat T: the sha of the registered commit's reference build (cargo build --release -p raptorpath --features test-seams on rust:1-slim-bookworm). The operator hands LD_BIN_SHA_T = T_REF_SHA when the build reproduces it;
# otherwise the built sha is recorded with the build commit (the rehearsal's KN-SEAT line in AMENDMENT-KN.txt).
T_COMMIT = "c2191e49"      # branch fixa-delay-check
T_REF_SHA = "b3bdda8bdeaf59b0e4d7561a1ffd2252e2ad9a91633d585c8e1e696228a5c92e"
STAGE_RHO = {s: "1" for s in STAGES}
# The echo `turn from the dial` (net/mod.rs info!(turn = pol.emit_burst)) prints the DIAL's quantum, turn_quantum(emit_burst, phi) (net/sender_policy.rs): 1 at Realtime (phi = 1), 64 at Auto (phi = 0) whatever RWM_EMIT_BATCH says.
# RWM_EMIT_BATCH is not an input of it, so it is witnessed separately: `[GATES] RWM_EMIT_BATCH=` at both ends and the client's `emission batching OFF|ACTIVE` echo (net/mod.rs).
TURN_WANT = {"kr": 1, "ad": 64, "ka": 64}
BATCH_OFF = "emission batching OFF (RWM_EMIT_BATCH=0: per-symbol emission)"
BATCH_ACTIVE = "emission batching ACTIVE"      # followed by `burst=<n>` (the field of the same info!)
BATCH_ACTIVE_BURST = 64
# Model constants of the hole-wait reading (paper section 4.4 research block; full-term-research.md section 14): per hint, D (displacement ratio at the socket) and delta (the dial's weight)
D_OF = {"kr": 1.05, "ka": 1.02}      # Realtime 512 B, Auto 1200 B (full-term-research.md section 16)
DELTA_OF = {"kr": 50.0, "ka": 0.5}
LINK_MBIT = 100.0      # c2-100's link rate (fullness = the staged total / this)
EPS = 0.0253      # c2's stationary loss
SIGMA2 = 2.90      # c2's GE 1.3 % / 50 %, mean run 2 (burst_variance_factor)
AD_DELTA = 0.5      # AD's U sign is read at the Auto delta

# ── the registered design (two-space constants: the stub run shrinks them by source edit; `seams` reports a difference) ──
N_GROUPS = {"kr": 6, "ad": 6, "ka": 6}      # n = 6 per arm
MIN_VALID = 5           # valid rows of an arm below this: the arm's reading is marked short and the stage's fits read NOT SHOWN
MAX_REPLACED = 1        # a voided slot is re-run once; one replacement per stage
DRAW_SEED = 20261210
ORDER_SEED = 4217
REGISTERED = {"N_GROUPS": 6, "MIN_VALID": 5, "ORDER_SEED": 4217, "DRAW_SEED": 20261210}      # literals: a changed constant above is reported by `seams`
SEAM_ENV = ("LD_HARD_MIN_S", "LD_ROW_BYTES", "LD_BLOCK_ROW_S", "LD_DEVSHM", "LD_PROCFS", "LD_LOCK_VM", "LD_LOCK_RP", "LD_TMPD")

# ── budget (docs/derivations/vm-knee-plan.md section 3) ──
ROW_S = {"kr": 30, "ka": 30, "ad": 80}      # Realtime c2 100 MB 30 s and Auto c2 600 MB 80 s (the stack registration's measured rows); Auto 100 MB is priced at 30 s
INSTALL_S = 260
REPLACEMENT_S = 200          # per stage: one replaced row, the dearest 80 s row with its overhead (MAX_REPLACED = 1)
TOOLS_TESTS_S = 3300         # the rehearsal's tools tests (rejoin-4's figure: an ASSUMPTION for this tree, not measured here)
MIN_STAGE_RESERVE_S = 600
HARD_RESERVE_S = 1200
HARD_QUANTUM_S = 600
SESSION_CAP_S = 2 * 3600
HARD_OFFSET_S = {SESSION_NAME: 6600, SESSION_NAME + "-rehearsal": 6000}      # plan_rejoin's rule (offset_rule_s): worst 4 820 s and rehearsal 4 220 s, each + 1 200 s reserve, rounded up to 600 s; test_plan_vm_knee pins them to the rule


def offset_rule_s(worst):
    """The worst case plus HARD_RESERVE_S, rounded UP to a multiple of HARD_QUANTUM_S (plan_rejoin's rule)."""
    return -(-(worst + HARD_RESERVE_S) // HARD_QUANTUM_S) * HARD_QUANTUM_S


def arm_seat(arm):
    return ARM_SEAT.get(arm)


def arm_cap(arm):
    """The arm's RWM_TEST_R_CAP (a float), None for the uncapped arm rN and for AD's uncapped arms."""
    return CAPS.get(arm, AD_CAPS.get(arm))


def arm_capped(stage, arm):
    return (stage in ("kr", "ka") and arm in CAPS or stage == "ad" and arm in AD_CAPS) and arm_cap(arm) is not None


def echo_want(stage, arm):
    """The turn the row's `turn from the dial` echo must print: the dial's quantum (1 at Realtime, 64 at Auto), never RWM_EMIT_BATCH's."""
    return TURN_WANT[stage]


def one_symbol(stage, arm):
    """True where the row runs RWM_EMIT_BATCH=0: every KA arm, AD's t1 and t1c02."""
    return stage == "ka" or (stage == "ad" and arm in ONE_SYMBOL_AD)


def batch_want(stage, arm):
    """-> (the `[GATES] RWM_EMIT_BATCH=` value both ends must show, the client's batching echo: 'off' | 'active' | None). KR rows only need the gate."""
    if one_symbol(stage, arm):
        return "0", "off"
    return "1", ("active" if stage == "ad" else None)


def seat_line(built_sha):
    """The rehearsal's KN-SEAT line of AMENDMENT-KN.txt: the registered commit and reference sha, the built sha, and whether the build reproduces the reference."""
    return f"KN-SEAT commit={T_COMMIT} sha={built_sha} ref={T_REF_SHA} reproduces={'yes' if built_sha == T_REF_SHA else 'no'}"


def stage_seats(stage):
    return ("T",)


def session_seats():
    return SEAT_ORDER


def stages(session):
    return list(STAGES) if session == "all" else list(SESSION[session])


def arm_env(stage, arm):
    env = list(STAGE_ENV[stage]) + list(ARM_ENV.get(arm, ()))
    if arm_capped(stage, arm):
        env.append(f"RWM_TEST_R_CAP={arm_cap(arm):.2f}")
    return env


# ── draws ──
def random_order(stage, g, arms):
    a = list(arms)
    random.Random(f"kn-order:{ORDER_SEED}:{stage}:{g}").shuffle(a)
    return a


def slot_permutation(stage, g, arms):
    perm = list(range(len(arms)))
    random.Random(f"kn-slot:{ORDER_SEED}:{stage}:{g}").shuffle(perm)
    return {arm: perm.index(i) for i, arm in enumerate(arms)}


def slot_map(stage, g):
    return slot_permutation(stage, g, STAGE_ARMS[stage])


def draw(stage):
    """-> [(group g, seed str, [arms in run order])]: seeds from Random(f"{DRAW_SEED}/{stage}") over the REGISTERED 6 groups (a fast mode slices the same draw), orders from the ORDER_SEED."""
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


# ── the seat: the strings the binary must hold (grep -aF) ──
# RWM_TEST_* are the research seams (compiled in only with --features test-seams); `kc=` is the per-kind gauge; the echo is brake-dial's
COMMON_NEED = ("RWM_STORE", "[HOFF] t=", "hand_bind=", "spare_bind=", "RWM_DELTA", "burst-robust BBR", "turn from the dial", "RWM_TEST_R_CAP", "RWM_TEST_TURN", "RWM_TEST_NO_BRAKE", "kc=")


def strings(seat):
    return [("need", s) for s in COMMON_NEED]


def pin_sha(seat):
    return PIN_SHA[seat]


# ── budget ──
def n_rows(stage):
    return len(STAGE_ARMS[stage]) * N_GROUPS[stage]


def stage_seconds(stage):
    """Worst case = typical: the row costs are the registered per-row figures."""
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
    lines = [f"KN-BUDGET installs={INSTALL_S} replacements_per_stage={REPLACEMENT_S} worst={w} rehearsal={rehearsal_s(session)} hard_offset={HARD_OFFSET_S[session]} cap={SESSION_CAP_S} session={session}"]
    for s in SESSION[session]:
        lines.append(f"KN-BUDGET stage={s} rows={n_rows(s)} row_s={ROW_S[s]} seconds={stage_seconds(s)} with_replacements={stage_budget_s(s)} min_stage={min_stage_s(s)}")
    lines.append(f"KN-BUDGET order_seed={ORDER_SEED} draw_seed={DRAW_SEED}")
    lines.append(f"KN-BUDGET rehearsal_parts installs={INSTALL_S} tools_tests={TOOLS_TESTS_S} smoke_rows={sum(smoke_s(s) for s in SESSION[session])} rehearsal={rehearsal_s(session)}")
    return lines


def rehearsal_draws(run_dir):
    try:
        return [ln.strip() for ln in open(os.path.join(run_dir, "AMENDMENT-KN.txt"), errors="replace") if ln.startswith("KN-DRAW ")]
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
    """-> [problems]: every stage's REHEARSAL-PASS, AMENDMENT-KN.txt, BINSHA.txt, and the launch's draw equal to the rehearsal's recorded one."""
    bad = []
    if not run_dir or not os.path.isdir(run_dir):
        return [f"no rehearsal run dir ({run_dir or 'LD_REHEARSAL_RUN unset'})"]
    for s in SESSION[session]:
        if not os.path.exists(os.path.join(run_dir, STAGE_DIR[s], "REHEARSAL-PASS")):
            bad.append(f"stage {s}: no REHEARSAL-PASS in {os.path.join(run_dir, STAGE_DIR[s])}")
    for f in ("AMENDMENT-KN.txt", "BINSHA.txt"):
        if not os.path.exists(os.path.join(run_dir, f)):
            bad.append(f"no {f}")
    if os.path.exists(os.path.join(run_dir, "AMENDMENT-KN.txt")):
        have = rehearsal_draws(run_dir)
        for s in SESSION[session]:
            want = f"KN-DRAW {s} sha256={draw_sha(s)}"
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
        print("REHEARSAL-OK" if not bad else "ABORT-REHEARSAL-KN " + "; ".join(bad))
        return 0 if not bad else 1
    if cmd == "seat-line":
        print(seat_line(a[0] if a else ""))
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
            print(f"KN-DRAW {s} sha256={draw_sha(s)}")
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
