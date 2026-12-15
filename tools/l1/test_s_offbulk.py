#!/usr/bin/env python3
"""The off-Bulk guard's battery wiring in python (plan_offbulk.py's plan69-style verbs, sessions and budgets, stage C's table and T1 scorer, stage T's table and scorer, the T-count reader, s_offbulk's
smoke / report on stored-shape rows). The shell side (loopdiag_offbulk.sh and its hooks) is exercised by test_stubrun.py's plan `offbulk-*` cases."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FX = os.path.join(HERE, "fixtures", "offbulk")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:500]) if not ok else ""))
    if not ok:
        fails += 1


BASE, CAND = "a" * 40, "b" * 40
BLOCK = f"""## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: inflight-fix 8082d61a; fixes: model-fix-inflight-count; ledger rows: E15,K04; default-off arm: {{DEFAULT}}
- BASE: main {BASE} (merge base); CAND: {CAND}; engine tree: {"c" * 64}
- Law gauge: token ifd= (post-bound value); "ran" condition > 0 on each arm; direction CAND vs BASE up; BASE reading if the law is new -
- Stages: core A, R, P, M; extensions {{EXT}}
- Trade clauses: none
- Absolute clauses: held cells A c8 (E06); fixes an owed input? no
"""
tmp = tempfile.mkdtemp(prefix="obtest-")


def reg_file(default="no", ext="E, C"):
    p = os.path.join(tmp, "reg-%s-%s.md" % (default.replace("=", "_"), ext.replace(", ", "").replace("; ", "").replace(" ", "_")))
    open(p, "w", newline="\n").write(BLOCK.replace("{DEFAULT}", default).replace("{EXT}", ext))
    return p


def run(args, reg=None, env=None):
    e = dict(os.environ)
    e.pop("LD_TEST_SEAMS", None)
    e.pop("LD_OB_GROUPS", None)
    if reg:
        e["LD_OB_REG"] = reg
    e.update(env or {})
    r = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py")] + args, capture_output=True, text=True, env=e, cwd=HERE)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


R1 = reg_file()
R1MP = reg_file(ext="E, C; C cells c2-100, c8-100")      # the registration states stage C at c8 too (a closure that reads multipath, K05)
RD = reg_file("RWM_X=1")
# ---- sessions, budgets, start thresholds ---------------------------------------------------------------------------------------------------------
check("plain change: offbulk-1 = G + the core, offbulk-2 = the extensions, no offbulk-3", run(["stages", "offbulk-1"], R1)[1] == "g a r p m" and run(["stages", "offbulk-2"], R1)[1] == "e c" and run(["stages", "offbulk-3"], R1)[1] == "")
check("default-off change: offbulk-1 = both G stages, offbulk-2 = the core, offbulk-3 = the extensions", run(["stages", "offbulk-1"], RD)[1] == "g gz" and run(["stages", "offbulk-2"], RD)[1] == "a r p m" and run(["stages", "offbulk-3"], RD)[1] == "e c")
check("the rehearsal smokes every stage of every session", run(["stages", "all"], R1)[1] == "g a r p m e c" and run(["stages", "all"], RD)[1] == "g gz a r p m e c")
check("budgets (section 7): a plain offbulk-1 15 000 s at +4.5 h; default-off offbulk-1 7 320 s at +3 h and offbulk-2 15 080 s at +4.5 h; the rehearsal 4 500 s",
      run(["budget-token", "offbulk-1"], R1)[1] == "15000" and run(["hard-offset", "offbulk-1"], R1)[1] == str(int(4.5 * 3600)) and run(["budget-token", "offbulk-1"], RD)[1] == "7320"
      and run(["hard-offset", "offbulk-1"], RD)[1] == str(3 * 3600) and abs(int(run(["budget-token", "offbulk-2"], RD)[1]) - 15080) <= 40 and run(["budget-token", "offbulk-1-rehearsal"], R1)[1] == "4500")
check("the extension session's budget is installs + its rows (E 12 + 12 x 65 s, C 36 x 80 s per cell)", run(["budget-token", "offbulk-2"], R1)[1] == str(260 + 12 * 1 * 2 * 65 + 36 * 80 * 1), run(["budget-token", "offbulk-2"], R1))
check("a stage with under 1800 s left is not started; a replacement run needs 900 s", run(["min-stage", "A"], R1)[1] == "1800" and run(["min-repl"], R1)[1] == "900")
check("pins: LD_PIN_BASE / LD_PIN_CAND carry the registration's commit prefixes", run(["pin", "BASE"], R1)[1] == "LD_PIN_BASE" and run(["pin-prefix", "CAND"], R1)[1] == "b" * 8 and run(["pin-prefix", "BASE"], R1)[1] == "a" * 8)
check("a missing registration is refused (no defaults)", run(["stages", "offbulk-1"])[0] != 0)
# ---- plan / count / armspec / seat / strings -------------------------------------------------------------------------------------------------------
check("obA: 48 rows, obR 24, obP 24, obM 24, obE 24, obC 36 (c2 only)", [run(["count", p], R1)[1] for p in ("obA", "obR", "obP", "obM", "obE", "obC")] == ["48", "24", "24", "24", "24", "36"])
check("a default-off change runs three arms: obA has 72 rows", run(["count", "obA"], RD)[1] == "72")
check("smoke: one row per arm on the first cell (obA: B and C; obC: AM and AP)", run(["count", "obA", "smoke"], R1)[1] == "2" and run(["count", "obC", "smoke"], R1)[1] == "2" and run(["count", "obA", "smoke"], RD)[1] == "3")
check("armspec: obA 600 MB, obM carries RWM_DELTA=0.05, obC the nudged delta (AM = 0.49), obP the pacer", run(["armspec", "obA", "c2-100", "B"], R1)[1] == "600000000 200 auto"
      and run(["armspec", "obM", "c2-100", "C"], R1)[1].endswith("auto RWM_DELTA=0.05") and run(["armspec", "obC", "c2-100", "AM"], R1)[1].endswith("auto RWM_DELTA=0.49") and "RWM_PERF_RATE_MBIT=70" in run(["armspec", "obP", "c2-100", "B"], R1)[1])
check("an unknown slot is refused (rc 1 and UNKNOWN-ARM): a C arm on obA, a c8 cell on obR", run(["armspec", "obA", "c2-100", "AM"], R1)[0] == 1 and run(["armspec", "obR", "c8-100", "B"], R1)[0] == 1)
check("seat: B is BASE, C CAND; every stage C arm is CAND", run(["seat", "obA", "B"], R1)[1] == "BASE" and run(["seat", "obA", "C"], R1)[1] == "CAND" and run(["seat", "obC", "AM"], R1)[1] == "CAND" and run(["stage-seats", "C"], R1)[1] == "CAND" and run(["stage-seats", "A"], R1)[1] == "BASE CAND")
check("strings: both seats must hold RWM_STORE and the registered gauge token (the gauge lands on main first)", run(["strings", "BASE"], R1)[1].splitlines() == ["need RWM_STORE", "need ifd="] and run(["strings", "CAND"], R1)[1].splitlines() == ["need RWM_STORE", "need ifd="])
check("stage-plan and hint: G stages are plan obG (41d's stage under the flipped default: its own machine-table id) at bulk, the rest obX at their hint", run(["stage-plan", "g"], R1)[1] == "obG" and run(["stage-plan", "gz"], R1)[1] == "obG" and run(["stage-plan", "m"], R1)[1] == "obM" and run(["stage-hint", "g"], R1)[1] == "bulk" and run(["stage-hint", "r"], R1)[1] == "realtime")
# seams
rc, out, _ = run(["seams"], R1, {"LD_TEST_SEAMS": "1", "LD_OB_GROUPS": "2"})
check("seams: a changed group count is a seam (the envelope aborts ABORT-SEAM without LD_TEST_SEAMS=1), and none is silent by default", "N_GROUPS=2" in out and run(["seams"], R1)[1] == "" and run(["seams"], R1, {"LD_OB_GROUPS": "2"})[1] == "")
rc, out, _ = run(["count", "obA"], R1, {"LD_TEST_SEAMS": "1", "LD_OB_GROUPS": "2"})
check("LD_OB_GROUPS shrinks the tables only under the stub marker", out == "8" and run(["count", "obA"], R1, {"LD_OB_GROUPS": "2"})[1] == "48")

# ---- replace / check on a ledger --------------------------------------------------------------------------------------------------------------------
import plan_offbulk as po  # noqa: E402
rows = [{"cell": "c2-100", "arm": "B", "seed": "42", "rep": 1, "status": "VOID-NOREPAIR"}, {"cell": "c2-100", "arm": "C", "seed": "42", "rep": 1, "status": "NO_DATA"},
        {"cell": "c2-100", "arm": "C", "seed": "7", "rep": 1, "status": "VOID-INERT"}, {"cell": "c2-100", "arm": "B", "seed": "7", "rep": 1, "status": "VOID-RC"}, {"cell": "c2-100", "arm": "B", "seed": "42", "rep": 2, "status": "LIVE"}]
led = os.path.join(tmp, "ld.log")
open(led, "w", newline="\n").write("".join("P69ROW " + json.dumps(r) + "\n" for r in rows))
check("replace: a BASE witness void is re-run; a CAND crash never is (a finding); a CAND witness void and a BASE crash are", run(["replace", "obA", led, "c2-100", "B", "42", "1"], R1)[1] == "void-norepair"
      and run(["replace", "obA", led, "c2-100", "C", "42", "1"], R1)[0] == 1 and run(["replace", "obA", led, "c2-100", "C", "7", "1"], R1)[1] == "void-inert" and run(["replace", "obA", led, "c2-100", "B", "7", "1"], R1)[1] == "void-rc"
      and run(["replace", "obA", led, "c2-100", "B", "42", "2"], R1)[0] == 1)
many = [{"cell": "c2-100", "arm": "B", "seed": str(i), "rep": 1, "status": "VOID-WITNESS"} for i in range(4)] + [{"cell": "c2-100", "arm": "B", "seed": str(i), "rep": 1, "status": "LIVE"} for i in range(4)] + [{"cell": "c2-100", "arm": "B", "seed": "9", "rep": 1, "status": "VOID-WITNESS"}]
open(led, "w", newline="\n").write("".join("P69ROW " + json.dumps(r) + "\n" for r in many))
check("replace: the cap is 4 slots per stage", run(["replace", "obA", led, "c2-100", "B", "9", "1"], R1)[0] == 1)
tbl = po.stage_table("obR", po.parse_registration(open(R1).read()))
open(led, "w", newline="\n").write("".join("P69ROW " + json.dumps({"cell": c, "arm": a, "seed": sd, "rep": rp, "status": "LIVE"}) + "\n" for c, _, a, sd, rp in tbl) + "LD-BATTERY-DONE tag=ld\n")
check("check: rc 0 iff LD-BATTERY-DONE and a row for every slot", run(["check", "obR", led], R1)[0] == 0)
open(led, "w", newline="\n").write("".join("P69ROW " + json.dumps({"cell": c, "arm": a, "seed": sd, "rep": rp, "status": "LIVE"}) + "\n" for c, _, a, sd, rp in tbl[:-1]) + "LD-BATTERY-DONE tag=ld\n")
check("... and 1 whenever a slot is missing", run(["check", "obR", led], R1)[0] == 1)

# ---- stage C ------------------------------------------------------------------------------------------------------------------------------------------
import offbulk_c  # noqa: E402
check("C: six arms (P / 1.02 and P x 1.02 at Bulk, Auto, Realtime), 6 rows each = 36 per cell; 72 with c8", len(po.c_table()) == 36 and {r[2] for r in po.c_table()} == set(po.C_ARMS)
      and run(["count", "obC"], R1)[1] == "36" and run(["count", "obC"], R1MP)[1] == "72")      # the registration states C at c8 too (multipath read): 72
check("C: every group runs every arm once per cell; the confirmation run takes seeds 43 and 8", all(sum(1 for r in po.c_table() if r[3] == sd and r[4] == rp and r[2] == a) == 1 for sd, rp in (("42", 1), ("7", 1), ("42", 2)) for a in po.C_ARMS) and {r[3] for r in po.c_table(True)} == {"43", "8"})


def crow(arm, i, cell="c2-100", cpu=20.0):
    rng = random.Random(100 * i + sum(map(ord, arm)))
    return {"arm": arm, "cell": cell, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": 80 + rng.random(), "cpu_cli": cpu + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + rng.random()}


flat = [crow(a, i) for a in po.C_ARMS for i in range(6)]
res = offbulk_c.score_c(flat)
check("C: arms from one distribution read PASS at every preset (no step above d80)", res["verdict"] == "PASS" and set(res["presets"]) == {"Bulk@c2-100", "Auto@c2-100", "Realtime@c2-100"} and all(d["p"] > po.C_FAIL_P for d in res["presets"].values()), res["presets"])
step = [crow(a, i, cpu=20.0 + (6 if a == "AP" else 0)) for a in po.C_ARMS for i in range(6)]
res = offbulk_c.score_c(step)
check("C: a step in client CPU at the Auto nudge pair FAILs Auto only (family p <= 0.05 / 3), the other presets PASS", res["verdict"] == "FAIL" and res["fails"] == ["Auto@c2-100"], (res["verdict"], res["fails"]))
dnf = [dict(r, status="NO_DATA") if r["arm"] == "BM" else r for r in flat]
check("C: a preset with fewer than 3 usable rows per side is UNSCOREABLE, never a pass; DNFs are dropped", offbulk_c.score_c(dnf)["unscoreable"] == ["Bulk@c2-100"] and offbulk_c.score_c(dnf)["verdict"] == "PASS")

# ---- stage T ------------------------------------------------------------------------------------------------------------------------------------------
inv, ref = po.t_table()
check("T: 4 invocations (BASE and CAND at auto and realtime, 5 transfers each) and 16 refusal commands", len(inv) == 4 and all(len(x[2]) == 5 for x in inv) and len(ref) == 16 and {x[1] for x in inv} == {"auto", "realtime"})
good = {(s, h): [{"rc": 0, "mbps": 70.0 + i} for i in range(5)] for s in ("BASE", "CAND") for h in ("auto", "realtime")}
check("T: every transfer completes on both seats: PASS, goodput reported only", po.score_t(good)["verdict"] == "PASS")
bad = dict(good)
bad[("CAND", "auto")] = [dict(x, rc=1) if i == 2 else x for i, x in enumerate(good[("CAND", "auto")])]
check("T-complete: a CAND transfer that fails where every BASE transfer completed is ABS-FAIL", po.score_t(bad)["verdict"] == "ABS-FAIL")
bad2 = dict(bad)
bad2[("BASE", "auto")] = [dict(x, rc=1) if i == 0 else x for i, x in enumerate(good[("BASE", "auto")])]
check("... but not when BASE fails too (a BASE failure there is not a regression)", po.score_t(bad2)["verdict"] == "PASS")
check("T: fewer than 5 transfers a seat is UNSCOREABLE; a refusal not as registered is an ABS-FAIL", po.score_t({("BASE", "auto"): good[("BASE", "auto")][:3]})["verdict"] == "UNSCOREABLE"
      and po.score_t(good, {("CAND", "run", "window_coded_only"): {"rc": 0, "ok": False}})["verdict"] == "ABS-FAIL")

# ---- the T-count reader -------------------------------------------------------------------------------------------------------------------------------
import tcount  # noqa: E402
lines = open(os.path.join(FX, "diag_c2_excerpt.log")).read().splitlines()
r = tcount.read_tcount(lines)
check("T-count (BASE shape): infl / sout on flat pairs (count > 100 at both ticks), the median over the row", r["pairs"] >= 1 and 0.0 < r["ratio"] < 1.0, r)
cand = ["[DIAG] t=%d.0s p0:infl=%d/sinfl=0/bdp1(cap0) sout=2000 khr=1.00 ifd=%d rwz=0/0/m0 swp=0/0/m0" % (i, 1990 + i % 3, 1990 + i % 3) for i in range(12)]
r = tcount.read_tcount(cand)
check("T-count (S-1 / S shape): the same infl / sout on every arm, whatever `ifd=` prints (no ifd branch)", 0.99 < r["ratio"] < 1.01 and r["pairs"] == 11, r)
moving = ["[DIAG] t=%d.0s p0:infl=100/sinfl=0/bdp1(cap0) sout=%d khr=1.00" % (i, 1000 + 100 * i) for i in range(6)]
check("T-count: outstanding that moves by more than 20 between ticks, or sits at or under 100, reads None (no flat pair)", tcount.read_tcount(moving)["ratio"] is None and tcount.read_tcount(["[DIAG] t=1.0s p0:infl=5/sinfl=0/bdp1(cap0) sout=50", "[DIAG] t=2.0s p0:infl=5/sinfl=0/bdp1(cap0) sout=50"])["ratio"] is None)

# ---- the smoke check -----------------------------------------------------------------------------------------------------------------------------------
os.environ["LD_OB_REG"] = R1
import s_offbulk  # noqa: E402
sm = os.path.join(tmp, "smoke.log")
good_rows = [{"cell": "c2-100", "arm": a, "seed": "42", "rep": 1, "status": "LIVE", "stage": "A", "mbps": 80.0, "cpu_cli": 20.0, "cpu_srv": 25.0, "bytes": 600_000_000, "inorder_mean": 300.0, "problems": [], "dnf": False,
             "w69": {"cpu_cli_gb": 33.0, "cpu_srv_gb": 41.0, "inorder_mean_ms": 300.0}} for a in ("B", "C")]
open(sm, "w", newline="\n").write("".join("P69ROW " + json.dumps(r) + "\n" for r in good_rows))
out = []
check("smoke: B and C rows LIVE with non-null clause fields: SMOKE-PASS", s_offbulk.smoke("obA", sm, out.append) == 0 and out[-1] == "SMOKE-PASS", out)
open(sm, "w", newline="\n").write("".join("P69ROW " + json.dumps(dict(r, status="VOID-INERT", problems=["VOID-INERT: the law gauge did not run"]) if r["arm"] == "C" else r) + "\n" for r in good_rows))
out = []
check("smoke: a void row fails the rehearsal (ABORT-SMOKE)", s_offbulk.smoke("obA", sm, out.append) == 1 and out[-1].startswith("SMOKE-FAIL"), out)
sc = []
open(sm, "w", newline="\n").write("".join("P69ROW " + json.dumps(r) + "\n" for r in good_rows))
s_offbulk.stage_report("obA", [sm], sc.append)
check("the stage report prints rows, voids, the cells' readings and a zero stop record", any(x.startswith("OBREPORT stage=A") for x in sc) and any(x.startswith("OBCELL A/c2-100") for x in sc) and sc[-1] == "STOPS-OB count=0 rows=none" and any(x.startswith("OBORDER order=") for x in sc), sc)
check("the stage report prints the GUARD-U line of each non-paced stage-cell (paper 9.1; offbulk-v2: a report, decides=no)", any(x.startswith("GUARD-U stage=A cell=c2-100 delta=0.5 groups=") and x.endswith("decides=no") for x in sc), [x for x in sc if "GUARD-U" in x])

# ---- stage BL at the row parser: row_of reads the BL witnesses from the row's own logs (the unit of the void is plan_offbulk.witness_problems, test_plan_offbulk) --------------------------------------
os.environ.update(LD_OB_REG=os.path.join(FX, "untangle_reg.md"), LD_MACHINE="new")
import stubrun_gen as gen  # noqa: E402
_diag = gen.run_lines("c2", False, n=4)
_cli = [x for k_, ln in enumerate(_diag) for x in ([ln] + ([gen.hoff68(k_, 1, False, False)] if ln.startswith("[DIAG]") else []))]
_echo = "quinn congestion controller: BBR (RWM_QUIC_CC=bbr; the legacy default, overridden by the bbr_rs default, ADR-0086)"
_noecho = [ln for ln in _cli if gen.STOCK_ECHO not in ln]
_with, _without = _noecho + [_echo], _noecho
_rw, _ro = s_offbulk.row_of("obBL", "c2-100", "B", "42", 1, 0, 60, [], _with, [], 0, None), s_offbulk.row_of("obBL", "c2-100", "B", "42", 1, 0, 60, [], _without, [], 0, None)
_rg = s_offbulk.row_of("obBL", "c2-100", "B", "42", 1, 0, 60, [], [ln.replace("gate=off", "gate=on") for ln in _with], [], 0, None)
_rr = s_offbulk.row_of("obR", "c2-100", "B", "42", 1, 0, 60, [], _without, [], 0, None)
check("BL row reads [HOFF] gate=off and the client echo `quinn congestion controller: BBR (RWM_QUIC_CC=bbr`: both present -> bl_echo true, gates [off]; no echo -> bl_echo false; a gate=on [HOFF] reads gates [on]; stage R's rows never read bl_echo",
      _rw["w69"]["bl_echo"] is True and _rw["w69"]["gates"] == ["off"] and _ro["w69"]["bl_echo"] is False and _ro["w69"]["gates"] == ["off"] and _rg["w69"]["gates"] == ["on"] and "bl_echo" not in _rr["w69"] and _rw["stage"] == "BL" and _rw["seat"] == "BASE", (_rw["w69"].get("bl_echo"), _rw["w69"].get("gates")))
check("... and the row's void labels carry the BL witness only where it fails: the same logs without the echo (or with gate=on) add a VOID-WITNESS to BL's, stage R's rows of the same logs read none of it",
      "VOID-WITNESS" in _ro["void69"] and "VOID-WITNESS" in _rg["void69"] and not [x for x in po.witness_problems("BL", "c2-100", "B", dict(_rw["w69"], law=None), po.reg_from_env(), "new", ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"]) if "BL:" in x[1]]
      and [x for x in po.witness_problems("BL", "c2-100", "B", dict(_ro["w69"], law=None), po.reg_from_env(), "new", ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"]) if "BL:" in x[1]], (_ro["void69"], _rg["void69"]))

print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
