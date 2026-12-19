#!/usr/bin/env python3
"""The off-Bulk guard's plan module (docs/derivations/guard-offbulk.md offbulk-v2, sections 2, 6, 7, 9.1, 10.1): the stage and arm tables of the standard form, read from a registration block
instead of per-plan constants. It reuses plan69's table machinery (the rotated interleave, seeds, the 600 MB / 100 MB cell specs, plan 68's paced cells) and adds no battery wiring: the VM side
(loopdiag_*.sh, the row parser `row_of`) is a later step; `witness_problems` is the row witness table the parser will call.

    plan_offbulk.py parse <registration.md>            the REG dict as json
    plan_offbulk.py plan <registration.md> <stage> [confirm]   `cell store arm seed rep` per line (stages A R P M L E; C and T have no table yet)
    plan_offbulk.py count <registration.md> <stage> [confirm]
    plan_offbulk.py armspec <registration.md> <stage> <cell> <arm>    `BYTES TIMEOUT_S HINT ENV...`
    plan_offbulk.py seat <registration.md> <arm>       BASE | CAND
    plan_offbulk.py budget <registration.md> [<stages>]   the section 7 seconds: typical, registered worst case, LD_HARD offset, sessions

Arms: B = BASE (main at the merge base), C = CAND; with a default-off arm: B, Z (CAND, arm off) and G (CAND, arm on). 12 groups per cell (12 + 12), seeds 42 and 7; the confirmation run 43 and 8.
Batch-1 registration options (all absent in older registrations, which parse and plan as before): `Arms: B, C` | `B, P, C`; `Stage E: R2` (6 plain + 6 twin rows per arm with a twin, seats BASET and CANDT, arms BT / CT);
`Row witnesses: gate, ack-merge`; `Sessions: 1 = G, GZ, E (replacements 3, hard 3.5); 2 = ...`; `Seat strings: BASE forbid a,b | MID need c forbid d | ...`; a bound's owner `swp@<member>`; member keywords `stat`, `ran-via`.
Batch-2 options (the draft registration of 2026-12-07, its section 12 block, fixtures/offbulk/batch2_reg.md): `BASE: <label> <sha>` and placeholder pins (`KCPU: (..., at the rehearsal)`, `CAND: (...)`); `Arm env: P <tokens> | C <tokens> | B0 <tokens> on BASE | K none on KCPU`;
the Stages line's `registration stages D (CPU, K v B, ..), TF (frames, B v B0), TH (headroom, B v B0)` and `B0 at A c2-100 and E`; stage BL (the untangle identity guard, `registration stage BL (R's cell, the BL machine on both arms)`: R's spec on c2 with `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0` on both arms B and C, reported only); members with `cells <S/cell>[, ..] | none`, `identity against <arm>`; the seats BASE, KCPU, MID, CAND, arms B, P, C, B0, K,
per-cell arm lists (`cell_arms`), stages D / TF / TH (cells `f200`, `f400`), and, when the block names no `Sessions:` / `Seat strings:`, the draft's own (B2_SESSIONS, B2_SEAT_STRINGS); `budget-table` prints the draft's section 8 table."""
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402

FORM = "offbulk-v2"
FORM_U = "offbulk-v3"                            # paper 9.1: U at the stage's delta replaces goodput + in-order delay in the scored pools A, R, M (owner 2026-12-09)
FORMS = (FORM, FORM_U)
C2, C8 = plan69.C2, plan69.C8
CORE = ("A", "R", "P", "M")
CORE_Q = "Q"                                     # a registration that lists it (`Stages: core A, R, P, M, Q`) adds stage Q to the core: stage R's spec on the c8 cell (core_of); absent, every registration is as before
EXT = ("L", "E", "C", "T")                       # chosen by guard_stages.py, never by hand
EXTRA = ("D", "TF", "TH", "BL")                  # batch 2's registration stages (the Stages line: `registration stages D (...), TF (...), TH (...)`) and BL (the untangle identity guard): never part of the family
BL_ENV = ("RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0")   # stage BL: the BL machine (quinn's BBR, the hand-off gate off) on BOTH arms; the battery's scrub runs before the arm env, so these reach the row
BL_ECHO = "quinn congestion controller: BBR (RWM_QUIC_CC=bbr"      # the client's echo of an explicit RWM_QUIC_CC=bbr (transport/quic.rs); the machine witness reads the bare controller echo on both ends
TF_CELLS = ("f200", "f400")                      # batch 2's frame cells (draft 4.1): c2-100, Realtime, rho = 1, RWM_PERF_BURST=<k>/33+70000
TF_BURST = {"f200": 200, "f400": 400}
TF_LEAD, TF_FRAME_B = 70000, 182                 # the lead-in in symbols, and the frame's worth: bytes = (70000 + k * 182) * 494
STAGE_CELLS = {"A": (C2, C8), "R": (C2,), "Q": (C8,), "P": (C2,), "M": (C2,), "L": (C2,), "E": (C2,), "C": (C2,), "D": (C2,), "TF": TF_CELLS, "TH": (C2,), "BL": (C2,)}
STAGE_HINT = {"A": "auto", "R": "realtime", "Q": "realtime", "P": "auto", "M": "auto", "L": "realtime", "E": "realtime", "C": "auto", "D": "auto", "TF": "realtime", "TH": "realtime", "BL": "realtime"}
STAGE_DELTA = {"M": "0.05"}                      # beta = 0.5 on the Auto carrier (2.1); C takes plan 51's nudges


def stage_price(stage):
    """The stage's delta as a number for U (paper 9.1): its RWM_DELTA where the stage sets one, else the named point of its hint (paper 1.2). Not STAGE_DELTA itself: that table drives the env and the echo void."""
    import uscore
    return float(STAGE_DELTA[stage]) if stage in STAGE_DELTA else uscore.NAMED[STAGE_HINT[stage]]


