#!/usr/bin/env python3
"""Tests for plan_vm_knee.py (session vm-knee-1): tables and row counts, the one seat and its strings, the draw and its pinned seeds, row specs (the cap and turn env per arm), the budget arithmetic, the rehearsal check,
the seams, the replacement rule, and the wiring into loopdiag_battery.sh / loopdiag_run_all.sh / loopdiag_vm_knee.sh (static: those are bash and run only on the VM; their stub run is test_stubrun's, nightly).
Run: python3 test_plan_vm_knee.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_vm_knee as pk  # noqa: E402
import s_vm_knee as sk  # noqa: E402
import stub_rows_vm_knee as g  # noqa: E402

fails = 0
PLANS = tuple(pk.STAGE_PLAN[s] for s in pk.STAGES)


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, env=None):
    cp = subprocess.run([sys.executable, os.path.join(HERE, "plan_vm_knee.py"), *a], capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    return cp.returncode, cp.stdout.strip()


def read(f):
    return open(os.path.join(HERE, f), encoding="utf-8").read()


# ── stages, tables, counts ──
check("session vm-knee-1: stages KR, AD, KA in that order; plans knKR knAD knKA", cli("stages", "vm-knee-1") == (0, "kr ad ka") and PLANS == ("knKR", "knAD", "knKA") and cli("stage-plan", "ad") == (0, "knAD")
      and cli("session-name") == (0, "vm-knee-1"))
check("one seat, T: every arm of every stage runs it (a fresh copy in its slot); an unknown arm has none", cli("session-seats") == (0, "T") and all(cli("seat", a) == (0, "T") for a in pk.CAP_ARMS + pk.AD_ARMS) and cli("seat", "X")[0] == 1
      and {s: cli("stage-seats", s)[1] for s in pk.STAGES} == {"kr": "T", "ad": "T", "ka": "T"})
want_counts = {"knKR": {a: 6 for a in ("r02", "r04", "r06", "r08", "r10", "r12", "rN")}, "knKA": {a: 6 for a in ("r02", "r04", "r06", "r08", "r10", "r12", "rN")}, "knAD": {"t64": 6, "t1": 6, "t1c02": 6}}
for p, want in want_counts.items():
    got = {}
    for _, _, a, _, _ in pk.plan(p):
        got[a] = got.get(a, 0) + 1
    check(f"{p}: n = 6 per arm {sorted(want)}", got == want and pk.count_rows(p) == sum(want.values()) and cli("count", p) == (0, str(sum(want.values()))), got)
check("rows: 42 + 18 + 42 = 102", [pk.n_rows(s) for s in pk.STAGES] == [42, 18, 42])
check("smoke tables: one row per (stage, arm): 7 + 3 + 7", [pk.count_rows(p, True) for p in PLANS] == [7, 3, 7])
check("every row of a group shares the group's netem seed (paired arms); reps are 1..6; the plan line has six columns (cell store arm seed rep group)",
      all(len({sd for _, _, _, sd, rp in pk.plan(p) if rp == k}) == 1 for p in PLANS for k in range(1, 7)) and all(len(ln.split()) == 6 for ln in cli("plan", "knKR")[1].splitlines()) and cli("plan", "knKR")[1].splitlines()[0].split()[:2] == ["c2-100", "def"])
check("every stage is cell c2-100", all(c == "c2-100" for p in PLANS for c, *_ in pk.plan(p)))
# ── draws ──
for st in pk.STAGES:
    check(f"draw {st}: stable across calls and processes, seeds distinct per group, a KN-DRAW sha line",
          pk.draw_text(st) == pk.draw_text(st) and cli("draw", st)[1].count("seed=") == 6 and len({sd for _, sd, _ in pk.draw(st)}) == 6 and cli("draw", st)[1].splitlines()[-1] == f"KN-DRAW {st} sha256={pk.draw_sha(st)}")
check("registered seeds: DRAW_SEED 20261210 and ORDER_SEED 4217 (named in REGISTERED and the budget report)", pk.DRAW_SEED == 20261210 and pk.ORDER_SEED == 4217 and pk.REGISTERED["DRAW_SEED"] == 20261210
      and pk.REGISTERED["ORDER_SEED"] == 4217 and "order_seed=4217 draw_seed=20261210" in cli("budget-report")[1])
check("the registered netem seeds of the draw are pinned (random.Random('<DRAW_SEED>/<stage>').sample(range(100, 1000), 6))",
      {st: [sd for _, sd, _ in pk.draw(st)] for st in pk.STAGES} == {"kr": ["256", "986", "200", "307", "729", "498"], "ad": ["530", "994", "494", "402", "984", "733"], "ka": ["595", "908", "594", "410", "252", "353"]})
check("the arm order is randomised per group (not one order in every group) and is a permutation of the stage's arms", all(len({tuple(o) for _, _, o in pk.draw(st)}) > 1 and all(sorted(o) == sorted(pk.STAGE_ARMS[st]) for _, _, o in pk.draw(st)) for st in pk.STAGES))
check("order and slot are pure functions of ORDER_SEED (`kn-order:` / `kn-slot:` prefixes), the slot map is a bijection per group",
      all(pk.random_order(st, g_, pk.STAGE_ARMS[st]) == (lambda a: (random.Random(f"kn-order:4217:{st}:{g_}").shuffle(a), a)[1])(list(pk.STAGE_ARMS[st])) and sorted(pk.slot_map(st, g_).values()) == list(range(len(pk.STAGE_ARMS[st])))
          for st in pk.STAGES for g_ in range(6)))
check("slot CLI: `slot <plan> <group> <arm>` is the arm's slot, `slots` lists every arm; an unknown arm is rc 1",
      cli("slot", "knKR", "3", "r06") == (0, str(pk.slot_map("kr", 3)["r06"])) and len(cli("slots", "knKR", "3")[1].splitlines()) == 7 and cli("slot", "knAD", "3", "r06")[0] == 1)
# ── row specs ──
spec = lambda p, arm: cli("armspec", p, "c2-100", arm, "101", "1")  # noqa: E731
check("armspec KR: 100 MB, timeout 150, realtime, no blackout; the cap arms carry RWM_TEST_R_CAP=<cap>, the uncapped arm rN no env",
      all(spec("knKR", a) == (0, f"100000000 150 realtime - RWM_TEST_R_CAP={c:.2f}") for a, c in (("r02", 0.02), ("r04", 0.04), ("r06", 0.06), ("r08", 0.08), ("r10", 0.10), ("r12", 0.12))) and spec("knKR", "rN") == (0, "100000000 150 realtime -"))
check("armspec KA: auto 100 MB, timeout 150, RWM_EMIT_BATCH=0 in every arm, then the cap (none for rN)",
      all(spec("knKA", a) == (0, f"100000000 150 auto - RWM_EMIT_BATCH=0 RWM_TEST_R_CAP={c:.2f}") for a, c in (("r02", 0.02), ("r12", 0.12))) and spec("knKA", "rN") == (0, "100000000 150 auto - RWM_EMIT_BATCH=0"))
check("armspec AD: auto 600 MB, timeout 200; t64 (the shipped turn) has no env, t1 has RWM_EMIT_BATCH=0 and no cap, t1c02 has RWM_EMIT_BATCH=0 and RWM_TEST_R_CAP=0.02",
      spec("knAD", "t64") == (0, "600000000 200 auto -") and spec("knAD", "t1") == (0, "600000000 200 auto - RWM_EMIT_BATCH=0") and spec("knAD", "t1c02") == (0, "600000000 200 auto - RWM_EMIT_BATCH=0 RWM_TEST_R_CAP=0.02"))
check("AD's t1c02 is capped (0.02) and one-symbol; t64 is neither; the draw has the three arms in every group, paired on the group's seed", pk.arm_capped("ad", "t1c02") and pk.arm_cap("t1c02") == 0.02 and not pk.arm_capped("ad", "t1") and not pk.arm_capped("ad", "t64")
      and all(sorted(o) == ["t1", "t1c02", "t64"] for _, _, o in pk.draw("ad")) and all(len({sd for _, _, _, sd, rp in pk.plan("knAD") if rp == k}) == 1 for k in range(1, 7)))
check("no RWM_DELTA and no RWM_C_RELIABLE anywhere (rho = 1 via the harness default; the named point)", all("RWM_DELTA" not in spec(p, a)[1] and "RWM_C_RELIABLE" not in spec(p, a)[1] for p in PLANS for a in pk.STAGE_ARMS[pk.PLAN_STAGE[p]]))
check("armspec: an arm of the other stage (t64 at KR) or an unknown cell is rc 1; fewer than five arguments is rc 2", cli("armspec", "knKR", "c2-100", "t64", "1", "1")[0] == 1 and cli("armspec", "knKR", "c8-100", "r02", "1", "1")[0] == 1 and cli("armspec", "knKR", "c2-100", "r02")[0] == 2)
check("the stage tables agree with the plan doc: hint, rho, the turn each row must echo, D and delta of the derived rate", pk.STAGE_HINT == {"kr": "realtime", "ad": "auto", "ka": "auto"} and pk.STAGE_RHO == {"kr": "1", "ad": "1", "ka": "1"}
      and [pk.echo_want("kr", a) for a in pk.CAP_ARMS] == [1] * 7 and [pk.echo_want("ka", a) for a in pk.CAP_ARMS] == [64] * 7 and [pk.echo_want("ad", a) for a in pk.AD_ARMS] == [64] * 3
      and pk.D_OF == {"kr": 1.05, "ka": 1.02} and pk.DELTA_OF == {"kr": 50.0, "ka": 0.5} and pk.EPS == 0.0253 and pk.SIGMA2 == 2.90)
check("the cap helpers: the KR / KA cap arms and AD's t1c02 are capped; rN and AD's other arms are not", [pk.arm_capped("kr", a) for a in pk.CAP_ARMS] == [True] * 6 + [False] and [pk.arm_capped("ad", a) for a in pk.AD_ARMS] == [False, False, True])
check("B1: the emission-mode witness is RWM_EMIT_BATCH in [GATES] plus the client's batching echo: 0 / OFF in every KA arm and AD's t1, t1c02; 1 / ACTIVE (burst 64) in AD's t64; 1 and no echo in KR",
      all(pk.batch_want("ka", a) == ("0", "off") for a in pk.CAP_ARMS) and [pk.batch_want("ad", a) for a in pk.AD_ARMS] == [("1", "active"), ("0", "off"), ("0", "off")] and all(pk.batch_want("kr", a) == ("1", None) for a in pk.CAP_ARMS)
      and pk.BATCH_OFF == "emission batching OFF (RWM_EMIT_BATCH=0: per-symbol emission)" and pk.BATCH_ACTIVE == "emission batching ACTIVE" and pk.BATCH_ACTIVE_BURST == 64)
check("T's registered commit and reference sha are constants; the KN-SEAT line says whether a build reproduces the reference",
      pk.T_COMMIT == "c2191e49" and pk.T_REF_SHA == "b3bdda8bdeaf59b0e4d7561a1ffd2252e2ad9a91633d585c8e1e696228a5c92e" and cli("seat-line", pk.T_REF_SHA) == (0, f"KN-SEAT commit=c2191e49 sha={pk.T_REF_SHA} ref={pk.T_REF_SHA} reproduces=yes")
      and cli("seat-line", "f" * 64) == (0, f"KN-SEAT commit=c2191e49 sha={'f' * 64} ref={pk.T_REF_SHA} reproduces=no"))
# ── the seat and its strings ──
sc = cli("strings", "T")[1].splitlines()
check("strings: T must hold the three research seams (compiled in only with --features test-seams), the kc= gauge, the echo and the [HOFF] readout; nothing is forbidden",
      all(f"need {s}" in sc for s in ("RWM_TEST_R_CAP", "RWM_TEST_TURN", "RWM_TEST_NO_BRAKE", "kc=", "turn from the dial", "[HOFF] t=", "spare_bind=")) and not any(x.startswith("forbid") for x in sc))
check("pin-sha stays EMPTY in the tracked tree (the rehearsal's BINSHA.txt registers T's sha)", cli("pin-sha", "T") == (0, ""))
# ── budget ──
check("row seconds: KR 30, KA 30 (Auto 100 MB priced at 30 s), AD 80", pk.ROW_S == {"kr": 30, "ka": 30, "ad": 80})
w = pk.worst_s()
check("worst case = installs 260 + rows (1 260 + 1 440 + 1 260 = 3 960) + 3 x 200 replacements (one per stage) = 4 820 s, within the 2 h cap (7 200 s)", w == 260 + 3960 + 600 == 4820 and w <= pk.SESSION_CAP_S == 7200
      and cli("budget", "vm-knee-1") == (0, "4820"))
check("the replacement allowance covers the cap: one replaced row (the dearest, 80 s) fits one 200 s allowance", pk.MAX_REPLACED * max(pk.ROW_S.values()) <= pk.REPLACEMENT_S and pk.MAX_REPLACED == 1)
check("the hard offsets follow the rule (worst case + 1 200 s, rounded up to 600 s): 6 600 s, 6 000 s for the rehearsal, within the cap",
      pk.HARD_OFFSET_S["vm-knee-1"] == pk.offset_rule_s(w) == 6600 and pk.HARD_OFFSET_S["vm-knee-1-rehearsal"] == pk.offset_rule_s(pk.rehearsal_s()) == 6000
      and max(pk.HARD_OFFSET_S.values()) <= pk.SESSION_CAP_S and cli("hard-offset", "vm-knee-1") == (0, "6600"))
check("rehearsal budget = installs + tools tests + one row per (stage, arm) at its row seconds (= 4 220)", pk.rehearsal_s() == 260 + 3300 + (7 * 30 + 3 * 80 + 7 * 30) == 4220 and cli("budget", "vm-knee-1-rehearsal") == (0, "4220"))
check("every stage is startable in order in the worst case (reachable): each stage's left >= its min-stage", all(ln.endswith("ok") for ln in cli("reachable", "vm-knee-1")[1].splitlines()) and len(cli("reachable", "vm-knee-1")[1].splitlines()) == 3)
check("min-stage = max(1800, the stage's seconds + 600): KR 1860, AD 2040, KA 1860", [pk.min_stage_s(s) for s in ("kr", "ad", "ka")] == [1860, 2040, 1860] and cli("min-stage", "kr") == (0, "1860"))
check("budget-report prints the per-stage lines", len(cli("budget-report")[1].splitlines()) == 1 + 3 + 2)
check("every row's timeout stays under the battery's per-row bound (loopdiag_battery.sh LD_BLOCK_ROW_S default)", max(pk.STAGE_TIMEOUT_S.values()) + 15 <= int(re.search(r'LD_BLOCK_ROW_S:-(\d+)', read("loopdiag_battery.sh")).group(1)))
# ── the rehearsal check ──
tmp = tempfile.mkdtemp(prefix="kn-reh-")
for st in pk.STAGES:
    os.makedirs(os.path.join(tmp, st))
    open(os.path.join(tmp, st, "REHEARSAL-PASS"), "w").write("")
shas = {"T": "a" * 64}
open(os.path.join(tmp, "BINSHA.txt"), "w").write("".join(f"{v}  /dev/shm/x/bin-{k}/raptorpath  seat={k}\n" for k, v in shas.items()))
amend = "".join(f"KN-DRAW {st} sha256={pk.draw_sha(st)}\n" for st in pk.STAGES)
open(os.path.join(tmp, "AMENDMENT-KN.txt"), "w").write("AMENDMENT-KN plan vm-knee-1 rehearsal\n" + amend)
env_sha = {"LD_BIN_SHA_T": "a" * 64}
rc, out = cli("rehearsal-check", tmp, "vm-knee-1", env=env_sha)
check("rehearsal-check: a complete run dir with the given sha is REHEARSAL-OK", (rc, out) == (0, "REHEARSAL-OK"), out)
rc, out = cli("rehearsal-check", tmp, "vm-knee-1", env={"LD_BIN_SHA_T": "c" * 64})
check("rehearsal-check: a launch sha that is not the registered one is ABORT-REHEARSAL-KN naming the seat", rc == 1 and out.startswith("ABORT-REHEARSAL-KN") and "seat T" in out, out)
check("rehearsal-check: no run dir is an abort", cli("rehearsal-check", "", "vm-knee-1")[0] == 1 and cli("rehearsal-check", os.path.join(tmp, "nope"), "vm-knee-1")[0] == 1)
os.remove(os.path.join(tmp, "ad", "REHEARSAL-PASS"))
rc, out = cli("rehearsal-check", tmp, "vm-knee-1", env=env_sha)
check("rehearsal-check: a stage without its REHEARSAL-PASS is an abort", rc == 1 and "stage ad" in out, out)
open(os.path.join(tmp, "ad", "REHEARSAL-PASS"), "w").write("")
open(os.path.join(tmp, "AMENDMENT-KN.txt"), "w").write(amend.replace(pk.draw_sha("ka"), "0" * 64))
rc, out = cli("rehearsal-check", tmp, "vm-knee-1", env=env_sha)
check("rehearsal-check: a launch whose draw differs from the rehearsal's recorded one is an abort", rc == 1 and "stage ka" in out and "draw" in out, out)
open(os.path.join(tmp, "AMENDMENT-KN.txt"), "w").write(amend)
open(os.path.join(tmp, "BINSHA.txt"), "w").write("")
rc, out = cli("rehearsal-check", tmp, "vm-knee-1", env=env_sha)
check("rehearsal-check: a BINSHA.txt without seat T is an abort", rc == 1 and "seat T" in out, out)
shutil.rmtree(tmp)
# ── seams ──
check("seams: none at the registered design; LD_HARD_MIN_S / LD_ROW_BYTES (env) and a changed constant are reported", cli("seams") == (0, "") and "LD_HARD_MIN_S" in cli("seams", env={"LD_HARD_MIN_S": "1"})[1] and "LD_ROW_BYTES" in cli("seams", env={"LD_ROW_BYTES": "1"})[1])
src = read("plan_vm_knee.py")
mut = tempfile.mkdtemp(prefix="kn-mut-")
open(os.path.join(mut, "plan_vm_knee.py"), "w", encoding="utf-8").write(src.replace('N_GROUPS = {"kr": 6,', 'N_GROUPS = {"kr": 2,').replace("ORDER_SEED = 4217", "ORDER_SEED = 1"))
cp = subprocess.run([sys.executable, "plan_vm_knee.py", "seams"], capture_output=True, text=True, cwd=mut)
check("seams: a shrunk N_GROUPS and a changed ORDER_SEED are reported", "N_GROUPS[kr]=2" in cp.stdout and "ORDER_SEED=1" in cp.stdout, cp.stdout + cp.stderr)
shutil.rmtree(mut)
check("armspec honours the LD_ROW_BYTES seam only under LD_TEST_SEAMS=1", cli("armspec", "knAD", "c2-100", "t64", "1", "1", env={"LD_ROW_BYTES": "5"}) == (0, "600000000 200 auto -") and cli("armspec", "knAD", "c2-100", "t64", "1", "1", env={"LD_ROW_BYTES": "5", "LD_TEST_SEAMS": "1"}) == (0, "5 200 auto -"))
# ── the ledger side (replace / check) ──
tmpd = tempfile.mkdtemp(prefix="kn-led-")
led = os.path.join(tmpd, "ld.log")


def put(rows, tail=True):
    open(led, "w").write("\n".join("RJROW " + json.dumps(r, sort_keys=True) for r in rows) + "\n" + ("LD-BATTERY-DONE tag=ld blocks=1\n" if tail else ""))


sl = [(c, a, sd, rp) for c, _, a, sd, rp in pk.plan("knAD")]
mk = lambda slot, status="VALID": {"cell": slot[0], "arm": slot[1], "seed": slot[2], "rep": str(slot[3]), "status": status, "void_why": "x"}  # noqa: E731
run = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "plan_vm_knee.py"), *a], capture_output=True, text=True)  # noqa: E731
put([mk(s_) for s_ in sl])
check("check: a ledger holding exactly the table's slots and LD-BATTERY-DONE is rc 0; a missing slot or no DONE line is rc 1",
      run("check", "knAD", led).returncode == 0 and (put([mk(s_) for s_ in sl[1:]]) or run("check", "knAD", led).returncode == 1) and (put([mk(s_) for s_ in sl], tail=False) or run("check", "knAD", led).returncode == 1))
put([mk(sl[0], "VOID-WITNESS"), mk(sl[1], "VOID-SEAT")] + [mk(sl[3])])
rr = lambda s_: run("replace", "knAD", led, s_[0], s_[1], s_[2], str(s_[3]))  # noqa: E731
check("replace: a one-row VOID slot is replaced (reason on stdout), a VALID slot is not", rr(sl[0]).returncode == 0 and rr(sl[0]).stdout.strip() == "void-witness" and rr(sl[3]).returncode == 1)
put([mk(sl[0], "VOID-WITNESS"), mk(sl[0], "VALID"), mk(sl[1], "VOID-SEAT")])
check("replace: at most MAX_REPLACED (1) slot per stage holds two rows; the next void is not replaced", rr(sl[1]).returncode == 1)
shutil.rmtree(tmpd)
# ── the stub rows are the plan's rows ──
check("every (stage, arm) of the plan has stub rows that the reader reads VALID", all(sk.analyse(st, a, "1", 1, 0, *(lambda r: (r["drv"], r["cli"], r["srv"]))(g.make_row(st, a)))[0]["status"] == "VALID" for st in pk.STAGES for a in pk.STAGE_ARMS[st]))
# ── the wiring (static) ──
bat, run_all, env_sh = read("loopdiag_battery.sh"), read("loopdiag_run_all.sh"), read("loopdiag_vm_knee.sh")
check("battery: the kn plans set PKN and PRJ, read their tables and row parser through RJPY / RJSC, are declared machine=new and listed in the crlf guard",
      'PKN=1; PRJ=1' in bat and '[ "$PKN" != 1 ] || { RJPY=./plan_vm_knee.py; RJSC=./s_vm_knee.py; }' in bat and re.search(r"knKR\|knAD\|knKA\) MACHINE=new", bat) is not None
      and "crlf_guard plan_vm_knee.py s_vm_knee.py stub_rows_vm_knee.py test_plan_vm_knee.py test_s_vm_knee.py loopdiag_vm_knee.sh" in bat)
check("run_all: vm-knee-1 sets PKN and PRJ and PRJPY; its parser tests are the two kn tests; the envelope is sourced and the rejoin one is not; the rehearsal is allowed; the crlf guard lists the files",
      'vm-knee-1) PKN=1; PRJ=1; PRJPY=./plan_vm_knee.py' in run_all and "test_plan_vm_knee.py test_s_vm_knee.py; do" in run_all and 'source "$HERE/loopdiag_vm_knee.sh"' in run_all
      and '[ "$PKN" = 1 ] || [ "$PRJ" != 1 ] || [ "$PBD" = 1 ] || source "$HERE/loopdiag_rejoin.sh"' in run_all and 'PKN_REH=1; REHEARSE=0' in run_all and '[ "$PKN_REH" != 1 ] || REHEARSE=1' in run_all
      and "crlf_guard plan_vm_knee.py s_vm_knee.py" in run_all and '[ "$PBD" != 1 ] && [ "$PKN" != 1 ]' in run_all)
check("envelope: one seat T (no P seat), rehearsal-check on a launch, AMENDMENT-KN.txt and BINSHA.txt, the per-stage min-stage rule, the reported lines from s_vm_knee.py final, no decision label",
      all(k in env_sh for k in ("plan_vm_knee.py rehearsal-check", "AMENDMENT-KN.txt", "plan_vm_knee.py min-stage", "s_vm_knee.py final", "LD-ALL-REHEARSAL-DONE", "ABORT-BUDGET", "TRUNCATED-ALL", "KN-SESSION"))
      and "BD-" not in env_sh and "KNSHA[P]" not in env_sh and "DECISION" not in env_sh)
cmds = sorted(set(re.findall(r"python3 \./plan_vm_knee\.py ([a-z-]+)", env_sh)) | set(re.findall(r'"\$RJPY" ([a-z-]+)', bat)))
check("envelope and battery: every plan_vm_knee.py command they call is implemented (and the list is not empty)", len(cmds) >= 10 and all(re.search(r'"' + c + '"', read("plan_vm_knee.py")) for c in cmds), cmds)
check("envelope: every s_vm_knee.py command is implemented", all(re.search(r'"' + c + '"', read("s_vm_knee.py")) for c in sorted(set(re.findall(r"s_vm_knee\.py ([a-z]+)", env_sh)))))
check("no CRLF in the new or edited files", all("\r" not in read(f) for f in ("plan_vm_knee.py", "s_vm_knee.py", "stub_rows_vm_knee.py", "test_plan_vm_knee.py", "test_s_vm_knee.py", "loopdiag_vm_knee.sh", "loopdiag_battery.sh", "loopdiag_run_all.sh")))
bash = shutil.which("bash")
if bash:
    for f in ("loopdiag_vm_knee.sh", "loopdiag_battery.sh", "loopdiag_run_all.sh"):
        check(f"bash -n {f}", subprocess.run([bash, "-n", os.path.join(HERE, f)], capture_output=True).returncode == 0)

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
