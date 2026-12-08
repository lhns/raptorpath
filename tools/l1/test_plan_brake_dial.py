#!/usr/bin/env python3
"""Tests for plan_brake_dial.py (session brake-dial-1): tables and row counts, seats and strings, the draw and its pinned seeds, row specs, the budget arithmetic, the rehearsal check, the seams, the replacement
rule, and the wiring into loopdiag_battery.sh / loopdiag_run_all.sh / loopdiag_brake_dial.sh (static: those are bash and run only on the VM; their stub run is test_stubrun's, nightly).
Run: python3 test_plan_brake_dial.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_brake_dial as pb  # noqa: E402
import s_brake_dial as sb  # noqa: E402
import stub_rows_brake_dial as g  # noqa: E402

fails = 0
PLANS = tuple(pb.STAGE_PLAN[s] for s in pb.STAGES)


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    cp = subprocess.run([sys.executable, os.path.join(HERE, "plan_brake_dial.py"), *a], capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    return cp.returncode, cp.stdout.strip()


def read(f):
    return open(os.path.join(HERE, f), encoding="utf-8").read()


# ── stages, tables, counts ──
check("session brake-dial-1: stages IA, IR, MA, MR, Irho in that order; plans bdIA bdIR bdMA bdMR bdIrho", cli("stages", "brake-dial-1") == (0, "ia ir ma mr irho") and PLANS == ("bdIA", "bdIR", "bdMA", "bdMR", "bdIrho")
      and cli("stage-plan", "irho") == (0, "bdIrho") and cli("session-name") == (0, "brake-dial-1"))
check("seats: B, P (the second install of B's artefact), S; arm Bp runs seat P; every stage runs B and S, IA and IR also P", cli("session-seats") == (0, "B P S") and cli("seat", "Bp") == (0, "P") and cli("seat", "S") == (0, "S")
      and cli("seat", "X")[0] == 1 and {s: cli("stage-seats", s)[1] for s in pb.STAGES} == {"ia": "B P S", "ir": "B P S", "ma": "B S", "mr": "B S", "irho": "B S"})
want_counts = {"bdIA": {"B": 12, "Bp": 12, "S": 12}, "bdIR": {"B": 12, "Bp": 12, "S": 12}, "bdMA": {"B": 12, "S": 12}, "bdMR": {"B": 12, "S": 12}, "bdIrho": {"B": 12, "S": 12}}
for p, want in want_counts.items():
    got = {}
    for _, _, a, _, _ in pb.plan(p):
        got[a] = got.get(a, 0) + 1
    check(f"{p}: n = 12 per arm {want}", got == want and pb.count_rows(p) == sum(want.values()) and cli("count", p) == (0, str(sum(want.values()))), got)
check("smoke tables: one row per (stage, arm): 3 + 3 + 2 + 2 + 2", [pb.count_rows(p, True) for p in PLANS] == [3, 3, 2, 2, 2])
check("every row of a group shares the group's netem seed (paired arms); reps are 1..12; the plan line has six columns (cell store arm seed rep group)",
      all(len({sd for _, _, _, sd, rp in pb.plan(p) if rp == k}) == 1 for p in PLANS for k in range(1, 13)) and all(len(ln.split()) == 6 for ln in cli("plan", "bdIA")[1].splitlines()) and cli("plan", "bdIA")[1].splitlines()[0].split()[:2] == ["c2-100", "def"])
check("every stage is cell c2-100", all(c == "c2-100" for p in PLANS for c, *_ in pb.plan(p)))
# ── draws ──
for st in pb.STAGES:
    check(f"draw {st}: stable across calls and processes, seeds distinct per group, a BD-DRAW sha line",
          pb.draw_text(st) == pb.draw_text(st) and cli("draw", st)[1].count("seed=") == 12 and len({sd for _, sd, _ in pb.draw(st)}) == 12 and cli("draw", st)[1].splitlines()[-1] == f"BD-DRAW {st} sha256={pb.draw_sha(st)}")
check("registered seeds: DRAW_SEED 20261209 and ORDER_SEED 9091 (named in REGISTERED and the budget report)", pb.DRAW_SEED == 20261209 and pb.ORDER_SEED == 9091 and pb.REGISTERED["DRAW_SEED"] == 20261209
      and pb.REGISTERED["ORDER_SEED"] == 9091 and "order_seed=9091 draw_seed=20261209" in cli("budget-report")[1])
check("the registered netem seeds of the draw are pinned (random.Random('<DRAW_SEED>/<stage>').sample(range(100, 1000), 12))",
      {st: [sd for _, sd, _ in pb.draw(st)] for st in pb.STAGES} == {
          "ia": ["668", "869", "933", "780", "622", "707", "453", "884", "998", "795", "331", "928"], "ir": ["272", "796", "115", "901", "599", "898", "353", "841", "240", "774", "900", "981"],
          "ma": ["187", "987", "134", "663", "480", "589", "488", "852", "371", "302", "218", "226"], "mr": ["215", "309", "769", "434", "847", "289", "989", "863", "800", "263", "917", "421"],
          "irho": ["914", "847", "324", "859", "431", "263", "792", "963", "611", "669", "453", "414"]})
check("the arm order is randomised per group (not one order in every group) and is a permutation of the stage's arms", all(len({tuple(o) for _, _, o in pb.draw(st)}) > 1 and all(sorted(o) == sorted(pb.STAGE_ARMS[st]) for _, _, o in pb.draw(st)) for st in pb.STAGES))
import random  # noqa: E402
check("order and slot are pure functions of ORDER_SEED (`bd-order:` / `bd-slot:` prefixes), the slot map is a bijection per group",
      all(pb.random_order(st, g_, pb.STAGE_ARMS[st]) == (lambda a: (random.Random(f"bd-order:9091:{st}:{g_}").shuffle(a), a)[1])(list(pb.STAGE_ARMS[st])) and sorted(pb.slot_map(st, g_).values()) == list(range(len(pb.STAGE_ARMS[st])))
          for st in pb.STAGES for g_ in range(12)))
check("slot CLI: `slot <plan> <group> <arm>` is the arm's slot, `slots` lists every arm; an unknown arm is rc 1",
      cli("slot", "bdIA", "3", "S") == (0, str(pb.slot_map("ia", 3)["S"])) and len(cli("slots", "bdIA", "3")[1].splitlines()) == 3 and cli("slot", "bdMA", "3", "Bp")[0] == 1)
ok_bin = True
for st in pb.STAGES:
    cnt = {a: 0 for a in pb.STAGE_ARMS[st]}
    for g_ in range(12):
        for a, j in pb.slot_map(st, g_).items():
            cnt[a] += 1
    ok_bin = ok_bin and all(v == 12 for v in cnt.values())
check("every arm has a slot in every group", ok_bin)
# ── row specs ──
spec = lambda p, arm: cli("armspec", p, "c2-100", arm, "101", "1")  # noqa: E731
check("armspec IA: 600 MB, timeout 200, auto, no blackout, no env, for B, Bp and S", all(spec("bdIA", a) == (0, "600000000 200 auto -") for a in ("B", "Bp", "S")))
check("armspec IR: 100 MB, timeout 150, realtime, no env (rho = 1: perf_rwm_c.sh keeps --window-reliable)", all(spec("bdIR", a) == (0, "100000000 150 realtime -") for a in ("B", "Bp", "S")))
check("armspec Irho: 100 MB, timeout 150 (the stage-R timeout: the DNF rows run to it), realtime, RWM_C_RELIABLE=0 (no --window-reliable), no RWM_DELTA", all(spec("bdIrho", a) == (0, "100000000 150 realtime - RWM_C_RELIABLE=0") for a in ("B", "S")))
check("armspec MA: 600 MB, 200, auto, RWM_DELTA=5; MR: 100 MB, 150, realtime, RWM_DELTA=5", all(spec("bdMA", a) == (0, "600000000 200 auto - RWM_DELTA=5") for a in ("B", "S")) and all(spec("bdMR", a) == (0, "100000000 150 realtime - RWM_DELTA=5") for a in ("B", "S")))
check("no RWM_DELTA at the named points (IA, IR, Irho) and RWM_C_RELIABLE=0 at Irho only", all("RWM_DELTA" not in spec(p, "S")[1] for p in ("bdIA", "bdIR", "bdIrho")) and sum("RWM_C_RELIABLE" in spec(p, "S")[1] for p in PLANS) == 1)
check("armspec: an unknown arm (Bp at MA) or cell is rc 1; fewer than five arguments is rc 2", cli("armspec", "bdMA", "c2-100", "Bp", "1", "1")[0] == 1 and cli("armspec", "bdIA", "c8-100", "S", "1", "1")[0] == 1 and cli("armspec", "bdIA", "c2-100", "S")[0] == 2)
check("the stage tables agree with the registration: hint and rho per stage", pb.STAGE_HINT == {"ia": "auto", "ir": "realtime", "ma": "auto", "mr": "realtime", "irho": "realtime"} and pb.STAGE_RHO == {"ia": "1", "ir": "1", "ma": "1", "mr": "1", "irho": "<1"}
      and pb.ECHO_WANT == {"ia": (64, 0), "ir": (1, 1000), "irho": (1, 1000), "ma": (8, 500), "mr": (8, 500)})
# ── seats and strings ──
sc, sn = cli("strings", "S")[1].splitlines(), cli("strings", "B")[1].splitlines()
check("strings: S needs the echo and full_share=; B (and P) forbid both; all need the [HOFF] readout and spare_bind=", "need turn from the dial" in sc and "need full_share=" in sc and "forbid turn from the dial" in sn and "forbid full_share=" in sn
      and cli("strings", "P")[1] == cli("strings", "B")[1] and all(f"need {s}" in sc + sn for s in ("[HOFF] t=", "spare_bind=", "hand_bind=")))
check("pin-sha stays EMPTY in the tracked tree for every seat (the rehearsal's BINSHA.txt registers them)", all(cli("pin-sha", s) == (0, "") for s in pb.SEAT_ORDER))
check("the echo text the scorer reads is the engine's literal and the engine prints it (net/mod.rs)", sb.ECHO in open(os.path.join(HERE, "..", "..", "raptorpath", "src", "net", "mod.rs"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "..", "..", "raptorpath", "src", "net", "mod.rs")) else True)
# ── budget ──
check("row seconds: IA 80, IR 30, MA 80, MR 30 (reg-bbr-stack-promotion.md section 6); Irho at its per-row bound (timeout 150 + overhead 15 = 165)", pb.ROW_S == {"ia": 80, "ir": 30, "ma": 80, "mr": 30, "irho": 165})
check("rows: 36 + 36 + 24 + 24 + 24 = 144", [pb.n_rows(s) for s in pb.STAGES] == [36, 36, 24, 24, 24])
w = pb.worst_s()
check("worst case = installs 260 + rows (2 880 + 1 080 + 1 920 + 720 + 3 960 = 10 560) + 5 x 600 replacements = 13 820 s, under the 5 h cap (18 000 s)", w == 260 + 10560 + 3000 == 13820 and w <= pb.SESSION_CAP_S and cli("budget", "brake-dial-1") == (0, "13820"))
check("the replacement allowance covers the cap: two replaced rows of the dearest stage (2 x 165 s) fit one 600 s allowance", pb.MAX_REPLACED * max(pb.ROW_S.values()) <= pb.REPLACEMENT_S)
check("the hard offset is the rule's value of the worst case (15 600) and of the rehearsal's (6 000); both under the cap", pb.HARD_OFFSET_S["brake-dial-1"] == pb.offset_rule_s(w) == 15600 and pb.HARD_OFFSET_S["brake-dial-1-rehearsal"] == pb.offset_rule_s(pb.rehearsal_s()) == 6000
      and max(pb.HARD_OFFSET_S.values()) <= pb.SESSION_CAP_S and cli("hard-offset", "brake-dial-1") == (0, "15600"))
check("rehearsal budget = installs + tools tests + one row per (stage, arm) at its row seconds (= 4 440)", pb.rehearsal_s() == 260 + 3300 + (3 * 80 + 3 * 30 + 2 * 80 + 2 * 30 + 2 * 165) == 4440 and cli("budget", "brake-dial-1-rehearsal") == (0, "4440"))
check("every stage is startable in order in the worst case (reachable): each stage's left >= its min-stage", all(ln.endswith("ok") for ln in cli("reachable", "brake-dial-1")[1].splitlines()) and len(cli("reachable", "brake-dial-1")[1].splitlines()) == 5)
check("min-stage = max(1800, the stage's seconds + 600): IR 1800, IA 3480, Irho 4560", [pb.min_stage_s(s) for s in ("ir", "ia", "irho")] == [1800, 3480, 4560] and cli("min-stage", "irho") == (0, "4560"))
check("budget-report prints the per-stage lines", len(cli("budget-report")[1].splitlines()) == 1 + 5 + 2)
check("the Irho per-row price stays under the battery's per-row bound (loopdiag_battery.sh LD_BLOCK_ROW_S default)", pb.ROW_S["irho"] <= int(re.search(r'LD_BLOCK_ROW_S:-(\d+)', read("loopdiag_battery.sh")).group(1)))
# ── the rehearsal check ──
tmp = tempfile.mkdtemp(prefix="bd-reh-")
for st in pb.STAGES:
    os.makedirs(os.path.join(tmp, st))
    open(os.path.join(tmp, st, "REHEARSAL-PASS"), "w").write("")
shas = {"B": "a" * 64, "P": "a" * 64, "S": "b" * 64}
open(os.path.join(tmp, "BINSHA.txt"), "w").write("".join(f"{v}  /dev/shm/x/bin-{k}/raptorpath  seat={k}\n" for k, v in shas.items()))
amend = "".join(f"BD-DRAW {st} sha256={pb.draw_sha(st)}\n" for st in pb.STAGES)
open(os.path.join(tmp, "AMENDMENT-BD.txt"), "w").write("AMENDMENT-BD plan brake-dial-1 rehearsal\n" + amend)
env_sha = {f"LD_BIN_SHA_{k}": v for k, v in shas.items()}
rc, out = cli("rehearsal-check", tmp, "brake-dial-1", env=env_sha)
check("rehearsal-check: a complete run dir with the given shas is REHEARSAL-OK", (rc, out) == (0, "REHEARSAL-OK"), out)
rc, out = cli("rehearsal-check", tmp, "brake-dial-1", env=dict(env_sha, LD_BIN_SHA_S="c" * 64))
check("rehearsal-check: a launch sha that is not the registered one is ABORT-REHEARSAL-BD naming the seat", rc == 1 and out.startswith("ABORT-REHEARSAL-BD") and "seat S" in out, out)
check("rehearsal-check: no run dir is an abort", cli("rehearsal-check", "", "brake-dial-1")[0] == 1 and cli("rehearsal-check", os.path.join(tmp, "nope"), "brake-dial-1")[0] == 1)
os.remove(os.path.join(tmp, "ir", "REHEARSAL-PASS"))
rc, out = cli("rehearsal-check", tmp, "brake-dial-1", env=env_sha)
check("rehearsal-check: a stage without its REHEARSAL-PASS is an abort", rc == 1 and "stage ir" in out, out)
open(os.path.join(tmp, "ir", "REHEARSAL-PASS"), "w").write("")
open(os.path.join(tmp, "AMENDMENT-BD.txt"), "w").write(amend.replace(pb.draw_sha("ma"), "0" * 64))
rc, out = cli("rehearsal-check", tmp, "brake-dial-1", env=env_sha)
check("rehearsal-check: a launch whose draw differs from the rehearsal's recorded one is an abort", rc == 1 and "stage ma" in out and "draw" in out, out)
open(os.path.join(tmp, "AMENDMENT-BD.txt"), "w").write(amend)
open(os.path.join(tmp, "BINSHA.txt"), "w").write(f"{'a' * 64}  /x  seat=B\n{'b' * 64}  /x  seat=S\n")
rc, out = cli("rehearsal-check", tmp, "brake-dial-1", env=env_sha)
check("rehearsal-check: a BINSHA.txt without seat P is an abort", rc == 1 and "seat P" in out, out)
shutil.rmtree(tmp)
# ── seams ──
check("seams: none at the registered design; LD_HARD_MIN_S / LD_ROW_BYTES (env) and a changed constant are reported", cli("seams") == (0, "") and "LD_HARD_MIN_S" in cli("seams", env={"LD_HARD_MIN_S": "1"})[1] and "LD_ROW_BYTES" in cli("seams", env={"LD_ROW_BYTES": "1"})[1])
src = read("plan_brake_dial.py")
mut = tempfile.mkdtemp(prefix="bd-mut-")
open(os.path.join(mut, "plan_brake_dial.py"), "w", encoding="utf-8").write(src.replace('N_GROUPS = {"ia": 12,', 'N_GROUPS = {"ia": 2,').replace("ORDER_SEED = 9091", "ORDER_SEED = 1"))
cp = subprocess.run([sys.executable, "plan_brake_dial.py", "seams"], capture_output=True, text=True, cwd=mut)
check("seams: a shrunk N_GROUPS and a changed ORDER_SEED are reported", "N_GROUPS[ia]=2" in cp.stdout and "ORDER_SEED=1" in cp.stdout, cp.stdout + cp.stderr)
shutil.rmtree(mut)
check("armspec honours the LD_ROW_BYTES seam only under LD_TEST_SEAMS=1", cli("armspec", "bdIA", "c2-100", "S", "1", "1", env={"LD_ROW_BYTES": "5"}) == (0, "600000000 200 auto -") and cli("armspec", "bdIA", "c2-100", "S", "1", "1", env={"LD_ROW_BYTES": "5", "LD_TEST_SEAMS": "1"}) == (0, "5 200 auto -"))
# ── the ledger side (replace / check) ──
tmpd = tempfile.mkdtemp(prefix="bd-led-")
led = os.path.join(tmpd, "ld.log")


def put(rows, tail=True):
    open(led, "w").write("\n".join("RJROW " + json.dumps(r, sort_keys=True) for r in rows) + "\n" + ("LD-BATTERY-DONE tag=ld blocks=1\n" if tail else ""))


sl = [(c, a, sd, rp) for c, _, a, sd, rp in pb.plan("bdMA")]
mk = lambda slot, status="VALID": {"cell": slot[0], "arm": slot[1], "seed": slot[2], "rep": str(slot[3]), "status": status, "void_why": "x"}  # noqa: E731
put([mk(s_) for s_ in sl])
check("check: a ledger holding exactly the table's slots and LD-BATTERY-DONE is rc 0; a missing slot or no DONE line is rc 1",
      subprocess.run([sys.executable, os.path.join(HERE, "plan_brake_dial.py"), "check", "bdMA", led], capture_output=True).returncode == 0
      and (put([mk(s_) for s_ in sl[1:]]) or subprocess.run([sys.executable, os.path.join(HERE, "plan_brake_dial.py"), "check", "bdMA", led], capture_output=True).returncode == 1)
      and (put([mk(s_) for s_ in sl], tail=False) or subprocess.run([sys.executable, os.path.join(HERE, "plan_brake_dial.py"), "check", "bdMA", led], capture_output=True).returncode == 1))
put([mk(sl[0], "VOID-WITNESS"), mk(sl[1], "VOID-SEAT"), mk(sl[2], "VOID-WITNESS")] + [dict(mk(sl[3]), status="VALID")])
rr = lambda s_: subprocess.run([sys.executable, os.path.join(HERE, "plan_brake_dial.py"), "replace", "bdMA", led, s_[0], s_[1], s_[2], str(s_[3])], capture_output=True, text=True)  # noqa: E731
check("replace: a one-row VOID slot is replaced (reason on stdout), a VALID slot is not", rr(sl[0]).returncode == 0 and rr(sl[0]).stdout.strip() == "void-witness" and rr(sl[3]).returncode == 1)
put([mk(sl[0], "VOID-WITNESS"), mk(sl[0], "VOID-WITNESS"), mk(sl[1], "VOID-SEAT"), mk(sl[1], "VALID"), mk(sl[2], "VOID-WITNESS")])
check("replace: at most MAX_REPLACED (2) slots per stage hold two rows; the third void is not replaced", rr(sl[2]).returncode == 1)
shutil.rmtree(tmpd)
# ── the stub rows are the plan's rows ──
check("every (stage, arm) of the plan has stub rows that the scorer reads VALID with the plan's echo", all(sb.analyse(st, a, "1", 1, 0, *(lambda r: (r["drv"], r["cli"], r["srv"]))(g.make_row(st, a)))[0]["status"] == "VALID" for st in pb.STAGES for a in pb.STAGE_ARMS[st]))
# ── the wiring (static) ──
bat, run, env_sh = read("loopdiag_battery.sh"), read("loopdiag_run_all.sh"), read("loopdiag_brake_dial.sh")
check("battery: the bd plans set PBD and PRJ, read their tables and row parser through RJPY / RJSC, and no PRJ call still names plan_rejoin.py directly", 'PBD=1; PRJ=1' in bat and 'RJPY=./plan_brake_dial.py; RJSC=./s_brake_dial.py' in bat
      and 'python3 ./plan_rejoin.py' not in bat and 'parser="$RJSC"' in bat)
check("battery: the bd plans are declared machine=new (every arm runs the shipped default) and listed in the crlf guard", re.search(r"bdIA\|bdIR\|bdMA\|bdMR\|bdIrho\) MACHINE=new", bat) is not None and "crlf_guard plan_brake_dial.py s_brake_dial.py stub_rows_brake_dial.py test_plan_brake_dial.py test_s_brake_dial.py loopdiag_brake_dial.sh" in bat)
check("run_all: brake-dial-1 sets PBD and PRJ and PRJPY; the seams and budget gates read PRJPY; its parser tests are the two bd tests; the envelope is sourced; the rehearsal is allowed; the crlf guard lists the files",
      'brake-dial-1) PBD=1; PRJ=1; PRJPY=./plan_brake_dial.py' in run and 'python3 "$PRJPY" seams' in run and 'python3 "$PRJPY" budget' in run and "test_plan_brake_dial.py test_s_brake_dial.py; do" in run
      and 'source "$HERE/loopdiag_brake_dial.sh"' in run and 'PBD_REH=1; REHEARSE=0' in run and '[ "$PBD_REH" != 1 ] || REHEARSE=1' in run and "crlf_guard plan_brake_dial.py s_brake_dial.py" in run and 'python3 ./plan_rejoin.py' not in run)
check("run_all: the rejoin envelope is not sourced for brake-dial-1", '[ "$PRJ" != 1 ] || [ "$PBD" = 1 ] || source "$HERE/loopdiag_rejoin.sh"' in run)
check("envelope: P is checked to BE B's artefact, B and S must differ, install paths of equal length, rehearsal-check on a launch, AMENDMENT-BD.txt and BINSHA.txt, the per-stage min-stage rule, the decision from s_brake_dial.py final",
      all(k in env_sh for k in ('"${BDSHA[P]}" = "${BDSHA[B]}"', "ABORT-SEAT plan $PLAN: P (", "the seats' install paths differ in length", "plan_brake_dial.py rehearsal-check", "AMENDMENT-BD.txt", "plan_brake_dial.py min-stage", "s_brake_dial.py final", "LD-ALL-REHEARSAL-DONE",
                                 "ABORT-BUDGET", "TRUNCATED-ALL")))
cmds = sorted(set(re.findall(r"python3 \./plan_brake_dial\.py ([a-z-]+)", env_sh)) | set(re.findall(r'"\$RJPY" ([a-z-]+)', bat)))
check("envelope and battery: every plan_brake_dial.py command they call is implemented (and the list is not empty)", len(cmds) >= 12 and all(re.search(r'"' + c + '"', read("plan_brake_dial.py")) for c in cmds), cmds)
check("envelope: every s_brake_dial.py command is implemented", all(re.search(r'"' + c + '"', read("s_brake_dial.py")) for c in sorted(set(re.findall(r"s_brake_dial\.py ([a-z]+)", env_sh)))))
check("no CRLF in the new or edited files", all("\r" not in read(f) for f in ("plan_brake_dial.py", "s_brake_dial.py", "stub_rows_brake_dial.py", "test_plan_brake_dial.py", "test_s_brake_dial.py", "loopdiag_brake_dial.sh", "loopdiag_battery.sh", "loopdiag_run_all.sh")))
bash = shutil.which("bash")
if bash:
    for f in ("loopdiag_brake_dial.sh", "loopdiag_battery.sh", "loopdiag_run_all.sh"):
        check(f"bash -n {f}", subprocess.run([bash, "-n", os.path.join(HERE, f)], capture_output=True).returncode == 0)

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