SYMBOL_ECHO = {"B": 512, "C": 1200}               # the `symbol_size=` echo of the Realtime rows per arm (witness `symbol-size`, reg-hint-symbol-size)
STAGE_RHO1 = {"A": True, "R": True, "Q": True, "P": True, "M": True, "L": True, "E": False, "C": True, "D": True, "TF": True, "TH": True, "BL": True}
STAGE_PACE = {"P": "PC", "L": "LR", "E": "PM"}   # plan 68's cell codes (P, L); E is plan 51e's PM (35 Mbit/s, evicting)
PACED = tuple(STAGE_PACE)
REGISTERED_GROUPS = 12
# LD_OB_GROUPS: the stub run's fast mode, a test seam (the envelope aborts ABORT-SEAM on it without LD_TEST_SEAMS=1)
N_GROUPS = int(os.environ["LD_OB_GROUPS"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_OB_GROUPS") else REGISTERED_GROUPS
SEEDS = plan69.SEEDS                             # 42, 7
SEEDS_CONFIRM = ("43", "8")
E_RATE_MBIT, E_BYTES, E_TIMEOUT = "35", 262_500_000, 75       # block E's PM shape (plan51e.py), VM batch 1 R2
MAX_REPLACED = plan69.MAX_REPLACED
# section 7: seconds per piece
ROW_S = {"A": 80, "R": 30, "Q": 30, "P": 75, "M": 80, "L": 75, "E": 65, "C": 80, "D": 80, "TF": 40, "TH": 40, "BL": 30}      # D / TF / TH: batch 2 (draft 8; TF and TH are not measured on the VM, the rehearsal reads them)
INSTALL_S, G_S, REPL_S = 260, 2930, 3000
CORE_WORST_S, HARD_OFFSET_S = 15000, int(4.5 * 3600)
CAP_S = 5 * 3600
T_S, D_S, REHEARSAL_S = 1200, 720, 4500      # REHEARSAL_S: the registered rehearsal figure of plan 69 (section 7)
DEFAULT_OFF_EXTRA_S = 7070


def order_line(reg):
    """The session's arm-order draw, for headers: `order=randomised <seed> (...) null=<exact|mc>`, or the cyclic rotation."""
    od = ("order=randomised %d (arm order per block and binary slot per group drawn from this seed; keys ob-order / ob-slot)" % reg["order_seed"] if reg.get("order_seed") is not None
          else "order=cyclic rotation")
    return od + " null=%s" % reg.get("null", "mc")


def is_batch(reg):
    """A batched guard (guard-offbulk.md 6.1): a stack of two or more members runs as three arms on every cell of the union of the members' stages: B (main), P = S-1 (the stack minus its last member, reported),
    C = S (the full stack, scored). The same N-arm machinery as the default-off case (B, Z, G): `multi` is either."""
    return len(reg.get("members") or ()) >= 2


def multi(reg):
    """True when a session of the form needs the two-session split of section 7: three arms on every cell."""
    return bool(reg.get("default_off")) or is_batch(reg)


def cand_arm(reg):
    """The arm the verdict reads: CAND = C (no default-off arm, S of a batch), else Z for the identity variant and G for the law variant."""
    if is_batch(reg) or not reg.get("default_off"):
        return "C"
    return "Z" if reg["variant"] == "identity" else "G"


def arms(reg):
    """(arm, ...) in table order: B first, the scored arm last. A batch's middle arm P is the stack minus its last member. The registration's `Arms:` bullet sets the list (a batch run as B, C alone,
    or B, P, C): the same harness runs two arms or three."""
    if reg.get("arm_list"):
        return tuple(reg["arm_list"])
    if is_batch(reg):
        return ("B", "P", "C")
    return ("B", "Z", "G") if reg.get("default_off") else ("B", "C")


def has_mid(reg):
    """True when the S-1 arm P runs (the MID seat, the STACK-1 commit, the S-1 comparisons)."""
    return "P" in arms(reg)


TWIN_ARMS = {"BT": "BASET", "CT": "CANDT"}       # stage E's test-seams twins (R2): the twin of B is BT on the BASET seat, of C is CT on CANDT. No MIDT: S-1 has no twin
TWIN_OF = {"B": "BT", "C": "CT"}
TWIN_SEAT_OF = {"BASET": "BASE", "CANDT": "CAND"}      # the seat whose commit a twin is built from (built --features test-seams)


def seat_of(arm):
    """The seat whose binary an arm runs: B = BASE (main), P = MID (S-1 of a batch), BT / CT the test-seams twins BASET / CANDT, every other arm = CAND (the change, or the full stack S)."""
    if arm in TWIN_ARMS:
        return TWIN_ARMS[arm]
    return {"B": "BASE", "P": "MID", "B0": "BASE", "K": "KCPU"}.get(arm, "CAND")      # B0 (BASE with RWM_RATE_TSEND=0) and K (KCPU, the cleanup and sender CPU work alone) are batch 2's same-binary arms


def e_r2(reg):
    """Stage E as the form's R2 (6 plain + 6 twin rows per arm that has a twin): the registration's `Stage E: R2` bullet."""
    return bool(reg.get("e_r2"))


def seats(reg):
    """The binaries a session installs, in order. A registration with stage E as R2 adds the twin seats BASET and CANDT."""
    base = ("BASE", "MID", "CAND") if has_mid(reg) else ("BASE", "CAND")
    if reg.get("kcpu_arm"):      # batch 2's CPU stage: KCPU (segment B's tip, every switch off) is a fourth seat
        base = ("BASE", "KCPU") + base[1:]
    return base + (("BASET", "CANDT") if e_r2(reg) else ())


def stage_arms(reg, stage):
    """The arms of a stage (the union over its cells). Batch 2 (`reg["stage_arms"]`, parsed from the Stages line): D is B and K, TF and TH are B and B0, and the stages named by `B0 at` carry B0 beside the batch's B, P, C."""
    a = arms(reg)
    if reg.get("stage_arms") and stage in reg["stage_arms"]:
        return tuple(reg["stage_arms"][stage])
    if reg.get("b0_at") and any(st == stage for st, _ in reg["b0_at"]):
        return a + ("B0",)
    if stage == "E" and e_r2(reg):
        return a + tuple(TWIN_OF[x] for x in a if x in TWIN_OF)
    return a


def cell_arms(reg, stage, cell):
    """The arms run at one cell of a stage: `stage_arms`, but B0 only at the cells `B0 at` names (batch 2: A c2-100 and every cell of E)."""
    out = stage_arms(reg, stage)
    if "B0" in out and reg.get("b0_at") and not (reg.get("stage_arms") or {}).get(stage):
        ok = [c for st, c in reg["b0_at"] if st == stage]
        if ok and None not in ok and cell not in ok:
            out = tuple(x for x in out if x != "B0")
    return out


E_R2_GROUPS = 6      # the form's R2: 6 plain + 6 twin rows per arm
STAGE_GROUPS = {"TF": 6, "TH": 6}      # batch 2: the T-send stages run 6 groups (6 + 6 per cell and arm); every other stage N_GROUPS


def stage_groups(reg, stage):
    """Groups per cell of a stage: N_GROUPS, except stage E as R2 (E_R2_GROUPS, or fewer in the stub's fast mode)."""
    if stage in STAGE_GROUPS:
        return min(STAGE_GROUPS[stage], N_GROUPS)
    return min(E_R2_GROUPS, N_GROUPS) if stage == "E" and e_r2(reg) else N_GROUPS


def core_of(reg):
    """The core stages of a registration: A, R, P, M, and Q when its Stages line lists it (`core A, R, P, M, Q`). A registration with no Q is as it always was."""
    if reg.get("core_override"):      # a registration whose `core` list omits Auto's stages (a declared deviation: `core R, Q`, Realtime-only change)
        return tuple(reg["core_override"])
    return CORE + ((CORE_Q,) if reg.get("core_q") else ())


def stages_of(reg):
    """The stages the registration runs: the core and its extensions, in the form's order, then its registration stages (batch 2: D, TF, TH)."""
    return list(core_of(reg)) + [s for s in EXT if s in set(reg.get("extensions") or ())] + [s for s in EXTRA if s in set(reg.get("extra_stages") or ())]


def _rot(a, k):
    return plan69._rot(a, k)


def random_order(prefix, seed, stage, g, cell, arms_):
    """The arm order of block (stage, group g, cell): the arm tuple (copied) shuffled by random.Random(f"{prefix}:{seed}:{stage}:{g}:{cell}"). Shared with plan_stack (prefix "stack-order")."""
    a = list(arms_)
    random.Random(f"{prefix}:{seed}:{stage}:{g}:{cell}").shuffle(a)
    return a


def slot_permutation(prefix, seed, stage, g, arms_):
    """{arm: slot j} of (stage, group g): j = the arm's index in random.Random(f"{prefix}:{seed}:{stage}:{g}")'s shuffle of range(len(arms_)) (a bijection). Each arm of the group runs a fresh copy of
    its seat's binary at <slot root>/slot-<j>/raptorpath, so the arm is not tied to an install path. Shared with plan_stack (prefix "stack-slot")."""
    perm = list(range(len(arms_)))
    random.Random(f"{prefix}:{seed}:{stage}:{g}").shuffle(perm)
    return {arm: perm.index(i) for i, arm in enumerate(arms_)}


def table_groups(stage, reg, confirm=False):
    """[(cell, "def", arm, seed, rep, group)] in run order, plan69.table's rule with the stage set made data: group g = (seed SEEDS[g % 2], rep g // 2 + 1); each group runs every arm once per cell. The arm order
    of a block is the cyclic rotation by (g + cell index), or, when the registration says `order: randomised <seed>`, random_order("ob-order", ...). The confirmation run takes the same table on seeds 43 and 8
    (the argmin pool alone: the caller names the stage)."""
    if stage not in STAGE_CELLS or stage == "C":
        raise NotImplementedError(f"stage {stage}: no table yet (C is CAND-only presets x nudges, T is the tunnel stage: VM wiring, a later step)")
    seeds = SEEDS_CONFIRM if confirm else SEEDS
    a0 = stage_arms(reg, stage)
    a = a0
    cells = STAGE_CELLS[stage]
    if confirm:      # the argmin pool alone: one cell and the two arms it compares (LD_OB_CONFIRM_CELL, LD_OB_CONFIRM_ARMS=B,C); unset keeps every cell and arm of the stage
        if os.environ.get("LD_OB_CONFIRM_CELL"):
            cells = tuple(c for c in cells if c == os.environ["LD_OB_CONFIRM_CELL"])
        if os.environ.get("LD_OB_CONFIRM_ARMS"):
            a = [x for x in a if x in os.environ["LD_OB_CONFIRM_ARMS"].split(",")]
        if not cells or not a:
            raise ValueError("LD_OB_CONFIRM_CELL / LD_OB_CONFIRM_ARMS select no cell or no arm of stage " + stage)
    out = []
    for g in range(stage_groups(reg, stage)):
        seed, rep = seeds[g % 2], g // 2 + 1
        for ci, cell in enumerate(cells):
            ac = [x for x in cell_arms(reg, stage, cell) if x in a]
            order = _rot(ac, g + ci) if reg.get("order_seed") is None else random_order("ob-order", reg["order_seed"], stage, g, cell, ac)
            for arm in order:
                out.append((cell, "def", arm, seed, rep, g))
    return out


def table(stage, reg, confirm=False):
    """[(cell, "def", arm, seed, rep)] in run order: table_groups without its group column."""
    return [r[:5] for r in table_groups(stage, reg, confirm)]


def slot_map(reg, stage, g):
    """{arm: slot} of (stage, group g) under `order: randomised <seed>` (key prefix "ob-slot")."""
    if reg.get("order_seed") is None:
        raise ValueError("no randomised order registered: the arms run from their seat's install path")
    return slot_permutation("ob-slot", reg["order_seed"], stage, g, slot_arms(reg, stage))


def cell_spec(stage):
    """-> (bytes, timeout, hint, env tokens) of the stage's cell rows."""
    hint = STAGE_HINT[stage]
    if stage in ("A", "M"):
        env = ["RWM_DELTA=" + STAGE_DELTA[stage]] if stage in STAGE_DELTA else []
        return plan69.BYTES_BIG, plan69.TIMEOUT_BIG, hint, env
    if stage in ("R", "Q", "BL"):      # Q is R's spec on the c8 cell (Realtime, rho = 1, 100 MB, 150 s, diagnostics on); BL is R's spec on c2 with the BL machine's own pair on both arms
        return plan69.BYTES_RT, plan69.TIMEOUT_RT, hint, list(BL_ENV) if stage == "BL" else []
    if stage in ("P", "L"):
        return plan69.cell_spec("p" if stage == "P" else "l")
    if stage == "E":
        return E_BYTES, E_TIMEOUT, hint, ["RWM_C_RELIABLE=0", "RWM_PERF_RATE_MBIT=" + E_RATE_MBIT]
    if stage == "D":      # M0's CPU stage (coordinator's change of 2026-12-07: K = B in decisions only on the Auto cell): the A c2 cell (c2-100, Auto, rho = 1, 600 MB, 200 s) with the diagnostics off (the battery's own LD_DIAGS=off token: no RWM_DIAG, RWM_RDIAG, RWM_RTOBS; plan 69c's stage D)
        return plan69.BYTES_BIG, plan69.TIMEOUT_BIG, hint, [plan69.DIAGS_OFF]
    if stage == "TH":      # T-send's headroom: the R cell paced to 70 Mbit/s
        return plan69.BYTES_RT, plan69.TIMEOUT_RT, hint, ["RWM_PERF_RATE_MBIT=70"]
    if stage == "TF":      # T-send's frames: lead-in plus k frames of 182 symbols, bursts of k / 33 ms (`RWM_PERF_BURST=<k>/33+70000`)
        raise ValueError("TF is cell-specific: use tf_spec(cell)")
    raise NotImplementedError(f"stage {stage}")


def prints_ifd(reg, arm):
    """The arms whose build prints ifd= (IFD-ID is read on them): the seats above BASE and KCPU; batch 2 (revision 2) puts the in-flight fix in S alone, so S-1 (MID) prints none."""
    return seat_of(arm) == "CAND" if reg.get("b2") else seat_of(arm) not in ("BASE", "KCPU")


def topo_cell(cell):
    """The topology cell the row parsers know: TF's frame cells run the c2-100 topology (f200 and f400 are labels of the burst source, not scenarios)."""
    return C2 if cell in TF_CELLS else cell


def tf_spec(cell):
    k = TF_BURST[cell]
    import plan68
    return (TF_LEAD + k * TF_FRAME_B) * plan68.CHUNK_PAYLOAD, plan69.TIMEOUT_RT, STAGE_HINT["TF"], ["RWM_PERF_BURST=%d/33+%d" % (k, TF_LEAD)]


def smoke_clauses(stage):
    """The family clauses a smoke row of the stage must carry non-null. D reads the two CPU clauses; TF, TH and E (a DNF-by-design row: no goodput or delay clause) read none of the family's."""
    import offbulk_rows as rw
    if stage == "D":
        return ("cpu_cli/GB", "cpu_srv/GB")
    if stage in ("TF", "TH", "E"):
        return ()
    return rw.PACED_CLAUSES if stage in PACED else rw.SCORED_CLAUSES


def arm_env(reg, arm):
    """The arm's own env: B and C none (the binary differs); Z the CAND binary with the arm off (none); G the default-off arm's token. Batch 2 (the `Arm env:` line): P and C carry the five switch tokens, B0 RWM_RATE_TSEND=0, K none."""
    if arm == "G" and reg.get("default_off"):
        return [reg["default_off"]]
    return list((reg.get("arm_env") or {}).get(arm, []))


def g_arm_env(reg):
    """The env of stage G's CAND arm (plan 41d's S arm): a default-off change's token, else the registration's `Arm env` for C (batch 2: the five switches on, so the Bulk stage runs the stack as S runs everywhere else)."""
    return reg.get("default_off") or " ".join((reg.get("arm_env") or {}).get("C", []))


WIRE_CELL = C8      # the windowed clause is read at A c8 leg 0 (every c2 row has full = 0: nothing is evicted there)


def fixes_of(reg):
    """The inputs the registration fixes, as a list (`fixes_input` is a name, a list, or None)."""
    fx = reg.get("fixes_input")
    return [] if not fx else ([fx] if isinstance(fx, str) else list(fx))


def wants_wire(reg):
    """The registration's windowed fed-vs-truth clause (a member `fixes T-window`) needs the driver's wire sampler."""
    return "T-window" in fixes_of(reg)


def wire_env(reg, stage, cell, arm):
    """RWM_WIRE_SAMPLE=1 (perf_rwm_c.sh starts wire_sample.sh: read-only tc counters of the rp netns) on every arm's rows at A c8 (leg 0 is the windowed clause's cell; an arm-specific sampler would be a load confound). No other row runs a sampler."""
    if wants_wire(reg) and stage == "A" and cell == WIRE_CELL:
        return ["RWM_WIRE_SAMPLE=1"]
    return []


def armspec(reg, stage, cell, arm):
    """`BYTES TIMEOUT HINT ENV...`, None for an unknown slot (a cell the stage does not run, an arm the registration does not have at that cell)."""
    if stage not in STAGE_CELLS or cell not in STAGE_CELLS[stage] or arm not in cell_arms(reg, stage, cell):
        return None
    b, t, h, env = tf_spec(cell) if stage == "TF" else cell_spec(stage)
    return b, t, h, list(env) + arm_env(reg, arm) + wire_env(reg, stage, cell, arm)


def gate_row(machine, arm_env=()):
    """True when the row's machine has the hand-off gate on (the declared machine's pin, then the arm's own RWM_HOFF_GATE on top): the machine whose rows send and use repair with rr_med 0 (reg-bbr-stack-promotion.md
    section 243-245: in 69b stage A 12 of 12 gate rows read rr_med 0.000 with cod and fill_coded > 0). An unknown machine reads as not gate-on, so the stricter rr_med witness applies."""
    import machine_witness as mw
    if machine not in mw.MACHINES:
        return False
    return mw.expected(machine, arm_env)["RWM_HOFF_GATE"] == "1"


def witness_problems(stage, cell, arm, w, reg, machine, arm_env=()):
    """The row witnesses of 4.1 as [(void label, text)]. `w`: cod, rr_med, fill_coded (BASE's repair was sent and used: BASE only, CAND's repair is an outcome), law (the gauge reading), wr_cli / wr_srv
    (window_reliable: true), pace_ok (the pacer echo with the stage's token), delta_echo. `machine` (legacy | new, the plan's declared one; no default) and the arm's env pick BASE's repair witness: a gate-off row
    must read rr_med > 0 (the [SPAN] rr= median), a gate-on row (the flipped machine) reads cod > 0 and fill_coded > 0 only, as s_stack.py does for its gate arms."""
    out = []
    if stage == "D":      # M0's CPU stage: the diagnostics-off row (s_stack.py's stage D rule): [GATES] RWM_DIAG / RWM_RDIAG / RWM_RTOBS = 0 on both ends, no [DIAG] and no [HOFF] line; no repair, gauge or T-send witness can be read on it
        gt = w.get("gate_tok") or {}
        bad = [f"{k}={(gt.get(end) or {}).get(k)}" for end in ("cli", "srv") for k in ("RWM_DIAG", "RWM_RDIAG", "RWM_RTOBS") if (gt.get(end) or {}).get(k) != "0"]
        if bad:
            out.append(("VOID-WITNESS", "diag-switch-off: [GATES] " + " ".join(bad) + " (want 0 on both ends)"))
        if w.get("n_diag") or w.get("n_hoff"):
            out.append(("VOID-WITNESS", f"diag-switch-off: {w.get('n_diag')} [DIAG] and {w.get('n_hoff')} [HOFF] lines on a diagnostics-off row"))
        if not (w.get("wr_cli") and w.get("wr_srv")):
            out.append(("VOID-RHO", "window_reliable missing"))
        return out
    if stage == "BL":      # the BL machine's rows (reported pool): the gate is off in the [HOFF] echo and the client says it runs quinn's BBR on RWM_QUIC_CC=bbr; the gate-on witnesses of the other stages do not apply
        if w.get("gates") != ["off"]:
            out.append(("VOID-WITNESS", "BL: [HOFF] gate echo %s (want ['off'])" % (w.get("gates"),)))
        if not w.get("bl_echo"):
            out.append(("VOID-WITNESS", "BL: no client echo '%s'" % BL_ECHO))
    if arm == "B":
        if not (w.get("cod") or 0) > 0:
            out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime"))
        elif not gate_row(machine, arm_env) and not (w.get("rr_med") or 0) > 0:
            out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime (rr_med 0 on a gate-off row)"))
        if not (w.get("fill_coded") or 0) > 0:
            out.append(("VOID-NOREPAIR-RX", "BASE's repair was not used at the receiver (rule 6)"))
    law = reg.get("law")
    if law and not reg.get("members") and not (law.get("arms") and arm not in law["arms"]) and not (law.get("base_reading") and arm == reg.get("base_arm", "B")):      # a registered BASE reading (the law is new: BASE prints no gauge, it reads that value by construction): BASE's rows are not voided for a gauge they cannot print; the scorer (offbulk_gauge.law_reads) reads them as the registered value      # (a batch reads every member's gauge per member in the scorer: one silent member must not void the rows the others read; a batch's last member prints its tokens on its own arm only: absence elsewhere is expected, 6.1)
        import offbulk_gauge as og
        if not og.ran(w.get("law"), law.get("ran", "present")):
            out.append(("VOID-INERT", "the law gauge did not run"))
    wit = reg.get("witnesses") or ()
    if "gate" in wit:      # the arm's gate state, read from the [GATES] / [HOFF] echo, on every row (an arm env token RWM_HOFF_GATE=1 means on, anything else off)
        spec = armspec(reg, stage, cell, arm)
        want = "on" if spec and "RWM_HOFF_GATE=1" in spec[3] else "off"
        if w.get("gates") != [want]:
            out.append(("VOID-WITNESS", "gate echo %s (want [%s]: the arm's gate state)" % (w.get("gates"), want)))
    if "ack-merge" in wit and (w.get("ack_merge") not in (None, "1") or w.get("release_1to1") not in (None, "0")):      # the changed charge / release paths are defined under the shipped ack merge and the 1-to-1 release arm off (both switches are deleted: a build without the token is the default, a BASE seat prints 0)
        out.append(("VOID-WITNESS", "[GATES] RWM_ACK_MERGE=%s RWM_RELEASE_1TO1=%s (want absent or 1, and absent or 0)" % (w.get("ack_merge"), w.get("release_1to1"))))
    if arm in TWIN_ARMS and not (w.get("acct") and w.get("acct_rx")):      # R2's twins: the [ACCT] (client) and [ACCT-RX] (server) lines must be in the row
        out.append(("VOID-WITNESS", "twin row without its [ACCT] / [ACCT-RX] lines"))
    if "symbol-size" in wit:      # the start-up echo `symbol_size=` (net/mod.rs::SYMBOL_SIZE): the candidate prints 1200, the baseline's Realtime rows print 512 (reg-hint-symbol-size section 1)
        want_s = SYMBOL_ECHO["B" if arm in ("B", "B0") else "C"]
        if w.get("symbol_size") != want_s:
            out.append(("VOID-SEAT", "symbol_size echo %s (want %s on arm %s)" % (w.get("symbol_size"), want_s, arm)))
    if "rho-default" in wit:      # the preset's default is the thing under test (no rho flag on either arm): BASE resolves window_reliable false, the candidate true, read from `perf configuration` at both ends (ADR-0090)
        want_r = arm not in ("B", "B0")
        if w.get("wr_cli") is not want_r or w.get("wr_srv") is not want_r:
            out.append(("VOID-RHO", "window_reliable cli=%s srv=%s (want %s at both ends on arm %s: the default under test)" % (w.get("wr_cli"), w.get("wr_srv"), str(want_r).lower(), arm)))
    elif STAGE_RHO1[stage] and not (w.get("wr_cli") and w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable missing"))
    if "rho-default" not in wit and not STAGE_RHO1[stage] and (w.get("wr_cli") or w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable present on an evicting stage"))
    if (stage in STAGE_PACE or stage == "TH") and not w.get("pace_ok"):
        out.append(("VOID-WITNESS", "pacer echo"))
    if stage == "TF" and not w.get("burst_echo"):
        out.append(("VOID-WITNESS", "burst echo (offered-load pacing ACTIVE and the row's RWM_PERF_BURST token)"))
    if stage in STAGE_DELTA and w.get("delta_echo") != STAGE_DELTA[stage]:
        out.append(("VOID-WITNESS", "RWM_DELTA echo %s (want %s)" % (w.get("delta_echo"), STAGE_DELTA[stage])))
    return out


# ---- budget (section 7) ------------------------------------------------------------------------------------------------------------------------
def rows_per_stage(reg, stage):
    return stage_groups(reg, stage) * sum(len(cell_arms(reg, stage, c)) for c in STAGE_CELLS[stage])


def budget(reg, stages=None):
    """-> dict(typical, worst, hard_offset, sessions [(label, worst_s, hard_offset_s)], over_cap). Section 7: the core session is G + the core stages (typical 11 470 s, registered worst 15 000 s,
    LD_HARD = launch + 4.5 h); the extensions run in a second session, a confirmation run in a further one; a default-off change takes two sessions."""
    if reg.get("sessions"):      # the registered split: every session's worst case from its tables (C at the registration's cells, the registered replacement slots), the sum, the cap check
        ss = [(f"{tok}: {','.join(st)}", *session_budget(reg, tok)) for tok, st in sorted(session_stages(reg).items())]
        worst = sum(w for _, w, _ in ss)
        return {"hard_offset": HARD_OFFSET_S, "sessions": ss, "typical": worst, "worst": worst, "over_cap": [lab for lab, w, _ in ss if w > CAP_S]}
    stages = stages or stages_of(reg)
    core = [s for s in stages if s in CORE or s == CORE_Q]
    ext = [s for s in stages if s in EXT]

    def stage_s(s):
        return rows_per_stage(reg, s) * ROW_S[s]
    out = {"hard_offset": HARD_OFFSET_S, "sessions": []}
    if multi(reg):
        s1 = 2 * G_S + INSTALL_S + 1200
        s2 = INSTALL_S + sum(stage_s(s) for s in core) + 2400
        out["sessions"] += [("default-off session 1: G vs B and Z vs B", s1, 3 * 3600), ("default-off session 2: the core, three arms", s2, HARD_OFFSET_S)]
        out["typical"], out["worst"] = s1 + s2 - 3600, s1 + s2
    else:
        typical = INSTALL_S + G_S + sum(stage_s(s) for s in core)
        out["typical"], out["worst"] = typical, CORE_WORST_S if set(core) == set(CORE) else typical + REPL_S
        out["sessions"].append(("core: G and the core stages", out["worst"], HARD_OFFSET_S))
    ext_rows = [(s, stage_s(s)) for s in ext if s not in ("C", "T")]
    if "C" in ext:
        ext_rows.append(("C", 36 * ROW_S["C"] * len(c_cells(reg))))      # the registration's C cells (c2 and c8 when it says so), not c2 alone
    if "T" in ext:
        ext_rows.append(("T", T_S))
    if ext_rows:
        out["sessions"].append(("extensions " + ",".join(s for s, _ in ext_rows), INSTALL_S + sum(x for _, x in ext_rows), HARD_OFFSET_S))
    out["over_cap"] = [lab for lab, w, _ in out["sessions"] if w > CAP_S]
    return out


# ---- the registration block (9.1) --------------------------------------------------------------------------------------------------------------
HEADING = re.compile(r"^##\s+Off-Bulk guard \(form: docs/derivations/guard-offbulk\.md, (offbulk-v\d+)\)\s*$")


def _bullets(text):
    """The template's bullets as {label: text}, continuation lines (indented) joined; the block is the heading to the next heading."""
    lines = text.replace("\r\n", "\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if HEADING.match(ln)), None)
    if start is None:
        raise ValueError("no `## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)` block")
    form = HEADING.match(lines[start]).group(1)
    if form not in FORMS:
        raise ValueError(f"the block names form {form}, this module reads {', '.join(FORMS)}")
    items, cur = [], None
    for ln in lines[start + 1:]:
        if re.match(r"^#{1,6}\s", ln):
            break
        if ln.startswith("- "):
            cur = [ln[2:].rstrip()]
            items.append(cur)
        elif cur is not None and ln.startswith("  ") and ln.strip():
            cur.append(ln.strip())
    out = {}
    for it in items:
        s = " ".join(it)
        label, _, rest = s.partition(":")
        out[label.strip().lower()] = s
    out["__form__"] = form
    return out


def _kv(s):
    """`key: value; key: value` -> {key: value}, the first `key:` of the line included."""
    out = {}
    for part in s.split(";"):
        k, _, v = part.partition(":")
        if v:
            out[k.strip().lower()] = v.strip()
    return out


def parse_registration(text):
    """The section 9.1 block -> REG (see this module's CLI). Strict where the guard depends on a field (variant, commits, gauge, trade bands, readouts), tolerant of the prose around them."""
    b = _bullets(text)
    reg = {"form": b.pop("__form__", FORM)}
    v = _kv(b["variant"])
    reg["variant"] = v["variant"].split()[0].lower()
    if reg["variant"] not in ("law", "identity"):
        raise ValueError(f"variant must be law or identity, got {v['variant']!r}")
    reg["change"], reg["fixes"] = v.get("change"), v.get("fixes")
    reg["ledger_rows"] = [x for x in re.split(r"[,\s]+", v.get("ledger rows", "")) if x and x != "-"]
    d = v.get("default-off arm", "no").strip()
    reg["default_off"] = None if d.lower() in ("no", "none", "-", "") else d
    bm = b["base"]
    m = re.search(r"BASE:\s*(?:[\w.\-]+\s+)?([0-9a-f]{40}|SHA_\w+)", bm)      # `BASE: main <sha>` (a draft names an unfixed pin `SHA_<WHAT>`: parsed, pinned at the rehearsal) or a branch label (`BASE: rejoin-fix3 <sha>`)
    n = re.search(r"CAND:\s*([0-9a-f]{40}|SHA_\w+)", bm)
    e = re.search(r"engine tree:\s*([0-9a-f]{64}|\S+)", bm)
    if not m or not (n or re.search(r"CAND:\s*\(", bm)):      # a seat the registration pins at the rehearsal is `CAND: (tip, at the rehearsal)`: no commit yet, the rehearsal records the sha
        raise ValueError("BASE and CAND need 40-hex commits")
    reg["base_commit"], reg["cand_commit"] = (None if m.group(1).startswith("SHA_") else m.group(1)), (n.group(1) if n and not n.group(1).startswith("SHA_") else None)
    reg["engine_tree"] = e.group(1) if e and not e.group(1).startswith("(") else None
    s1 = re.search(r"STACK-1:\s*([0-9a-f]{40})", bm)
    reg["mid_commit"] = s1.group(1) if s1 else None
    reg["stack1_placeholder"] = bool(re.search(r"STACK-1:\s*\(", bm))
    kc = re.search(r"KCPU:\s*([0-9a-f]{40})", bm)
    reg["kcpu_commit"] = kc.group(1) if kc else None
    reg["kcpu_arm"] = bool(re.search(r"KCPU:", bm))      # batch 2's fourth seat: segment B's tip (draft 1.3), the K arm of stage D
    reg["arm_list"] = None      # `Arms: B, C` or `Arms: B, P, C`: the arms the harness runs (a batch with no S-1 arm needs no STACK-1); absent = the registration's default
    if "arms" in b:
        al = [x.strip() for x in b["arms"].partition(":")[2].split(",") if x.strip()]
        if not al or al[0] != "B" or al[-1] != "C" or any(x not in ("B", "P", "C") for x in al) or len(set(al)) != len(al):
            raise ValueError(f"Arms must be B, C or B, P, C (B first, the scored arm C last), got {b['arms']!r}")
        reg["arm_list"] = al
    reg["e_r2"] = "stage e" in b and b["stage e"].partition(":")[2].strip().lower().startswith("r2")      # stage E as the form's R2: 6 plain + 6 twin rows per arm with a twin (BASET, CANDT)
    reg["witnesses"] = tuple(x.strip().lower() for x in b["row witnesses"].partition(":")[2].split(",") if x.strip()) if "row witnesses" in b else ()      # `gate` (the arm's gate state from the echo), `ack-merge` ([GATES] RWM_ACK_MERGE=1 and RWM_RELEASE_1TO1=0)
    bad_w = [x for x in reg["witnesses"] if x not in ("gate", "ack-merge", "dead-close", "rho-default", "symbol-size")]
    if bad_w:
        raise ValueError(f"Row witnesses: unknown {bad_w} (gate, ack-merge, dead-close, rho-default, symbol-size)")
    reg["sessions"], reg["session_hard_h"], reg["session_repl"] = parse_sessions(b["sessions"]) if "sessions" in b else (None, {}, {})
    reg["seat_strings"] = parse_seat_strings(b["seat strings"]) if "seat strings" in b else []
    reg["changed_law"] = (re.search(r"Changed law:\s*([^;]+)", b.get("changed law", "")) or [None, None])[1]
    g = b.get("law gauge", "")
    tok = re.search(r"token\s+([A-Za-z_][\w]*=?)", g)
    if tok and tok.group(1).rstrip("=") not in ("none", "n"):
        base_reading = re.search(r"BASE reading if the law is new\s+([^;]+?)\s*(?:;|$)", g)
        br = base_reading.group(1).strip().rstrip(".") if base_reading else None
        ran_m = re.search(r'"ran" condition\s+(.+?)\s+on each arm', g) or re.search(r"(?<!\w)ran\s+(.+?)(?=\s+direction|;|\s*$)", g)      # `"ran" condition > 0 on each arm` (the form) or `ran > 0 direction up` (a single-change block)
        dir_m = re.search(r"direction CAND vs BASE\s+(up|down|none)", g) or re.search(r"direction\s+(up|down|none)", g)
        acts_m = re.search(r"ACTS cells\s+([^;]+?)\s*(?:;|$)", g)      # `; ACTS cells A/c2-100, M/c2-100`: the cells whose gauge reading counts as the off-Bulk witness (a single change: the others are printed)
        reg["law"] = {"token": tok.group(1), "ran": ran_m.group(1).strip() if ran_m else "present",
                      "direction": dir_m.group(1) if dir_m else "none",
                      "base_reading": None if br in (None, "", "-", "none", "n/a") else br}
        if acts_m:
            reg["law"]["cells"] = [tuple(x.strip().split("/", 1)) for x in acts_m.group(1).split(",") if x.strip()]
        if tok.group(1) in ("infl=", "scw="):
            reg["law"]["stat"] = "median"      # the post-boot median of the level gauge (offbulk_b1.row_stat), as batch 2's member
    else:
        reg["law"] = None
    bd = b.get("bounds in the closure", "")
    body = bd.partition(":")[2].strip()
    reg["bounds"] = [] if body.lower() in ("", "none", "-") else [((x.partition("=")[0].strip()), (x.partition("=")[2].strip().partition("@")[0].strip() or None)) for x in body.split(",") if x.strip() and x.strip() != "BIND-UNREAD"]
    reg["bound_owner"] = {} if body.lower() in ("", "none", "-") else {x.partition("=")[2].strip().partition("@")[0].strip().rstrip("="): x.partition("@")[2].strip() for x in body.split(",") if "@" in x}      # `swp@inflight-fix`: the member whose cell a PIN of this bound pins (a bound with no owner pins every member's)
    stg = b.get("stages", "")
    cr = re.search(r"\bcore\s+([A-Z](?:\s*,\s*[A-Z])*)", stg)      # `core A, R, P, M, Q`: Q (stage R's spec on c8-100) joins the core only when listed
    reg["core_q"] = bool(cr) and CORE_Q in [x.strip() for x in cr.group(1).split(",")]
    core_l = [x.strip() for x in cr.group(1).split(",")] if cr else []
    reg["core_override"] = core_l if core_l and not set(CORE) <= set(core_l) else None      # `core R, Q`: any core list that drops one of A, R, P, M
    ext = re.search(r"extensions\s+([A-Z](?:\s*,\s*[A-Z])*)", stg)
    reg["extensions"] = [x.strip() for x in ext.group(1).split(",")] if ext else []
    cc = re.search(r"C cells\s+(c\d+-\d+(?:\s*,\s*c\d+-\d+)*)", stg)      # `; C cells c2-100, c8-100`: stage C's cells as the registration states them (default c2-100; guard_stages' rule says c8 too when multipath is read, and offbulk_guard checks the two agree)
    reg["c_cells"] = tuple(x.strip() for x in cc.group(1).split(",")) if cc else (C2,)
    if any(x not in (C2, C8) for x in reg["c_cells"]):
        raise ValueError(f"C cells {reg['c_cells']} (want c2-100 and/or c8-100)")
    reg["extra_stages"], reg["stage_arms"], reg["b0_at"] = [], {}, []
    for st_, body_ in re.findall(r"(?:^|[\s,(])(D|TF|TH|BL)\s*\(([^)]*)\)", re.split(r"registration stages?", stg, maxsplit=1)[-1] if re.search(r"registration stages?", stg) else ""):      # `registration stages D (CPU, K v B, ...), TF (frames, B v B0), ...`: the stage and the pair it compares
        reg["extra_stages"].append(st_)
        pair = re.search(r"(?<!\w)(\w+)\s+v\s+(\w+)(?!\w)", body_)
        if pair:
            reg["stage_arms"][st_] = ("B", [x for x in pair.groups() if x != "B"][0]) if "B" in pair.groups() else tuple(pair.groups())
    b0 = re.search(r"B0 at\s+(.+?)\s*$", stg)      # `B0 at A c2-100 and E`: the stages (and cells) that carry the identity variant beside B
    if b0:
        reg["b0_at"] = [(m_.group(1), m_.group(2)) for m_ in re.finditer(r"(?<!\w)([A-Z]{1,2})(?:\s+(c\d+-\d+))?", re.sub(r"(?!\w)and(?<!\w)", ",", b0.group(1)))]
    ae = b.get("arm env", "")      # `Arm env: P <tokens> | C <tokens> | B0 RWM_RATE_TSEND=0 on BASE | K none on KCPU`
    reg["arm_env"], reg["arm_seat"] = {}, {}
    for item in ae.partition(":")[2].split("|"):
        m_ = re.match(r"\s*(B0|B|K|P|C)\s+(.*?)\s*$", item)
        if item.strip() and not m_:
            raise ValueError(f"Arm env item not `<arm> <tokens|none> [on <SEAT>]`: {item!r}")
        if m_:
            toks, on_ = m_.group(2), re.search(r"(?<!\w)on\s+(BASE|KCPU|MID|CAND)\s*$", m_.group(2))
            if on_:
                toks = toks[:on_.start()].strip()
                reg["arm_seat"][m_.group(1)] = on_.group(1)
            reg["arm_env"][m_.group(1)] = [] if toks.lower() == "none" else toks.split()
    nh = b.get("no-harm bands", "").partition(":")[2].strip()      # `A/c8-100 goodput>=0.97 coded_share<=1.10 ... (C/B, reported)`: no-harm bands on the candidate's medians against BASE's (a single change; reported, never family clauses)
    reg["no_harm"] = None
    if nh:
        cm_ = re.match(r"(\w)/(c\d+-\d+)\s+(.*?)\s*(?:\(|$)", nh)
        reg["no_harm"] = {"cell": (cm_.group(1), cm_.group(2)), "bands": [({"inorder_delay": "inorder_delay_mean"}.get(m_.group(1), m_.group(1)), m_.group(2), float(m_.group(3))) for m_ in re.finditer(r"([\w/]+?)(>=|<=)([\d.]+)", cm_.group(3))]}
    os_ = b.get("one-sided clauses", "").partition(":")[2]      # `cpu_cli/GB, cpu_srv/GB (K worse)`: clauses scored one-sided (candidate worse) inside an otherwise two-sided identity family
    reg["one_sided"] = [x.strip() for x in re.sub(r"\(.*?\)", "", os_).split(",") if x.strip()]
    reg["b2"] = bool(reg["extra_stages"] or reg["b0_at"] or reg["kcpu_arm"] or reg["no_harm"] or reg["one_sided"])      # batch 2's shape: same-binary arms, per-cell arm lists, registration stages
    tr = b.get("trade clauses", "").partition(":")[2].strip()
    reg["trade"] = []
    if tr.lower() not in ("", "none"):
        for item in tr.split("|"):
            t = re.match(r"\s*([A-Z])/(c\d+-\d+)/(\S+?)\s*(?:<=|≤)\s*([\d.]+)\s*(.*)$", item)
            if not t:
                raise ValueError(f"trade clause not `<stage>/<cell>/<clause> <= <band> <source>`: {item!r}")
            reg["trade"].append((t.group(1), t.group(2), t.group(3), float(t.group(4)), t.group(5).strip()))
    reg["readouts"] = {}
    ro = b.get("decision readouts", "").partition(":")[2]
    for item in ro.split(";"):
        m2 = re.match(r"\s*([A-Z])/(c\d+-\d+)\s+(.*)$", item)
        if m2:
            reg["readouts"][(m2.group(1), m2.group(2))] = {k: v for k, v in re.findall(r"(coded_share|inorder_delay|goodput)=(up|down|none)", m2.group(3))}
    ab = b.get("absolute clauses", "")
    fx = re.search(r"fixes an owed input\?\s*(no|[^;:]+)", ab)
    reg["fixes_input"] = None if not fx or fx.group(1).strip().lower().startswith("no") else fx.group(1).strip().split()[0]
    reg["members"] = parse_members(b.get("batch members", ""))
    if reg["law"] and reg["law"]["token"] == "infl=" and not reg["members"]:
        reg["fixes_input"] = fixes_of(reg) + ["T-count"]      # the in-flight count's T-count is a reported reading on this gauge's cells
    if is_batch(reg):
        if not reg["mid_commit"] and has_mid(reg) and not reg["stack1_placeholder"]:
            raise ValueError("a batch needs `STACK-1: <40 hex>` (the stack minus its last member) in the BASE line")
        if reg["default_off"]:
            raise ValueError("a batch and a default-off arm in one registration: the arms of a batch are B, S-1 and S; register the default-off arm as its own guard")
        reg["law"] = reg["members"][-1]["law"]      # the last member's gauge is the one S adds over S-1
        fx = [f for m in reg["members"] for f in (m.get("fixes") or [])]
        fx += [f for f in re.findall(r"(?<!\w)(T-count|IFD-ID|T-window)(?!\w)", ab.partition("fixes an owed input?")[2]) if f not in fx]      # an input the Absolute clauses line names (batch 2: `T-count and IFD-ID`)
        reg["fixes_input"] = fx or None
        ro = {}
        for m in reg["members"]:
            ro.update(m.get("readouts") or {})
        reg["readouts"] = {**ro, **reg["readouts"]}      # tuple keys: dict(ro, **x) raises TypeError (a block-level `Decision readouts` line with cell items)
    reg["base_arm"], reg["cand_arm"] = "B", cand_arm(reg)
    reg["null"] = (b["null"].partition(":")[2].strip().lower() if "null" in b else "mc") or "mc"      # the family's permutation null: exact enumeration or Monte Carlo (the default of every older registration)
    if reg["null"] not in ("exact", "mc"):
        raise ValueError(f"null must be exact or mc, got {reg['null']!r}")
    reg["order_seed"] = None      # `order: randomised <seed>`: the arm order and binary slot of each (stage, group, cell) block drawn from the seed (order_table); absent = the cyclic table
    if "order" in b:
        om = re.match(r"^\s*randomised\s+(\d+)\s*$", b["order"].partition(":")[2])
        if not om:
            raise ValueError(f"order must be `randomised <seed>`, got {b['order']!r}")
        reg["order_seed"] = int(om.group(1))
    gi = (b["gauges_in_family"].partition(":")[2].strip().lower() if "gauges_in_family" in b else "no")
    if gi not in ("yes", "no"):
        raise ValueError(f"gauges_in_family must be yes or no, got {gi!r}")
    reg["gauges_in_family"] = gi == "yes"
    if reg["sessions"] is None and reg["b2"] and reg["extra_stages"]:      # batch 2's registered split (draft 8): the block names `sessions R, 1, 2, 3 as section 8`, the table is this module's
        reg["sessions"], reg["session_hard_h"], reg["session_repl"] = parse_sessions(B2_SESSIONS)
    reg["rehearsal_s"] = B2_REHEARSAL_S if reg["b2"] else REHEARSAL_S
    if reg["one_sided"] and reg["extra_stages"] and not reg["seat_strings"]:      # the cleanup change: the candidate build echoes the five switch names (at 0), BASE does not know them
        reg["seat_strings"] = parse_seat_strings("Seat strings: BASE forbid RWM_FATE_SPAN | CAND need RWM_FATE_SPAN")
    if reg["kcpu_arm"] and not reg["seat_strings"]:      # draft 1.3's seat strings (the block carries none): what each build must and must not hold
        reg["seat_strings"] = parse_seat_strings(B2_SEAT_STRINGS)
    reg["idle_witness"] = "idle witness" in b      # the `[RJ]` idle witness is read on the CAND seat's rows (offbulk_rj.py): reported, never a verdict
    return reg


SESSION_STAGES_OK = set("ARPMLECQ") | {"G", "GZ"} | set(EXTRA)
B2_SESSIONS = "Sessions: 1 = G, A, R (replacements 4, hard 4.25); 2 = P, M, E (replacements 3, hard 3.5); 3 = C, D, TF, TH (replacements 4, hard 3.5)"      # draft 8: session 3 is cut TH first, then TF (the order is the run order and the start thresholds)
B2_SEAT_STRINGS = ("Seat strings: BASE forbid tsend=x,ifd=,reorder_refused=,RWM_FATE_SPAN | KCPU need RWM_FATE_SPAN forbid qidr=,ifd=,reorder_refused= | "
                   "MID need qidr= forbid ifd=,reorder_refused= | CAND need ifd=,qidr= forbid reorder_refused=")      # revision 2 (the span bound is gone; the in-flight fix, which prints ifd=, is S alone)
B2_REHEARSAL_S = 5400 + 3940      # draft 8's rehearsal: 5 400 s of builds and smoke rows plus the tools tests (3 940 s); LD_HARD = launch + 2.75 h
REPL_ROW_S = 600      # one replacement row's worst case (batch-1 registration section 9)


def parse_sessions(text):
    """`Sessions: 1 = G, GZ, E (replacements 3, hard 3.5); 2 = A, R, P, M (replacements 4); 3 = C, L (replacements 4)` -> ({token: [stages in run order]}, {token: LD_HARD hours}, {token: replacement slots}).
    The registration's session split (batch 1: G, GZ and E in session 1, the core in 2, the extensions in 3); a token is `offbulk-<n>`; the hard offset defaults to 4.5 h, replacements to 0."""
    stages, hard, repl = {}, {}, {}
    for item in text.partition(":")[2].split(";"):
        m = re.match(r"\s*(\d+)\s*=\s*([A-Z, ]+?)\s*(?:\((.*)\))?\s*$", item)
        if not m:
            raise ValueError(f"Sessions item not `<n> = <stages> [(replacements N, hard H)]`: {item!r}")
        tok = "offbulk-" + m.group(1)
        st = [x.strip() for x in m.group(2).split(",") if x.strip()]
        bad = [x for x in st if x not in SESSION_STAGES_OK]
        if bad or not st or tok in stages:
            raise ValueError(f"Sessions {tok}: stage(s) {bad or st} unknown or repeated (known: A R P M Q L E C D TF TH BL G GZ)")
        stages[tok] = st
        opts = m.group(3) or ""
        h = re.search(r"hard\s+([\d.]+)", opts)
        r = re.search(r"replacements\s+(\d+)", opts)
        hard[tok] = float(h.group(1)) if h else 4.5
        repl[tok] = int(r.group(1)) if r else 0
    return stages, hard, repl


SEAT_NAMES = ("BASE", "KCPU", "MID", "CAND", "BASET", "CANDT")


def parse_seat_strings(text):
    """`Seat strings: BASE forbid ifd=,rwz= | MID need ifd=,rwz= forbid ldm | CAND need ifd=,ldm` (items split on `|` or `;`, need / needs / forbid / forbids, strings split on commas) ->
    [(seat, "need" | "forbid", string)]: the registered identity strings of each seat beyond RWM_STORE (a bare short token can match a binary by chance: use the literal the build holds, checked on the
    commits). They replace the strings derived from the members' gauge tokens."""
    out = []
    for item in re.split(r"[|;]", text.partition(":")[2]):
        if not item.strip():
            continue
        parts = re.split(r"\b(needs?|forbids?)\b", item.strip())
        seat = parts[0].strip()
        if seat not in SEAT_NAMES or len(parts) < 3:
            raise ValueError(f"seat strings item not `<{'|'.join(SEAT_NAMES)}> <need|forbid> <s>[, <s>]`: {item!r}")
        for kind, body in zip(parts[1::2], parts[2::2]):
            out += [(seat, "need" if kind.startswith("need") else "forbid", x.strip()) for x in body.split(",") if x.strip()]
    return out


def parse_members(text):
    """`Batch members: <name>: token <tok> [field N] ran <cond> direction <up|down|none> [on <arms>] [fixes <T-count|T-window|A/c8-100>] [also <tok> field N ran <cond> stages <letters>]... [readouts ..] | <name>: ...`
    -> [{name, law, arms, conds, fixes, readouts}] in stack order; [] when the bullet is absent (a single change).
      token   the gauge as the engine prints it: `ifd=`, or a per-path multi-field token written with `<i>` (`ldm<i>=`, read by offbulk_gauge.read_field on the data-sender [DIAG] line); `field N` is the 1-based
              `/` field the law reads (the row key is `ldm<i>[2]`). `direction` is the registered direction of S against B.
      stat    the row statistic of the gauge: `median` / `max` over the post-boot data-sender ticks (`infl=`, the top-level sum over paths; offbulk_b1.row_stat), `last` (default) the last tick (cumulative tokens)
      ran-via a registered witness the "ran" condition reads instead of the gauge's value: `charge-paths` (the retransmit path fired on the row; the margin half has no token and is reported unread);
              `start-join` (the client's `[START]` lines: every leg joined at its first attempt, the start without a release; ADR-0089, `reg-rel-start-missing.md`)
      on      the arms that print it (a member's tokens are absent on BASE and S-1 rows when the member is the stack's last: `on C`); a row of another arm is not checked and the comparison reads BASE's value as 0
              (the registration names BASE's reading of the same quantity, 4.1). Default: every arm (the gauge landed on main first).
      also    a further condition the gauge must hold on the arms it is `on`, at the named stages (`stages <letters>`) or stage-cells (`cells A/c8-100[,..]`) only. The loss-feed member's `ld<i>= field 1 ran > 0 cells A/c8-100`: evictions happen where the quinn buffer fills (c8), NOT at stage E (E is the store's eviction, a different thing)."""
    body = text.partition(":")[2].strip()
    if not body:
        return []
    out = []
    for item in body.split("|"):
        name, _, rest = item.strip().partition(":")
        head, *also = re.split(r"\s+also\s+", rest)
        tok = re.search(r"token\s+([A-Za-z_][\w<>]*=?)(?:\s+field\s+(\d+))?", head)
        if not name.strip() or not tok:
            raise ValueError(f"batch member not `<name>: token <tok> [field N] ran <cond> direction <up|down>`: {item!r}")
        ran = re.search(r"ran\s+(.+?)(?=\s+(?:direction|cells|fixes|identity|against|stat|ran-via|on)(?!\w)|\s*$)", head)      # the condition runs to the next keyword (a switch member has no `direction`)
        dr = re.search(r"direction\s+(up|down|none)", head)
        on = re.search(r"(?:^|\s)on\s+([BPC](?:\s*,\s*[BPC])*)(?!\w)", head)
        bt = re.search(r"base-token\s+(\S+)", head)      # the token BASE (arm B) prints for the same quantity (`p0:infl=` for the in-flight count: main has no `ifd=`); read into the same law key, never assumed 0
        fx = re.findall(r"fixes\s+(\S+)", head)      # a member may fix several inputs: `fixes T-count fixes T-window` (a repeated name is an error, never silently one)
        if len(set(fx)) != len(fx):
            raise ValueError(f"batch member {name.strip()!r}: a `fixes` token is repeated: {fx}")
        arms_on = [x.strip() for x in on.group(1).split(",")] if on else None
        field = int(tok.group(2)) if tok.group(2) else None
        token = tok.group(1)
        key = token.replace("<i>", "").rstrip("=") + (f"[{field}]" if field else "")
        ro = {}
        for r in re.finditer(r"readouts\s+([A-Z])/(c\d+-\d+)((?:\s+(?:coded_share|inorder_delay|goodput)=(?:up|down|none))+)", head):
            ro[(r.group(1), r.group(2))] = {k: v for k, v in re.findall(r"(coded_share|inorder_delay|goodput)=(up|down|none)", r.group(3))}
        conds = []
        for a in also:
            m2 = re.match(r"\s*([A-Za-z_][\w<>]*=?)\s+field\s+(\d+)\s+ran\s+(.+?)\s+(?:stages\s+([A-Z]+)|cells\s+([A-Z]/c\d+-\d+(?:\s*,\s*[A-Z]/c\d+-\d+)*))\s*$", a)
            if not m2:
                raise ValueError(f"batch member `also` not `<tok> field N ran <cond> stages <letters>` or `... cells <S/cell>[,<S/cell>]`: {a!r}")
            cd = {"token": m2.group(1), "field": int(m2.group(2)), "key": m2.group(1).replace("<i>", "").rstrip("=") + f"[{m2.group(2)}]", "ran": m2.group(3).strip()}
            if m2.group(4):
                cd["stages"] = list(m2.group(4))
            else:
                cd["cells"] = [tuple(x.strip().split("/")) for x in m2.group(5).split(",")]
            conds.append(cd)
        stt = re.search(r"(?:^|\s)stat\s+(median|max|last)\b", head)      # the row statistic of the gauge: median / max over the post-boot data-sender ticks (infl=), last = the last tick (cumulative tokens, the default)
        via = re.search(r"ran-via\s+(charge-paths|start-join)\b", head)      # the "ran" witness is another reading (member 1: the retransmit path fired), not the gauge's own value
        cm_ = re.search(r"(?:^|\s)cells\s+(none|[A-Z]{1,2}/[^\s,|]+(?:\s*,\s*[A-Z]{1,2}/[^\s,|]+)*)", head)      # the cells the member's gauge is predicted to ACT at (batch 2: `cells P/c2-100, TF/f200`, or `cells none`); absent = the family's cells
        cells_ = None if not cm_ else ([] if cm_.group(1) == "none" else [tuple(x.strip().split("/", 1)) for x in cm_.group(1).split(",")])
        ag = re.search(r"(?:^|\s)against\s+([BPC])(?!\w)", head)      # `identity against P`: an identity member, read as S against the named arm (two-sided), never for ACTS
        out.append({"name": name.strip(), "arms": arms_on, "conds": conds, "fixes": fx, "readouts": ro, "cells": cells_, "identity": bool(re.search(r"(?:^|\s)identity(?!\w)", head)), "against": ag.group(1) if ag else None,
                    "law": {"token": token, "key": key, "field": field, "ran": ran.group(1).strip() if ran else "present", "direction": dr.group(1) if dr else "none",
                            "base_reading": "0" if arms_on and "B" not in arms_on and not bt else None, "base_token": bt.group(1) if bt else None, "arms": arms_on,
                            "stat": stt.group(1) if stt else "last", "ran_via": via.group(1) if via else None, "ran_key": (key + "~ran") if via else None}})
    return out


# ---- stage C (the preset-continuity nudges, CAND only) and stage T (the tunnel) -----------------------------------------------------------------------
# C is s51's T1 on CAND alone: at each preset P in {Bulk, Auto, Realtime}, P / 1.02 against P x 1.02 on the Auto carrier (plan51's arms BM BP AM AP RM RP), 6 v 6 per cell, c2, and c8 when
# `multipath` is read. 36 rows per cell, every one the CAND seat. The cells are the registration's (`C cells` on its Stages line; guard_stages' rule adds c8 when K05-style multipath is read and offbulk_guard checks the two agree): c_cells().
C_ARMS = ("BM", "BP", "AM", "AP", "RM", "RP")
C_PRESETS = {"Bulk": ("BM", "BP"), "Auto": ("AM", "AP"), "Realtime": ("RM", "RP")}
C_ROWS_PER_ARM = 6
C_FAIL_P = 0.05 / 3                 # s51's T1: FAIL at a preset iff the family p <= 0.05 / 3 (three presets)


def c_cells(reg=None):
    """C's cells: the REGISTRATION's (`C cells` on its Stages line, default c2-100), never an environment knob a launch could set apart from it. No registration (LD_OB_REG unset) -> c2 only."""
    try:
        reg = reg or reg_from_env()
    except ValueError:
        return (C2,)
    return tuple(reg.get("c_cells") or (C2,))


def c_table(confirm=False):
    """[(cell, "def", arm, seed, rep)]: rep-major, each group runs the six arms once per cell in a rotated order (plan69's rule with six arms); C_ROWS_PER_ARM groups (the stub's fast mode shrinks them)."""
    seeds = SEEDS_CONFIRM if confirm else SEEDS
    n = min(C_ROWS_PER_ARM, N_GROUPS)
    out = []
    for g in range(n):
        seed, rep = seeds[g % 2], g // 2 + 1
        for ci, cell in enumerate(c_cells()):
            for arm in _rot(C_ARMS, g + ci):
                out.append((cell, "def", arm, seed, rep))
    return out


def c_spec(arm):
    """-> (bytes, timeout, hint, env): plan51's arm (the Auto carrier at RWM_DELTA = the nudged preset)."""
    import plan51
    return plan51.BYTES, plan51.TIMEOUT_S, plan51.arm_hint(arm), plan51.arm_env(C2, arm)


# T: the tunnel stage (vm-batch-1-registration.md 3.3): ONE bring-up per (seat, hint), 5 transfers of 100 MB at seed 42, hints auto and realtime, both seats: 4 invocations, 20 transfers; plus the refusal
# commands (`check` and `run` per object-mode key per seat: 16). The table and the scorer are here; the shell side is tun67_battery.sh's, which is keyed to plan 67's seats (B0 / S1) and its S06
# refusal text: a generic T battery (BASE / CAND, the registration naming the refusal keys) is a later step.
T_HINTS = ("auto", "realtime")
T_SEATS = ("BASE", "CAND")
T_REPS = 5
T_KEYS = ("window_out_of_order", "window_coded_only", "window_generation_coding", "window_systematic_repair")


def t_table():
    """-> ([(seat, hint, [rep...])] the four invocations in run order, [(seat, cmd, key)] the sixteen refusal commands)."""
    inv = [(s, h, list(range(1, T_REPS + 1))) for h in T_HINTS for s in T_SEATS]
    ref = [(s, c, k) for s in T_SEATS for c in ("check", "run") for k in T_KEYS]
    return inv, ref


def score_t(transfers, refusals=None):
    """T's scoring: `transfers` = {(seat, hint): [{"rc": 0, "mbps": x} ...]} (one dict per transfer, rc 0 = completed). T-complete (absolute): every CAND transfer completes wherever every BASE transfer
    does, at each hint. The goodput of the 5 + 5 transfers is REPORTED (median ratio), never scored: 5 v 5 has no resolution to score a regression with (guard-offbulk.md 3.3 sets 12 + 12 for that).
    `refusals` = {(seat, cmd, key): {"rc": int, "ok": bool}} (the registration's expected refusal text read by the shell side) must all be ok on the seats the registration says; any not-ok is a T fail.
    -> dict(verdict ABS-FAIL | PASS | UNSCOREABLE, lines [...])"""
    lines, bad = [], []
    for h in T_HINTS:
        b, c = transfers.get(("BASE", h)), transfers.get(("CAND", h))
        if not b or not c or len(b) < T_REPS or len(c) < T_REPS:
            return {"verdict": "UNSCOREABLE", "lines": [f"T {h}: {len(b or [])} BASE / {len(c or [])} CAND transfers (want {T_REPS} each)"]}
        bd, cd = all(x.get("rc") == 0 for x in b), [x for x in c if x.get("rc") != 0]
        if bd and cd:
            bad.append(f"{h}: {len(cd)} CAND transfer(s) did not complete where every BASE transfer did")
        mb = sorted(x["mbps"] for x in b if x.get("mbps") is not None)
        mc = sorted(x["mbps"] for x in c if x.get("mbps") is not None)
        lines.append(f"T {h}: BASE median {mb[len(mb) // 2] if mb else '-'} Mbit/s, CAND median {mc[len(mc) // 2] if mc else '-'} Mbit/s (reported)")
    for k, v in sorted((refusals or {}).items()):
        if not v.get("ok"):
            bad.append("refusal %s %s %s: rc %s not as registered" % (k[0], k[1], k[2], v.get("rc")))
    return {"verdict": "ABS-FAIL" if bad else "PASS", "lines": lines + bad}


# ---- sessions, seats, budgets (section 7), the plan69.py verbs ------------------------------------------------------------------------------------------------------
STAGE_OF_PLAN = {"ob" + s: s for s in ("A", "R", "P", "M", "Q", "L", "E", "C") + EXTRA}
G_ROWS_REGISTERED = 96      # plan 41d's stage G: 4 cells x 12 x 2 arms (loopdiag_offbulk.sh G_ROWSOB)
G_STAGES = ("G", "GZ")           # plan 41d's stage (hint=bulk): G = the CAND arm as registered (arm on for a default-off change), GZ = the arm off (default-off only)
G_PLAN = "obG"                   # the battery plan id of those stages: plan 41d's code and tables, but its own machine-table entry (`new`, the shipped default); the battery runs it as 41d after the table (ADR-0086, as plans 54 / 64 do)
MIN_STAGE_S = 1800               # plan 67's truncation rule: a stage with less than this before LD_HARD is not started
MIN_REPL_S = 900
SEAT_PIN = {"BASE": "LD_PIN_BASE", "KCPU": "LD_PIN_KCPU", "MID": "LD_PIN_MID", "CAND": "LD_PIN_CAND", "BASET": "LD_PIN_BASET", "CANDT": "LD_PIN_CANDT"}


def reg_from_env():
    p = os.environ.get("LD_OB_REG")
    if not p or not os.path.exists(p):
        raise ValueError("LD_OB_REG (the registration file) is unset or missing")
    return parse_registration(open(p, encoding="utf-8").read())


def session_stages(reg):
    """{token: [stage letters / G stages in run order]}. Plain change: -1 = G + the core, -2 = the extensions. Default-off: -1 = both G stages, -2 = the core with three arms, -3 = the extensions.
    A session with no stage is absent."""
    core = list(core_of(reg))
    ext = [s for s in EXT if s in set(reg.get("extensions") or ())]
    ext = [s for s in ext if s != "T"]            # T has no battery yet (a table and a scorer only)
    if reg.get("sessions"):      # the registration's own split (`Sessions:`); GZ needs the S-1 arm
        out = {k: [x for x in v if x != "GZ" or has_mid(reg)] for k, v in reg["sessions"].items()}
    elif multi(reg):
        out = {"offbulk-1": list(G_STAGES), "offbulk-2": core, "offbulk-3": ext}
    else:
        out = {"offbulk-1": ["G"] + core, "offbulk-2": ext}
    if is_batch(reg) and not has_mid(reg):      # no S-1 arm: no GZ stage (B against S-1)
        out = {k: [x for x in v if x != "GZ"] for k, v in out.items()}
    if os.environ.get("LD_OB_AA") == "1":      # the A/A calibration (both arms one binary): the Bulk stage G compares BASE with main and refuses equal binaries, and the question is not asked of an unchanged build
        only = [x for x in os.environ.get("LD_OB_AA_STAGES", "").replace(",", "").upper()]      # the calibration asks one question (the windowed clause at A c8): LD_OB_AA_STAGES=A runs A alone
        out = {k: [s for s in v if s not in G_STAGES and (not only or s in only)] for k, v in out.items()}      # G and GZ both: neither asks anything of an unchanged build
    return {k: v for k, v in out.items() if v}


def session_budget(reg, token):
    """(worst-case seconds the session needs before LD_HARD, the LD_HARD offset) of section 7."""
    if token == "offbulk-c":
        return 1920 + INSTALL_S, HARD_OFFSET_S
    stages = session_stages(reg).get(token)
    if stages is None:
        raise KeyError(token)
    if reg.get("sessions"):      # the registered split: installs + every stage's rows (the tables, C at the registration's cells) + the registered replacement slots
        cost = INSTALL_S + reg["session_repl"].get(token, 0) * REPL_ROW_S
        for s in stages:
            cost += G_S if s in G_STAGES else (36 * ROW_S["C"] * len(c_cells(reg)) if s == "C" else rows_per_stage(reg, s) * ROW_S[s])
        return cost, int(reg["session_hard_h"].get(token, 4.5) * 3600)
    if token == "offbulk-1" and multi(reg):
        return 2 * G_S + INSTALL_S + 1200, 3 * 3600
    if token == "offbulk-1":
        return CORE_WORST_S, HARD_OFFSET_S
    if token == "offbulk-2" and multi(reg):
        return budget(reg, session_stages(reg)["offbulk-2"])["sessions"][1][1], HARD_OFFSET_S
    ext = [s for s in stages if s in EXT]
    n_arms = len(arms(reg))
    cost = INSTALL_S
    for s in ext:
        cost += (36 * ROW_S["C"] * len(c_cells())) if s == "C" else N_GROUPS * len(STAGE_CELLS[s]) * n_arms * ROW_S[s]
    return cost, HARD_OFFSET_S


def stage_worst_s(reg, stage):
    """One stage's worst case without replacements: its rows times the form's row time (G: 41d's 2 930 s, C: 36 rows per cell and cell)."""
    if stage in G_STAGES:
        return G_S
    return 36 * ROW_S["C"] * len(c_cells(reg)) if stage == "C" else rows_per_stage(reg, stage) * ROW_S[stage]


def min_stage_s(reg, stage):
    """The start threshold of a stage. Batch 2 (draft 8): max(1 800, the stage's worst case + 600) s before LD_HARD, so the last stages of a session (TF, then TH) are the ones a late session cuts; every other registration keeps plan 67's flat 1 800 s."""
    if reg.get("b2") and stage.upper() in set(stage_names_of(reg)):
        return max(MIN_STAGE_S, stage_worst_s(reg, stage.upper()) + 600)
    return MIN_STAGE_S


def stage_names_of(reg):
    return [s for ss in session_stages(reg).values() for s in ss]


def budget_table(reg):
    """The draft's section 8 table: one line per session (rows, worst case, LD_HARD offset), the stage rows behind each, the rehearsal and the start thresholds. Printed by `plan_offbulk.py budget-table`."""
    out = [f"BUDGET-TABLE form={FORM} installs={INSTALL_S}s replacement={REPL_ROW_S}s/slot cap={CAP_S}s"]
    tot = 0
    for tok, st in sorted(session_stages(reg).items()):
        worst, hard = session_budget(reg, tok)
        rows = sum(stage_rows(reg, s) for s in st)
        parts = " + ".join(f"{s} {stage_rows(reg, s)} rows = {stage_worst_s(reg, s)}" for s in st)
        out.append(f"{tok}: stages {','.join(st)}; installs {INSTALL_S} + {parts} + replacements {reg['session_repl'].get(tok, 0)} x {REPL_ROW_S}; rows {rows}; worst {worst} s ({worst / 3600:.2f} h); LD_HARD = launch + {hard / 3600:g} h (cap {CAP_S // 3600} h): {'OK' if worst <= hard <= CAP_S else 'OVER'}")
        tot += worst
        for s in st:
            out.append(f"  start {s}: needs {min_stage_s(reg, s)} s before LD_HARD")
    out.append(f"rehearsal: {reg.get('rehearsal_s') or REHEARSAL_S} s (builds and smoke rows 5400 + tools tests 3940 for batch 2); sessions total {tot} s")
    return chr(10).join(out)


def stage_rows(reg, stage):
    if stage in G_STAGES:
        return G_ROWS_REGISTERED
    return 36 * len(c_cells(reg)) if stage == "C" else rows_per_stage(reg, stage)


def all_stage_names(reg):
    """The rehearsal's stages: every stage of every session (G stages first)."""
    return [s for ss in session_stages(reg).values() for s in ss]


def stage_dir(stage):
    return stage.lower()


def plan_of_stage(stage):
    return "ob" + stage


def seats_of_stage(stage, reg=None):
    """The seats a stage runs. C is CAND only; a batch's core stages run all three; its stage G is 41d's (G: B against S) and GZ is B against S-1 (BASE and MID)."""
    if stage == "C":
        return ("CAND",)
    if reg is not None and e_r2(reg) and stage.upper() == "E":      # R2: the plain seats and the twins (BASET, CANDT; S-1 has no twin)
        return seats(reg)
    if reg is not None and reg.get("b2") and stage.upper() not in G_STAGES:      # batch 2: the seats of the stage's arms, in seat order (D: BASE and KCPU, TF / TH: BASE alone, A: BASE, MID, CAND)
        used = {seat_of(a_) for a_ in stage_arms(reg, stage.upper())}
        return tuple(x for x in seats(reg) if x in used)
    if reg is not None and (is_batch(reg) or reg.get("arm_list")):
        mid = has_mid(reg)
        return ("BASE", "MID") if stage.upper() == "GZ" else (("BASE", "CAND") if stage.upper() == "G" else (("BASE", "MID", "CAND") if mid else ("BASE", "CAND")))
    return ("BASE", "CAND")


def binary_string(token):
    """The string a binary holds for a gauge token. A scalar token (`ifd=`) is one literal piece. A per-path token written with `<i>` (`ldm<i>=`) is a format `" ldm{id}={..}"`: the binary holds the stem ` ldm` and the
    `=` as separate pieces (diag.rs: `" ldu{id}={u} ldm{id}={binds}/.."`), so the seat check greps the contiguous stem (`ldm`), never the token as written."""
    return token.split("<i>")[0] if "<i>" in token else token


def strings(reg, seat):
    """-> [("need"|"forbid", string)]: the strings the seat's binary must hold. Both seats print the registered gauge token (the gauge lands on main first, 6), so a stale BASE aborts ABORT-SEAT."""
    if reg.get("seat_strings") and os.environ.get("LD_OB_AA") != "1":      # the registration's own identity strings per seat (a twin seat inherits its counterpart's, plus the twin markers)
        twin = seat in TWIN_SEAT_OF
        own = [(k, x) for sd, k, x in reg["seat_strings"] if sd == TWIN_SEAT_OF.get(seat, seat)]
        return [("need", "RWM_STORE")] + [(k, x) for k, x in own if k == "need"] + ([("need", "[ACCT-RX]")] if twin else []) + [(k, x) for k, x in own if k == "forbid"] + ([("forbid", "[ACCT-RX]")] if not twin and e_r2(reg) else [])
    need = ["RWM_STORE"]
    arm_of = {"BASE": "B", "MID": "P", "CAND": "C", "BASET": "B", "CANDT": "C"}
    if os.environ.get("LD_OB_AA") == "1":      # the A/A runs the S build on EVERY seat: main and the S-1 build print no lfe / lfl, so every seat must hold every member's tokens
        arm_of = dict.fromkeys(arm_of, "C")
    for m in (reg.get("members") or [{"law": reg.get("law")}]):      # every member's gauge lands on main first (6): every seat prints every token, except a member that prints on some arms only (`on C`: the loss-feed member's tokens are absent on BASE and S-1)
        if m.get("law") and (not m.get("arms") or arm_of[seat] in m["arms"]):
            need.append(binary_string(m["law"]["token"]))
    return [("need", x) for x in need]


def seams():
    """The test seams active: the plan69 env ones and a changed group count."""
    out = [k for k in plan69.SEAM_ENV if os.environ.get(k)]
    if N_GROUPS != REGISTERED_GROUPS:
        out.append(f"N_GROUPS={N_GROUPS}(registered {REGISTERED_GROUPS})")
    return out


def stage_table(stage_or_plan, reg, smoke=False, confirm=False):
    s = STAGE_OF_PLAN.get(stage_or_plan, stage_or_plan)
    confirm = confirm or (not smoke and os.environ.get("LD_OB_CONFIRM") == "1")      # an offbulk-c session (the envelope exports it): every table verb the battery and the check read is the confirmation's
    if smoke:
        if s == "C":
            return [(c_cells()[0], "def", a, "42", 1) for a in ("AM", "AP")]
        c0 = WIRE_CELL if (s == "A" and wants_wire(reg)) else STAGE_CELLS[s][0]
        return [(c0, "def", a, "42", 1) for a in cell_arms(reg, s, c0)]
    if s == "C":
        return c_table(confirm)
    return table(s, reg, confirm)


def slot_arms(reg, stage):
    return C_ARMS if stage == "C" else stage_arms(reg, stage)


def valid_slot(reg, plan, cell, arm):
    s = STAGE_OF_PLAN.get(plan)
    if s is None:
        return False
    cells = c_cells() if s == "C" else STAGE_CELLS[s]
    return cell in cells and arm in (C_ARMS if s == "C" else cell_arms(reg, s, cell))


def armspec_of(reg, plan, cell, arm):
    """`BYTES TIMEOUT HINT ENV...` of a battery slot (plan obA..obC); None for an unknown slot."""
    if not valid_slot(reg, plan, cell, arm):
        return None
    s = STAGE_OF_PLAN[plan]
    if s == "C":
        b, t, h, env = c_spec(arm)
        return b, t, h, list(env) + arm_env(reg, "C")      # C runs the S seat: the arm env of S rides every preset row (draft 4.1: C is S only)
    return armspec(reg, s, cell, arm)


REPLACEABLE = ("VOID-MACHINE-ROW", "VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-NOREPAIR-RX", "VOID-RHO", "CONTAMINATED", "VOID-COTENANT", "VOID-ONDISK", "VOID-SHORT", "NO_DATA")


def replaceable(status, arm):
    """A precondition-witness void is re-run once; a CAND crash (NO_DATA, VOID-RC) is a finding and never replaced (VM batch 1's rule), a BASE crash is."""
    if status in ("VOID-RC",):
        return arm == "B"
    return status in REPLACEABLE and not (status == "NO_DATA" and arm != "B")


def _rows(ledger):
    import s69_score
    return s69_score.rows_of([ledger])[0]


def slots(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], str(r["seed"]), str(r["rep"])), []).append(r)
    return d


def replace_decision(plan, ledger, cell, arm, seed, rep):
    """The battery helper: the slot's rows so far are exactly one, it is a replaceable void, fewer than MAX_REPLACED slots hold two rows -> its status (rc 0), else None."""
    sl = slots(_rows(ledger))
    mine = sl.get((cell, arm, str(seed), str(rep)), [])
    done = sum(1 for v in sl.values() if len(v) > 1)
    if len(mine) == 1 and replaceable(mine[0]["status"], arm) and done < MAX_REPLACED:
        return mine[0]["status"]
    return None


def check_ledger(reg, plan, ledger):
    """rc 0 iff the battery finished and the ledger holds a row for every slot of the plan (and no other)."""
    import s69_score
    rows = s69_score.rows_of([ledger])[0]
    text = open(ledger, errors="replace").read()
    got = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = {(c, a, sd, str(rp)) for c, _, a, sd, rp in stage_table(plan, reg)}
    ok = "LD-BATTERY-DONE" in text and got == want
    print(f"CHECK{plan} done={'LD-BATTERY-DONE' in text} slots={len(got & want)}/{len(want)} rows={len(rows)} extra={len(got - want)}")
    return 0 if ok else 1


def cli_verbs(cmd, a):
    """The plan69.py-compatible verbs; the registration is LD_OB_REG. Returns an exit code, or None when `cmd` is not one of them."""
    verbs = ("plan", "count", "armspec", "seat", "strings", "pin", "pin-prefix", "stage-seats", "stages", "min-stage", "hard-offset", "seams", "replace", "check", "min-repl", "budget-token",
             "stage-hint", "stage-plan", "stage-dir", "session-seats", "order", "order-line", "slot", "slots", "seat-features", "budget-table")
    if cmd not in verbs:
        return None
    if cmd == "seams":
        print(" ".join(seams()))
        return 0
    if cmd == "min-stage":
        try:
            print(min_stage_s(reg_from_env(), a[0]) if a else MIN_STAGE_S)
        except ValueError:      # no registration in the environment: the form's flat figure
            print(MIN_STAGE_S)
        return 0
    if cmd == "budget-table":
        try:
            print(budget_table(reg_from_env()))
        except ValueError as e:
            print(f"ABORT-REG {e}")
            return 3
        return 0
    if cmd == "min-repl":
        print(MIN_REPL_S)
        return 0
    reg = reg_from_env()
    if cmd in ("plan", "count"):
        smoke = len(a) > 1 and a[1] == "smoke"
        rows = stage_table(a[0], reg, smoke)
        if cmd == "count":
            print(len(rows))
        else:
            stg = STAGE_OF_PLAN.get(a[0], a[0])
            grouped = reg.get("order_seed") is not None and stg != "C"      # the randomised order: a sixth column, the group (the battery installs the group's slots before its first row; the smoke is group 0)
            if grouped and not smoke:
                rows = table_groups(stg, reg, os.environ.get("LD_OB_CONFIRM") == "1")      # an offbulk-c session: the grouped plan is the confirmation's too (seeds 43 and 8, the narrowed cell and arms), as `count` reads it
            for row in rows:
                print(" ".join(str(x) for x in (row + (0,) if grouped and smoke else row)))
        return 0
    if cmd == "order-line":
        print(order_line(reg))
        return 0
    if cmd == "order":
        if reg.get("order_seed") is not None:
            print(reg["order_seed"])
        return 0
    if cmd in ("slot", "slots"):      # slot <plan> <group> <arm> -> j;  slots <plan> <group> -> an `<arm> <j>` line per arm
        sm = slot_map(reg, STAGE_OF_PLAN[a[0]], int(a[1]))
        if cmd == "slot":
            if a[2] not in sm:
                return 1
            print(sm[a[2]])
        else:
            for arm in slot_arms(reg, STAGE_OF_PLAN[a[0]]):
                print(arm, sm[arm])
        return 0
    if cmd == "armspec":
        spec = armspec_of(reg, a[0], a[1], a[2])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (plan {a[0]})")
            return 1
        print(spec[0], spec[1], spec[2], *spec[3])
        return 0
    if cmd == "seat":
        s = STAGE_OF_PLAN.get(a[0])
        if s is None or a[1] not in slot_arms(reg, s):
            return 1
        print(seat_of(a[1]) if s != "C" else "CAND")
        return 0
    if cmd == "strings":
        for k, v in strings(reg, a[0]):
            print(k, v)
        return 0
    if cmd == "pin":
        print(SEAT_PIN[a[0]])
        return 0
    if cmd == "seat-features":      # the cargo features a seat is built with: the twins carry the test seams (their [ACCT] / [ACCT-RX] lines), every other seat a release build
        print("test-seams" if a[0] in TWIN_SEAT_OF else "")
        return 0
    if cmd == "pin-prefix":
        print(({"BASE": reg["base_commit"], "KCPU": reg.get("kcpu_commit"), "MID": reg.get("mid_commit"), "CAND": reg["cand_commit"], "BASET": reg["base_commit"], "CANDT": reg["cand_commit"]}[a[0]] or "")[:8])      # a seat the registration pins "at the rehearsal" has no prefix: the empty prefix accepts the rehearsal's pin
        return 0
    if cmd == "stage-seats":
        print(*seats_of_stage(a[0], reg))
        return 0
    if cmd == "session-seats":
        print(*seats(reg))
        return 0
    if cmd == "stages":
        tok = a[0]
        if tok == "all":
            print(*[stage_dir(s) for s in all_stage_names(reg)])
            return 0
        if tok == "offbulk-c":
            print(stage_dir(os.environ["LD_OB_CONFIRM_STAGE"]))
            return 0
        print(*[stage_dir(s) for s in session_stages(reg).get(tok, [])])
        return 0
    if cmd == "stage-plan":
        print(G_PLAN if a[0].upper() in G_STAGES else plan_of_stage(a[0].upper()))
        return 0
    if cmd == "stage-hint":
        print("bulk" if a[0].upper() in G_STAGES else STAGE_HINT[a[0].upper()])
        return 0
    if cmd == "stage-dir":
        print(stage_dir(a[0]))
        return 0
    if cmd == "hard-offset":
        print(session_budget(reg, a[0])[1])
        return 0
    if cmd == "budget-token":
        tok = a[0]
        if tok.endswith("-rehearsal"):
            print(reg.get("rehearsal_s") or REHEARSAL_S)
            return 0
        print(session_budget(reg, tok)[0])
        return 0
    if cmd == "replace":
        why = replace_decision(a[0], a[1], a[2], a[3], a[4], a[5])
        if why is None:
            return 1
        print(why.lower())
        return 0
    if cmd == "check":
        return check_ledger(reg, a[0], a[1])
    return None


def _jsonable(x):
    """The registration as json: tuple keys (a stage-cell readout, a member's `readouts`) become `A/c2-100`, tuples lists, sets sorted lists, at any depth (a plain `dict` dump raises TypeError on a tuple key)."""
    if isinstance(x, dict):
        return {("/".join(map(str, k)) if isinstance(k, tuple) else str(k)): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        return [_jsonable(v) for v in (sorted(x, key=str) if isinstance(x, (set, frozenset)) else x)]
    return x


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    rc = cli_verbs(cmd, argv[1:])
    if rc is not None:
        return rc
    reg = parse_registration(open(argv[1], encoding="utf-8").read())
    a = argv[2:]
    if cmd == "parse":
        print(json.dumps(_jsonable(reg), sort_keys=True, indent=1))
        return 0
    if cmd in ("plan", "count"):
        rows = table(a[0], reg, len(a) > 1 and a[1] == "confirm")
        if cmd == "count":
            print(len(rows))
        else:
            for c, s, ar, sd, rp in rows:
                print(f"{c} {s} {ar} {sd} {rp}")
        return 0
    if cmd == "armspec":
        spec = armspec(reg, a[0], a[1], a[2])
        if spec is None:
            print(f"UNKNOWN-ARM {a[2]} at {a[1]} (stage {a[0]})")
            return 1
        print(spec[0], spec[1], spec[2], *spec[3])
        return 0
    if cmd == "seat":
        print(seat_of(a[0]))
        return 0
    if cmd == "budget":
        bu = budget(reg, a[0].split(",") if a else None)
        print(json.dumps(bu, sort_keys=True))
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
