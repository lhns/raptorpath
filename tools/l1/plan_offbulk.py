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

Arms: B = BASE (main at the merge base), C = CAND; with a default-off arm: B, Z (CAND, arm off) and G (CAND, arm on). 12 groups per cell (12 + 12), seeds 42 and 7; the confirmation run 43 and 8."""
import json
import os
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
N_GROUPS = 12
SEEDS = plan69.SEEDS                             # 42, 7
SEEDS_CONFIRM = ("43", "8")
E_RATE_MBIT, E_BYTES, E_TIMEOUT = "35", 262_500_000, 75       # block E's PM shape (plan51e.py), VM batch 1 R2
MAX_REPLACED = plan69.MAX_REPLACED
# section 7: seconds per piece
ROW_S = {"A": 80, "R": 30, "P": 75, "M": 80, "L": 75, "E": 65, "C": 80}
INSTALL_S, G_S, REPL_S = 260, 2930, 3000
CORE_WORST_S, HARD_OFFSET_S = 15000, int(4.5 * 3600)
CAP_S = 5 * 3600
T_S, D_S, REHEARSAL_S = 1200, 720, 4500
DEFAULT_OFF_EXTRA_S = 7070


def cand_arm(reg):
    """The arm the verdict reads: CAND = C (no default-off arm), else Z for the identity variant and G for the law variant."""
    if not reg.get("default_off"):
        return "C"
    return "Z" if reg["variant"] == "identity" else "G"


def arms(reg):
    return ("B", "Z", "G") if reg.get("default_off") else ("B", "C")


def seat_of(arm):
    return "BASE" if arm == "B" else "CAND"


def stage_arms(reg, stage):
    return arms(reg)


def stages_of(reg):
    """The stages the registration runs: the core and its extensions, in the form's order."""
    return list(CORE) + [s for s in EXT if s in set(reg.get("extensions") or ())]


def _rot(a, k):
    return plan69._rot(a, k)


def table(stage, reg, confirm=False):
    """[(cell, "def", arm, seed, rep)] in run order, plan69.table's rule with the stage set made data: group g = (seed SEEDS[g % 2], rep g // 2 + 1); each group runs every arm once per cell, the order
    rotated by (g + cell index). The confirmation run takes the same table on seeds 43 and 8 (the argmin pool alone: the caller names the stage)."""
    if stage not in STAGE_CELLS or stage == "C":
        raise NotImplementedError(f"stage {stage}: no table yet (C is CAND-only presets x nudges, T is the tunnel stage: VM wiring, a later step)")
    seeds = SEEDS_CONFIRM if confirm else SEEDS
    a = stage_arms(reg, stage)
    out = []
    for g in range(N_GROUPS):
        seed, rep = seeds[g % 2], g // 2 + 1
        for ci, cell in enumerate(STAGE_CELLS[stage]):
            for arm in _rot(a, g + ci):
                out.append((cell, "def", arm, seed, rep))
    return out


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
    if arm == "G":
        return [reg["default_off"]]
    return []


def armspec(reg, stage, cell, arm):
    """`BYTES TIMEOUT HINT ENV...`, None for an unknown slot (a cell the stage does not run, an arm the registration does not have)."""
    if stage not in STAGE_CELLS or cell not in STAGE_CELLS[stage] or arm not in arms(reg):
        return None
    b, t, h, env = cell_spec(stage)
    return b, t, h, list(env) + arm_env(reg, arm)


def witness_problems(stage, cell, arm, w, reg):
    """The row witnesses of 4.1 as [(void label, text)]. `w`: cod, rr_med, fill_coded (BASE's repair was sent and used: BASE only, CAND's repair is an outcome), law (the gauge reading), wr_cli / wr_srv
    (window_reliable: true), pace_ok (the pacer echo with the stage's token), delta_echo."""
    out = []
    if arm == "B":
        if not (w.get("cod") or 0) > 0 or not (w.get("rr_med") or 0) > 0:
            out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime"))
        if not (w.get("fill_coded") or 0) > 0:
            out.append(("VOID-NOREPAIR-RX", "BASE's repair was not used at the receiver (rule 6)"))
    law = reg.get("law")
    if law:
        import offbulk_gauge as og
        if not og.ran(w.get("law"), law.get("ran", "present")):
            out.append(("VOID-INERT", "the law gauge did not run"))
    if STAGE_RHO1[stage] and not (w.get("wr_cli") and w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable missing"))
    if not STAGE_RHO1[stage] and (w.get("wr_cli") or w.get("wr_srv")):
        out.append(("VOID-RHO", "window_reliable present on an evicting stage"))
    if stage in STAGE_PACE and not w.get("pace_ok"):
        out.append(("VOID-WITNESS", "pacer echo"))
    if stage in STAGE_DELTA and w.get("delta_echo") != STAGE_DELTA[stage]:
        out.append(("VOID-WITNESS", "RWM_DELTA echo"))
    return out


# ---- budget (section 7) ------------------------------------------------------------------------------------------------------------------------
def rows_per_stage(reg, stage):
    return N_GROUPS * len(STAGE_CELLS[stage]) * len(arms(reg))


def budget(reg, stages=None):
    """-> dict(typical, worst, hard_offset, sessions [(label, worst_s, hard_offset_s)], over_cap). Section 7: the core session is G + the core stages (typical 11 470 s, registered worst 15 000 s,
    LD_HARD = launch + 4.5 h); the extensions run in a second session, a confirmation run in a further one; a default-off change takes two sessions."""
    stages = stages or stages_of(reg)
    core = [s for s in stages if s in CORE]
    ext = [s for s in stages if s in EXT]
    n_arms = len(arms(reg))

    def stage_s(s):
        return N_GROUPS * len(STAGE_CELLS[s]) * n_arms * ROW_S[s]
    out = {"hard_offset": HARD_OFFSET_S, "sessions": []}
    if reg.get("default_off"):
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
        ext_rows.append(("C", 36 * ROW_S["C"] * len(STAGE_CELLS["C"])))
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
    m = re.search(r"BASE:\s*main\s+([0-9a-f]{40})", bm)
    n = re.search(r"CAND:\s*([0-9a-f]{40})", bm)
    e = re.search(r"engine tree:\s*([0-9a-f]{64}|\S+)", bm)
    if not m or not n:
        raise ValueError("BASE and CAND need 40-hex commits")
    reg["base_commit"], reg["cand_commit"], reg["engine_tree"] = m.group(1), n.group(1), (e.group(1) if e else None)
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
    reg["bounds"] = [] if body.lower() in ("", "none", "-") else [((x.partition("=")[0].strip()), (x.partition("=")[2].strip() or None)) for x in body.split(",") if x.strip() and x.strip() != "BIND-UNREAD"]
    stg = b.get("stages", "")
    ext = re.search(r"extensions\s+([A-Z](?:\s*,\s*[A-Z])*)", stg)
    reg["extensions"] = [x.strip() for x in ext.group(1).split(",")] if ext else []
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
    reg["base_arm"], reg["cand_arm"] = "B", cand_arm(reg)
    return reg


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[0]
    reg = parse_registration(open(argv[1], encoding="utf-8").read())
    a = argv[2:]
    if cmd == "parse":
        print(json.dumps({k: (v if not isinstance(v, dict) else {str(kk): vv for kk, vv in v.items()}) for k, v in reg.items()}, sort_keys=True, indent=1))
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
