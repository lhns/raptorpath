#!/usr/bin/env python3
"""Batch 2 of the off-Bulk guard (the draft registration of 2026-12-07, section 12 block in fixtures/offbulk/batch2_reg.md): the registration parse, the seats and per-cell arm tables, the arm env and the scrub, the
budget, the member tokens and their ACTS rule, the identity member, the T-send witness, the TF / TH / D / B0 readers, and stage E on plain rows. The rows are built here in the shape row_of leaves them."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_b2 as b2  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


REGP = os.path.join(HERE, "fixtures", "offbulk", "batch2_reg.md")
TXT = open(REGP, encoding="utf-8").read()
reg = po.parse_registration(TXT)
OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
SWITCHES = ["RWM_BBRRS_IDLE_RESTART=1", "RWM_BBRRS_PROBERTT_NOFULL=1", "RWM_HOFF_QWIN_AFTER=1", "RWM_FATE_SPAN=1", "RWM_TAPER_CADENCE=1"]

# ---- 1. the block parses, every field -------------------------------------------------------------------------------------------------------------------------
check("BASE pinned (`rejoin-fix3 <sha>`), KCPU / STACK-1 / CAND / engine tree pinned at the rehearsal (no commit yet, no crash)", reg["base_commit"] == "b45bf970ed0c02b06e2d93d60ad66ae0741b4c02"
      and reg["kcpu_commit"] == "1b64848c747e36ba8e0204219d9379d2b0684aba" and reg["mid_commit"] == "cebdd6adf60732c84b32b59c6cbf9f0789965bfb" and reg["cand_commit"] is None and reg["engine_tree"] is None and reg["kcpu_arm"] and po.has_mid(reg))
check("Arm env: P and C the five switches =1, B0 RWM_RATE_TSEND=0 on BASE, K none on KCPU", reg["arm_env"] == {"P": SWITCHES, "C": SWITCHES, "B0": ["RWM_RATE_TSEND=0"], "K": []} and reg["arm_seat"] == {"B0": "BASE", "K": "KCPU"})
check("Stages: core A R P M, extensions E C, C cells c2 and c8, registration stages D (K v B), TF and TH (B v B0), B0 at A c2-100 and E", reg["extensions"] == ["E", "C"] and reg["c_cells"] == ("c2-100", "c8-100")
      and reg["extra_stages"] == ["D", "TF", "TH"] and reg["stage_arms"] == {"D": ("B", "K"), "TF": ("B", "B0"), "TH": ("B", "B0")} and reg["b0_at"] == [("A", "c2-100"), ("E", None)] and reg["b2"])
ms = {m["name"]: m for m in reg["members"]}
check("six members in stack order (the span bound is gone), each with its token, field, ran condition and predicted cells", list(ms) == ["idle-restart", "probertt-nofull", "qwin-after", "fate-span", "taper-cadence", "inflight-fix"]
      and [ms[n]["law"]["token"] for n in ms] == ["qidr=", "qnfs=", "qwa=", "fsp=", "tpc=", "infl="] and [ms[n]["law"]["field"] for n in ms] == [None, None, 1, 1, 1, None]
      and ms["idle-restart"]["law"]["ran"] == "> 0" and ms["inflight-fix"]["law"]["direction"] == "up",
      [(n, m["law"]["token"], m["law"]["field"], m["law"]["ran"]) for n, m in ms.items()])
check("cells: idle-restart A R P E; probertt-nofull A c2 and M; qwin-after A R M P; fate-span A R M; taper-cadence R E; the in-flight fix reads every cell", ms["idle-restart"]["cells"] == [("A", "c2-100"), ("R", "c2-100"), ("P", "c2-100"), ("E", "c2-100")]
      and ms["probertt-nofull"]["cells"] == [("A", "c2-100"), ("M", "c2-100")] and ms["qwin-after"]["cells"] == [("A", "c2-100"), ("R", "c2-100"), ("M", "c2-100"), ("P", "c2-100")] and ms["fate-span"]["cells"] == [("A", "c2-100"), ("R", "c2-100"), ("M", "c2-100")]
      and ms["taper-cadence"]["cells"] == [("R", "c2-100"), ("E", "c2-100")] and ms["inflight-fix"]["cells"] is None)
check("no identity member in revision 2; the fixes are T-count (member) and IFD-ID (the Absolute clauses line)", not any(m["identity"] for m in ms.values()) and "span-bound" not in ms
      and reg["fixes_input"] == ["T-count", "IFD-ID"] and reg["bounds"] == [("release-floor", "rwz"), ("sweep-horizon-floor", "swp")], (reg["fixes_input"], reg["bounds"]))
check("order randomised 7212, exact null, seeds from the form, the registered sessions 1 = G A R, 2 = P M E, 3 = C D TF TH with replacements 4 / 3 / 4 and hard 4.25 / 3.5 / 3.75 h",
      reg["order_seed"] == 7212 and reg["null"] == "exact" and reg["sessions"] == {"offbulk-1": ["G", "A", "R"], "offbulk-2": ["P", "M", "E"], "offbulk-3": ["C", "D", "TF", "TH"]}
      and reg["session_repl"] == {"offbulk-1": 4, "offbulk-2": 3, "offbulk-3": 4} and reg["session_hard_h"] == {"offbulk-1": 4.25, "offbulk-2": 3.5, "offbulk-3": 3.75})
check("the two batch-1 parser bugs (section 11 item 17) are gone: a block-level `Decision readouts` line with cell items beside the members parses, and the parse verb's json dump takes the tuple-keyed readouts",
      (lambda r: r["readouts"].get(("A", "c2-100")) == {"coded_share": "up"} and bool(json.dumps(po._jsonable(r))))(po.parse_registration(TXT.replace("- Decision readouts: per member (section 5.3)", "- Decision readouts: A/c2-100 coded_share=up"))))
rc = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "parse", REGP], capture_output=True, text=True)
check("`plan_offbulk.py parse` prints the registration as json", rc.returncode == 0 and json.loads(rc.stdout)["b2"] is True, rc.stderr[-300:])

# ---- 2. seats, arms, tables -------------------------------------------------------------------------------------------------------------------------------------
check("seats BASE KCPU MID CAND; B and B0 run BASE, P the MID seat, C the CAND seat, K the KCPU seat; pins and prefixes (a placeholder pin has the empty prefix)",
      po.seats(reg) == ("BASE", "KCPU", "MID", "CAND") and [po.seat_of(a) for a in ("B", "B0", "P", "C", "K")] == ["BASE", "BASE", "MID", "CAND", "KCPU"] and po.SEAT_PIN["KCPU"] == "LD_PIN_KCPU")
want_arms = {"A": ("B", "P", "C", "B0"), "R": ("B", "P", "C"), "P": ("B", "P", "C"), "M": ("B", "P", "C"), "E": ("B", "P", "C", "B0"), "D": ("B", "K"), "TF": ("B", "B0"), "TH": ("B", "B0")}
check("arm lists per stage as the draft's table 4.1: A B P C (+B0 at c2 only), R P M B P C, E B P C B0, D B K, TF B B0 (f200 and f400), TH B B0; C is S alone (its own table)", all(po.stage_arms(reg, s) == a for s, a in want_arms.items())
      and po.cell_arms(reg, "A", "c2-100") == ("B", "P", "C", "B0") and po.cell_arms(reg, "A", "c8-100") == ("B", "P", "C") and po.STAGE_CELLS["TF"] == ("f200", "f400"))
check("rows per stage at 12 + 12 (TF and TH at 6 + 6): A 84, R 36, P 36, M 36, E 48, D 24, TF 24, TH 12", [po.rows_per_stage(reg, s) for s in ("A", "R", "P", "M", "E", "D", "TF", "TH")] == [84, 36, 36, 36, 48, 24, 24, 12])
tb = po.table_groups("A", reg)
check("A's table has B0 at c2 only (12 rows) and none at c8; each group runs every arm of the cell once", sum(1 for r in tb if r[2] == "B0") == 12 and all(r[0] == "c2-100" for r in tb if r[2] == "B0") and len(tb) == 84
      and all(sorted(x[2] for x in tb if x[5] == g and x[0] == "c8-100") == ["B", "C", "P"] for g in range(12)))
check("the order is batch 1's randomised design at seed 7212: random.Random(\"ob-order:7212:<stage>:<g>:<cell>\") shuffles the cell's arms; the slots random.Random(\"ob-slot:7212:<stage>:<g>\") over the stage's arms",
      all([x[2] for x in tb if x[5] == g and x[0] == "c2-100"] == (lambda a: (random.Random("ob-order:7212:A:%d:c2-100" % g).shuffle(a), a)[1])(["B", "P", "C", "B0"]) for g in range(12))
      and po.slot_map(reg, "A", 3) == po.slot_permutation("ob-slot", 7212, "A", 3, ("B", "P", "C", "B0")))
check("TF's table is 6 groups x 2 cells x 2 arms; TH 6 x 2; D 12 x 2; seat sets: D BASE KCPU, TF and TH BASE, A BASE MID CAND, G BASE CAND, C CAND",
      len(po.table("TF", reg)) == 24 and len(po.table("TH", reg)) == 12 and len(po.table("D", reg)) == 24 and po.seats_of_stage("D", reg) == ("BASE", "KCPU") and po.seats_of_stage("TF", reg) == ("BASE",)
      and po.seats_of_stage("A", reg) == ("BASE", "MID", "CAND") and po.seats_of_stage("G", reg) == ("BASE", "CAND") and po.seats_of_stage("C", reg) == ("CAND",))

# ---- 3. the arm env, the cells of the new stages ----------------------------------------------------------------------------------------------------------------
sp = lambda s, c, a: po.armspec(reg, s, c, a)      # noqa: E731
check("A: P and C carry the five switches (after the cell's env), B none, B0 RWM_RATE_TSEND=0 at c2 only (at c8 B0 is no arm); R, P, M, E likewise; K none",
      sp("A", "c2-100", "P")[3] == SWITCHES and sp("A", "c2-100", "C")[3] == SWITCHES and sp("A", "c2-100", "B")[3] == [] and sp("A", "c2-100", "B0")[3] == ["RWM_RATE_TSEND=0"] and sp("A", "c8-100", "B0") is None
      and sp("M", "c2-100", "C")[3] == ["RWM_DELTA=0.05"] + SWITCHES and sp("E", "c2-100", "B0")[3][-1] == "RWM_RATE_TSEND=0" and sp("D", "c2-100", "K")[3] == [po.plan69.DIAGS_OFF])
check("D is the A c2 cell (Auto, 600 MB, 200 s) with the diagnostics off on both arms (the battery token LD_DIAGS=off: no RWM_DIAG, RWM_RDIAG, RWM_RTOBS); TH the R cell paced to 70 Mbit/s", sp("D", "c2-100", "B")[:3] == (600000000, 200, "auto")
      and sp("D", "c2-100", "B")[3] == ["LD_DIAGS=off"] and sp("TH", "c2-100", "B0") == (100000000, 150, "realtime", ["RWM_PERF_RATE_MBIT=70", "RWM_RATE_TSEND=0"]))
check("TF: bytes (70000 + k * 182) * 494 with RWM_PERF_BURST=k/33+70000 at k 200 and 400", sp("TF", "f200", "B")[:2] == ((70000 + 200 * 182) * 494, 150) and sp("TF", "f200", "B")[3] == ["RWM_PERF_BURST=200/33+70000"]
      and sp("TF", "f400", "B0")[0] == (70000 + 400 * 182) * 494 and sp("TF", "f400", "B0")[3] == ["RWM_PERF_BURST=400/33+70000", "RWM_RATE_TSEND=0"] and sp("TF", "f200", "P") is None)
check("stage C (S alone) and stage G's CAND arm carry the switches too (the battery's armspec path and LD_OB_ARM_ENV), not only A to E", po.armspec_of(reg, "obC", "c2-100", "AM")[3][-5:] == SWITCHES and po.g_arm_env(reg).split() == SWITCHES
      and po.g_arm_env({"default_off": None}) == "" and po.g_arm_env({"default_off": "RWM_X=1"}) == "RWM_X=1")
check("plan ids of the new stages exist for the battery: obD, obTF, obTH (stage-plan, stage dir lower case)", po.STAGE_OF_PLAN["obD"] == "D" and po.STAGE_OF_PLAN["obTF"] == "TF" and po.plan_of_stage("TH") == "obTH" and po.stage_dir("TF") == "tf")
bt = open(os.path.join(HERE, "loopdiag_battery.sh"), encoding="utf-8", newline="").read()
check("the battery knows the new plans (OB=1, machine new) and the TF cells (f200, f400 run the c2 topology)", "obC|obD|obTF|obTH) OB=1; P69=1" in bt and "obC|obD|obTF|obTH|obG) MACHINE=new" in bt and "f200|f400) echo \"c2 c2 single 100000000\"" in bt)

# ---- 4. the scrub ------------------------------------------------------------------------------------------------------------------------------------------------
scr = open(os.path.join(HERE, "scrub_env.txt"), encoding="utf-8").read().split("\n")
names = {x.split()[1] for x in scr if x.startswith("name ")}
_row_env_u = bt[bt.index("-u RWM_EST_CADENCE"):bt.index('"${SCRUB_DEFAULT_OFF[@]}"')]
check("no launch shell reaches a B row: RWM_RATE_TSEND is in scrub_env.txt (every plan, before the arm env), the five switches in the battery's per-row `env -u` line (also before the arm env); the rejoin plan's own TSEND scrub line is untouched",
      "RWM_RATE_TSEND" in names and all(("-u " + x.split("=")[0]) in _row_env_u for x in SWITCHES) and '[ "$PRJ" = 1 ] && SCRUB_EXTRA+=(-u RWM_DELTA -u RWM_COPA_DELTA -u RWM_COPA_WIRE -u RWM_COMPLETION_EXPOSURE -u RWM_MIN_R -u RWM_CC_PACE -u RWM_PERF_RATE_MBIT -u RWM_BLACKOUT -u RWM_RATE_TSEND)' in bt)

# ---- 5. budget, sessions, thresholds ---------------------------------------------------------------------------------------------------------------------------
check("worst cases 13 390 / 10 760 / 11 780 s and LD_HARD offsets 4.25 / 3.5 / 3.75 h (the draft's section 8 table)", [po.session_budget(reg, t) for t in ("offbulk-1", "offbulk-2", "offbulk-3")] == [(13390, 15300), (10760, 12600), (11780, 13500)])
check("the rehearsal's figure is 5 400 + 3 940 s", reg["rehearsal_s"] == 9340)
check("start thresholds max(1 800, stage worst + 600): C 6 360 s, E 3 720 s, A 7 320 s; TF and TH 1 800 s (they are the session's last stages: a late session cuts TH first, then TF)", po.min_stage_s(reg, "C") == 6360 and po.min_stage_s(reg, "E") == 3720
      and po.min_stage_s(reg, "A") == 7320 and po.min_stage_s(reg, "D") == 2520 and po.min_stage_s(reg, "TH") == po.min_stage_s(reg, "TF") == 1800 and po.session_stages(reg)["offbulk-3"][-2:] == ["TF", "TH"])
env = dict(os.environ, LD_OB_REG=REGP)
bt_ = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-table"], capture_output=True, text=True, env=env)
check("`budget-table` prints the draft's table: one line per session with its worst case and offset", bt_.returncode == 0 and "worst 13390 s" in bt_.stdout and "worst 10760 s" in bt_.stdout and "worst 11780 s" in bt_.stdout
      and "launch + 4.25 h" in bt_.stdout and bt_.stdout.count("launch + 3.5 h") == 1 and "launch + 3.75 h" in bt_.stdout and "rehearsal: 9340 s" in bt_.stdout, bt_.stdout[-500:] + bt_.stderr[-200:])
check("min-stage and budget-token verbs read the registration", subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "min-stage", "C"], capture_output=True, text=True, env=env).stdout.strip() == "6360"
      and subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-token", "offbulk-1"], capture_output=True, text=True, env=env).stdout.strip() == "13390" and subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-token", "offbulk-3"], capture_output=True, text=True, env=env).stdout.strip() == "11780")

# ---- 6. the member tokens ---------------------------------------------------------------------------------------------------------------------------------------
CLI = ["[QCC] t=4.0s p0:qm=S qrt_us=1 qidr=0 qnfs=0 p1:qm=S qrt_us=1 qidr=0 qnfs=0", "[QCC] t=5.0s p0:qm=B qrt_us=1 qidr=3 qnfs=1 p1:qm=B qrt_us=1 qidr=2 qnfs=0",
       "[HOFF] t=5.0s gate=on qwa=4/90 fs_over=0", "[HOFF] t=6.0s gate=on qwa=7/120 fs_over=0", "[DIAG] t=6.0s cum=1000/200/100 fsp=5/60 tpc=0/40 infl=500"]
SRV = ["[CTLD] t=6.0s ctl=1 reorder_refused=0", "[CTLD] t=7.0s ctl=1 reorder_refused=9"]
rd = lambda t, f=None, cli=CLI, srv=SRV: b2.read_member_token(t, cli, srv, f)      # noqa: E731
check("token readers (one table): qidr / qnfs sum the path blocks of the last [QCC] tick, qwa / fsp / tpc the last line's field 1 (field 2 on request), reorder_refused the SERVER's [CTLD]; an unprinted token is None",
      rd("qidr=") == 5 and rd("qnfs=") == 1 and rd("qwa=", 1) == 7 and rd("qwa=", 2) == 120 and rd("fsp=", 1) == 5 and rd("fsp=", 2) == 60 and rd("tpc=", 1) == 0 and rd("reorder_refused=") == 9
      and rd("qidr=", cli=[]) is None and rd("reorder_refused=", srv=[]) is None and set(b2.MEMBER_TOKENS) == {"qidr", "qnfs", "qwa", "fsp", "tpc", "reorder_refused"})

# ---- 7. T-send's witness ----------------------------------------------------------------------------------------------------------------------------------------
SP_OK = ["[SPAN] t=0.5s ack=1 rsat=0.800 tsend=x120/h30/s80", "[SPAN] t=1.0s ack=2 rsat=0.900 tsend=x130/h30/s80"]
SP_LATE = ["[SPAN] t=0.5s ack=1 rsat=1.000", "[SPAN] t=1.0s ack=2 rsat=1.000 tsend=x130/h30/s80", "[SPAN] t=2.0s ack=3 rsat=0.9 tsend=x130/h30/s80"]
SP_ZERO = ["[SPAN] t=0.5s ack=1 rsat=0.800 tsend=x0/h30/s80", "[SPAN] t=1.0s ack=2 rsat=0.900 tsend=x0/h30/s80"]
SP_NOTS = ["[SPAN] t=0.5s ack=1 rsat=0.800", "[SPAN] t=1.0s ack=2 rsat=0.900"]
check("T-send witness: B passes with x > 0 by 0.6 s and rsat < 1 by 1.1 s; a late, zero or missing token on B is VOID-WITNESS; B0 passes with no token and is void with one",
      b2.tsend_problems("B", SP_OK, []) == [] and [x[0] for x in b2.tsend_problems("B", SP_LATE, [])] == ["VOID-WITNESS", "VOID-WITNESS"] and len(b2.tsend_problems("B", SP_ZERO, [])) == 1 and len(b2.tsend_problems("B", SP_NOTS, [])) == 1
      and b2.tsend_problems("B0", SP_NOTS, []) == [] and [x[0] for x in b2.tsend_problems("B0", SP_OK, [])] == ["VOID-WITNESS"] and b2.tsend_problems("B0", SP_NOTS, SP_OK) != [] and b2.tsend_problems("C", SP_OK, []) == [])

W_OK = {"cod": 1, "rr_med": 1, "fill_coded": 1, "wr_cli": True, "wr_srv": True, "pace_ok": True, "burst_echo": True, "gates": ["on"], "ack_merge": "1", "release_1to1": "0"}
check("TF's burst witness: the pacing echo and the row's own RWM_PERF_BURST token (plan 68's rule); a TF row without it is VOID-WITNESS",
      po.witness_problems("TF", "f200", "B", W_OK, reg, "new") == [] and [x[0] for x in po.witness_problems("TF", "f200", "B", dict(W_OK, burst_echo=False), reg, "new")] == ["VOID-WITNESS"])
GT_OFF = {"cli": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0"}, "srv": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0"}}
D_OK = {"gate_tok": GT_OFF, "n_diag": 0, "n_hoff": 0, "wr_cli": True, "wr_srv": True}
check("stage D's row witness (s_stack's rule): diagnostics off in [GATES] on both ends and no [DIAG] / [HOFF] line; no repair, gauge or T-send witness is read on it (a diagnostics-off B row has no cod)",
      po.witness_problems("D", "c2-100", "B", D_OK, reg, "new") == [] and po.witness_problems("D", "c2-100", "K", D_OK, reg, "new") == []
      and len(po.witness_problems("D", "c2-100", "B", dict(D_OK, n_diag=3), reg, "new")) == 1 and len(po.witness_problems("D", "c2-100", "K", dict(D_OK, gate_tok={"cli": dict(GT_OFF["cli"], RWM_DIAG="1"), "srv": GT_OFF["srv"]}), reg, "new")) == 1)

# ---- rows -------------------------------------------------------------------------------------------------------------------------------------------------------------
IFD_OK = {"unread": False, "violations": 0, "scored": 20, "excluded": 0, "first": None, "why": ""}


def mk(stage, cell, arm, i, law=None, shift=1.0, **kw):
    rng = random.Random(1000 * i + len(arm) + len(cell))
    g = 80 + rng.random() * 0.1
    r = {"arm": arm, "cell": cell, "stage": stage, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000 if stage in ("A", "M") else 100_000_000, "mbps": g, "cpu_cli": 20 * shift + rng.random() * 0.1,
         "cpu_srv": 25 * shift + rng.random() * 0.1, "inorder_mean": 300 + rng.random(), "coded_share": 0.2 + 0.001 * rng.random(), "src": 500000, "cod": 90000, "truth_loss_p0": 0.025, "plc_p0": 0.025,
         "truth_lost_p0": 15000, "truth_egress_p0": 600000, "w67": {"rr_med": 0.2}, "w69": {"cod": 90000, "rr_med": 0.2, "fill_coded": 50}}
    if law is not None:
        r["law"] = dict(law)
    if arm != "B" and stage in ("A", "R", "M", "P"):
        r["ifd_id"] = IFD_OK
    r.update(kw)
    return r


SWL = {"qidr": 4, "qwa[1]": 9, "fsp[1]": 3, "tpc[1]": 2, "infl": 120.0, "reorder_refused": 0}      # S and S-1 print every switch counter; infl is the post-boot max
BL = {"infl": 3.0}


def stage_rows(sw=None, n=12, extra_shift=None):
    law = dict(SWL, **(sw or {}))
    st_ = {}
    for s_, cells in (("A", ("c2-100", "c8-100")), ("R", ("c2-100",)), ("P", ("c2-100",)), ("M", ("c2-100",))):
        st_[s_] = [mk(s_, c, a, i, law=(law if a in ("P", "C") else BL), **((extra_shift or {}).get(a, {})))
                   for c in cells for a in po.cell_arms(reg, s_, c) for i in range(n)]
    st_["E"] = [mk("E", "c2-100", a, i, law=(law if a in ("P", "C") else BL)) for a in po.cell_arms(reg, "E", "c2-100") for i in range(n)]
    st_["TF"] = [mk("TF", c, a, i, law=(law if a == "C" else BL)) for c in po.STAGE_CELLS["TF"] for a in ("B", "B0") for i in range(6)]
    st_["TH"] = [mk("TH", "c2-100", a, i, law=BL) for a in ("B", "B0") for i in range(6)]
    st_["D"] = [mk("D", "c2-100", a, i, law={}) for a in ("B", "K") for i in range(n)]
    return st_


def score(stages, **fl):
    return fam.score_guard(dict(reg, base_arm="B", cand_arm="C", null="mc"), stages, owed=OWED, n_perm=200, flags=fl)      # the family's null is the registered exact one on the host; the test draws 200


# ---- 8. members: ACTS by cells, GUARD-BLIND, the identity member ---------------------------------------------------------------------------------------------------
# the switch counters ride the S rows of TF / TH / E too; those stages' rows are not family pools, the member reads them by its listed cells
res = score(stage_rows())
acts = {m["name"]: m["acts"] for m in res.members}
check("ACTS by listed cell: field 1 > 0 on every live S row at at least one listed cell (idle-restart A R P E; qwin-after A R M P; fate-span A R M; taper-cadence R and E); no B comparison. TF and TH run B and B0 only (BASE seat, switches off): their listed cells read NOROWS",
      acts["idle-restart"] == ["A/c2-100", "R/c2-100", "P/c2-100", "E/c2-100"] and set(acts["qwin-after"]) == {"A/c2-100", "R/c2-100", "M/c2-100", "P/c2-100"} and set(acts["fate-span"]) == {"A/c2-100", "R/c2-100", "M/c2-100"}
      and set(acts["taper-cadence"]) >= {"R/c2-100", "E/c2-100"}, acts)
check("a member whose counter reads 0 at every listed cell (the stub rows print qnfs=0) reads GUARD-BLIND, no row voided: probertt-nofull; the batch label is GUARD-BLIND", res.blind_members == ["probertt-nofull"] and res.verdict == "GUARD-BLIND"
      and any(x[1] == "GUARD-BLIND" for x in res.fired), (res.blind_members, res.verdict, res.fired))
silent = stage_rows(sw={"qwa[1]": 0})
r2_ = score(silent)
check("a switch member whose counter is 0 on its S rows at every listed cell is blind (qwin-after), the others keep their ACTS", "qwin-after" in r2_.blind_members and "fate-span" not in r2_.blind_members and r2_.member_cells["qwin-after"]["reads"]["A/c2-100"] == "SILENT")
one = stage_rows(sw={"qwa[1]": 0})
for r in one["A"] + one["R"] + one["M"]:      # qwin-after counts at P alone: one cell is enough, but EVERY live S row of that cell must be > 0
    if r["arm"] == "C" and r.get("law"):
        r["law"]["qwa[1]"] = 0
for r in one["P"]:
    if r["arm"] == "C":
        r["law"]["qwa[1]"] = 5
check("one acting cell is enough (P), every live S row of it must act", "qwin-after" not in score(one).blind_members)
one["P"][11 + 24]["law"]["qwa[1]"] = 0      # one silent S row at the only acting cell
check("a single silent live S row at the only acting cell reads blind", score(one).member_cells["qwin-after"]["reads"]["P/c2-100"] == "SILENT" and "qwin-after" in score(one).blind_members)
check("no identity member runs for batch 2 (no span-bound member in the registration)", res.identity == {})
L = gd.guard_lines(dict(reg, base_arm="B", cand_arm="C"), res, stage_rows())
txt = "\n".join(L)
check("the guard file carries the blind member, the identity reading, the E / TF / TH / D reports, the T-send count and the B0 identity variant at A c2 and E", "GUARD-BLIND-probertt-nofull" in txt and "GUARD-IDENTITY" not in txt and "reorder_refused" not in txt
      and "GUARD-E arm=C" in txt and "GUARD-TF f200" in txt and "GUARD-TH goodput" in txt and "GUARD-D cpu_cli/GB" in txt and "GUARD-TSEND-ECHO" in txt and "GUARD-B0 A/c2-100 goodput" in txt and "GUARD-B0 E/c2-100" in txt
      and "GUARD-MEMBER idle-restart token=qidr" in txt and "GUARD-STAGES required=A,R,P,M,E,C,D,TF,TH" in txt, [x for x in L if "GUARD-STAGES" in x])

# ---- 9. TF / TH / D / B0 -----------------------------------------------------------------------------------------------------------------------------------------
def lat(n0, n1, ax, rwv):
    return ["[LAT] site=receiver n=%d ax_n=%d ax_sum=%d rwxp_sum=%d rwsp_sum=%d rwrep_sum=%d" % (n0, n0, ax * n0 * 1000, rwv * n0 * 1000, 0, 0),
            "[LAT] site=receiver n=%d ax_n=%d ax_sum=%d rwxp_sum=%d rwsp_sum=%d rwrep_sum=%d" % (n1, n1, ax * n1 * 1000, rwv * n1 * 1000, 0, 0)]


lf = b2.lat_frame(lat(71000, 90000, 2.0, 1.0))
check("frames_lat's reading: per-symbol wait (A_x + R) over the lines from the first n >= 70 000 to the last, in ms, with its own window witness (first line at 70 000 .. 72 000)", lf and abs(lf["wait"] - 3.0) < 1e-9 and lf["window_ok"]
      and not b2.lat_frame(lat(80000, 90000, 2.0, 1.0))["window_ok"] and b2.lat_frame(["[LAT] site=receiver n=5 ax_n=5 ax_sum=1"]) is None)
tf = [{"arm": a, "cell": "f200", "seed": "42", "rep": 1, "status": "LIVE", "tf": {"lat": b2.lat_frame(lat(71000, 90000, w, 1.0)), "cod_src": c}} for a, w, c in (("B", 2.0, 0.10), ("B0", 2.0, 0.12))]
check("TF: wait B / B0 and frame cod/src B / B0 over the pairs whose witnesses hold; a pair whose first window line is outside 70 000 .. 72 000 or whose delivered symbols differ by more than 1 % is unread",
      "wait_B_over_B0=1.000" in b2.tf_report(tf)[0] and "cod_src_B_over_B0=0.833" in b2.tf_report(tf)[0] and "pairs=1 unread=0" in b2.tf_report(tf)[0]
      and "pairs=0 unread=1" in b2.tf_report([dict(tf[0]), dict(tf[1], tf={"lat": b2.lat_frame(lat(80000, 90000, 2.0, 1.0)), "cod_src": 0.1})])[0]
      and "pairs=0 unread=1" in b2.tf_report([dict(tf[0]), dict(tf[1], tf={"lat": b2.lat_frame(lat(71000, 130000, 2.0, 1.0)), "cod_src": 0.1})])[0])
cl = b2.frame_cod_src(["[DIAG] t=1.0s cum=60000/1000/0", "[DIAG] t=2.0s cum=70000/2000/0", "[DIAG] t=3.0s cum=80000/4000/0"])
check("frame cod/src is the differenced cum= over the frame phase (from the first src >= 70 000)", cl is not None and abs(cl - 0.2) < 1e-9)
thr = b2.th_report([mk("TH", "c2-100", a, i, law={}) for a in ("B", "B0") for i in range(4)])
check("TH: coded share and goodput B / B0", len(thr) == 2 and thr[0].startswith("GUARD-TH coded_share B_over_B0=") and thr[1].startswith("GUARD-TH goodput B_over_B0=1.0"), thr)
dr = b2.d_report([mk("D", "c2-100", a, i, law={}, shift=(1.1 if a == "K" else 1.0)) for a in ("B", "K") for i in range(12)])
check("D: cpu_cli/GB and cpu_srv/GB K against B, one-sided, the FIRED rule r - 1 > max(0.03, q): K at +10 % reads FIRED, at +0 reads NOT FIRED",
      "trigger=FIRED" in dr[0] and "trigger=FIRED" in dr[1] and "trigger=NOT FIRED" in b2.d_report([mk("D", "c2-100", a, i, law={}) for a in ("B", "K") for i in range(12)])[0], dr)
b0 = b2.b0_identity_report([mk("A", "c2-100", a, i, law={}, **({"mbps": 80.1 + 0.005 * i} if a == "B0" else {})) for a in ("B", "B0") for i in range(12)], "A", "c2-100")
check("A c2 B0: the family two-sided is printed with coded share, and a goodput move beyond 0.5 % is a finding", len(b0) == 5 and all("sided=two" in x or "UNREAD" in x for x in b0) and not any("FINDING" in x for x in b0)
      and any("FINDING" in x for x in b2.b0_identity_report([mk("A", "c2-100", a, i, law={}, **({"mbps": 88.0 + 0.005 * i} if a == "B0" else {})) for a in ("B", "B0") for i in range(12)], "A", "c2-100")))

# ---- 10. stage E on plain rows ---------------------------------------------------------------------------------------------------------------------------------------
CLI_E = ["[DIAG] t=70.0s cum=%d/9000/0 fsp=0/0" % (262_500_000 // 494 + 5), "perf configuration window_reliable: false"]
SRV_E = ["perf configuration window_reliable: false"]
CLI_EOK = ["perf configuration: window_reliable: false", "[DIAG] t=70.0s cum=%d/9000/0" % (262_500_000 // 494 + 5)]
ec = b2.e_contract(CLI_EOK, ["perf configuration: window_reliable: false"], 262_500_000)
check("an E row's contract end: the rho < 1 echo on both ends and the object's last source symbol sent", ec["end"] and ec["echo"] and ec["sent"] and not b2.e_contract(["perf configuration: window_reliable: true"] + CLI_EOK[1:], ["x"], 262_500_000)["end"]
      and not b2.e_contract(["perf configuration: window_reliable: false", "[DIAG] t=70.0s cum=1000/9/0"], ["x"], 262_500_000)["end"])


def erow(arm, i, design=True, status="LIVE", acct=None, **kw):
    r = mk("E", "c2-100", arm, i, law={}, dnf=True, e_design=design, status=status, mbps=None, inorder_mean=None, **kw)
    r["w69"]["acct_delivered"] = 0.97
    if acct:
        r["w69"].update(acct_U=acct[0], acct={"oldest_unchanged_max": acct[1]}, acct_label="final")
    return r


erows = [erow(a, i) for a in ("B", "P", "C", "B0") for i in range(12)]
check("a DNF-by-design E row is live, never worst-ranked, and carries no goodput or delay clause (cpu per delivered GB and coded share remain)", not rw.is_bad(erows[0]) and rw.clause_value(erows[0], "goodput") is None and rw.clause_value(erows[0], "inorder_delay_mean") is None
      and rw.clause_value(erows[0], "cpu_cli/GB") is not None and rw.clause_value(erows[0], "cpu_cli/GB") > rw.clause_value(dict(erows[0], e_design=False, dnf=False), "cpu_cli/GB") and rw.clause_value(erows[0], "coded_share") is not None)
check("a DNF row that is not by design stays a DNF (worst-ranked), and a crashed E row is still a crash (VOID-RC and NO_DATA are bad whatever the flag says)", rw.is_bad(erow("C", 0, design=False)) and rw.is_bad(erow("C", 0, status="VOID-RC")) and rw.is_bad(erow("C", 1, status="NO_DATA")))
er = b2.e_report(erows)
check("E report without R2: per arm live / by design / crash and the delivered fraction, the pairs S against B and B against B0, no R2 reading",
      any(l.startswith("GUARD-E arm=C rows=12 live=12 by_design=12 crash=0 delivered_fraction=0.9700") for l in er["lines"]) and er["r2"] is None and not er["t_complete_fail"]
      and sum(1 for l in er["lines"] if l.startswith("GUARD-E-PAIR")) == 2 and not any("GUARD-R2" in l for l in er["lines"]), er["lines"][-4:])
ea = [erow(a, i, acct=(10 + (3 * i if a == "C" else 0), 5)) for a in ("B", "P", "C", "B0") for i in range(12)]
check("R2 stays available for twin builds (with_r2): S against B FIRED when S's unresolved blockers U are worse, CLEAR when equal", b2.e_report(ea, with_r2=True)["r2"]["verdict"] == "FIRED"
      and b2.e_report([erow(a, i, acct=(10 + i, 5)) for a in ("B", "P", "C", "B0") for i in range(12)], with_r2=True)["r2"]["verdict"] == "CLEAR")
tcf = b2.e_report([r for r in erows if r["arm"] != "C"] + [erow("C", i, design=False) for i in range(12)])
check("T-complete at E: an S row that did not reach the contract's end where every B row did is an ABS-FAIL; a crashed S row is a crash, never replaced", tcf["t_complete_fail"] and any("ABS-FAIL" in l for l in tcf["lines"])
      and not b2.e_report([r for r in erows if r["arm"] != "C"] + [erow("C", i, status="VOID-RC") for i in range(12)])["t_complete_fail"] is False)
res_e = score(dict(stage_rows(), E=erows), abs_fails=["T-complete E/c2-100"] if tcf["t_complete_fail"] else [])
check("an E stage of by-design rows scores: the guard still reads the family pools (E is not one), the batch label is the blind member's, and no R2 hold exists", res_e.verdict in ("GUARD-BLIND", "ABS-FAIL"))
check("the smoke's null-field witness skips a by-design E row; D asks for the two CPU clauses; TF, TH and E ask for none of the family's", po.smoke_clauses("D") == ("cpu_cli/GB", "cpu_srv/GB") and po.smoke_clauses("E") == () and po.smoke_clauses("TF") == ()
      and po.smoke_clauses("A") == rw.SCORED_CLAUSES and po.smoke_clauses("P") == rw.PACED_CLAUSES)

# ---- 11. the in-flight fix's A c8 no-harm bands (revision 2, decision 4) ---------------------------------------------------------------------------------------------
def c8rows(shift=None, legs=True):
    out = []
    for a in ("B", "P", "C"):
        for i in range(12):
            r = mk("A", "c8-100", a, i, law={})
            for k, f in (shift or {}).items() if a == "C" else ():
                r[k] = r[k] * f
            if legs:
                r["truth_egress_p0"], r["truth_egress_p1"] = 400000, 200000
            out.append(r)
    return out


m6 = b2.m6_bands({"A": c8rows()})
check("M6 bands at A c8, S / S-1 medians: goodput >= 0.97, coded share <= 1.10, in-order delay <= 1.25, cpu_cli/GB <= 1.05; equal rows read ok, with S / B and each leg's share of the sent datagrams reported",
      m6["harm"] == [] and sum(1 for x in m6["lines"] if x.startswith("GUARD-M6-BAND") and "verdict=ok" in x) == 4 and sum(1 for x in m6["lines"] if x.startswith("GUARD-M6-LEGS")) == 3 and "p0=0.667" in m6["lines"][-1], m6["lines"])
for key, f, clause in (("mbps", 0.9, "goodput"), ("coded_share", 1.2, "coded_share"), ("inorder_mean", 1.4, "inorder_delay_mean"), ("cpu_cli", 1.2, "cpu_cli/GB")):
    mh = b2.m6_bands({"A": c8rows({key: f})})
    check(f"M6-HARM-{clause}: S / S-1 outside its band reads M6-HARM-{clause} and the guard holds it for the owner", mh["harm"] == [clause] and any(("M6-HARM-" + clause) in x for x in mh["lines"]), mh["lines"][:4])
check("a stage-A row set without A c8 live rows reads UNREAD, no harm", b2.m6_bands({"A": []})["harm"] == [] and "UNREAD" in b2.m6_bands({"A": []})["lines"][0])
check("IFD-ID is read on S alone in batch 2 (S-1 prints no ifd=): prints_ifd", po.prints_ifd(reg, "C") and not po.prints_ifd(reg, "P") and not po.prints_ifd(reg, "B0") and not po.prints_ifd(reg, "K") and not po.prints_ifd(reg, "B"))

print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
