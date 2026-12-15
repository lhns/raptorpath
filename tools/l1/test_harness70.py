#!/usr/bin/env python3
"""Tests for status 70's harness (plan 70a / 70r: tools/l1/plan70.py, s70_score.py, the place38_parse hook, the battery / run_all wiring). The registration is
docs/derivations/reg-c8-store-place.md; the end-to-end launch paths run in test_stubrun.py.

  1. the tables: 36 rows, the smoke 2, the rehearsal 4, the Williams square;
  2. the per-arm run spec (exact env strings for every token), the RWM_PLACE_T / RWM_HOFF_GATE / RWM_BBR_PROBERTT_ROUNDS (+ the default-off review arms) scrub;
  3. the row witnesses on synthetic logs (both ways), the replacement rule, the stopper arithmetic, the budgets;
  4. the scorer: every LABEL70A outcome and its precedence, A7 / A8, CONTROL-INPUT-B / -R4, the REDERIVED70 numbers, the succ_open table;
  5. the shell side: the plan is accepted, the wiring strings, no stage C left.
Run: python3 test_harness70.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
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
ALL = plan70.plan("70a")
check("the session 36 rows, the smoke 2, the rehearsal 4, six per group", (len(ALL), len(plan70.plan("70a", smoke=True)), len(plan70.plan("70r")), plan70.group_rows()) == (36, 2, 4, 6),
      (len(ALL), len(plan70.plan("70a", smoke=True)), len(plan70.plan("70r"))))
check("every arm once per group, once per position across the six groups, 30 distinct ordered adjacent pairs",
      all(sorted(plan70.williams_rows(g)) == sorted(plan70.ARMS_A) for g in range(6))
      and all(sorted(plan70.williams_rows(g)[p] for g in range(6)) == sorted(plan70.ARMS_A) for p in range(6))
      and len(set((plan70.williams_rows(g)[p], plan70.williams_rows(g)[p + 1]) for g in range(6) for p in range(5))) == 30)
check("the six groups' (seed, rep) are (42,1) (7,1) (42,2) (7,2) (42,3) (7,3); every row is at c8-100 with store 'def'",
      [(r[3], r[4]) for r in ALL[::6]] == [("42", 1), ("7", 1), ("42", 2), ("7", 2), ("42", 3), ("7", 3)] and all(r[0] == "c8-100" and r[1] == "def" for r in ALL))
check("smoke = RP1536 s42 r1, P1536 s42 r1; rehearsal = P2048, RP2048, P1536, RP1024 (c8-100, s42 r1)",
      [r[2] for r in plan70.plan("70a", smoke=True)] == ["RP1536", "P1536"] and [r[2] for r in plan70.plan("70r")] == ["P2048", "RP2048", "P1536", "RP1024"]
      and all((r[0], r[3], r[4]) == ("c8-100", "42", 1) for r in plan70.plan("70a", smoke=True) + plan70.plan("70r")))
check("budgets: 70r 3 600 s, 70a 40 x 165 + 900 = 7 500 s", (plan70.budget("70r"), plan70.budget("70a")) == (3600, 7500) and 40 * 165 + 900 == 7500)

# ═══ 2. the run spec ═══
spec = {a: plan70.arm_env(a) for a in plan70.all_arms()}
check("armspec env: P2048 nothing; P1536 / P1024 the pool only; RP* RWM_QUIC_CC=bbr_rs (+ the pool unless 2048)",
      spec["P2048"] == [] and spec["P1536"] == ["RWM_STORE_PATH_POOL=1536"] and spec["P1024"] == ["RWM_STORE_PATH_POOL=1024"] and spec["RP2048"] == ["RWM_QUIC_CC=bbr_rs"]
      and spec["RP1536"] == ["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1536"] and spec["RP1024"] == ["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1024"] and len(spec) == 6, spec)
check("armspec bytes / timeout / hint: 600 MB, 150 s, bulk", all((plan70.arm_bytes(a), plan70.arm_timeout(a), plan70.arm_hint(a)) == (600_000_000, 150, "bulk") for a in plan70.all_arms()))
check("an arm at the wrong cell, or unknown, is refused", not plan70.valid_slot("c2-100", "P1536") and not plan70.valid_slot("c8-100", "BRS64") and not plan70.valid_slot("c8-100", "P512") and plan70.valid_slot("c8-100", "RP1024"))
import subprocess  # noqa: E402
r = subprocess.run([sys.executable, os.path.join(HERE, "plan70.py"), "armspec", "c8-100", "RP1536"], capture_output=True, text=True)
check("plan70.py armspec prints 'BYTES TIMEOUT HINT ENV...'", r.stdout.split() == ["600000000", "150", "bulk", "RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1536"], r.stdout)
check("battery: RWM_PLACE_T, RWM_HOFF_GATE and RWM_BBR_PROBERTT_ROUNDS are in the per-arm env -u scrub list (once each) and the env header echo",
      battery.count("-u RWM_HOFF_GATE") == 1 and battery.count("-u RWM_BBR_PROBERTT_ROUNDS") == 1 and "-u RWM_PLACE_T -u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS" in battery
      and "RWM_STORE_PATH_POOL RWM_PLACE_T RWM_HOFF_GATE RWM_BBR_PROBERTT_ROUNDS RWM_BBRRS_IDLE_RESTART RWM_BBRRS_PROBERTT_NOFULL RWM_HOFF_QWIN_AFTER RWM_FATE_SPAN RWM_TAPER_CADENCE; plan=$PLAN" in battery)
check("battery (ADR-0086): the timer variants are scrubbed too (command and header echo); the machine pins sit before the arm env, so an arm's own value wins",
      "-u RWM_HOFF_TIMER_WANTED -u RWM_HOFF_TIMER_FOLLOW" in battery and "every arm env -u RWM_HOFF_TIMER_WANTED RWM_HOFF_TIMER_FOLLOW" in battery
      and '"${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}"' in battery and "machine=$MACHINE" in battery)
_valid = re.search(r'case "\$PLAN" in (60a\|[^)]*?)\) ;;', battery)      # obG (plan 41d's off-Bulk stage under its own machine-table id) is accepted by the group stopper above the list, like the P61 / P62 / P67 groups
_mach = re.search(r'case "\$PLAN" in\s+(67a\|[^)]*?)\) MACHINE=legacy', battery)
_grouped = {"67a", "67r", "67p", "67o", "67d", "62r0", "62a", "61a", "61b",      # accepted by the P61 / P62 / P67 groups above the plan list
            "69bk", "69ba", "69brt", "69bl", "69bp", "69cz", "69cd", "69cc", "stG", "stC", "stA", "stR", "stP", "stM", "stL", "stDB", "stDR"}      # and by the plan-69 / stack groups (all legacy: they predate the flip)
_tbl = battery.split("case " + chr(34) + "$PLAN" + chr(34) + " in" + chr(10) + "  67a|")[1].split("esac")[0]      # the machine table body
_new = re.search(r'(rjR\|rjO2\|[^)]*?)\) MACHINE=new', battery)
check("battery (ADR-0086): the machine table lists exactly the plan ids the battery accepts (a plan not in it aborts ABORT-PLAN, fail closed)",
      bool(_valid and _mach) and set(_valid.group(1).split("|")) | _grouped == set(_mach.group(1).split("|")) and "has no declared machine" in battery,
      (_valid.group(1) if _valid else None, _mach.group(1) if _mach else None))
check("battery (ADR-0086): the rejoin (stage T included: rjT) and off-Bulk stage plans (stage G is its own id obG) are the `new` machine with NO pin (MACHINE_ENV empty: the rows run the shipped default, the scrub unsets RWM_QUIC_CC / RWM_HOFF_GATE); plan 41d is legacy whatever the session env (no table entry reads one)",
      bool(_new) and set(_new.group(1).split("|")) == {"rjR", "rjO2", "rjO2s", "rjO1s", "rjO1h", "rjO1v", "rjT", "obA", "obR", "obP", "obM", "obQ", "obL", "obE", "obC", "obD", "obTF", "obTH", "obBL", "obG", "g41c"}
      and re.search(r'[)] MACHINE=new; MACHINE_ENV=[(][)] ;;', battery) is not None and "41d" in _mach.group(1).split("|") and "RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1" not in _tbl
      and "LD_OB:-}" not in _tbl and '[ "$PLAN" = "obG" ] && { PLAN=41d; LD_OB=1; export LD_PLAN=41d LD_OB; }' in battery and battery.index('case "$PLAN" in' + chr(10) + '  67a|') < battery.index('[ "$PLAN" = "obG" ] && { PLAN=41d;'), _new and _new.group(1))
check("battery: the scrub still unsets RWM_QUIC_CC and RWM_HOFF_GATE on every row before the (empty, for `new`) machine pins and the arm env, so a shell value cannot reach a `new` row",
      "-u RWM_QUIC_CC" in battery and "-u RWM_HOFF_GATE" in battery and battery.index("-u RWM_HOFF_GATE") < battery.index('"${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}"') and "no pin: the shipped default" in battery)
for _f in ("perf_rwm_c.sh", "lib.sh"):
    check(f"{_f}: no global legacy pin (rwm_legacy_pin and RWM_NO_LEGACY_PIN are gone)", "rwm_legacy_pin" not in open(os.path.join(HERE, _f), encoding="utf-8").read() and "RWM_NO_LEGACY_PIN" not in open(os.path.join(HERE, _f), encoding="utf-8").read())
_tm = open(os.path.join(HERE, "tail_matrix.sh"), encoding="utf-8").read()
_tb = open(os.path.join(HERE, "tun_bulk.sh"), encoding="utf-8").read()
check("tail_matrix.sh: an explicit `legacy` arm pins quinn BBR and no gate; `default` is the binary's own default (empty env)",
      'legacy)  AENV="RWM_QUIC_CC=bbr RWM_HOFF_GATE=0"' in _tm and 'default) AENV="";' in _tm and "rwm_legacy_pin" not in _tm)
check("tun_bulk.sh: machine argument default|legacy, legacy pins before the forwarded env, an unknown machine aborts",
      'TB_MACHINE="${6:-default}"' in _tb and "ABORT-MACHINE" in _tb and _tb.count("$TB_MENV $(rwm_forward_env)") == 2 and "rwm_legacy_pin" not in _tb)
import machine_witness as mw  # noqa: E402
_G = lambda gate: f"[GATES] RWM_UNIFIED=1 RWM_DIAG=1 RWM_HOFF_GATE={gate} RWM_THREE_TERM=0"
_STOCK, _BRS = "INFO quinn congestion controller: BBR (RWM_QUIC_CC=bbr; the legacy default)", "INFO RWM_QUIC_CC=bbr_rs (default): burst-robust BBR (in-tree controller)"
_ok = lambda m, g, cc, env=(): not mw.problems(m, [_G(g), cc], [_G(g), cc], env)
check("machine witness: legacy = gate 0 and quinn's echo on both ends passes; gate 1, or bbr_rs's echo, or a missing echo VOIDs",
      _ok("legacy", "0", _STOCK) and not _ok("legacy", "1", _STOCK) and not _ok("legacy", "0", _BRS) and not _ok("legacy", "0", "INFO nothing")
      and "gate-cli=1 (want 0)" in mw.problems("legacy", [_G("1"), _STOCK], [_G("0"), _STOCK]))
check("machine witness: an arm's own RWM_QUIC_CC / RWM_HOFF_GATE moves the expectation (BRS arms: bbr_rs's echo is the right one), the other half stays",
      _ok("legacy", "0", _BRS, ["RWM_QUIC_CC=bbr_rs"]) and not _ok("legacy", "0", _STOCK, ["RWM_QUIC_CC=bbr_rs"])
      and _ok("legacy", "1", _STOCK, ["RWM_HOFF_GATE=1"]) and not _ok("legacy", "0", _STOCK, ["RWM_HOFF_GATE=1"]))
check("machine witness: new = bbr_rs and gate 1; a log with no gate token is legacy only unless the controller echo says burst-robust BBR (a build whose gate is the only sender); an unknown machine is a problem",
      _ok("new", "1", _BRS) and not _ok("new", "0", _BRS) and not mw.problems("legacy", ["[GATES] RWM_DIAG=1", _STOCK], ["[GATES] RWM_DIAG=1", _STOCK])
      and mw.problems("new", ["[GATES] RWM_DIAG=1", _STOCK], ["[GATES] RWM_DIAG=1", _STOCK]) and not mw.problems("new", ["[GATES] RWM_DIAG=1", _BRS], ["[GATES] RWM_DIAG=1", _BRS]) and mw.problems("sideways", [], []) == ["unknown-machine-sideways"])
import tempfile as _tf  # noqa: E402
with _tf.TemporaryDirectory() as _d:
    _c, _s = os.path.join(_d, "c.log"), os.path.join(_d, "s.log")
    open(_c, "w").write(_G("1") + chr(10) + _STOCK + chr(10)); open(_s, "w").write(_G("0") + chr(10) + _STOCK + chr(10))
    _r = subprocess.run([sys.executable, os.path.join(HERE, "machine_witness.py"), "check", "legacy", _c, _s], capture_output=True, text=True)
check("machine_witness.py check: rc 1 and a VOID-MACHINE line on a gate-on client under the legacy machine", _r.returncode == 1 and _r.stdout.startswith("VOID-MACHINE gate-cli=1"), _r.stdout)
_NEWARMS = ("RWM_BBRRS_IDLE_RESTART", "RWM_BBRRS_PROBERTT_NOFULL", "RWM_HOFF_QWIN_AFTER", "RWM_FATE_SPAN", "RWM_TAPER_CADENCE")
check("battery: the default-off arms RWM_BBRRS_IDLE_RESTART, RWM_BBRRS_PROBERTT_NOFULL, RWM_HOFF_QWIN_AFTER, RWM_FATE_SPAN and RWM_TAPER_CADENCE are scrubbed per arm (once each) after RWM_BBR_PROBERTT_ROUNDS",
      all(battery.count("-u " + n) == 1 for n in _NEWARMS)
      and "-u RWM_BBR_PROBERTT_ROUNDS -u RWM_BBRRS_IDLE_RESTART -u RWM_BBRRS_PROBERTT_NOFULL -u RWM_HOFF_QWIN_AFTER -u RWM_FATE_SPAN -u RWM_TAPER_CADENCE" in battery)
check("perf_rwm_c.sh prints [FWDENV] <TENV> once, after the final TENV (the RWM_PLACE_T addition)", perf.index('echo "[FWDENV] $TENV"') > perf.index('TENV="$TENV RWM_PLACE_T=$PLACE_T"') and perf.count("[FWDENV]") == 1)


# ═══ 3. witnesses ═══
def gates(pool=2048, store="unset", diag="1", copa="0", hoff="0"):
    return f"[GATES] RWM_UNIFIED=1 RWM_STORE_PATHS=1 RWM_STORE_PATH_POOL={pool} RWM_STORE={store} RWM_COPA_FEED={copa} RWM_DIAG={diag} RWM_HOFF_GATE={hoff} RWM_THREE_TERM=0".replace(" RWM_HOFF_GATE=None", "").replace(" RWM_COPA_FEED=None", "")


def logs(arm, pool=None, store=None, fw=None, cc=None, qcc=None, diag="1", copa="0", srv_pool=None, hoff="0", probertt="1"):
    kind, n = plan70.arm_parse(arm)
    pool = plan70.arm_pool(arm) if pool is None else pool
    store = "unset" if store is None else store
    rs = plan70.arm_rs(arm) if cc is None else cc
    cc_line = "INFO RWM_QUIC_CC=bbr_rs: burst-robust BBR (in-tree controller)" if rs else "INFO quinn congestion controller: BBR (shipped default; RWM_QUIC_CC overrides)"
    pr = [f"INFO RWM_BBR_PROBERTT_ROUNDS={probertt} (bbr_rs ProbeRtt clean rounds)"] if (rs and probertt) else []
    qcc = rs if qcc is None else qcc
    pi = f"INFO path-scaled outstanding pool ACTIVE pool_per_path={pool}"
    g = gates(pool, store, diag, copa, hoff) if hoff is not None else gates(pool, store, diag, copa).replace(" RWM_HOFF_GATE=0", "")
    cli = [g, cc_line] + pr + [pi] + (["[QCC] t=5.0s p0:qm=B qrt_us=1 qsr_us=2 qbw=12000000 qal=5/6/7"] if qcc else [])
    srv = [g.replace(f"RWM_STORE_PATH_POOL={pool}", f"RWM_STORE_PATH_POOL={pool if srv_pool is None else srv_pool}"), cc_line] + pr + [pi]
    env = (["RWM_QUIC_CC=bbr_rs"] if kind == "RP" else []) + (["RWM_STORE_PATH_POOL=%d" % n] if n != 2048 else [])
    drv = ["--- RWM-C perf", "[FWDENV] " + " ".join((env if fw is None else fw) + ["RWM_DIAG=1"])]
    return cli, srv, drv


def rp(arm, sha="a" * 64, want="a" * 64, **kw):
    cli, srv, drv = logs(arm, **kw)
    return plan70.row_problems("c8-100", arm, cli, srv, drv, sha, want)


check("witnesses: a right row has none, on every arm", all(rp(a) == [] for a in plan70.all_arms()), {a: rp(a) for a in plan70.all_arms() if rp(a)})
for name, arm, kw, frag in (
        ("RWM_DIAG off on both ends", "P1536", dict(diag="0"), "gate-diag"), ("RWM_COPA_FEED=1", "P1536", dict(copa="1"), "gate-copa-feed"),
        ("RWM_STORE set", "P1536", dict(store="256"), "gate-store"), ("the pool echo disagrees (P1536 echoing 2048)", "P1536", dict(pool=2048), "gate-pool"),
        ("the server's pool echo disagrees", "RP1024", dict(srv_pool=2048), "gate-pool"), ("a P row with burst-robust echo", "P1536", dict(cc=True, qcc=False, probertt=None), "cc-echo"),
        ("a P row with a [QCC] block", "P1536", dict(qcc=True), "qcc-block"), ("an RP row with the stock echo", "RP1536", dict(cc=False, qcc=True), "cc-echo"),
        ("an RP row without a [QCC] block", "RP1536", dict(qcc=False), "no-qcc-block"),
        ("FWDENV without RWM_QUIC_CC on RP", "RP2048", dict(fw=[]), "fwdenv-quic-cc"), ("FWDENV with RWM_QUIC_CC on P", "P2048", dict(fw=["RWM_QUIC_CC=bbr_rs"]), "fwdenv-quic-cc"),
        ("FWDENV with RWM_PLACE_T", "P1536", dict(fw=["RWM_STORE_PATH_POOL=1536", "RWM_PLACE_T=0.5"]), "fwdenv-place-t"), ("FWDENV with the wrong pool", "RP1536", dict(fw=["RWM_QUIC_CC=bbr_rs", "RWM_STORE_PATH_POOL=1024"]), "fwdenv-pool"),
        ("FWDENV with a store", "P1536", dict(fw=["RWM_STORE_PATH_POOL=1536", "RWM_STORE=64"]), "fwdenv-store")):
    p = rp(arm, **kw)
    check(f"witness fires: {name}", any(frag in x for x in p), p)
check("witness holds: no RWM_COPA_FEED token in [GATES] (a build that deleted the switch) is no problem, on a P and an RP row",
      not any("copa" in x for x in rp("P1536", copa=None) + rp("RP1536", copa=None)) and rp("P1536", copa=None) == [] and rp("RP1536", copa=None) == [])
check("witness fires: RWM_HOFF_GATE=1 on both ends (gate-hoff-cli and gate-hoff-srv)", {"gate-hoff-cli=1 (want 0)", "gate-hoff-srv=1 (want 0)"} <= set(rp("P1536", hoff="1")), rp("P1536", hoff="1"))
check("witness fires: no RWM_HOFF_GATE token in [GATES] at all (the build predates the echo)", any("gate-hoff-cli" in x for x in rp("RP1024", hoff=None)), rp("RP1024", hoff=None))
check("witness holds: RWM_HOFF_GATE=0 on both ends is no problem, on a P and an RP row", not any("hoff" in x for x in rp("P2048") + rp("RP1536")))
check("witness fires: RWM_BBR_PROBERTT_ROUNDS=3 on an RP row (probertt-rounds-not-1), also when the echo is missing", "probertt-rounds-not-1" in rp("RP1536", probertt="3") and "probertt-rounds-not-1" in rp("RP1536", probertt=None))
check("witness holds: RWM_BBR_PROBERTT_ROUNDS=1 on an RP row; a P row is not asked for it", "probertt-rounds-not-1" not in rp("RP1536") and "probertt-rounds-not-1" not in rp("P1536", probertt=None))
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
row4 = {"cell": "c8-100", "status": "LIVE", "problems": [], "dnf": True}
plan70.final_status(row4, [])
check("leg drop: > 20 client ticks past 5 s with np_act=1 is VOID-LEGDROP (20 or early ticks are not); a DNF is VOID-DNF",
      (row["status"], row2["status"], row4["status"]) == ("VOID-LEGDROP", "LIVE", "VOID-DNF"), (row, row2, row4))
check("stopper: a group starts only with rows x 165 s left (6 x 165 = 990)", plan70.group_ok(6, 990) and not plan70.group_ok(6, 989) and plan70.group_ok(1, 165) and not plan70.group_ok(1, 164))
check("truncation sentinel: TRUNCATED-70a groups=3/6 parses; a clean session is None", plan70.truncated("x\nTRUNCATED-70a groups=3/6 left=1s\n") == 3 and plan70.truncated("clean") is None)

# ═══ 4. the scorer ═══
SEEDS = (("42", 1), ("7", 1), ("42", 2), ("7", 2), ("42", 3), ("7", 3))


def mk(arm, **vals):
    t = {k: None for k in sc.ALL_FIELDS}
    t.update(D=1.0, gp=100.0, room_rt=450.0, kappa=1.15, F_rt=2383.0, Csrc=2900.0, r_src=10000.0, p_loss=0.01, succ_open=5.0, pin_src=0.95, sumcap_pin=0.9, scw_max0=0.0, scw_max1=0.0, cpu_cli=1.0, cpu_srv=1.0)
    t.update(vals)
    return [{"cell": "c8-100", "arm": arm, "seed": sd, "rep": rp_, "status": "LIVE", "dnf": False, "problems": [], "t70": dict(t)} for sd, rp_ in SEEDS]


def stageA(**ov):
    d = {"P2048": dict(D=4.3, F_rt=2383.0, room_rt=60.0, gp=100.0), "P1536": dict(D=1.6, room_rt=450.0), "P1024": dict(D=0.9, room_rt=120.0, gp=108.0),
         "RP2048": dict(D=6.4, room_rt=1850.0, F_rt=1861.0), "RP1536": dict(D=3.4, room_rt=950.0, F_rt=1861.0), "RP1024": dict(D=1.0, room_rt=140.0, F_rt=1861.0)}
    for k, v in ov.items():
        d[k] = {**d[k], **v}
    return [r for a in plan70.ARMS_A for r in mk(a, **d[a])]


def labelA(rows):
    out, lab = sc.score_a(rows)
    return lab, out


lab, out = labelA(stageA())
check("LABEL70A ROOM-CONFIRMED when A1-A8 pass (and P1536's room is inside 270-620)", lab == "ROOM-CONFIRMED" and all(f"  A{i} " in "\n".join(out) for i in range(1, 9)), lab)
check("LABEL70A ROOM-REFUTED: F1 (P1536 D outside the band with its room inside 270-620)", labelA(stageA(P1536=dict(D=3.0)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F3 (RP1536 - P1536 negative)", labelA(stageA(RP1536=dict(D=1.0)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F4 (RP1024 / P1024 above 1.4)", labelA(stageA(RP1024=dict(D=1.5)))[0] == "ROOM-REFUTED")
check("LABEL70A ROOM-REFUTED: F2 (kappa outside the band on an arm with room > 300)", labelA(stageA(RP2048=dict(kappa=1.6)))[0] == "ROOM-REFUTED")
check("LABEL70A NEEDS-MORE-ROOM when P1536's room is outside 270-620 and no falsifier fires", labelA(stageA(P1536=dict(room_rt=700.0, D=2.6), RP1536=dict(D=4.2)))[0] == "NEEDS-MORE-ROOM")
check("PRECEDENCE: every clause A1-A8 passes but P1536's room is 700 -> NEEDS-MORE-ROOM, not ROOM-CONFIRMED (and 250 likewise)",
      labelA(stageA(P1536=dict(room_rt=700.0)))[0] == "NEEDS-MORE-ROOM" and labelA(stageA(P1536=dict(room_rt=250.0)))[0] == "NEEDS-MORE-ROOM"
      and all(x.rstrip().endswith("PASS") for x in labelA(stageA(P1536=dict(room_rt=700.0)))[1] if re.match(r"  A[1-8] ", x) and "A6" not in x[:5]))
check("PRECEDENCE: a falsifier beats NEEDS-MORE-ROOM (room 700 and F4 fired -> ROOM-REFUTED); UNSCOREABLE beats both",
      labelA(stageA(P1536=dict(room_rt=700.0), RP1024=dict(D=1.5)))[0] == "ROOM-REFUTED" and labelA([r for r in stageA(P1536=dict(room_rt=700.0)) if r["arm"] != "RP1536"])[0] == "UNSCOREABLE")
lab_p, out_p = labelA(stageA(RP1024=dict(D=0.65), RP1536=dict(D=3.0)))
check("LABEL70A ROOM-PARTIAL lists the failed clauses (A4 missed, no falsifier)", lab_p.startswith("ROOM-PARTIAL") and "A4" in lab_p, lab_p)
rows_u = [r for r in stageA() if not (r["arm"] == "P1536" and r["rep"] >= 2)]
check("LABEL70A UNSCOREABLE when P1536 has fewer than 4 scored rows (and the arm prints UNSCORED)", labelA(rows_u)[0] == "UNSCOREABLE" and any("UNSCORED" in x for x in labelA(rows_u)[1]))
rows_v = stageA()
for r in rows_v:
    if r["arm"] == "RP1536":
        r["status"] = "VOID-RC"
check("LABEL70A UNSCOREABLE when RP1536's rows are VOID (a VOID row is not scored)", labelA(rows_v)[0] == "UNSCOREABLE")
# A7 / A8
l7, o7 = labelA(stageA(P1536=dict(F_rt=2383.0 * 1.14), RP1536=dict(F_rt=1861.0 * 0.86)))
check("A7 passes with P1536 at +14 % of P2048's F_rt and RP1536 at -14 % of RP2048's", lab == "ROOM-CONFIRMED" and l7 == "ROOM-CONFIRMED" and any(x.startswith("  A7 ") and x.endswith("PASS") for x in o7), l7)
for what, ov in (("P1536 +16 %", dict(P1536=dict(F_rt=2383.0 * 1.16))), ("RP1536 +16 %", dict(RP1536=dict(F_rt=1861.0 * 1.16))), ("RP1536 -16 %", dict(RP1536=dict(F_rt=1861.0 * 0.84)))):
    l_, o_ = labelA(stageA(**ov))
    check(f"A7 fails ({what}): ROOM-PARTIAL (A7), not a falsifier, A7 line FAIL", l_ == "ROOM-PARTIAL (A7)" and any(x.startswith("  A7 ") and x.endswith("FAIL") for x in o_) and not any("FIRED" in x and "FALSIFIER" in x for x in o_), l_)
l8, o8 = labelA(stageA(P1536=dict(sumcap_pin=0.7)))
check("A8 passes at pin = 0.7 exactly", l8 == "ROOM-CONFIRMED" and any(x.startswith("  A8 ") and x.endswith("PASS") for x in o8), l8)
l8, o8 = labelA(stageA(P1536=dict(sumcap_pin=0.69)))
check("A8 fails at pin = 0.69: ROOM-PARTIAL (A8), A8 line FAIL, the PREMISE-PIN-FAILED print is gone", l8 == "ROOM-PARTIAL (A8)" and any(x.startswith("  A8 ") and x.endswith("FAIL") for x in o8) and not any("PREMISE-PIN-FAILED" in x for x in o8), l8)
# controls
check("CONTROL-INPUT-B (P2048 against 2383) and -R4 (RP2048 against 1861) print HELD when within +-15 %, and the old name is gone",
      any(x.startswith("CONTROL-INPUT-B ") and x.endswith("HELD") for x in out) and any(x.startswith("CONTROL-INPUT-R4 ") and x.endswith("HELD") for x in out) and not any(x.startswith("CONTROL-INPUT ") for x in out)
      and any(x.startswith("REPORTED70A controls") for x in out))
o_ = labelA(stageA(P2048=dict(F_rt=3500.0)))[1]
check("CONTROL-INPUT-B MOVED when P2048's F_rt is outside 2383 +- 15 %, R4 stays HELD", any(x.startswith("CONTROL-INPUT-B ") and x.endswith("MOVED") for x in o_) and any(x.startswith("CONTROL-INPUT-R4 ") and x.endswith("HELD") for x in o_))
o_ = labelA(stageA(RP2048=dict(F_rt=2200.0)))[1]
check("CONTROL-INPUT-R4 MOVED when RP2048's F_rt is outside 1861 +- 15 % (2200 is +18 %), B stays HELD", any(x.startswith("CONTROL-INPUT-R4 ") and x.endswith("MOVED") for x in o_) and any(x.startswith("CONTROL-INPUT-B ") and x.endswith("HELD") for x in o_))
o_ = labelA(stageA(RP2048=dict(F_rt=1861.0 * 1.15)))[1]
check("CONTROL-INPUT-R4 HELD at +15 % exactly", any(x.startswith("CONTROL-INPUT-R4 ") and x.endswith("HELD") for x in o_))
# REDERIVED70, hand-checked: r*p = 10000 x 0.01 = 100;
#   P1536 room' = 2903 - F(P2048) 2383 = 520 -> D' in [1.10 x 5.20, 1.25 x 5.20] = [5.720, 6.500]
#   RP1536 room' = 3501 - min(F(RP2048) 1863, F(P1536) 2383) = 1638 -> [1.10 x 16.38, 1.25 x 16.38] = [18.018, 20.475]
#   step' = (2383 - 1863) / 100 = 5.20 -> [5.720, 6.500]
oR = labelA(stageA(P1536=dict(Csrc=2903.0), RP2048=dict(F_rt=1863.0), RP1536=dict(Csrc=3501.0, F_rt=1863.0)))[1]
red = [x for x in oR if x.startswith("REDERIVED70")]
check("REDERIVED70 P1536: room'=520, D' in [5.720, 6.500] s, with the registered band beside", any(x.startswith("REDERIVED70 P1536 room'=520 D' in [5.720, 6.500] s (registered band 0.9-2.3") for x in red), red)
check("REDERIVED70 RP1536: room' = Csrc - min(F_RP2048, F_P1536) = 1638, D' in [18.018, 20.475] s", any(x.startswith("REDERIVED70 RP1536 room'=1638 D' in [18.018, 20.475] s (registered band 2.6-4.3") for x in red), red)
check("REDERIVED70 step' = F(P2048) - F(RP2048) = 520, in [5.720, 6.500] s; r*p printed; one line per arm; no verdict word on any of them",
      any(x.startswith("REDERIVED70 step' ") and "= 520:" in x and "[5.720, 6.500] s" in x for x in red) and any(x.startswith("REDERIVED70 r*p = ") and "= 100 (F(P2048)=2383" in x for x in red) and len(red) == 8
      and not any(w in x for x in red for w in ("PASS", "FAIL", "FIRED")))
check("REDERIVED70 prints on every scored session (also on the all-default one) and with '-' when the inputs are missing",
      sum(1 for x in out if x.startswith("REDERIVED70")) == 8 and any(x.startswith("REDERIVED70 P1536 room'=- D' in [-, -]") for x in labelA([r for r in stageA() if r["arm"] != "P2048"])[1]))
# succ_open
check("the succ_open ARMTABLE prints per-seed medians and every per-rep value, one row per arm",
      any(x.startswith("ARMTABLE70 succ_open") for x in out) and any(re.match(r"  P1536\s+n=6 median=5\.0\d* per-seed \[s42=.*\] per-rep \[s42r1=", x) for x in out))
check("succ_open is a needed (null-checked) field on every arm, with the others", all("succ_open" in sc.needed_fields(a, "c8-100") for a in plan70.ARMS_A) and "succ_open" in sc.null_fields({"D": 1.0}, "P1536", "c8-100")
      and sc.null_fields({k: 1.0 for k in sc.ALL_FIELDS if k != "succ_open"}, "P1536", "c8-100") == ["succ_open"] and sc.null_fields({k: 1.0 for k in sc.ALL_FIELDS}, "RP1024", "c8-100") == []
      and "qal_stamps" in sc.needed_fields("RP1024", "c8-100") and "qal_stamps" not in sc.needed_fields("P1024", "c8-100"))
rows_e = stageA()
for r in rows_e:
    if r["arm"] == "P1536":
        r["t70"]["D"] = 0.8 if r["seed"] == "7" else 1.0
check("EDGE: A1's two per-seed medians on opposite sides of a band edge", any("A1" in x and "EDGE" in x for x in labelA(rows_e)[1]))
check("per-row line carries every field ('-' iff missing)", all(f"{k}=" in sc.row_line(stageA()[0]) for k in sc.ALL_FIELDS) and "qal_stamps=-" in sc.row_line(stageA()[0]))
check("last_qal reads the last client [QCC] qal triple", sc.last_qal(["[QCC] t=1.00s p0:qm=B qal=1/2/3", "[DIAG] x", "[QCC] t=2.00s p0:qm=B qal=40/12/1"]) == (40, 12, 1) and sc.last_qal(["[DIAG] x"]) is None)
check("no stage C left: scorer and table module carry none of its names", not re.search(r"score_c|LABEL70C|C_FIELDS|gp_late|NS_C|c_order|LATE_T|BRS\d|\"BRS|\bC2\b|LINK_BPS|qcc_series", rd("s70_score.py") + rd("plan70.py")))

# ═══ 5. the shell side ═══
check("battery: plan 70a is accepted, rides P38 + PCAND, instrument env RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150, KEEP_PAT keeps [FWDENV], bytes/timeout/hint/env from plan70.py armspec",
      "|68v|70a|46|48|52|53|54b|63|64|65) ;;" in battery and 'P70=1; P38=1; PCAND=1' in battery and "INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150)" in battery and "./plan70.py armspec" in battery and "FWDENV" in battery)
b70 = battery.split("# ── plan 70a (status 70)")[1].split("# ── plans 61a")[0]
check("battery: the table-size asserts (36 / 4 / 2), the group stopper, the TRUNCATED-70a line and the end-of-session replacement are wired; no stage argument, no stage C",
      '"${#tbl[@]}" -eq 36' in b70 and '"${#tbl[@]}" -eq 4 ]' in b70 and '"${#tbl[@]}" -eq 2 ]' in b70 and "plan70.py groupok" in b70 and 'TRUNCATED-70a groups=$g/$ng' in b70 and "plan70.py voided" in b70 and "ATTEMPT_OFF=10" in b70
      and "stage70 C" not in b70 and "stage=C" not in b70 and "BRS" not in b70 and "c2-100" not in b70 and "stage70 ||" in b70)
check("run_all: 70a accepted (ABORT-PLAN list, rehearsal list), rides P46 + P57 and NOT P60, the ref70 manifest default with ABORT-SUITES on a MISS, the sha rule (recorded at rehearsal, required at launch), LD_BIN_PREBUILT, the budget from plan70.py",
      "|70a|63|64|65)" in runall and "|69c2|70a) ;;" in runall and 'P70=1; P46=1; P57=1' in runall and "P60=1" not in runall.split("P70=0;")[1].split("\n")[0] and "ref70-manifest.sha256" in runall
      and "ABORT-SUITES plan 70a suite-reuse MISS" in runall and "ABORT-BIN-SHA plan 70a" in runall and "plan70.py budget" in runall and 'elif [ "$P70" = 1 ] && [ -n "${LD_BIN_PREBUILT:-}" ]; then' in runall)
check("run_all: stage A only in the texts (smoke = 2 rows, 70a 7 500 s, 4 rehearsal rows), no BRS64 / stage C / LABEL70C",
      "7 500 s" in runall and "smoke = 2 rows (RP1536, P1536 at c8-100)" in runall and "the 4 rehearsal rows" in runall and "12 800" not in runall and "LABEL70C" not in runall and "BRS64" not in runall and "stage C (c2-100" not in runall)
check("run_all: the smoke / score / check calls (s70_score.py smoke70 70a|70r, score70, plan70.py check), the stage dispatch rep70a, the tools tests, both crlf lists name the new files",
      "s70_score.py smoke70" in runall and "s70_score.py score70" in runall and "plan70.py check" in runall and "70a) stage rep70a 70a" in runall and "test_harness70.py" in runall
      and all(runall.count(f) >= 1 for f in ("plan70.py s70_score.py test_harness70.py ref70-manifest.sha256",)) and "plan70.py s70_score.py test_harness70.py" in battery)
check("the 70 preflight tokens are checked with grep -aF (no regex on [SUMCAP])", 'grep -aqF -- "$_tok"' in battery and '"[SUMCAP]"' in battery and "RWM_SLAW" not in battery.split("Plan 70: main's binary")[1].split("fi\n")[0])
# the scorers' controller / gate echo is the DECLARED machine's (LD_MACHINE, exported by the battery's machine table): legacy keeps quinn's BBR, new wants bbr_rs, and a mismatch for the declared machine is still a VOID-WITNESS
import s69_score as _s69  # noqa: E402
import s_offbulk as _sob  # noqa: E402
_w = lambda cc, gates: {"cc": cc, "gates": gates, "qcc_block": cc == "bbr_rs", "hoff_lines": len(gates), "fs_over": 0, "hand_bind": 0.2, "cod": 1}      # noqa: E731
def _with_machine(m, fn):
    old = os.environ.pop("LD_MACHINE", None)
    if m is not None:
        os.environ["LD_MACHINE"] = m
    try:
        return fn()
    finally:
        os.environ.pop("LD_MACHINE", None)
        if old is not None:
            os.environ["LD_MACHINE"] = old
def _cc(m, cc):      # the off-Bulk scorer's machine witness on a row whose two endpoints echo `cc` (gate token as the declared machine's own); an unset LD_MACHINE aborts
    gate = {"bbr_rs": "1", "bbr": "0"}[cc]
    echo = {"bbr_rs": _BRS, "bbr": _STOCK}[cc]
    return bool(_with_machine(m, lambda: _sob.machine_problems([_G(gate), echo], [_G(gate), echo], [])))


def _aborts(fn):
    try:
        fn()
    except SystemExit as e:
        return e.code == 3
    return False
_wp = lambda m, kind, cc, gates: [x[1] for x in _with_machine(m, lambda: _s69.witness_problems(kind, "c2-100", _w(cc, gates), "g2"))]      # noqa: E731
check("off-Bulk scorer machine witness: legacy wants quinn's BBR with gate 0 (a bbr_rs echo voids), new wants bbr_rs with gate 1 (a stock echo voids), an unknown machine matches nothing, an UNSET machine aborts (ABORT-MACHINE rc 3: no default)",
      _aborts(lambda: _cc(None, "bbr")) and not _cc("legacy", "bbr") and _cc("legacy", "bbr_rs") and not _cc("new", "bbr_rs") and _cc("new", "bbr") and _cc("nonsense", "bbr") and _cc("nonsense", "bbr_rs"))
check("plan-69 witness of the plain arms (B, Z): legacy = quinn's BBR with no gate=on (a bbr_rs echo or gate=on voids; unset aborts, no default); new = bbr_rs with the gate on allowed, a stock echo voids",
      _aborts(lambda: _wp(None, "B", "bbr", [])) and not _wp("legacy", "B", "bbr", []) and not _wp("legacy", "Z", "bbr", []) and _wp("legacy", "B", "bbr_rs", []) and _wp("legacy", "B", "bbr", ["on"])
      and not _wp("new", "B", "bbr_rs", ["on"]) and not _wp("new", "Z", "bbr_rs", ["on"]) and _wp("new", "B", "bbr", []) and _wp("new", "Z", "bbr", ["on"])
      and not _wp("new", "G", "bbr_rs", ["on"]) and _wp("new", "G", "bbr_rs", []))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
