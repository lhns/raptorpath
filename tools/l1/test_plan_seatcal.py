#!/usr/bin/env python3
"""Plan seatcal (plan_seatcal.py): the K1 / K2 tables and their frozen draws, row specs, seats and pins, the budget, the whole-group replacement rule, the CLI. The envelope (loopdiag_seatcal.sh) and the
battery's group loop (seatcal_groups.sh) are exercised by test_stubrun.py's seatcal cases."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_SEATCAL_GROUPS", "LD_TEST_SEAMS"):      # a stub run exports the fast-mode seam: these tests pin the registered design
    os.environ.pop(_k, None)
import plan_seatcal as pl  # noqa: E402

fails = 0

# the registered draws, frozen: a change of Python's random or of the code that moves the draw fails here, not on a row
K1_HASH = "67e493ccc49fed5e82c61c53ffcc7ce516c87e995c33b08143e2d075a225b3c0"
K2_HASH = "8c2c7d456edbcd29e5797d45bb4e66050043dcd505c37199e961a3c08d52d5ea"


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("LD_")}
    e.update(env or {})
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "plan_seatcal.py")] + list(a), capture_output=True, text=True, cwd=HERE, env=e)
    return r.returncode, r.stdout.strip()


# ── tables ──
t1, t2 = pl.table("K1"), pl.table("K2")
check("row counts K1 72, K2 24; smoke 6 and 2", len(t1) == 72 and len(t2) == 24 and pl.count_rows("scK1", True) == 6 and pl.count_rows("scK2", True) == 2, (len(t1), len(t2)))
check("every slot is unique", len(pl.expect_slots("scK1")) == 72 and len(pl.expect_slots("scK2")) == 24)
check("K1: each copy runs once in every one of the 12 groups, 12 rows a copy",
      all(sorted(arms) == sorted(pl.COPIES) for _, _, _, arms in pl.groups("K1"))
      and all(sum(1 for r in t1 if r[2] == c) == 12 for c in pl.COPIES))
check("K2: arms B and C once in every group, 12 rows an arm", all(sorted(arms) == ["B", "C"] for _, _, _, arms in pl.groups("K2")) and all(sum(1 for r in t2 if r[2] == a) == 12 for a in ("B", "C")))
check("K1 seeds: 42 on even groups, 7 on odd, rep g // 2 + 1; K2 seeds 43 / 8, same reps", all((sd, rp) == (("42", "7")[g % 2], g // 2 + 1) for g, sd, rp, _ in pl.groups("K1")) and all((sd, rp) == (("43", "8")[g % 2], g // 2 + 1) for g, sd, rp, _ in pl.groups("K2")))
check("group_of inverts (seed, rep) on both stages", all(pl.group_of(st, sd, rp) == g for st in pl.STAGES for g, sd, rp, _ in pl.groups(st)))
check("the table is group after group, each group's arms in its registered order", [r[2] for r in t1[:6]] == pl.groups("K1")[0][3] and [(r[3], r[4]) for r in t1[6:12]] == [("7", 1)] * 6)
check("every row runs the one cell A c8 Auto (c8-100, 600 MB, hint auto, the wire sampler on)", {r[0] for r in t1 + t2} == {"c8-100"} and pl.armspec("scK1", "c8-100", "K3") == (600000000, 200, "auto", ["RWM_WIRE_SAMPLE=1"]))
# the order draw
orders = pl.registered_orders("K2")
check("K2 order draw: six BC and six CB", sorted("".join(o) for o in orders) == ["BC"] * 6 + ["CB"] * 6, ["".join(o) for o in orders])
check("K1 draw hash is frozen (random.Random(20261204): a fresh [K1..K6] shuffled in place per group, g = 0..11)", pl.draw_sha("K1") == K1_HASH, pl.draw_sha("K1"))
check("K2 draw hash is frozen (the same generator after the K1 draws: a shuffle of six BC and six CB)", pl.draw_sha("K2") == K2_HASH, pl.draw_sha("K2"))
import random  # noqa: E402
rng = random.Random(20261204)
ref = []
for _ in range(12):
    lst = ["K1", "K2", "K3", "K4", "K5", "K6"]
    rng.shuffle(lst)
    ref.append(lst)
k2 = ["BC"] * 6 + ["CB"] * 6
rng.shuffle(k2)
check("the draw is the registration's recipe written out here (independent of plan_seatcal's code path)", ref == pl.registered_orders("K1") and k2 == ["".join(o) for o in orders])
text = pl.draw_text("K1")
check("the hash covers LF-ended canonical text, one line a group", hashlib.sha256(text.encode()).hexdigest() == K1_HASH and "\r" not in text and text.count("\n") == 12 and text.startswith("K1 g=0 seed=42 rep=1 order="))
rc, out = cli("draw", "all")
check("`draw all` prints the realised tables and `SEATCAL-DRAW K1 sha256=...` / K2 lines", rc == 0 and f"SEATCAL-DRAW K1 sha256={K1_HASH}" in out and f"SEATCAL-DRAW K2 sha256={K2_HASH}" in out and out.count("SEATCAL-TABLE") == 24, out[-300:])
# the seam slices the registered draw
rc, out = cli("draw", "all", env={"LD_TEST_SEAMS": "1", "LD_SEATCAL_GROUPS": "4"})
c4 = cli("count", "scK1", env={"LD_TEST_SEAMS": "1", "LD_SEATCAL_GROUPS": "4"})
p4 = cli("plan", "scK1", env={"LD_TEST_SEAMS": "1", "LD_SEATCAL_GROUPS": "4"})[1].splitlines()
check("LD_SEATCAL_GROUPS slices the registered draw (the hashes and the K2 draw do not move; K1 / 4 groups = the first 24 rows)", f"sha256={K1_HASH}" in out and f"sha256={K2_HASH}" in out and c4[1] == "24" and p4 == [f"{c} {s} {a} {sd} {rp}" for c, s, a, sd, rp in t1[:24]])

# ── install steps ──
check("group-step: K1 installs at group 0 and at group 6 (the re-install of all six) and checks otherwise; K2 installs before EVERY group; the smoke installs",
      [pl.group_step("scK1", g) for g in range(12)] == ["install"] + ["check"] * 5 + ["install"] + ["check"] * 5 and all(pl.group_step("scK2", g) == "install" for g in range(12)) and pl.group_step("scK1", 0, True) == "install"
      and [pl.install_of(g) for g in range(12)] == [0] * 6 + [1] * 6)

# ── seats, strings, pins ──
check("seats: K1..K6 run themselves; K2's arm B runs K1 and arm C runs K2 (K3..K6 unused); an unknown arm has no seat",
      [pl.seat_of("scK1", c) for c in pl.COPIES] == list(pl.COPIES) and pl.seat_of("scK2", "B") == "K1" and pl.seat_of("scK2", "C") == "K2" and pl.seat_of("scK2", "K3") is None and pl.seat_of("scK1", "B") is None
      and pl.stage_seats("K1") == pl.SEAT_ORDER and pl.stage_seats("K2") == ("K1", "K2") and pl.session_seats() == pl.SEAT_ORDER)
check("one sha pin, e0207b50.., the S build; no commit pin (every seat is prebuilt)", pl.PIN_SHA == "e0207b507c97aed7e6fe8bbbc039168a3bfd640e95f1331c0c0995b6d3654f73" and cli("pin-sha", "K4")[1] == pl.PIN_SHA and cli("pin", "K1")[1] == "" and cli("pin-ok", "K1", "x")[0] == 1)
check("strings: every seat needs RWM_STORE and the `ldm` stem of the law gauge (the S build prints it)", pl.strings("K3") == [("need", "RWM_STORE"), ("need", "ldm")] and cli("strings", "K6")[1].splitlines() == ["need RWM_STORE", "need ldm"])
check("the registered artefact is one file: no seat has a sha of its own", not hasattr(pl, "SEATS") and cli("pin-sha", "K1")[1] == cli("pin-sha", "K6")[1])

# ── the budget (registration section 8) ──
check("session worst case 9 840 s at 80 s a row (96 rows 7 680 + install 260 + tools 700 + 1 200 replacement), the rehearsal 4 500 s", pl.session_budget_s("seatcal-1") == 9840 and pl.budget_token("seatcal-1-rehearsal") == 4500 and pl.budget_token("seatcal-1") == 9840)
check("row counts and seconds: K1 72 rows, K2 24 rows, 80 s a row", (pl.n_rows("K1"), pl.n_rows("K2"), pl.ROW_S) == (72, 24, 80) and pl.stage_seconds("K1") == 5760 and pl.stage_seconds("K2") == 1920)
check("LD_HARD offset 3 h (10 800 s) holds the worst case, under the 5 h cap; the measured 58 s a row is the lower figure of the report", pl.HARD_OFFSET_S == 10800 and pl.session_budget_s("seatcal-1") <= pl.HARD_OFFSET_S <= pl.CAP_S and "7728" in cli("budget")[1])
used, ok = pl.INSTALL_S + pl.TOOLS_S, True
for s in pl.STAGES:
    ok = ok and pl.HARD_OFFSET_S - used >= pl.min_stage_s(s)
    used += pl.stage_budget_s(s)
check("in the worst case each stage starts (K2 after a full K1)", ok and pl.min_stage_s("K1") == 6360 and pl.min_stage_s("K2") == 2520)
check("cli: count, stages, min-stage, hard-offset, budget-token, stage-plan, stage-seats, session-seats, min-repl",
      cli("count", "scK1")[1] == "72" and cli("count", "scK2")[1] == "24" and cli("stages", "seatcal-1")[1] == "k1 k2" and cli("stages", "all")[1] == "k1 k2" and cli("min-stage", "k2")[1] == "2520" and cli("hard-offset", "seatcal-1")[1] == "10800"
      and cli("budget-token", "seatcal-1")[1] == "9840" and cli("budget-token", "seatcal-1-rehearsal")[1] == "4500" and cli("stage-plan", "k1")[1] == "scK1" and cli("stage-seats", "k2")[1] == "K1 K2"
      and cli("session-seats")[1] == "K1 K2 K3 K4 K5 K6" and cli("min-repl")[1] == "900" and cli("stage-hint", "k1")[1] == "auto")
check("an unknown slot is refused (a c2 cell, a K arm at K2)", pl.armspec("scK1", "c2-100", "K1") is None and pl.armspec("scK2", "c8-100", "K3") is None and cli("armspec", "scK2", "c8-100", "K3")[0] == 1 and cli("seat", "scK2", "C")[1] == "K2")
check("seams: none by default; a changed group count only with LD_TEST_SEAMS=1, and then it is listed", cli("seams")[1] == "" and cli("seams", env={"LD_SEATCAL_GROUPS": "2"})[1] == "" and "N_GROUPS=2" in cli("seams", env={"LD_TEST_SEAMS": "1", "LD_SEATCAL_GROUPS": "2"})[1])


# ── replacement: the whole group, in its registered order, at most two groups a stage ──
def row(stage, g, arm, status="LIVE", attempt=None):
    _, seed, rep, _ = pl.groups(stage)[g]
    r = {"cell": "c8-100", "arm": arm, "seed": seed, "rep": rep, "status": status}
    if attempt is not None:
        r["sc_attempt"], r["sc_group"] = attempt, g
    return r


def ledger(rows, done=True):
    fd, path = tempfile.mkstemp(suffix=".log", prefix="sc-")
    with os.fdopen(fd, "w", newline="\n") as fh:
        for r in rows:
            fh.write("P69ROW " + json.dumps(r) + "\n")
        if done:
            fh.write("LD-BATTERY-DONE tag=ld\n")
    return path


def full_group(stage, g, bad=None, attempt=None):
    return [row(stage, g, a, bad[1] if bad and a == bad[0] else "LIVE", attempt) for a in pl.groups(stage)[g][3]]


def dec(stage, rows, g):
    p = ledger(rows)
    try:
        return pl.replace_group_decision("sc" + stage, p, g)
    finally:
        os.unlink(p)


check("a replaceable void in a group (witness, inert gauge, short, ondisk) re-runs the whole group", all(dec("K1", full_group("K1", 0, ("K2", s)), 0) == s for s in ("VOID-WITNESS", "VOID-INERT", "VOID-SHORT", "VOID-ONDISK")))
check("a crash row (VOID-RC, NO_DATA) is a finding and is never replaced, even beside a void", dec("K1", full_group("K1", 0, ("K2", "VOID-RC")), 0) is None and dec("K1", full_group("K1", 0, ("K3", "NO_DATA")), 0) is None
      and dec("K1", [row("K1", 0, a, "VOID-WITNESS" if a == "K1" else "VOID-RC") for a in pl.groups("K1")[0][3]], 0) is None)
check("a clean group is not re-run; a group already re-run is not re-run again", dec("K2", full_group("K2", 0), 0) is None and dec("K2", full_group("K2", 0, ("B", "VOID-WITNESS"), 1) + full_group("K2", 0, ("B", "VOID-WITNESS"), 2), 0) is None)
two = full_group("K1", 0, ("K1", "VOID-WITNESS"), 1) + full_group("K1", 0, attempt=2) + full_group("K1", 1, ("K2", "VOID-WITNESS"), 1) + full_group("K1", 1, attempt=2) + full_group("K1", 2, ("K3", "VOID-WITNESS"), 1)
check("at most 2 re-run GROUPS per stage: with two groups re-run, a third replaceable void is not re-run (and reads UNSCOREABLE)", dec("K1", two, 2) is None and dec("K1", two[:-6] + [two[-6]], 2) is None)
one = full_group("K1", 0, ("K1", "VOID-WITNESS"), 1) + full_group("K1", 0, attempt=2) + full_group("K1", 2, ("K3", "VOID-WITNESS"), 1)
check("with one group re-run a second replaceable void is re-run", dec("K1", one, 2) == "VOID-WITNESS")
check("the generic per-slot `replace` verb never re-runs a slot (whole groups only)", cli("replace", "scK1", "x", "c8-100", "K1", "42", "1")[0] == 1)
p = ledger(full_group("K1", 0, ("K2", "VOID-WITNESS")))
check("replace-group CLI: rc 0 and the reason (lower case) on a replaceable void, rc 1 otherwise", cli("replace-group", "scK1", p, "0") == (0, "void-witness") and cli("replace-group", "scK1", p, "1")[0] == 1)
os.unlink(p)

# ── final rows: the last COMPLETE attempt of each group ──
def table_rows(stage, groups_bad=None, extra=None):
    rows = []
    for g in range(12):
        rows += full_group(stage, g, (groups_bad or {}).get(g))
    return rows + (extra or [])


check("final_rows: a clean 12-group table gives 72 / 24 rows, group by group in the stage's arm order", len(pl.final_rows("K1", table_rows("K1"))) == 72 and [r["arm"] for r in pl.final_rows("K2", table_rows("K2"))[:4]] == ["B", "C", "B", "C"])
rows = table_rows("K1", {0: ("K1", "VOID-WITNESS")})
try:
    pl.final_rows("K1", rows)
    got = None
except pl.Unscoreable as e:
    got = str(e)
check("a void left standing is UNSCOREABLE", got is not None and "VOID-WITNESS" in got, got)
rows = [r for r in table_rows("K1") if not (pl.row_group("K1", r) == 0)] + full_group("K1", 0, ("K1", "VOID-WITNESS"), 1) + full_group("K1", 0, attempt=2)
check("a voided attempt followed by a clean re-run: the re-run's rows are scored", [r.get("sc_attempt") for r in pl.final_rows("K1", rows) if pl.row_group("K1", r) == 0] == [2] * 6)
rows = [r for r in table_rows("K1") if pl.row_group("K1", r) != 0] + full_group("K1", 0, ("K1", "VOID-WITNESS"), 1) + full_group("K1", 0, attempt=2)[:3]
try:
    fin = pl.final_rows("K1", rows, require_live=False)
    got = [r["sc_attempt"] for r in fin if pl.row_group("K1", r) == 0]
except pl.Unscoreable:
    got = None
check("a truncated re-run is never mixed with the voided run: the last COMPLETE attempt (the first) is the table", got == [1] * 6, got)
try:
    pl.final_rows("K1", [r for r in table_rows("K1") if pl.row_group("K1", r) != 5])
    got = None
except pl.Unscoreable as e:
    got = str(e)
check("a group with no row is UNSCOREABLE, never filled", got is not None and "group 5" in got, got)
three = []
for g in range(12):
    three += full_group("K1", g, ("K1", "VOID-WITNESS") if g < 3 else None, 1) + (full_group("K1", g, attempt=2) if g < 3 else [])
try:
    pl.final_rows("K1", three)
    got = None
except pl.Unscoreable as e:
    got = str(e)
check("three re-run groups in a stage is UNSCOREABLE", got is not None and "3 re-run groups" in got, got)
p = ledger(table_rows("K2"))
check("check verb: rc 0 on a complete finished ledger", cli("check", "scK2", p)[0] == 0)
os.unlink(p)
p = ledger(table_rows("K2")[:-1])
check("check verb: a missing slot fails", cli("check", "scK2", p)[0] == 1)
os.unlink(p)

print("FAILS", fails)
sys.exit(1 if fails else 0)
