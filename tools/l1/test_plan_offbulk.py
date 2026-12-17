#!/usr/bin/env python3
"""plan_offbulk.py (guard-offbulk.md sections 2, 6, 7, 9.1, 10.1): the registration block parser, the stage / arm tables (12 + 12 per cell, rotated interleave, seeds), the cell specs, the row witnesses
and the budget arithmetic of section 7. The tables reuse plan69's rotation, so the same machinery is pinned against plan69.table."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:500]) if not ok else ""))
    if not ok:
        fails += 1


BASE, CAND = "a" * 40, "b" * 40
BLOCK = f"""# Some registration

Prose that is not the block.

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: inflight-fix 8082d61a; fixes: model-fix-inflight-count; ledger rows: E15,K04,K05; default-off arm: no
- BASE: main {BASE} (merge base); CAND: {CAND}; engine tree: {"c" * 64}
- Changed law: raptorpath/src/scheduler/path.rs::charge_in_flight; formula in the paper at fec-arq-model.md section 6.2 (formula-first)
- Law gauge: token ifd= (post-bound value, on main since 1234abcd); "ran" condition > 0 on each arm;
  direction CAND vs BASE up (identity: none); BASE reading if the law is new -
- Bounds in the closure: K04.spare=spb=, K05.cold_r=BIND-UNREAD
- Stages: core A, R, P, M; extensions E, C
- Headroom (rule 16): c2 A 76 of 89 Mbit/s
- Trade clauses: A/c2-100/cpu_cli/GB <= 1.25 S2 arm vmb1/sa | M/c2-100/cpu_srv/GB <= 1.30 M arm
- Decision readouts: A/c2-100 coded_share=up inorder_delay=down; R/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A c8 (E06), L (rate-defect-loss-feed-low-rate); fixes an owed input? T-count
- Budget: worst case 15000 s; sessions 2
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141

