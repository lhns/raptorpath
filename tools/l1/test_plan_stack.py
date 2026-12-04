#!/usr/bin/env python3
"""Plan stack (plan_stack.py): tables and row counts, arms and their env, seats and strings, pins, the budget arithmetic (a pure function; each session's worst case under LD_HARD and the 5 h cap; every stage starts after the
previous worst case), the replacement rule, the CLI. The envelope (loopdiag_stack.sh) is exercised by test_stubrun.py's stack cases."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_STACK_GROUPS", "LD_TEST_SEAMS"):      # a stub run exports the fast-mode seam: these tests pin the registered design
    os.environ.pop(_k, None)
import plan_stack as ps  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("LD_")}
    e.update(env or {})
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "plan_stack.py")] + list(a), capture_output=True, text=True, cwd=HERE, env=e)
    return r.returncode, r.stdout.strip()


# ── tables ──
counts = {s: ps.count_rows("st" + s) for s in ps.STAGES}
check("row counts G 240, C 48, A 84 (c8 carries B2: +12), R 48 (R4: +12), P 48, M 36, L 24, DB 36, DR 36", counts == {"G": 240, "C": 48, "A": 84, "R": 48, "P": 48, "M": 36, "L": 24, "DB": 36, "DR": 36}, counts)
check("every table slot is unique and each (cell, arm) has 12 rows (6 per seed)", all(len(ps.expect_slots("st" + s)) == counts[s] and all(sum(1 for r in ps.plan("st" + s) if r[0] == c and r[2] == a) == 12 for c in ps.STAGE_CELLS[s] for a in ps.cell_arms(s, c)) for s in ps.STAGES)
      and not any(r[0] == "c2-100" and r[2] == "B2" for r in ps.plan("stA")) and sum(1 for r in ps.plan("stA") if r[2] == "B2") == 12 and ps.cell_arms("A", "c2-100") == ("B", "Z", "S") and ps.cell_arms("A", "c8-100") == ("B", "B2", "Z", "S")
      and sum(1 for r in ps.plan("stR") if r[2] == "R4") == 12 and ps.STAGE_ARMS["R"] == ("B", "Z", "S", "R4"))
check("seeds 42 and 7, six reps each", {(r[3], r[4]) for r in ps.plan("stA")} == {(sd, rp) for sd in ("42", "7") for rp in range(1, 7)})
# Randomised order and binary slots (the Williams rotation is gone): block (stage, group g, cell) shuffles the cell's arm tuple, each (stage, group) maps its arms onto fresh neutral slots
import random  # noqa: E402


def blocks(stage):
    """-> {cell: [arm order of each block]} from the stage's table; a block is the run of one group's rows in one cell."""
    out = {}
    for r in ps.table_groups(stage):
        out.setdefault((r[0], r[5]), []).append(r[2])
    res = {}
    for (cell, g), arms in sorted(out.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        res.setdefault(cell, []).append(arms)
    return res


check("ORDER_SEED is registered as 7071", ps.ORDER_SEED == 7071)
check("the Williams construction is gone", not hasattr(ps, "williams"))
want = []
for g in range(ps.N_GROUPS):
    for cell in ps.STAGE_CELLS["A"]:
        a_ = list(ps.cell_arms("A", cell))
        random.Random(f"stack-order:7071:A:{g}:{cell}").shuffle(a_)
        want += [(cell, "def", x, ps.SEEDS[g % 2], g // 2 + 1, g) for x in a_]
check("order of block (stage, g, cell) = random.Random('stack-order:7071:<stage>:<g>:<cell>').shuffle(copy of the cell's arm tuple); table() is table_groups() without the group",
      ps.table_groups("A") == want and [r[:5] for r in want] == ps.table("A") and ps.STAGE_ARMS["A"] == ("B", "B2", "Z", "S"))
check("the order is deterministic (two calls agree; a fresh interpreter agrees: the string seed is hashed, not Python's hash())", ps.table("G") == ps.table("G") and cli("plan", "stG")[1].splitlines()[:3] == [" ".join(str(x) for x in r) for r in ps.table_groups("G")[:3]])
for st in ps.STAGES:
    bl = blocks(st)
    check("stage %s: every block holds every arm of its cell exactly once, in 12 groups per cell" % st, all(len(v) == 12 and all(sorted(b) == sorted(ps.cell_arms(st, c)) for b in v) for c, v in bl.items()))
    seen = {}
    for g in range(ps.N_GROUPS):
        sm = ps.slot_map(st, g)
        seen[g] = sm
        assert sorted(sm.values()) == list(range(len(ps.STAGE_ARMS[st]))) and set(sm) == set(ps.STAGE_ARMS[st])
    check("stage %s: the slots of each group are a bijection of the stage's arms onto 0..n-1 (fresh copy per arm); deterministic; they differ across groups" % st,
          all(sorted(m.values()) == list(range(len(ps.STAGE_ARMS[st]))) for m in seen.values()) and seen == {g: ps.slot_map(st, g) for g in range(ps.N_GROUPS)} and len({tuple(sorted(m.items())) for m in seen.values()}) > 1)
perm = list(range(5))
random.Random("stack-slot:7071:G:3").shuffle(perm)
check("slot key: j = the arm's index in random.Random('stack-slot:7071:<stage>:<g>').shuffle(range(n))", ps.slot_map("G", 3) == {a: perm.index(i) for i, a in enumerate(ps.STAGE_ARMS["G"])})
check("CLI: plan prints six columns (the group last), slot and slots read the same map; the smoke table is group 0", cli("plan", "stA")[1].splitlines()[0].split()[-1] == "0" and len(cli("plan", "stA")[1].splitlines()) == 84
      and all(len(x.split()) == 6 for x in cli("plan", "stA")[1].splitlines()) and cli("slot", "stG", "3", "S")[1] == str(ps.slot_map("G", 3)["S"])
      and cli("slots", "stG", "3")[1].splitlines() == ["%s %d" % (a, ps.slot_map("G", 3)[a]) for a in ps.STAGE_ARMS["G"]] and cli("slot", "stA", "0", "F1")[0] == 1
      and all(x.split()[-1] == "0" for x in cli("plan", "stA", "smoke")[1].splitlines()) and cli("count", "stA")[1] == "84")


def realised(stage, cell):
    """Position and first-order carry-over counts of the realised blocks (printed, never asserted: a random order balances nothing by construction)."""
    arms = ps.cell_arms(stage, cell)
    pos = {a: [0] * len(arms) for a in arms}
    pair = {(x, y): 0 for x in arms for y in arms if x != y}
    for b in blocks(stage)[cell]:
        for k, a in enumerate(b):
            pos[a][k] += 1
            if k:
                pair[(b[k - 1], a)] += 1
    return "%s %s position(rows=arm, cols=position): %s | carry-over(prev,next): %s" % (stage, cell, [pos[a] for a in arms], {"%s>%s" % k: v for k, v in pair.items()})


for st in ps.STAGES:
    for cell in ps.STAGE_CELLS[st]:
        print("INFO realised", realised(st, cell))

# plan69 and plan_offbulk tables are untouched: stored sessions must re-score byte-identically (frozen hashes)
import hashlib  # noqa: E402
import plan69  # noqa: E402
import plan_offbulk as po  # noqa: E402
_h = lambda x: hashlib.sha256(repr(x).encode()).hexdigest()[:16]      # noqa: E731
check("plan69.plan tables are unchanged (frozen hashes)", {p: _h(plan69.plan(p)) for p in plan69.PLANS_B + plan69.PLANS_C} == {"69bk": "4f183ba233702e85", "69ba": "ea683c824c922067", "69brt": "324c534e2bd2d830", "69bl": "81284504c34f0126", "69bp": "81284504c34f0126", "69cz": "a85b42e53b7fec2d", "69cd": "6a5c7cdfb3798068", "69cc": "553ba346f8e75c68"})
check("plan_offbulk.table is unchanged (frozen hashes)", {s: _h(po.table(s, {"default_off": "G"})) for s in "ARPML"} == {"A": "25e1aaa602884ab7", "R": "e6c62f522b7cc617", "P": "e6c62f522b7cc617", "M": "e6c62f522b7cc617", "L": "e6c62f522b7cc617"})
check("smoke: one row per arm per stage cell (G 4 cells x 5 arms)", ps.count_rows("stG", True) == 20 and ps.count_rows("stC", True) == 4 and ps.count_rows("stDB", True) == 3 and ps.count_rows("stP", True) == 4)
check("sessions: stack-1 = G C, stack-2 = A R P, stack-3 = L M DB DR (M moved to session 3: A's B2 rows and R's R4 rows cost 960 s + 360 s)", ps.stages("stack-1") == ["G", "C"] and ps.stages("stack-2") == ["A", "R", "P"] and ps.stages("stack-3") == ["L", "M", "DB", "DR"])

# ── arms and env ──
S_ENV = ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"]
a = lambda p, c, arm: ps.armspec(p, c, arm)      # noqa: E731
check("arm env: B, B2, Z none; S the controller and the gate; F1 S plus RWM_HOFF_TIMER_WANTED=1; the -off arms the LD_DIAGS=off token",
      a("stG", "c2-100", "B")[3] == [] and a("stG", "c2-100", "B2")[3] == [] and a("stG", "c2-100", "Z")[3] == [] and a("stG", "c2-100", "S")[3] == S_ENV and a("stG", "c2-100", "F1")[3] == S_ENV + ["RWM_HOFF_TIMER_WANTED=1"]
      and a("stDB", "c2-100", "Boff")[3] == ["LD_DIAGS=off"] and a("stDB", "c2-100", "Soff")[3] == S_ENV + ["LD_DIAGS=off"] and a("stDR", "c2-100", "F1off")[3] == S_ENV + ["RWM_HOFF_TIMER_WANTED=1", "LD_DIAGS=off"])
check("cells: G c1 rows keep 41c's 400 MB at 150 s; G c2 / c8 600 MB at 200 s; C 5 GB at 200 s; DB 600 MB Bulk; DR 100 MB Realtime",
      a("stG", "c1s-400", "B")[:3] == (400000000, 150, "bulk") and a("stG", "c8-100", "B")[:3] == (600000000, 200, "bulk") and a("stC", "c1d-400", "B")[:3] == (5000000000, 200, "bulk")
      and a("stDB", "c2-100", "Boff")[:3] == (600000000, 200, "bulk") and a("stDR", "c2-100", "Boff")[:3] == (100000000, 150, "realtime"), [a("stG", "c1s-400", "B")[:3], a("stDR", "c2-100", "Boff")[:3]])
check("off-Bulk cells: A and M Auto 600 MB (M with RWM_DELTA=0.05), R Realtime, P / L paced",
      a("stA", "c8-100", "B")[2] == "auto" and "RWM_DELTA=0.05" in a("stM", "c2-100", "B")[3] and a("stR", "c2-100", "B")[2] == "realtime" and any(x.startswith("RWM_PERF_RATE_MBIT=") for x in a("stP", "c2-100", "B")[3])
      and any(x.startswith("RWM_PERF_RATE_MBIT=") for x in a("stL", "c2-100", "B")[3]) and a("stL", "c2-100", "B")[2] == "realtime")
check("an unknown slot is refused (an F1 arm at A, a c8 cell at R, B2 at A c2, R4 at P)", a("stA", "c2-100", "F1") is None and a("stR", "c8-100", "B") is None and a("stA", "c2-100", "B2") is None and a("stA", "c8-100", "B2")[3] == [] and a("stP", "c2-100", "R4") is None and cli("armspec", "stA", "c2-100", "F1")[0] == 1)
check("R4 = bbr_rs alone: seat CAND, env RWM_QUIC_CC=bbr_rs only (no gate, no timer); kind R4", a("stR", "c2-100", "R4")[3] == ["RWM_QUIC_CC=bbr_rs"] and ps.seat_of("stR", "R4") == "CAND" and ps.ARM_KIND["R4"] == "R4" and a("stR", "c2-100", "S")[3] == ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"])
check("one arm table: the env, seat and kind tables name the same arms (no arm env selects on a hint, delta or rho)", set(ps.ARM_ENV) == set(ps.ARM_SEAT) == set(ps.ARM_KIND))

# ── seats, strings, pins ──
check("seats: B, Boff BASE; B2 BASE2; Z, S, F1, Soff, F1off CAND", [ps.seat_of("stG", x) for x in ("B", "B2", "Z", "S", "F1")] == ["BASE", "BASE2", "CAND", "CAND", "CAND"] and ps.seat_of("stDB", "Boff") == "BASE" and ps.seat_of("stDB", "Soff") == "CAND"
      and ps.seat_of("stA", "B2") == "BASE2" and ps.seat_of("stR", "B2") is None and ps.stage_seats("G") == ("BASE", "BASE2", "CAND") and ps.stage_seats("A") == ("BASE", "BASE2", "CAND") and ps.stage_seats("R") == ("BASE", "CAND"))
need_b = [v for k, v in ps.strings("BASE") if k == "need"]
forb_b = [v for k, v in ps.strings("BASE") if k == "forbid"]
need_c = [v for k, v in ps.strings("CAND") if k == "need"]
check("strings: both seats need hand_bind=, [HOFF] t=, RWM_HOFF_GATE, RWM_QUIC_CC, [GATES] RWM_UNIFIED=, owner_timer_wakes; only CAND needs RWM_HOFF_TIMER_WANTED and `timer_wanted=1 owner_nudges=`; BASE and BASE2 forbid them; gate=on is no binary literal",
      all(x in need_b for x in ("hand_bind=", "[HOFF] t=", "RWM_HOFF_GATE", "RWM_QUIC_CC", "[GATES] RWM_UNIFIED=", "owner_timer_wakes")) and forb_b == ["RWM_HOFF_TIMER_WANTED", "timer_wanted=1 owner_nudges="]
      and "RWM_HOFF_TIMER_WANTED" in need_c and "timer_wanted=1 owner_nudges=" in need_c and ps.strings("BASE2") == ps.strings("BASE") and not any("gate=" in v for k, v in ps.strings("CAND")))
check("pins: BASE sha 9357557f.. (main 48b687e8, identical at 1d3b4cd8), BASE2 the same artefact, CAND ab8a051c.. (84417565); the commit prefixes are checked",
      ps.PIN_SHA["BASE"] == ps.PIN_SHA["BASE2"] == "9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5" and ps.PIN_SHA["CAND"].startswith("ab8a051c") and ps.pin_ok("BASE", "1d3b4cd8" + "0" * 32) and ps.pin_ok("BASE", "48b687e8" + "1" * 32)
      and ps.pin_ok("CAND", "84417565" + "2" * 32) and not ps.pin_ok("CAND", "48b687e8" + "0" * 32) and not ps.pin_ok("BASE", "84417565" + "0" * 32)
      and cli("pin-ok", "CAND", "84417565abc")[0] == 0 and cli("pin-ok", "CAND", "deadbeef")[0] == 1 and cli("pin", "BASE")[1] == "LD_PIN_BASE" and cli("pin", "BASE2")[1] == "")
check("BASE2 is the only named exception to the duplicate-sha rule", ps.SAME_BINARY_PAIR == ("BASE", "BASE2") and ps.PIN_SHA["BASE"] != ps.PIN_SHA["CAND"])

# ── the budget (reg section 6) ──
check("session worst cases: stack-1 11 886 s, stack-2 13 820 s (A 7 320 + R 2 040 + P 4 200 + 260), stack-3 10 580 s (L 2 400 + M 3 480 + DB 2 760 + DR 1 680 + 260); the rehearsal 4 500 s", [ps.session_budget_s(s) for s in ("stack-1", "stack-2", "stack-3")] == [11886, 13820, 10580] and ps.budget_token("stack-1-rehearsal") == 4500, [ps.session_budget_s(s) for s in ps.SESSION])
check("each session fits LD_HARD (launch + 4.5 h = 16 200 s) and the 5 h cap (18 000 s)", all(ps.session_budget_s(s) <= ps.HARD_OFFSET_S <= ps.CAP_S for s in ps.SESSION) and ps.HARD_OFFSET_S == 16200 and ps.CAP_S == 18000)
check("stage start thresholds = max(1 800, stage seconds + 600): G 7 925, C 3 701, A 7 320, R 2 040, P 4 200, M 3 480, L 2 400, DB 2 760, DR 1 800",
      [ps.min_stage_s(s) for s in ps.STAGES] == [7925, 3701, 7320, 2040, 4200, 3480, 2400, 2760, 1800], [ps.min_stage_s(s) for s in ps.STAGES])
ok = True
for sess, stages in ps.SESSION.items():
    used = ps.INSTALL_S
    for s in stages:
        left = ps.HARD_OFFSET_S - used
        ok = ok and left >= ps.min_stage_s(s)      # in the worst case every stage still starts (stage C after a full G; M after P)
        used += ps.stage_budget_s(s)
check("in every session's worst case each stage starts: the time left before LD_HARD after the previous stages' worst cases is at least its threshold (C after a full G, DR after L, M, DB)", ok)
rb = ps.row_bound_s("stack-1")
check("row-bound worst case is reported: rows x 215 s and rows x the cell timeout (stack-1: 288 rows -> 61 920 s; stack-2: 180 rows -> 38 700 s; stack-3: 132 rows -> 28 380 s)", rb[0] == 288 * 215 and rb[1] > 0 and ps.row_bound_s("stack-2")[0] == 180 * 215 == 38700 and ps.row_bound_s("stack-3")[0] == 132 * 215 == 28380 and "row-bound worst case" in cli("budget")[1], (rb, ps.row_bound_s("stack-2"), ps.row_bound_s("stack-3")))
check("budget CLI prints every session", all(f"{s}:" in cli("budget")[1] for s in ps.SESSION))

# ── CLI ──
check("cli: count, stages, min-stage, hard-offset, budget-token, stage-plan, stage-seats", cli("count", "stG")[1] == "240" and cli("stages", "stack-2")[1] == "a r p" and cli("stages", "stack-3")[1] == "l m db dr" and cli("stages", "all")[1] == "g c a r p l m db dr" and cli("min-stage", "c")[1] == "3701"
      and cli("hard-offset", "stack-1")[1] == "16200" and cli("budget-token", "stack-3")[1] == "10580" and cli("budget-token", "stack-2")[1] == "13820" and cli("stage-plan", "db")[1] == "stDB" and cli("stage-seats", "g")[1] == "BASE BASE2 CAND" and cli("min-repl")[1] == "900")
check("seams: none by default; a changed group count only with LD_TEST_SEAMS=1, and then it is listed", cli("seams")[1] == "" and cli("seams", env={"LD_STACK_GROUPS": "2"})[1] == "" and "N_GROUPS=2" in cli("seams", env={"LD_TEST_SEAMS": "1", "LD_STACK_GROUPS": "2"})[1]
      and cli("count", "stG", env={"LD_TEST_SEAMS": "1", "LD_STACK_GROUPS": "2"})[1] == "40")

# ── the owner's supplement (section 10): stack-sup = stage C's seed 42 rep 4 group, once ──
_orig = [r for r in ps.table_groups("C") if (r[3], r[4]) == ("42", 4)]
_sup = ps.plan_groups("stCs")
check("supplement: plan stCs is exactly the original group (seed 42 rep 4) of stage C: its 4 rows, group index and arm order unchanged, hence its binary slots",
      _sup == _orig and len(_sup) == 4 and ps.count_rows("stCs") == 4 and {r[5] for r in _sup} == {6} and ps.expect_slots("stCs") == {(r[0], r[2], r[3], str(r[4])) for r in _orig}
      and ps.slot_map("C", 6) == ps.slot_map(ps.PLAN_STAGE["stCs"], 6) and ps.count_rows("stC") == 48, (_sup, _orig))
check("supplement: session stack-sup = stage C only, LD_HARD offset 1 h, budget 4 rows x 65 s + 600 s + 260 s = 1 120 s, start threshold 1 800 s; the stage-C and session budgets are unchanged",
      ps.stages("stack-sup") == ["C"] and cli("hard-offset", "stack-sup")[1] == "3600" and cli("budget-token", "stack-sup")[1] == "1120" and cli("min-stage", "c", "stack-sup")[1] == "1800"
      and cli("stage-plan", "c", "stack-sup")[1] == "stCs" and cli("stage-plan", "c")[1] == "stC" and cli("min-stage", "c")[1] == "3701" and "stack-sup" not in ps.SESSION
      and cli("stages", "all")[1] == "g c a r p l m db dr" and cli("count", "stCs")[1] == "4")

# ── replacements ──
check("replaceable: a witness void of any arm; a crash of a BASE-seat row; never a crash of an S, F1 or Z row (an A1 finding)",
      ps.replaceable("VOID-WITNESS", "S") and ps.replaceable("VOID-INERT", "F1") and ps.replaceable("VOID-RC", "B") and ps.replaceable("NO_DATA", "B2") and ps.replaceable("VOID-RC", "Boff")
      and not ps.replaceable("VOID-RC", "S") and not ps.replaceable("NO_DATA", "Z") and not ps.replaceable("VOID-RC", "F1off") and not ps.replaceable("LIVE", "B"))

print("FAILS", fails)
sys.exit(1 if fails else 0)
