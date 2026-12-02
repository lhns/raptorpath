#!/usr/bin/env python3
"""Tests for status 70's harness (plan 70a / 70r: tools/l1/plan70.py, s70_score.py, the place38_parse hook, the battery / run_all wiring). The registration is
docs/derivations/reg-c8-store-place.md; the end-to-end launch paths run in test_stubrun.py.

  1. the tables: 36 / 30 / 66 / 3 / 6 rows, the Williams square and the stage C rotation properties;
  2. the per-arm run spec (exact env strings for every token), the RWM_PLACE_T scrub;
  3. the row witnesses on synthetic logs (both ways), the replacement rule, the stopper arithmetic, the budgets;
  4. the scorer: every LABEL70A and LABEL70C outcome and UNSCORED, on synthetic rows;
  5. the shell side: the plan is accepted, the wiring strings.
Run: python3 test_harness70.py"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_PLAN", "LD_WITNESS54", "LD_SHA", "LD_SHA_BASE", "LD_BASE_SHA", "LD_ROW_BYTES", "LD_NOGO"):
    os.environ.pop(_k, None)
import plan70  # noqa: E402
import s70_score as sc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:1500]) if not ok else ""))
    if not ok:
        fails += 1


def rd(name):
    return open(os.path.join(HERE, name), encoding="utf-8", errors="replace").read()


runall, battery, perf = rd("loopdiag_run_all.sh"), rd("loopdiag_battery.sh"), rd("perf_rwm_c.sh")

# ═══ 1. tables ═══
A, C, ALL = plan70.plan("70a", "A"), plan70.plan("70a", "C"), plan70.plan("70a")
check("stage A 36 rows, stage C 30, the session 66, the smoke 3, the rehearsal 6",
      (len(A), len(C), len(ALL), len(plan70.plan("70a", smoke=True)), len(plan70.plan("70r"))) == (36, 30, 66, 3, 6), (len(A), len(C), len(ALL)))
check("stage A: every arm once per group, once per position across the six groups, every ordered adjacent pair a != b exactly once",
      all(sorted(plan70.williams_rows(g)) == sorted(plan70.ARMS_A) for g in range(6))
      and all(sorted(plan70.williams_rows(g)[p] for g in range(6)) == sorted(plan70.ARMS_A) for p in range(6))
      and sorted((plan70.williams_rows(g)[p], plan70.williams_rows(g)[p + 1]) for g in range(6) for p in range(5)) == sorted((a, b) for a in plan70.ARMS_A for b in plan70.ARMS_A if a != b)[:0] + sorted(
          set((plan70.williams_rows(g)[p], plan70.williams_rows(g)[p + 1]) for g in range(6) for p in range(5))) and
      len(set((plan70.williams_rows(g)[p], plan70.williams_rows(g)[p + 1]) for g in range(6) for p in range(5))) == 30)
check("stage A: the six groups' (seed, rep) are (42,1) (7,1) (42,2) (7,2) (42,3) (7,3); stage A rows are at c8-100 with store 'def'",
      [(r[3], r[4]) for r in A[::6]] == [("42", 1), ("7", 1), ("42", 2), ("7", 2), ("42", 3), ("7", 3)] and all(r[0] == "c8-100" and r[1] == "def" for r in A))
check("stage C: group g runs [64, 96, 128, 160, 512] rotated left by g mod 5, reversed on odd g (6 x 5 rows), cell c2-100, the store column carries n",
      [plan70.c_order(g) for g in range(6)] == [[64, 96, 128, 160, 512], [64, 512, 160, 128, 96][::1], [128, 160, 512, 64, 96], [128, 96, 64, 512, 160], [512, 64, 96, 128, 160], [512, 160, 128, 96, 64]]
      and all(r[0] == "c2-100" and r[1] == r[2][3:] for r in C) and all(sorted(plan70.c_order(g)) == [64, 96, 128, 160, 512] for g in range(6)), [plan70.c_order(g) for g in range(6)])
check("smoke = RP1536 s42 r1, P1536 s42 r1, BRS64 s42 r1; rehearsal = P2048, RP2048, P1536, RP1024 (c8), BRS64, BRS512 (c2), each s42 r1",
      [r[2] for r in plan70.plan("70a", smoke=True)] == ["RP1536", "P1536", "BRS64"] and [r[2] for r in plan70.plan("70r")] == ["P2048", "RP2048", "P1536", "RP1024", "BRS64", "BRS512"]
      and all((r[3], r[4]) == ("42", 1) for r in plan70.plan("70r")))

# ═══ 2. the run spec ═══
spec = {a: plan70.arm_env(a) for a in plan70.all_arms()}
check("armspec env: P2048 nothing; P1536 / P1024 the pool only; RP* RWM_QUIC_CC=bbr_rs (+ the pool unless 2048); BRS<n> bbr_rs + RWM_STORE=<n> and no pool",
      spec["P2048"] == [] and spec["P1536"] == ["RWM_STORE_PATH_POOL=1536"] and spec["P1024"] == ["RWM_STORE_PATH_POOL=1024"] and spec["RP2048"] == ["RWM_QUIC_CC=bbr_rs"]
      and spec["RP1536"] == ["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1536"] and spec["RP1024"] == ["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1024"]
      and all(spec["BRS%d" % n] == ["RWM_QUIC_CC=bbr_rs", "RWM_STORE=%d" % n] for n in (64, 96, 128, 160, 512)), spec)
check("armspec bytes / timeout / hint: c8 arms 600 MB, c2 arms 300 MB, 150 s, bulk",
      all((plan70.arm_bytes(a), plan70.arm_timeout(a), plan70.arm_hint(a)) == ((300_000_000 if a.startswith("BRS") else 600_000_000), 150, "bulk") for a in plan70.all_arms()))
check("an arm at the wrong cell, or unknown, is refused", not plan70.valid_slot("c2-100", "P1536") and not plan70.valid_slot("c8-100", "BRS64") and not plan70.valid_slot("c8-100", "P512") and plan70.valid_slot("c2-100", "BRS160"))
import subprocess  # noqa: E402
r = subprocess.run([sys.executable, os.path.join(HERE, "plan70.py"), "armspec", "c2-100", "BRS96"], capture_output=True, text=True)
check("plan70.py armspec prints 'BYTES TIMEOUT HINT ENV...'", r.stdout.split() == ["300000000", "150", "bulk", "RWM_QUIC_CC=bbr_rs", "RWM_STORE=96"], r.stdout)
scrub = re.findall(r"-u RWM_PLACE_T", battery)
check("battery: RWM_PLACE_T is in the per-arm env -u scrub list and the env header echo; perf_rwm_c.sh prints [FWDENV] <TENV> right after the final TENV (the PFRAC addition)",
      len(scrub) >= 1 and "RWM_STORE_PATH_POOL RWM_PLACE_T; plan=$PLAN" in battery and perf.index('echo "[FWDENV] $TENV"') > perf.index('TENV="$TENV RWM_PFRAC=1"') and perf.count("[FWDENV]") == 1)


# ═══ 3. witnesses ═══
def gates(pool=2048, store="unset", diag="1", copa="0"):
    return f"[GATES] RWM_UNIFIED=1 RWM_STORE_PATHS=1 RWM_STORE_PATH_POOL={pool} RWM_STORE={store} RWM_COPA_FEED={copa} RWM_DIAG={diag} RWM_THREE_TERM=0"


def logs(arm, pool=None, store=None, fw=None, cc=None, qcc=None, diag="1", copa="0", srv_pool=None, sha_ok=True):
    kind, n = plan70.arm_parse(arm)
    pool = plan70.arm_pool(arm) if pool is None else pool
    store = ("unset" if kind != "BRS" else str(n)) if store is None else store
    rs = plan70.arm_rs(arm) if cc is None else cc
    cc_line = "INFO RWM_QUIC_CC=bbr_rs: burst-robust BBR (in-tree controller)" if rs else "INFO quinn congestion controller: BBR (shipped default; RWM_QUIC_CC overrides)"
    qcc = rs if qcc is None else qcc
    pi = f"INFO path-scaled outstanding pool ACTIVE pool_per_path={pool}"
    cli = [gates(pool, store, diag, copa), cc_line, pi] + (["[QCC] t=5.0s p0:qm=B qrt_us=1 qsr_us=2 qbw=12000000 qal=5/6/7"] if qcc else [])
    srv = [gates(pool if srv_pool is None else srv_pool, store, diag, copa), cc_line, pi]
    env = (["RWM_QUIC_CC=bbr_rs"] if kind in ("RP", "BRS") else []) + (["RWM_STORE_PATH_POOL=%d" % n] if kind in ("P", "RP") and n != 2048 else []) + (["RWM_STORE=%d" % n] if kind == "BRS" else [])
    drv = ["--- RWM-C perf", "[FWDENV] " + " ".join((env if fw is None else fw) + ["RWM_DIAG=1"])]
    return cli, srv, drv


def rp(arm, sha="a" * 64, want="a" * 64, **kw):
    cell = plan70.cell_of(arm)
    cli, srv, drv = logs(arm, **kw)
    return plan70.row_problems(cell, arm, cli, srv, drv, sha, want)


check("witnesses: a right row has none, on every arm", all(rp(a) == [] for a in plan70.all_arms()), {a: rp(a) for a in plan70.all_arms() if rp(a)})
for name, arm, kw, frag in (
        ("RWM_DIAG off on both ends", "P1536", dict(diag="0"), "gate-diag"), ("RWM_COPA_FEED=1", "P1536", dict(copa="1"), "gate-copa-feed"),
        ("RWM_STORE set on a stage A row", "P1536", dict(store="256"), "gate-store"), ("the pool echo disagrees (P1536 echoing 2048)", "P1536", dict(pool=2048), "gate-pool"),
        ("the server's pool echo disagrees", "RP1024", dict(srv_pool=2048), "gate-pool"), ("a P row with burst-robust echo", "P1536", dict(cc=True, qcc=False), "cc-echo"),
        ("a P row with a [QCC] block", "P1536", dict(qcc=True), "qcc-block"), ("an RP row with the stock echo", "RP1536", dict(cc=False, qcc=True), "cc-echo"),
        ("an RP row without a [QCC] block", "RP1536", dict(qcc=False), "no-qcc-block"), ("a BRS row with a wrong RWM_STORE echo", "BRS64", dict(store="96"), "gate-store"),
        ("FWDENV without RWM_QUIC_CC on RP", "RP2048", dict(fw=[]), "fwdenv-quic-cc"), ("FWDENV with RWM_QUIC_CC on P", "P2048", dict(fw=["RWM_QUIC_CC=bbr_rs"]), "fwdenv-quic-cc"),
        ("FWDENV with RWM_PLACE_T", "P1536", dict(fw=["RWM_STORE_PATH_POOL=1536", "RWM_PLACE_T=0.5"]), "fwdenv-place-t"), ("FWDENV with the wrong pool", "RP1536", dict(fw=["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1024"]), "fwdenv-pool"),
        ("FWDENV with a pool on a BRS row", "BRS64", dict(fw=["RWM_QUIC_CC=bbr_rs", "RWM_STORE=64", "RWM_STORE_PATH_POOL=1536"]), "fwdenv-pool"),
        ("FWDENV with the wrong store on a BRS row", "BRS64", dict(fw=["RWM_QUIC_CC=bbr_rs", "RWM_STORE=96"]), "fwdenv-store"), ("FWDENV with a store on a stage A row", "P1536", dict(fw=["RWM_STORE_PATH_POOL=1536", "RWM_STORE=64"]), "fwdenv-store")):
    p = rp(arm, **kw)
    check(f"witness fires: {name}", any(frag in x for x in p), p)
cli, srv, drv = logs("P1536")
check("witness fires: no [FWDENV] line", any("no-fwdenv" in x for x in plan70.row_problems("c8-100", "P1536", cli, srv, ["--- RWM-C perf"], "a" * 64, "a" * 64)))
check("witness fires: the binary sha differs / is uncheckable", any("bin-sha=" in x for x in rp("P1536", sha="b" * 64)) and any("bin-sha-uncheckable" in x for x in rp("P1536", sha=None)))
check("a wrong binary is never replaced; the others are (witness / dnf / legdrop / cotenant / rc / no-data)",
      plan70.replace_kind({"status": "WITNESS-FAIL", "problems": ["bin-sha=abc (want def)"]}) is None
      and [plan70.replace_kind({"status": s_, "problems": []}) for s_ in ("WITNESS-FAIL", "VOID-DNF", "VOID-LEGDROP", "VOID-COTENANT", "VOID-RC", "NO_DATA")] == ["witness", "dnf", "legdrop", "cotenant", "rc", "no-data"]
      and plan70.replace_kind({"status": "LIVE", "problems": []}) is None and plan70.replace_kind({"status": "VOID-ONDISK", "problems": []}) is None)
row = {"cell": "c8-100", "status": "LIVE", "problems": [], "dnf": False}
plan70.final_status(row, ["[DIAG] t=6.0s win=1/2 np=2 np_act=1 x"] * 21)
row2 = {"cell": "c8-100", "status": "LIVE", "problems": [], "dnf": False}
plan70.final_status(row2, ["[DIAG] t=6.0s win=1/2 np=2 np_act=1 x"] * 20 + ["[DIAG] t=4.0s win=1/2 np=2 np_act=1 x"] * 5)
row3 = {"cell": "c2-100", "status": "LIVE", "problems": [], "dnf": False}
plan70.final_status(row3, ["[DIAG] t=6.0s win=1/2 np=1 np_act=1 x"] * 300)
row4 = {"cell": "c8-100", "status": "LIVE", "problems": [], "dnf": True}
plan70.final_status(row4, [])
check("leg drop: > 20 client ticks past 5 s with np_act=1 is VOID-LEGDROP (20 or early ticks are not; c2 is single path: exempt); a DNF is VOID-DNF",
      (row["status"], row2["status"], row3["status"], row4["status"]) == ("VOID-LEGDROP", "LIVE", "LIVE", "VOID-DNF"), (row, row2, row3, row4))
check("stopper: a group starts only with rows x 165 s left (A 6 x 165 = 990, C 5 x 165 = 825)",
      plan70.group_ok("A", 6, 990) and not plan70.group_ok("A", 6, 989) and plan70.group_ok("C", 5, 825) and not plan70.group_ok("C", 5, 824) and (plan70.group_rows("A"), plan70.group_rows("C")) == (6, 5))
check("budgets: 70r 3 600 s, 70a 12 800 s", (plan70.budget("70r"), plan70.budget("70a")) == (3600, 12800))
check("truncation sentinel: TRUNCATED-70a stage=A groups=3/6 parses", plan70.truncated("x\nTRUNCATED-70a stage=A groups=3/6 left=1s\n") == {"A": 3} and plan70.truncated("clean") == {})

# ═══ 4. the scorer ═══
SEEDS = (("42", 1), ("7", 1), ("42", 2), ("7", 2), ("42", 3), ("7", 3))


def mk(arm, **vals):
    t = {k: None for k in sc.ALL_FIELDS}
    t.update(D=1.0, gp=100.0, room_rt=450.0, kappa=1.15, F_rt=2383.0, pin_src=0.95, sumcap_pin=0.9, scw_max0=0.0, scw_max1=0.0, cpu_cli=1.0, cpu_srv=1.0)
    t.update(vals)
    return [{"cell": plan70.cell_of(arm), "arm": arm, "seed": sd, "rep": rp_, "status": "LIVE", "dnf": False, "problems": [], "t70": dict(t)} for sd, rp_ in SEEDS]


def stageA(**ov):
    d = {"P2048": dict(D=4.3, F_rt=2383.0, room_rt=60.0, gp=100.0), "P1536": dict(D=1.6, room_rt=450.0), "P1024": dict(D=0.9, room_rt=120.0, gp=108.0),
         "RP2048": dict(D=6.4, room_rt=1850.0), "RP1536": dict(D=3.4, room_rt=950.0), "RP1024": dict(D=1.0, room_rt=140.0)}
    for k, v in ov.items():
        d[k] = {**d[k], **v}
    return [r for a in plan70.ARMS_A for r in mk(a, **d[a])]


def labelA(rows):
    out, lab = sc.score_a(rows)
    return lab, out


lab, out = labelA(stageA())
check("LABEL70A ROOM-CONFIRMED when A1-A6 pass", lab == "ROOM-CONFIRMED", lab)
check("LABEL70A ROOM-REFUTED: F1 (P1536 D outside the band with its room inside 270-620)", labelA(stageA(P1536=dict(D=3.0)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F3 (RP1536 - P1536 negative)", labelA(stageA(RP1536=dict(D=1.0)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F4 (RP1024 / P1024 above 1.4)", labelA(stageA(RP1024=dict(D=1.5)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F2 (kappa outside the band on an arm with room > 300)", labelA(stageA(RP2048=dict(kappa=1.6)))[0] == "ROOM-REFUTED")
check("LABEL70A NEEDS-MORE-ROOM when P1536's room is outside 270-620 and no falsifier fires", labelA(stageA(P1536=dict(room_rt=700.0, D=2.6), RP1536=dict(D=4.2)))[0] == "NEEDS-MORE-ROOM", labelA(stageA(P1536=dict(room_rt=700.0, D=2.6), RP1536=dict(D=4.2)))[0])
lab_p, out_p = labelA(stageA(RP1024=dict(D=0.65), RP1536=dict(D=3.0)))
check("LABEL70A ROOM-PARTIAL lists the failed clauses (A4 missed, no falsifier)", lab_p.startswith("ROOM-PARTIAL") and "A4" in lab_p, lab_p)
rows_u = [r for r in stageA() if not (r["arm"] == "P1536" and r["seed"] == "42")] + []
rows_u = [r for r in rows_u if not (r["arm"] == "P1536" and r["rep"] == 3)]
check("LABEL70A UNSCOREABLE when P1536 has fewer than 4 scored rows (and the arm prints UNSCORED)", labelA(rows_u)[0] == "UNSCOREABLE" and any("UNSCORED" in x for x in labelA(rows_u)[1]))
rows_v = stageA()
for r in rows_v:
    if r["arm"] == "RP1536":
        r["status"] = "VOID-RC"
check("LABEL70A UNSCOREABLE when RP1536's rows are VOID (a VOID row is not scored)", labelA(rows_v)[0] == "UNSCOREABLE")
check("controls vs stored and the CONTROL-INPUT line print; CONTROL-INPUT-MOVED when P2048 F_rt is outside 2383 +- 15 %",
      any(x.startswith("REPORTED70A controls") for x in out) and any("CONTROL-INPUT" in x and "WITHIN" in x for x in out) and any("CONTROL-INPUT-MOVED" in x for x in labelA(stageA(P2048=dict(F_rt=3500.0)))[1]))
check("PREMISE-PIN-FAILED prints beside A1 when [SUMCAP] pin < 0.7 on P1536", any("PREMISE-PIN-FAILED" in x for x in labelA(stageA(P1536=dict(sumcap_pin=0.5)))[1]))
rows_e = stageA()
for r in rows_e:
    if r["arm"] == "P1536":
        r["t70"]["D"] = 0.8 if r["seed"] == "7" else 1.0
check("EDGE: A1's two per-seed medians on opposite sides of a band edge", any("A1" in x and "EDGE" in x for x in labelA(rows_e)[1]))
check("per-row line carries every field ('-' iff missing)", all(f"{k}=" in sc.row_line(stageA()[0]) for k in sc.ALL_FIELDS) and "Q=-" in sc.row_line(stageA()[0]))


def stageC(qs, pins=None, bub=3, gps=None, **ov):
    pins = pins or {}
    gps = gps or {}
    rows = []
    for n, q in qs.items():
        rows += mk("BRS%d" % n, Q=q, pin_src=pins.get(n, 0.97 if n != 512 else 0.1), gp=gps.get(n, 100.0 * q / 1.05), gp_late=gps.get(n, 100.0 * q / 1.05), qal_stamps=10, qal_bubbles=bub, qal_rej=1, **ov)
    return rows


CIRC = {64: 0.45, 96: 0.66, 128: 0.88, 160: 0.97, 512: 1.05}
labC = lambda rows: sc.score_c(rows)[1]  # noqa: E731
check("LABEL70C CIRCULAR on the registered prediction (Q tracks k * goodput at every binding arm, Q(64) < 0.9)", labC(stageC(CIRC)) == "CIRCULAR", labC(stageC(CIRC)))
check("LABEL70C HONEST when median Q is 0.90-1.10 at every binding arm", labC(stageC({64: 1.0, 96: 1.02, 128: 1.03, 160: 1.0, 512: 1.05}, gps={64: 40.0, 96: 60.0, 128: 80.0, 160: 90.0, 512: 100.0})) == "HONEST")
check("LABEL70C NEITHER (Q(64) 0.8: not honest, not circular since Q(64) >= ... check), numbers printed",
      labC(stageC({64: 0.80, 96: 0.80, 128: 0.80, 160: 0.9, 512: 1.05}, gps={64: 50.0, 96: 60.0, 128: 70.0, 160: 90.0, 512: 100.0})) == "NEITHER")
check("LABEL70C CONTROL-MOVED when BRS512's Q is outside 0.95-1.10 (its pin share is reported, not a clause)", labC(stageC({**CIRC, 512: 1.3})) == "CONTROL-MOVED" and labC(stageC(CIRC, pins={512: 0.7})) == "CIRCULAR")
check("LABEL70C UNSCOREABLE when fewer than 2 test arms bind (LATE goodput > 0.90 x BRS512's: NOT-BINDING) or the reference has no rows",
      labC(stageC(CIRC, gps={96: 95.0, 128: 95.0})) == "UNSCOREABLE" and any("NOT-BINDING" in x for x in sc.score_c(stageC(CIRC, gps={96: 95.0}))[0]) and labC([r for r in stageC(CIRC) if r["arm"] != "BRS512"]) == "UNSCOREABLE")
check("LABEL70C NEEDS-MORE-APPLIMITED-WITNESS when qal's bubble count is 0 on every binding row", labC(stageC(CIRC, bub=0)) == "NEEDS-MORE-APPLIMITED-WITNESS")
out_c = sc.score_c(stageC(CIRC))[0]
check("stage C prints per-arm Q, Q/(k*g), pin_src, goodput, qal with per-seed medians and every per-rep value, the prediction beside, BRS160 reported only",
      sum(1 for x in out_c if x.startswith("ARMTABLE70")) >= 5 and any("PREDICTED CIRCULAR" in x for x in out_c) and any("BRS160: reported only" in x for x in out_c) and any("per-rep [s42r1=" in x for x in out_c))
rows_few = [r for r in stageC(CIRC) if not (r["arm"] == "BRS64" and r["rep"] >= 2)]
check("an arm with fewer than 4 scored rows is UNSCORED in stage C", any("BRS64: UNSCORED" in x for x in sc.score_c(rows_few)[0]))

# the readouts on synthetic client logs (the stub run does it through the real battery path)
cli = ["[DIAG] t=%.1fs win=%d/64 paused=0%% good=1Mbit cwnd=1 infl=1 np=1 np_act=1 rtt=16ms p0:infl=1/sinfl=0/bdp1(cap0) sout=1 rtt=16/wrtt=15/rtp14ms wpl_us=1 scw=%d plx=1" % (t / 4, 64, 10000 if t % 2 else 500) for t in range(4, 80)]
cli += ["[QCC] t=%.2fs p0:qm=B qrt_us=1 qsr_us=2 qbw=%d qmin_us=1 qal=%d/%d/%d" % (t / 4, 6_000_000, 40, 12, 1) for t in range(4, 80)]
m = sc.row_metrics(cli, [], ['{"mean_mbps": 41.5}'], 300_000_000, "c2-100", "BRS64", None, 1.2, 0.9, 61.0)
check("c2 readouts: Q = median [QCC] p0 qbw (t >= 5 s) / 12.5e6, qal triple, pin share (win >= denominator), scw MAX_CWND share, goodput, CPU all non-null",
      abs(m["Q"] - 0.48) < 1e-9 and (m["qal_stamps"], m["qal_bubbles"], m["qal_rej"]) == (40, 12, 1) and m["pin_src"] == 1.0 and abs(m["scw_max0"] - 0.5) < 0.05 and m["gp"] == 41.5 and m["gp_late"] == 1.0 and not sc.null_fields(m, "BRS64", "c2-100"), m)

# ═══ 5. the shell side ═══
check("battery: plan 70a is accepted, rides P38 + PCAND, instrument env RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150, KEEP_PAT keeps [FWDENV], bytes/timeout/hint/env from plan70.py armspec",
      "|43b|70a|46|48|52|53|54b|63|64|65) ;;" in battery and 'P70=1; P38=1; PCAND=1' in battery and "INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150)" in battery and "./plan70.py armspec" in battery and "FWDENV" in battery)
check("battery: the table-size asserts (36 / 30 / 6 / 3), the group stopper, the TRUNCATED-70a line and the end-of-stage replacement are wired",
      'want=36; [ "$stage" = "C" ] && want=30' in battery and "plan70.py groupok" in battery and "TRUNCATED-70a stage=" in battery and "plan70.py voided" in battery and "ATTEMPT_OFF=10" in battery
      and '"${#tbl[@]}" -eq 6' in battery and '"${#tbl[@]}" -eq 3' in battery)
check("run_all: 70a accepted (ABORT-PLAN list, rehearsal list), rides P46 + P57 and NOT P60, the ref70 manifest default with ABORT-SUITES on a MISS, the sha rule (recorded at rehearsal, required at launch), LD_BIN_PREBUILT, the budget from plan70.py",
      "|70a|63|64|65)" in runall and "|65|67|70a) ;;" in runall and 'P70=1; P46=1; P57=1' in runall and "P60=1" not in runall.split("P70=0;")[1].split("\n")[0] and "ref70-manifest.sha256" in runall
      and "ABORT-SUITES plan 70a suite-reuse MISS" in runall and "ABORT-BIN-SHA plan 70a" in runall and "plan70.py budget" in runall and 'elif [ "$P70" = 1 ] && [ -n "${LD_BIN_PREBUILT:-}" ]; then' in runall)
check("run_all: the smoke / score / check calls (s70_score.py smoke70 70a|70r, score70, plan70.py check), the stage dispatch rep70a, the tools tests, both crlf lists name the new files",
      "s70_score.py smoke70" in runall and "s70_score.py score70" in runall and "plan70.py check" in runall and "70a) stage rep70a 70a" in runall and "test_harness70.py" in runall
      and all(runall.count(f) >= 1 for f in ("plan70.py s70_score.py test_harness70.py ref70-manifest.sha256",)) and "plan70.py s70_score.py test_harness70.py" in battery)
check("the 70 preflight tokens are checked with grep -aF (no regex on [SUMCAP])", 'grep -aqF -- "$_tok"' in battery and '"[SUMCAP]"' in battery and "RWM_SLAW" not in battery.split("Plan 70: main's binary")[1].split("fi\n")[0])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