## Next heading
- Variant: ignored
"""
reg = po.parse_registration(BLOCK)
check("the block parses: variant, change, fixes, ledger rows, no default-off arm", reg["variant"] == "law" and reg["fixes"] == "model-fix-inflight-count" and reg["ledger_rows"] == ["E15", "K04", "K05"] and reg["default_off"] is None, reg)
check("commits and engine tree", reg["base_commit"] == BASE and reg["cand_commit"] == CAND and reg["engine_tree"] == "c" * 64)
check("the law gauge: token, ran condition (continuation line joined), direction, BASE reading `-` is None", reg["law"] == {"token": "ifd=", "ran": "> 0", "direction": "up", "base_reading": None}, reg["law"])
check("bounds with and without a gauge", reg["bounds"] == [("K04.spare", "spb="), ("K05.cold_r", "BIND-UNREAD")] or reg["bounds"] == [("K04.spare", "spb=")], reg["bounds"])
check("extensions and the stages the registration runs", reg["extensions"] == ["E", "C"] and po.stages_of(reg) == ["A", "R", "P", "M", "E", "C"])
check("trade clauses: stage, cell, clause, band, source (two, `|` separated)", reg["trade"] == [("A", "c2-100", "cpu_cli/GB", 1.25, "S2 arm vmb1/sa"), ("M", "c2-100", "cpu_srv/GB", 1.30, "M arm")], reg["trade"])
check("decision readouts per stage-cell", reg["readouts"] == {("A", "c2-100"): {"coded_share": "up", "inorder_delay": "down"}, ("R", "c2-100"): {"coded_share": "none", "inorder_delay": "none"}}, reg["readouts"])
check("fixes an owed input", reg["fixes_input"] == "T-count" and po.parse_registration(BLOCK.replace("fixes an owed input? T-count", "fixes an owed input? no"))["fixes_input"] is None)
check("arms: B against C for a plain change", reg["base_arm"] == "B" and reg["cand_arm"] == "C" and po.arms(reg) == ("B", "C"))
d = po.parse_registration(BLOCK.replace("default-off arm: no", "default-off arm: RWM_X=1"))
check("a default-off arm: B, Z, G; the identity verdict reads Z, the law reads G", po.arms(d) == ("B", "Z", "G") and d["cand_arm"] == "G" and po.parse_registration(BLOCK.replace("default-off arm: no", "default-off arm: RWM_X=1").replace("Variant: law", "Variant: identity"))["cand_arm"] == "Z")
idn = po.parse_registration(BLOCK.replace("Variant: law", "Variant: identity").replace("token ifd=", "token none"))
check("an identity change without a gauge has law None", idn["law"] is None and idn["variant"] == "identity")
for bad, why in ((BLOCK.replace("Variant: law", "Variant: maybe"), "variant"), (BLOCK.replace(BASE, "abc"), "BASE commit"), ("# no block\n", "no block"), (BLOCK.replace("offbulk-v2)", "offbulk-v1)"), "form"),
                 (BLOCK.replace("A/c2-100/cpu_cli/GB <= 1.25", "cpu_cli is allowed to rise"), "trade syntax")):
    try:
        po.parse_registration(bad)
        check("refused: " + why, False)
    except ValueError:
        check("refused: " + why, True)

# ---- the tables --------------------------------------------------------------------------------------------------------------------------------
for stage, n in (("A", 48), ("R", 24), ("P", 24), ("M", 24), ("L", 24), ("E", 24)):
    check(f"stage {stage}: {n} rows = 12 + 12 per cell", len(po.table(stage, reg)) == n, len(po.table(stage, reg)))
t = po.table("A", reg)
check("every cell has 12 rows per arm, seeds 42 and 7 alternate by group, rep = g // 2 + 1", all(sum(1 for r in t if r[0] == c and r[2] == a) == 12 for c in po.STAGE_CELLS["A"] for a in ("B", "C")) and {r[3] for r in t} == {"42", "7"} and max(r[4] for r in t) == 6)
check("the rotation is plan69's: each arm holds each position in the group about equally, and the two cells are offset", all(sum(1 for i in range(0, len(t), 4) if t[i][2] == a) == 6 for a in ("B", "C")) and t[0][2] != t[2][2])
t3 = po.table("A", d)
check("three arms: 72 rows, each arm 12 per cell, each position held 4 times per cell", len(t3) == 72 and all(sum(1 for r in t3 if r[0] == "c2-100" and r[2] == a) == 12 for a in ("B", "Z", "G")))
tc = po.table("R", reg, confirm=True)
check("the confirmation run takes seeds 43 and 8", {r[3] for r in tc} == {"43", "8"} and len(tc) == 24)
for s in ("C", "T"):
    try:
        po.table(s, reg)
        check(f"stage {s}: no table yet (VM wiring is a later step)", False)
    except NotImplementedError:
        check(f"stage {s}: no table yet (VM wiring is a later step)", True)
tr = po.table("R", reg)
check("the rotation is plan69's: group g runs the arms rotated by g (one cell), so the order alternates B C / C B", [r[2] for r in tr[:8]] == ["B", "C", "C", "B", "B", "C", "C", "B"] and po._rot(("B", "C"), 3) == plan69._rot(("B", "C"), 3))

# ---- the cell specs and arm specs -----------------------------------------------------------------------------------------------------------------
check("A: 600 MB, 200 s, Auto, no env", po.armspec(reg, "A", "c2-100", "B") == (600_000_000, 200, "auto", []))
check("A c8 exists, R has no c8", po.armspec(reg, "A", "c8-100", "C") is not None and po.armspec(reg, "R", "c8-100", "C") is None)
check("R: 100 MB, 150 s, Realtime", po.armspec(reg, "R", "c2-100", "C") == (100_000_000, 150, "realtime", []))
check("P: plan 68's PC cell, 70 Mbit/s pacer, Auto", po.armspec(reg, "P", "c2-100", "B")[2:] == ("auto", ["RWM_PERF_RATE_MBIT=70"]), po.armspec(reg, "P", "c2-100", "B"))
lp = po.armspec(reg, "L", "c2-100", "B")
check("L: plan 68's LR cell, Realtime, rho = 1 and the low-rate pacer", lp[2] == "realtime" and "RWM_C_RELIABLE=1" in lp[3] and any(x.startswith("RWM_PERF_RATE_MBIT=") for x in lp[3]), lp)
check("M: the Auto carrier at RWM_DELTA=0.05 (beta = 0.5), 600 MB", po.armspec(reg, "M", "c2-100", "B") == (600_000_000, 200, "auto", ["RWM_DELTA=0.05"]))
e = po.armspec(reg, "E", "c2-100", "B")
check("E: Realtime, evicting (RWM_C_RELIABLE=0), 35 Mbit/s", e[2] == "realtime" and "RWM_C_RELIABLE=0" in e[3] and "RWM_PERF_RATE_MBIT=35" in e[3], e)
check("the default-off arm's env rides on G only", po.armspec(d, "A", "c2-100", "G")[3] == ["RWM_X=1"] and po.armspec(d, "A", "c2-100", "Z")[3] == [] and po.armspec(d, "A", "c2-100", "B")[3] == [])
check("an unknown arm or cell reads None; seats: B is BASE, every other arm CAND", po.armspec(reg, "A", "c2-100", "G") is None and po.seat_of("B") == "BASE" and po.seat_of("Z") == "CAND" and po.seat_of("G") == "CAND")

# ---- the row witnesses (4.1) -----------------------------------------------------------------------------------------------------------------------
ok_w = {"cod": 5, "rr_med": 0.2, "fill_coded": 100, "law": 3, "wr_cli": True, "wr_srv": True, "pace_ok": True, "delta_echo": "0.05"}
wp = lambda stage, arm, **kw: [lab for lab, _ in po.witness_problems(stage, "c2-100", arm, dict(ok_w, **kw), reg, "legacy")]      # noqa: E731      (the machine is explicit: no default; test_offbulk_machine.py covers `new`)
check("a good BASE row at M has no void", wp("M", "B") == [])
check("VOID-NOREPAIR on BASE only: cod 0 voids B, never C (CAND's repair is an outcome)", wp("A", "B", cod=0) == ["VOID-NOREPAIR"] and wp("A", "C", cod=0, rr_med=0, fill_coded=0) == [])
check("VOID-NOREPAIR-RX on BASE only (rule 6: the receiver used it)", wp("A", "B", fill_coded=0) == ["VOID-NOREPAIR-RX"] and wp("A", "C", fill_coded=0) == [])
check("VOID-INERT is symmetric: the gauge must run on both arms", wp("A", "B", law=0) == ["VOID-INERT"] and wp("A", "C", law=None) == ["VOID-INERT"])
check("VOID-RHO: window_reliable on both ends on A R P M L; absent on E", wp("R", "B", wr_cli=False) == ["VOID-RHO"] and wp("E", "B", wr_cli=True) == ["VOID-RHO"] and wp("E", "B", wr_cli=False, wr_srv=False) == [])
check("VOID-WITNESS: the pacer echo on P L E, the RWM_DELTA echo on M", wp("P", "B", pace_ok=False) == ["VOID-WITNESS"] and wp("L", "B", pace_ok=False) == ["VOID-WITNESS"] and wp("M", "B", delta_echo="unset") == ["VOID-WITNESS"] and wp("A", "B", pace_ok=False, delta_echo="x") == [])
check("the witnesses apply on every off-Bulk stage (plan 69 registered VOID-INERT for G1 and A only)", all("VOID-INERT" in wp(s, "B", law=0) for s in "ARPMLE"))

# ---- the budget (section 7) ---------------------------------------------------------------------------------------------------------------------
b = po.budget({"variant": "law", "default_off": None, "extensions": []})
check("core typical 11 470 s = 260 + 2 930 + 3 840 + 720 + 1 800 + 1 920; worst case 15 000 s; LD_HARD = launch + 4.5 h, under the 5 h cap", b["typical"] == 11470 and b["worst"] == 15000 and b["hard_offset"] == 16200 and not b["over_cap"], b)
b = po.budget({"variant": "law", "default_off": None, "extensions": ["L", "E", "C", "T"]})
check("extensions run in their own session: L 1 800, E 1 560, C 2 880 per cell, T 1 200, plus installs", len(b["sessions"]) == 2 and b["sessions"][1][1] == 260 + 1800 + 1560 + 2880 + 1200, b["sessions"])
b = po.budget({"variant": "identity", "default_off": "RWM_X=1", "extensions": []})
check("a default-off change takes two sessions: about 7 300 s and about 15 100 s worst case", len(b["sessions"]) == 2 and abs(b["sessions"][0][1] - 7320) <= 40 and abs(b["sessions"][1][1] - 15080) <= 40 and b["sessions"][0][2] == 3 * 3600 and not b["over_cap"], b["sessions"])
check("rows per stage: A 48 (24 per arm pair), with three arms 72", po.rows_per_stage(reg, "A") == 48 and po.rows_per_stage(d, "A") == 72)
out = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "count", os.path.join(HERE, "fixtures", "offbulk", "no.md"), "A"], capture_output=True, text=True)
check("the CLI refuses a missing registration instead of running on defaults", out.returncode != 0)

# ---- the randomised-order option (`order: randomised <seed>`): arm order of each (stage, group, cell) block and the binary slot of each (stage, group) from the seed ------------------------------
import random as _random  # noqa: E402
import tempfile  # noqa: E402
BLOCK_RND = BLOCK.replace("- Budget:", "- order: randomised 4242\n- Budget:")
rnd = po.parse_registration(BLOCK_RND)
check("the option parses; a registration without it keeps order_seed None", rnd["order_seed"] == 4242 and reg["order_seed"] is None)
check("option absent: the cyclic rotation and five-column rows, byte for byte (the frozen hashes are test_plan_stack's)", [r[2] for r in po.table("R", reg)[:8]] == ["B", "C", "C", "B", "B", "C", "C", "B"] and all(len(r) == 5 for r in po.table("A", reg)))
tg = po.table_groups("A", rnd)
t0 = po.table("A", rnd)
check("option on: table() is table_groups() without the group column; the same slots (cell, arm, seed, rep) as the cyclic table",
      [r[:5] for r in tg] == t0 and {(r[0], r[2], r[3], r[4]) for r in t0} == {(r[0], r[2], r[3], r[4]) for r in po.table("A", reg)} and all(len(r) == 6 for r in tg))
want = []
for g in range(po.N_GROUPS):
    for cell in po.STAGE_CELLS["A"]:
        a_ = list(po.arms(rnd))
        _random.Random(f"ob-order:4242:A:{g}:{cell}").shuffle(a_)
        want += [(cell, "def", x, ("42", "7")[g % 2], g // 2 + 1, g) for x in a_]
check("order of block (stage, g, cell) = random.Random('ob-order:<seed>:<stage>:<g>:<cell>').shuffle(arms); deterministic", tg == want and po.table_groups("A", rnd) == tg)
check("every block holds each arm once; a different seed gives a different table", all(sorted(r[2] for r in tg[i:i + 2]) == ["B", "C"] for i in range(0, len(tg), 2)) and po.table("A", dict(rnd, order_seed=1)) != t0)
sm = po.slot_map(rnd, "A", 3)
check("slots: per (stage, group) a bijection of the arms onto 0..n-1, from 'ob-slot:<seed>:<stage>:<g>'; deterministic and group-dependent",
      sorted(sm.values()) == [0, 1] and sm == po.slot_map(rnd, "A", 3) and len({tuple(sorted(po.slot_map(rnd, "A", g).items())) for g in range(po.N_GROUPS)}) == 2)
sm3 = po.slot_map(dict(rnd, default_off="RWM_X=1"), "A", 5)
check("three arms: a bijection onto 0..2", sorted(sm3.values()) == [0, 1, 2] and set(sm3) == {"B", "Z", "G"})


def CLI(*a, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("LD_")}
    e.update(env)
    return subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "plan_offbulk.py")] + list(a), capture_output=True, text=True, cwd=HERE, env=e)


with tempfile.TemporaryDirectory() as td:
    pr, pc = os.path.join(td, "rnd.md"), os.path.join(td, "cyc.md")
    open(pr, "w", newline="\n").write(BLOCK_RND)
    open(pc, "w", newline="\n").write(BLOCK)
    pl = CLI("plan", "obA", LD_OB_REG=pr)
    lines = pl.stdout.splitlines()
    check("CLI: with the option `plan` prints six columns (the group last); `slot` and `slots` print the slot of an arm / of every arm; `order` prints the seed",
          pl.returncode == 0 and len(lines) == 48 and all(len(x.split()) == 6 for x in lines) and CLI("slot", "obA", "3", "B", LD_OB_REG=pr).stdout.strip() == str(sm["B"])
          and CLI("slots", "obA", "3", LD_OB_REG=pr).stdout.split() == [x for a in po.arms(rnd) for x in (a, str(sm[a]))] and CLI("order", LD_OB_REG=pr).stdout.strip() == "4242", (pl.stderr[-300:], lines[:2]))
    smk = CLI("plan", "obA", "smoke", LD_OB_REG=pr).stdout.splitlines()
    check("CLI: the smoke table carries group 0 too (the rehearsal exercises the slot install)", len(smk) == 2 and all(x.split()[-1] == "0" for x in smk), smk)
    cy = CLI("plan", "obA", LD_OB_REG=pc)
    check("CLI: without the option `plan` is the five-column cyclic table, `order` prints nothing, `slot` is refused", cy.returncode == 0 and all(len(x.split()) == 5 for x in cy.stdout.splitlines())
          and CLI("order", LD_OB_REG=pc).stdout.strip() == "" and CLI("slot", "obA", "3", "B", LD_OB_REG=pc).returncode != 0)
# ---- a confirmation run (offbulk-c) with a randomised order: `plan` and `count` agree, on seeds 43 and 8 and the narrowed cell and arms ----
import subprocess as _sp
_reg = os.path.join(HERE, "fixtures", "offbulk", "fix_stack_1_reg.md")
_env = dict(os.environ, LD_OB_REG=_reg, LD_OB="1", LD_OB_CONFIRM="1", LD_OB_CONFIRM_STAGE="a", LD_OB_CONFIRM_CELL="c2-100", LD_OB_CONFIRM_ARMS="B,C")
_plan = _sp.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "plan", "obA"], capture_output=True, text=True, env=_env, cwd=HERE).stdout.split("\n")
_plan = [x.split() for x in _plan if x.strip()]
_cnt = _sp.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "count", "obA"], capture_output=True, text=True, env=_env, cwd=HERE).stdout.strip()
check("offbulk-c with a randomised order: `plan` prints the confirmation's rows (as many as `count`, seeds 43 and 8, the one cell, arms B and C)",
      len(_plan) == int(_cnt) == 24 and {r[3] for r in _plan} == {"43", "8"} and {r[0] for r in _plan} == {"c2-100"} and {r[2] for r in _plan} == {"B", "C"}, (len(_plan), _cnt, _plan[:2]))

# ---- the untangle identity registration (docs/derivations/reg-untangle-identity.md): stage BL, the BL machine's reported pool at R's cell ----------------------------------------------------------
_doc = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-untangle-identity.md")
_fx = os.path.join(HERE, "fixtures", "offbulk", "untangle_reg.md")
_ud = po.parse_registration(open(_fx, encoding="utf-8").read())      # the tests read the fixture (the freeze fills the doc's pins; the fixture keeps the draft's)
_pins = ("base_commit", "cand_commit", "mid_commit", "engine_tree")
check("the stub fixture is the registered block of reg-untangle-identity.md (it parses to the same registration, the pins aside: the freeze fills them)",
      {k: v for k, v in po.parse_registration(open(_doc, encoding="utf-8").read()).items() if k not in _pins} == {k: v for k, v in _ud.items() if k not in _pins})
check("untangle: identity variant, BASE = main f22abdf1, CAND pinned at freeze, CPU clauses one-sided, registration stage BL, session 1 = G A R P M BL (5 replacements, hard 4.75 h), seat strings for the removed [GATES] literals",
      _ud["variant"] == "identity" and _ud["base_commit"] == "f22abdf1592564dc10f93c2621c2316b358ad62e" and _ud["cand_commit"] is None and _ud["one_sided"] == ["cpu_cli/GB", "cpu_srv/GB"] and _ud["extra_stages"] == ["BL"] and _ud["stage_arms"] == {}
      and _ud["sessions"] == {"offbulk-1": ["G", "A", "R", "P", "M", "BL"]} and _ud["session_repl"] == {"offbulk-1": 5} and _ud["session_hard_h"] == {"offbulk-1": 4.75} and po.arms(_ud) == ("B", "C")
      and ("BASE", "need", "RWM_COPA_FEED=") in [tuple(x) for x in _ud["seat_strings"]] and ("CAND", "forbid", "RWM_THREE_TERM=") in [tuple(x) for x in _ud["seat_strings"]] and ("CAND", "need", "RWM_STORE_PATH_POOL=") in [tuple(x) for x in _ud["seat_strings"]], _ud["seat_strings"])
_bl = {a: po.armspec(_ud, "BL", po.C2, a) for a in ("B", "C")}
_r = {a: po.armspec(_ud, "R", po.C2, a) for a in ("B", "C")}
check("BL is R's spec on the same cell (c2, Realtime, 100 MB, 150 s) with RWM_QUIC_CC=bbr RWM_HOFF_GATE=0 on BOTH arms; R itself carries neither",
      all(_bl[a][:3] == _r[a][:3] and _bl[a][3] == ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"] and _r[a][3] == [] for a in ("B", "C")) and po.armspec(_ud, "BL", po.C8, "C") is None and po.armspec(_ud, "BL", po.C2, "P") is None, (_bl, _r))
check("BL's table is R's rows (c2, B and C, 12 + 12, seeds 42 and 7) in a randomised order of its own; 24 rows of 30 s; its plan token is obBL and it runs the BASE and CAND seats",
      len(po.table("BL", _ud)) == len(po.table("R", _ud)) == 24 and {r[2] for r in po.table("BL", _ud)} == {"B", "C"} and po.STAGE_OF_PLAN["obBL"] == "BL" and po.plan_of_stage("BL") == "obBL" and po.ROW_S["BL"] == 30
      and po.seats_of_stage("BL", _ud) == ("BASE", "CAND") and po.table("BL", _ud) != po.table("R", _ud), po.table("BL", _ud)[:4])
_bu = po.budget(_ud)
check("the budget keeps the session under its hard offset: 15 190 s worst case (260 installs + G 2 930 + A 3 840 + R 720 + P 1 800 + M 1 920 + BL 720 + 5 x 600 replacements) against launch + 4.75 h = 17 100 s, inside the 5 h cap",
      _bu["worst"] == 15190 and _bu["sessions"][0][2] == 17100 and _bu["worst"] <= 17100 <= po.CAP_S and not _bu["over_cap"] and po.stages_of(_ud) == ["A", "R", "P", "M", "BL"] and po.session_stages(_ud) == {"offbulk-1": ["G", "A", "R", "P", "M", "BL"]}, _bu)
check("stage BL's start threshold is the form's flat 1 800 s (720 s of rows + 600 s is below it)", po.min_stage_s(_ud, "BL") == 1800)


def _blw(**kw):      # a BL row's witnesses: BASE repair sent and used on a gate-off row, the gate echoed off, the client echo present
    w = {"cod": 9, "rr_med": 0.2, "fill_coded": 5, "wr_cli": True, "wr_srv": True, "gates": ["off"], "bl_echo": True, "law": None}
    w.update(kw)
    return w


_ok = po.witness_problems("BL", po.C2, "B", _blw(), _ud, "new", _bl["B"][3])
check("BL witnesses: gate=off and the client echo hold -> no void; a row without [HOFF] gate=off (gate on, or no [HOFF]) or without the `quinn congestion controller: BBR (RWM_QUIC_CC=bbr` echo is a VOID-WITNESS",
      _ok == [] and [x[0] for x in po.witness_problems("BL", po.C2, "C", _blw(gates=["on"]), _ud, "new", _bl["C"][3])] == ["VOID-WITNESS"] and [x[0] for x in po.witness_problems("BL", po.C2, "C", _blw(gates=[]), _ud, "new", _bl["C"][3])] == ["VOID-WITNESS"]
      and [x[0] for x in po.witness_problems("BL", po.C2, "B", _blw(bl_echo=False), _ud, "new", _bl["B"][3])] == ["VOID-WITNESS"] and po.witness_problems("R", po.C2, "C", _blw(gates=["on"], bl_echo=False), _ud, "new", []) == [], _ok)
check("BL's BASE repair witness is the gate-off one (rr_med > 0 is read, as on every gate-off row), and stage R never reads the BL echo", [x[0] for x in po.witness_problems("BL", po.C2, "B", _blw(rr_med=0), _ud, "new", _bl["B"][3])] == ["VOID-NOREPAIR"])
_pb = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget", _fx], capture_output=True, text=True)
_pa = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "armspec", "obBL", po.C2, "B"], capture_output=True, text=True, env=dict(os.environ, LD_OB_REG=_fx))
check("the CLI verbs read it: `budget <reg>` prints the worst case and `armspec obBL c2-100 B` the BL pair", _pb.returncode == 0 and '"worst": 15190' in _pb.stdout and _pa.stdout.split() == ["100000000", "150", "realtime", "RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"], (_pb.stderr[-200:], _pa.stdout))

# ---- the flags-gone identity registration (docs/derivations/reg-flags-gone-identity.md): core A R P M, no BL stage ----------------------------------------------------------------------------
_fgd = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-flags-gone-identity.md"), encoding="utf-8").read()
_fgx = open(os.path.join(HERE, "fixtures", "offbulk", "flags_gone_reg.md"), encoding="utf-8").read()
_fg = po.parse_registration(_fgx)
check("the flags-gone fixture is the registered block of reg-flags-gone-identity.md", _fgx.strip() == ("## Off-Bulk guard (form:" + _fgd.split("## Off-Bulk guard (form:", 1)[1]).strip())
check("flags-gone: identity variant, CPU clauses one-sided, NO BL stage (no registration stage, none in the session), session 1 = G A R P M (5 replacements, hard 4.5 h), seats main and flags-main, the removed [GATES] literals as seat strings",
      _fg["variant"] == "identity" and _fg["base_commit"] == "2137c9c381fe4828a617c353cb67e0f50d7399e7" and _fg["cand_commit"] == "505b46c0ddb0f674bddb38392de3bae18c0ab9bc" and _fg["one_sided"] == ["cpu_cli/GB", "cpu_srv/GB"]
      and _fg["extra_stages"] == [] and po.stages_of(_fg) == ["A", "R", "P", "M"] and po.session_stages(_fg) == {"offbulk-1": ["G", "A", "R", "P", "M"]} and _fg["session_repl"] == {"offbulk-1": 5} and _fg["session_hard_h"] == {"offbulk-1": 4.5}
      and po.arms(_fg) == ("B", "C") and ("BASE", "need", "RWM_HOFF_GATE=") in [tuple(x) for x in _fg["seat_strings"]] and ("CAND", "forbid", "RWM_HOFF_GATE=") in [tuple(x) for x in _fg["seat_strings"]]
      and ("CAND", "forbid", "RWM_EMIT_BATCH=") in [tuple(x) for x in _fg["seat_strings"]], _fg["seat_strings"])
_fb = po.budget(_fg)
check("flags-gone budget: 14 470 s worst case (260 installs + G 2 930 + A 3 840 + R 720 + P 1 800 + M 1 920 + 5 x 600 replacements) inside launch + 4.5 h = 16 200 s, under the 5 h cap",
      _fb["worst"] == 14470 and _fb["sessions"][0][2] == 16200 and _fb["worst"] <= 16200 <= po.CAP_S and not _fb["over_cap"], _fb)
check("flags-gone: no row of the registration carries RWM_QUIC_CC or RWM_HOFF_GATE in its arm env (the BL pair is gone with the machine)", not any(("RWM_QUIC_CC" in e or "RWM_HOFF_GATE" in e) for st in ("A", "R", "P", "M") for c in (po.C2, po.C8) for a in ("B", "C") for sp in [po.armspec(_fg, st, c, a)] if sp for e in sp[3]))

print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
