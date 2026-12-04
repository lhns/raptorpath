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
`Row witnesses: gate, ack-merge`; `Sessions: 1 = G, GZ, E (replacements 3, hard 3.5); 2 = ...`; `Seat strings: BASE forbid a,b | MID need c forbid d | ...`; a bound's owner `swp@<member>`; member keywords `stat`, `ran-via`."""
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402

FORM = "offbulk-v2"
C2, C8 = plan69.C2, plan69.C8
CORE = ("A", "R", "P", "M")
EXT = ("L", "E", "C", "T")                       # chosen by guard_stages.py, never by hand
STAGE_CELLS = {"A": (C2, C8), "R": (C2,), "P": (C2,), "M": (C2,), "L": (C2,), "E": (C2,), "C": (C2,)}
STAGE_HINT = {"A": "auto", "R": "realtime", "P": "auto", "M": "auto", "L": "realtime", "E": "realtime", "C": "auto"}
STAGE_DELTA = {"M": "0.05"}                      # beta = 0.5 on the Auto carrier (2.1); C takes plan 51's nudges
STAGE_RHO1 = {"A": True, "R": True, "P": True, "M": True, "L": True, "E": False, "C": True}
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
ROW_S = {"A": 80, "R": 30, "P": 75, "M": 80, "L": 75, "E": 65, "C": 80}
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
    return {"B": "BASE", "P": "MID"}.get(arm, "CAND")


def e_r2(reg):
    """Stage E as the form's R2 (6 plain + 6 twin rows per arm that has a twin): the registration's `Stage E: R2` bullet."""
    return bool(reg.get("e_r2"))


def seats(reg):
    """The binaries a session installs, in order. A registration with stage E as R2 adds the twin seats BASET and CANDT."""
    base = ("BASE", "MID", "CAND") if has_mid(reg) else ("BASE", "CAND")
    return base + (("BASET", "CANDT") if e_r2(reg) else ())


def stage_arms(reg, stage):
    a = arms(reg)
    if stage == "E" and e_r2(reg):
        return a + tuple(TWIN_OF[x] for x in a if x in TWIN_OF)
    return a


E_R2_GROUPS = 6      # the form's R2: 6 plain + 6 twin rows per arm


def stage_groups(reg, stage):
    """Groups per cell of a stage: N_GROUPS, except stage E as R2 (E_R2_GROUPS, or fewer in the stub's fast mode)."""
    return min(E_R2_GROUPS, N_GROUPS) if stage == "E" and e_r2(reg) else N_GROUPS


def stages_of(reg):
    """The stages the registration runs: the core and its extensions, in the form's order."""
    return list(CORE) + [s for s in EXT if s in set(reg.get("extensions") or ())]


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
    a = stage_arms(reg, stage)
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
            order = _rot(a, g + ci) if reg.get("order_seed") is None else random_order("ob-order", reg["order_seed"], stage, g, cell, a)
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
    if stage == "R":
        return plan69.BYTES_RT, plan69.TIMEOUT_RT, hint, []
    if stage in ("P", "L"):
        return plan69.cell_spec("p" if stage == "P" else "l")
    if stage == "E":
        return E_BYTES, E_TIMEOUT, hint, ["RWM_C_RELIABLE=0", "RWM_PERF_RATE_MBIT=" + E_RATE_MBIT]
    raise NotImplementedError(f"stage {stage}")


def arm_env(reg, arm):
    """The arm's own env: B and C none (the binary differs); Z the CAND binary with the arm off (none); G the default-off arm's token."""
    if arm == "G" and reg.get("default_off"):
        return [reg["default_off"]]
    return []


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
    """`BYTES TIMEOUT HINT ENV...`, None for an unknown slot (a cell the stage does not run, an arm the registration does not have)."""
    if stage not in STAGE_CELLS or cell not in STAGE_CELLS[stage] or arm not in stage_arms(reg, stage):
        return None
    b, t, h, env = cell_spec(stage)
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
    if arm == "B":
        if not (w.get("cod") or 0) > 0:
            out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime"))
        elif not gate_row(machine, arm_env) and not (w.get("rr_med") or 0) > 0:
            out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime (rr_med 0 on a gate-off row)"))
        if not (w.get("fill_coded") or 0) > 0:
            out.append(("VOID-NOREPAIR-RX", "BASE's repair was not used at the receiver (rule 6)"))
    law = reg.get("law")
    if law and not reg.get("members") and not (law.get("arms") and arm not in law["arms"]):      # (a batch reads every member's gauge per member in the scorer: one silent member must not void the rows the others read; a batch's last member prints its tokens on its own arm only: absence elsewhere is expected, 6.1)
        import offbulk_gauge as og
        if not og.ran(w.get("law"), law.get("ran", "present")):
            out.append(("VOID-INERT", "the law gauge did not run"))
    wit = reg.get("witnesses") or ()
    if "gate" in wit:      # the arm's gate state, read from the [GATES] / [HOFF] echo, on every row (an arm env token RWM_HOFF_GATE=1 means on, anything else off)
        spec = armspec(reg, stage, cell, arm)
        want = "on" if spec and "RWM_HOFF_GATE=1" in spec[3] else "off"
        if w.get("gates") != [want]:
            out.append(("VOID-WITNESS", "gate echo %s (want [%s]: the arm's gate state)" % (w.get("gates"), want)))
    if "ack-merge" in wit and (w.get("ack_merge") != "1" or w.get("release_1to1") != "0"):      # the changed charge / release paths are defined under the shipped ack merge and the 1-to-1 release arm off
        out.append(("VOID-WITNESS", "[GATES] RWM_ACK_MERGE=%s RWM_RELEASE_1TO1=%s (want 1 and 0)" % (w.get("ack_merge"), w.get("release_1to1"))))
    if arm in TWIN_ARMS and not (w.get("acct") and w.get("acct_rx")):      # R2's twins: the [ACCT] (client) and [ACCT-RX] (server) lines must be in the row
        out.append(("VOID-WITNESS", "twin row without its [ACCT] / [ACCT-RX] lines"))
    if STAGE_RHO1[stage] and not (w.get("wr_cli") and w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable missing"))
    if not STAGE_RHO1[stage] and (w.get("wr_cli") or w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable present on an evicting stage"))
    if stage in STAGE_PACE and not w.get("pace_ok"):
        out.append(("VOID-WITNESS", "pacer echo"))
    if stage in STAGE_DELTA and w.get("delta_echo") != STAGE_DELTA[stage]:
        out.append(("VOID-WITNESS", "RWM_DELTA echo %s (want %s)" % (w.get("delta_echo"), STAGE_DELTA[stage])))
    return out


# ---- budget (section 7) ------------------------------------------------------------------------------------------------------------------------
def rows_per_stage(reg, stage):
    return stage_groups(reg, stage) * len(STAGE_CELLS[stage]) * len(stage_arms(reg, stage))


def budget(reg, stages=None):
    """-> dict(typical, worst, hard_offset, sessions [(label, worst_s, hard_offset_s)], over_cap). Section 7: the core session is G + the core stages (typical 11 470 s, registered worst 15 000 s,
    LD_HARD = launch + 4.5 h); the extensions run in a second session, a confirmation run in a further one; a default-off change takes two sessions."""
    if reg.get("sessions"):      # the registered split: every session's worst case from its tables (C at the registration's cells, the registered replacement slots), the sum, the cap check
        ss = [(f"{tok}: {','.join(st)}", *session_budget(reg, tok)) for tok, st in sorted(session_stages(reg).items())]
        worst = sum(w for _, w, _ in ss)
        return {"hard_offset": HARD_OFFSET_S, "sessions": ss, "typical": worst, "worst": worst, "over_cap": [lab for lab, w, _ in ss if w > CAP_S]}
    stages = stages or stages_of(reg)
    core = [s for s in stages if s in CORE]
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
    if form != FORM:
        raise ValueError(f"the block names form {form}, this module reads {FORM}")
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
    reg = {"form": FORM}
    v = _kv(b["variant"])
    reg["variant"] = v["variant"].split()[0].lower()
    if reg["variant"] not in ("law", "identity"):
        raise ValueError(f"variant must be law or identity, got {v['variant']!r}")
    reg["change"], reg["fixes"] = v.get("change"), v.get("fixes")
    reg["ledger_rows"] = [x for x in re.split(r"[,\s]+", v.get("ledger rows", "")) if x and x != "-"]
    d = v.get("default-off arm", "no").strip()
    reg["default_off"] = None if d.lower() in ("no", "none", "-", "") else d
    bm = b["base"]
    m = re.search(r"BASE:\s*(?:main|default-flip)\s+([0-9a-f]{40})", bm)
    n = re.search(r"CAND:\s*([0-9a-f]{40})", bm)
    e = re.search(r"engine tree:\s*([0-9a-f]{64}|\S+)", bm)
    if not m or not n:
        raise ValueError("BASE and CAND need 40-hex commits")
    reg["base_commit"], reg["cand_commit"], reg["engine_tree"] = m.group(1), n.group(1), (e.group(1) if e else None)
    s1 = re.search(r"STACK-1:\s*([0-9a-f]{40})", bm)
    reg["mid_commit"] = s1.group(1) if s1 else None
    reg["arm_list"] = None      # `Arms: B, C` or `Arms: B, P, C`: the arms the harness runs (a batch with no S-1 arm needs no STACK-1); absent = the registration's default
    if "arms" in b:
        al = [x.strip() for x in b["arms"].partition(":")[2].split(",") if x.strip()]
        if not al or al[0] != "B" or al[-1] != "C" or any(x not in ("B", "P", "C") for x in al) or len(set(al)) != len(al):
            raise ValueError(f"Arms must be B, C or B, P, C (B first, the scored arm C last), got {b['arms']!r}")
        reg["arm_list"] = al
    reg["e_r2"] = "stage e" in b and b["stage e"].partition(":")[2].strip().lower().startswith("r2")      # stage E as the form's R2: 6 plain + 6 twin rows per arm with a twin (BASET, CANDT)
    reg["witnesses"] = tuple(x.strip().lower() for x in b["row witnesses"].partition(":")[2].split(",") if x.strip()) if "row witnesses" in b else ()      # `gate` (the arm's gate state from the echo), `ack-merge` ([GATES] RWM_ACK_MERGE=1 and RWM_RELEASE_1TO1=0)
    bad_w = [x for x in reg["witnesses"] if x not in ("gate", "ack-merge")]
    if bad_w:
        raise ValueError(f"Row witnesses: unknown {bad_w} (gate, ack-merge)")
    reg["sessions"], reg["session_hard_h"], reg["session_repl"] = parse_sessions(b["sessions"]) if "sessions" in b else (None, {}, {})
    reg["seat_strings"] = parse_seat_strings(b["seat strings"]) if "seat strings" in b else None
    reg["changed_law"] = (re.search(r"Changed law:\s*([^;]+)", b.get("changed law", "")) or [None, None])[1]
    g = b.get("law gauge", "")
    tok = re.search(r"token\s+([A-Za-z_][\w]*=?)", g)
    if tok and tok.group(1).rstrip("=") not in ("none", "n"):
        base_reading = re.search(r"BASE reading if the law is new\s+(.+?)\s*$", g)
        br = base_reading.group(1).strip().rstrip(".") if base_reading else None
        reg["law"] = {"token": tok.group(1), "ran": (re.search(r'"ran" condition\s+(.+?)\s+on each arm', g) or [None, "present"])[1].strip(),
                      "direction": (re.search(r"direction CAND vs BASE\s+(up|down|none)", g) or [None, "none"])[1],
                      "base_reading": None if br in (None, "", "-", "none", "n/a") else br}
    else:
        reg["law"] = None
    bd = b.get("bounds in the closure", "")
    body = bd.partition(":")[2].strip()
    reg["bounds"] = [] if body.lower() in ("", "none", "-") else [((x.partition("=")[0].strip()), (x.partition("=")[2].strip().partition("@")[0].strip() or None)) for x in body.split(",") if x.strip() and x.strip() != "BIND-UNREAD"]
    reg["bound_owner"] = {} if body.lower() in ("", "none", "-") else {x.partition("=")[2].strip().partition("@")[0].strip().rstrip("="): x.partition("@")[2].strip() for x in body.split(",") if "@" in x}      # `swp@inflight-fix`: the member whose cell a PIN of this bound pins (a bound with no owner pins every member's)
    stg = b.get("stages", "")
    ext = re.search(r"extensions\s+([A-Z](?:\s*,\s*[A-Z])*)", stg)
    reg["extensions"] = [x.strip() for x in ext.group(1).split(",")] if ext else []
    cc = re.search(r"C cells\s+(c\d+-\d+(?:\s*,\s*c\d+-\d+)*)", stg)      # `; C cells c2-100, c8-100`: stage C's cells as the registration states them (default c2-100; guard_stages' rule says c8 too when multipath is read, and offbulk_guard checks the two agree)
    reg["c_cells"] = tuple(x.strip() for x in cc.group(1).split(",")) if cc else (C2,)
    if any(x not in (C2, C8) for x in reg["c_cells"]):
        raise ValueError(f"C cells {reg['c_cells']} (want c2-100 and/or c8-100)")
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
            reg["readouts"][(m2.group(1), m2.group(2))] = {k: v for k, v in re.findall(r"(coded_share|inorder_delay)=(up|down|none)", m2.group(3))}
    ab = b.get("absolute clauses", "")
    fx = re.search(r"fixes an owed input\?\s*(no|[^;:]+)", ab)
    reg["fixes_input"] = None if not fx or fx.group(1).strip().lower().startswith("no") else fx.group(1).strip().split()[0]
    reg["members"] = parse_members(b.get("batch members", ""))
    if is_batch(reg):
        if not reg["mid_commit"] and has_mid(reg):
            raise ValueError("a batch needs `STACK-1: <40 hex>` (the stack minus its last member) in the BASE line")
        if reg["default_off"]:
            raise ValueError("a batch and a default-off arm in one registration: the arms of a batch are B, S-1 and S; register the default-off arm as its own guard")
        reg["law"] = reg["members"][-1]["law"]      # the last member's gauge is the one S adds over S-1
        fx = [f for m in reg["members"] for f in (m.get("fixes") or [])]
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
    # `Seat strings: BASE forbids [RJ], rj_bytes; CAND needs [RJ], rj_bytes`: strings a seat's binary must / must not hold beyond the gauge tokens (the leg-rejoin guard: the candidate carries the `[RJ]` readout, main none)
    reg["seat_strings"] = []
    for item in (b["seat strings"].partition(":")[2].split(";") if "seat strings" in b else []):
        ms = re.match(r"\s*(BASE|MID|CAND)\s+(needs|forbids)\s+(.+?)\s*$", item)
        if item.strip() and not ms:
            raise ValueError(f"seat strings item not `<BASE|MID|CAND> <needs|forbids> <s>[, <s>]`: {item!r}")
        if ms:
            reg["seat_strings"] += [(ms.group(1), "need" if ms.group(2) == "needs" else "forbid", x.strip()) for x in ms.group(3).split(",") if x.strip()]
    reg["idle_witness"] = "idle witness" in b      # the `[RJ]` idle witness is read on the CAND seat's rows (offbulk_rj.py): reported, never a verdict
    return reg


SESSION_STAGES_OK = set("ARPMLEC") | {"G", "GZ"}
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
            raise ValueError(f"Sessions {tok}: stage(s) {bad or st} unknown or repeated (known: A R P M L E C G GZ)")
        stages[tok] = st
        opts = m.group(3) or ""
        h = re.search(r"hard\s+([\d.]+)", opts)
        r = re.search(r"replacements\s+(\d+)", opts)
        hard[tok] = float(h.group(1)) if h else 4.5
        repl[tok] = int(r.group(1)) if r else 0
    return stages, hard, repl


def parse_seat_strings(text):
    """`Seat strings: BASE forbid ifd=,rwz= | MID need ifd=,rwz= forbid ldm | CAND need ifd=,ldm` -> {seat: {"need": [...], "forbid": [...]}}: the registered identity strings of each seat
    (a bare short token can match a binary by chance: use the literal the build holds, checked on the three commits). Overrides the strings derived from the members' gauge tokens."""
    out = {}
    for item in text.partition(":")[2].split("|"):
        toks = item.split()
        if not toks:
            continue
        seat, d, cur = toks[0], {"need": [], "forbid": []}, None
        for t in toks[1:]:
            if t in ("need", "forbid"):
                cur = t
            elif cur:
                d[cur] += [x for x in t.split(",") if x]
            else:
                raise ValueError(f"Seat strings {seat}: `{t}` before need / forbid")
        if seat not in ("BASE", "MID", "CAND", "BASET", "CANDT"):
            raise ValueError(f"Seat strings: unknown seat {seat!r}")
        out[seat] = d
    return out


def parse_members(text):
    """`Batch members: <name>: token <tok> [field N] ran <cond> direction <up|down|none> [on <arms>] [fixes <T-count|T-window|A/c8-100>] [also <tok> field N ran <cond> stages <letters>]... [readouts ..] | <name>: ...`
    -> [{name, law, arms, conds, fixes, readouts}] in stack order; [] when the bullet is absent (a single change).
      token   the gauge as the engine prints it: `ifd=`, or a per-path multi-field token written with `<i>` (`ldm<i>=`, read by offbulk_gauge.read_field on the data-sender [DIAG] line); `field N` is the 1-based
              `/` field the law reads (the row key is `ldm<i>[2]`). `direction` is the registered direction of S against B.
      stat    the row statistic of the gauge: `median` / `max` over the post-boot data-sender ticks (`infl=`, the top-level sum over paths; offbulk_b1.row_stat), `last` (default) the last tick (cumulative tokens)
      ran-via a registered witness the "ran" condition reads instead of the gauge's value: `charge-paths` (the retransmit path fired on the row; the margin half has no token and is reported unread)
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
        ran = re.search(r"ran\s+(.+?)\s+direction", head)
        dr = re.search(r"direction\s+(up|down|none)", head)
        on = re.search(r"(?:^|\s)on\s+([BPC](?:\s*,\s*[BPC])*)", head)
        bt = re.search(r"base-token\s+(\S+)", head)      # the token BASE (arm B) prints for the same quantity (`p0:infl=` for the in-flight count: main has no `ifd=`); read into the same law key, never assumed 0
        fx = re.findall(r"fixes\s+(\S+)", head)      # a member may fix several inputs: `fixes T-count fixes T-window` (a repeated name is an error, never silently one)
        if len(set(fx)) != len(fx):
            raise ValueError(f"batch member {name.strip()!r}: a `fixes` token is repeated: {fx}")
        arms_on = [x.strip() for x in on.group(1).split(",")] if on else None
        field = int(tok.group(2)) if tok.group(2) else None
        token = tok.group(1)
        key = token.replace("<i>", "").rstrip("=") + (f"[{field}]" if field else "")
        ro = {}
        for r in re.finditer(r"readouts\s+([A-Z])/(c\d+-\d+)((?:\s+(?:coded_share|inorder_delay)=(?:up|down|none))+)", head):
            ro[(r.group(1), r.group(2))] = {k: v for k, v in re.findall(r"(coded_share|inorder_delay)=(up|down|none)", r.group(3))}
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
        via = re.search(r"ran-via\s+(charge-paths)\b", head)      # the "ran" witness is another reading (member 1: the retransmit path fired), not the gauge's own value
        out.append({"name": name.strip(), "arms": arms_on, "conds": conds, "fixes": fx, "readouts": ro,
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
STAGE_OF_PLAN = {"ob" + s: s for s in "ARPMLEC"}
G_STAGES = ("G", "GZ")           # plan 41d's stage (hint=bulk): G = the CAND arm as registered (arm on for a default-off change), GZ = the arm off (default-off only)
G_PLAN = "obG"                   # the battery plan id of those stages: plan 41d's code and tables, but its own machine-table entry (`new`, the shipped default); the battery runs it as 41d after the table (ADR-0086, as plans 54 / 64 do)
MIN_STAGE_S = 1800               # plan 67's truncation rule: a stage with less than this before LD_HARD is not started
MIN_REPL_S = 900
SEAT_PIN = {"BASE": "LD_PIN_BASE", "MID": "LD_PIN_MID", "CAND": "LD_PIN_CAND", "BASET": "LD_PIN_BASET", "CANDT": "LD_PIN_CANDT"}


def reg_from_env():
    p = os.environ.get("LD_OB_REG")
    if not p or not os.path.exists(p):
        raise ValueError("LD_OB_REG (the registration file) is unset or missing")
    return parse_registration(open(p, encoding="utf-8").read())


def session_stages(reg):
    """{token: [stage letters / G stages in run order]}. Plain change: -1 = G + the core, -2 = the extensions. Default-off: -1 = both G stages, -2 = the core with three arms, -3 = the extensions.
    A session with no stage is absent."""
    core = [s for s in CORE]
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
        ss = reg["seat_strings"]
        twin = seat in TWIN_SEAT_OF
        d = ss.get(seat) or ss.get(TWIN_SEAT_OF.get(seat, seat)) or {"need": [], "forbid": []}
        need = ["RWM_STORE"] + list(d["need"]) + (["[ACCT-RX]"] if twin else [])
        forbid = list(d["forbid"]) + ([] if twin or not e_r2(reg) else ["[ACCT-RX]"])
        return [("need", x) for x in need] + [("forbid", x) for x in forbid]
    need = ["RWM_STORE"]
    arm_of = {"BASE": "B", "MID": "P", "CAND": "C", "BASET": "B", "CANDT": "C"}
    if os.environ.get("LD_OB_AA") == "1":      # the A/A runs the S build on EVERY seat: main and the S-1 build print no lfe / lfl, so every seat must hold every member's tokens
        arm_of = dict.fromkeys(arm_of, "C")
    for m in (reg.get("members") or [{"law": reg.get("law")}]):      # every member's gauge lands on main first (6): every seat prints every token, except a member that prints on some arms only (`on C`: the loss-feed member's tokens are absent on BASE and S-1)
        if m.get("law") and (not m.get("arms") or arm_of[seat] in m["arms"]):
            need.append(binary_string(m["law"]["token"]))
    return [("need", x) for x in need] + [(k, s) for sd, k, s in (reg.get("seat_strings") or []) if sd == seat]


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
        return [((WIRE_CELL if (s == "A" and wants_wire(reg)) else STAGE_CELLS[s][0]), "def", a, "42", 1) for a in stage_arms(reg, s)]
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
    return cell in cells and arm in slot_arms(reg, s)


def armspec_of(reg, plan, cell, arm):
    """`BYTES TIMEOUT HINT ENV...` of a battery slot (plan obA..obC); None for an unknown slot."""
    if not valid_slot(reg, plan, cell, arm):
        return None
    s = STAGE_OF_PLAN[plan]
    if s == "C":
        b, t, h, env = c_spec(arm)
        return b, t, h, list(env)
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
             "stage-hint", "stage-plan", "stage-dir", "session-seats", "order", "order-line", "slot", "slots", "seat-features")
    if cmd not in verbs:
        return None
    if cmd == "seams":
        print(" ".join(seams()))
        return 0
    if cmd == "min-stage":
        print(MIN_STAGE_S)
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
                rows = table_groups(stg, reg)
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
        print(({"BASE": reg["base_commit"], "MID": reg.get("mid_commit"), "CAND": reg["cand_commit"], "BASET": reg["base_commit"], "CANDT": reg["cand_commit"]}[a[0]] or "")[:8])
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
            print(REHEARSAL_S)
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
