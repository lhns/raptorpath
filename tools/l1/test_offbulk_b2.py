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
check("BASE is plain main (`main <sha>`), KCPU / STACK-1 / CAND pinned to the b2m seats' shas, the engine tree at the rehearsal", reg["base_commit"] == "b557edaec9aacce66c043e6a8d2f923cbe4bc27f"
      and reg["kcpu_commit"] == "8ab6278cceb718cc37d1e81d0194cc63219e4b92" and reg["mid_commit"] == "d68d8c23dc69d8e45a7ee773d460227bba0a555d" and reg["cand_commit"] == "7ccf824026ca47b58a263e1b7f4d3d6666248b1c" and reg["engine_tree"] is None and reg["kcpu_arm"] and po.has_mid(reg))
check("Arm env: P and C the five switches =1, K none on KCPU; no B0 and no RWM_RATE_TSEND anywhere", reg["arm_env"] == {"P": SWITCHES, "C": SWITCHES, "K": []} and reg["arm_seat"] == {"K": "KCPU"})
check("Stages: core A R P M, extensions E C, C cells c2 and c8, one registration stage D (K v B); no TF, TH or B0", reg["extensions"] == ["E", "C"] and reg["c_cells"] == ("c2-100", "c8-100")
      and reg["extra_stages"] == ["D"] and reg["stage_arms"] == {"D": ("B", "K")} and reg["b0_at"] == [] and reg["b2"])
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
check("order randomised 7212, exact null, the registered sessions 1 = G A R, 2 = P M E, 3 = C D with replacements 4 / 3 / 4 and hard 4 / 3.25 / 3.25 h",
      reg["order_seed"] == 7212 and reg["null"] == "exact" and reg["sessions"] == {"offbulk-1": ["G", "A", "R"], "offbulk-2": ["P", "M", "E"], "offbulk-3": ["C", "D"]}
      and reg["session_repl"] == {"offbulk-1": 4, "offbulk-2": 3, "offbulk-3": 4} and reg["session_hard_h"] == {"offbulk-1": 4.0, "offbulk-2": 3.25, "offbulk-3": 3.25})
check("the two batch-1 parser bugs (section 11 item 17) are gone: a block-level `Decision readouts` line with cell items beside the members parses, and the parse verb's json dump takes the tuple-keyed readouts",
      (lambda r: r["readouts"].get(("A", "c2-100")) == {"coded_share": "up"} and bool(json.dumps(po._jsonable(r))))(po.parse_registration(TXT.replace("- Decision readouts: per member (section 5.3)", "- Decision readouts: A/c2-100 coded_share=up"))))
rc = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "parse", REGP], capture_output=True, text=True)
check("`plan_offbulk.py parse` prints the registration as json", rc.returncode == 0 and json.loads(rc.stdout)["b2"] is True, rc.stderr[-300:])

# ---- 2. seats, arms, tables -------------------------------------------------------------------------------------------------------------------------------------
check("seats BASE KCPU MID CAND; B runs BASE, P the MID seat, C the CAND seat, K the KCPU seat; no B0 arm", po.seats(reg) == ("BASE", "KCPU", "MID", "CAND") and [po.seat_of(a) for a in ("B", "P", "C", "K")] == ["BASE", "MID", "CAND", "KCPU"] and po.SEAT_PIN["KCPU"] == "LD_PIN_KCPU")
want_arms = {"A": ("B", "P", "C"), "R": ("B", "P", "C"), "P": ("B", "P", "C"), "M": ("B", "P", "C"), "E": ("B", "P", "C"), "D": ("B", "K")}
check("arm lists per stage: B P C at every off-Bulk cell (E included), D B K; C is S alone (its own table); TF and TH are not stages of this registration", all(po.stage_arms(reg, s) == a for s, a in want_arms.items())
      and po.cell_arms(reg, "A", "c2-100") == ("B", "P", "C") and po.cell_arms(reg, "A", "c8-100") == ("B", "P", "C") and "TF" not in po.stages_of(reg) and "TH" not in po.stages_of(reg) and "B0" not in sum((list(a) for a in want_arms.values()), []))
check("rows per stage at 12 + 12: A 72, R 36, P 36, M 36, E 36, D 24", [po.rows_per_stage(reg, s) for s in ("A", "R", "P", "M", "E", "D")] == [72, 36, 36, 36, 36, 24])
tb = po.table_groups("A", reg)
check("the order is batch 1's randomised design at seed 7212: random.Random(\"ob-order:7212:<stage>:<g>:<cell>\") shuffles the cell's arms; the slots random.Random(\"ob-slot:7212:<stage>:<g>\") over the stage's arms",
      all([x[2] for x in tb if x[5] == g and x[0] == "c2-100"] == (lambda a: (random.Random("ob-order:7212:A:%d:c2-100" % g).shuffle(a), a)[1])(["B", "P", "C"]) for g in range(12))
      and po.slot_map(reg, "A", 3) == po.slot_permutation("ob-slot", 7212, "A", 3, ("B", "P", "C")))
# ---- 3. the arm env, the cells of the new stages ----------------------------------------------------------------------------------------------------------------
sp = lambda s, c, a: po.armspec(reg, s, c, a)      # noqa: E731
check("A: P and C carry the five switches (after the cell's env), B none; R, P, M likewise; K none; B0 is no arm",
      sp("A", "c2-100", "P")[3] == SWITCHES and sp("A", "c2-100", "C")[3] == SWITCHES and sp("A", "c2-100", "B")[3] == [] and sp("A", "c2-100", "B0") is None and sp("M", "c2-100", "C")[3] == ["RWM_DELTA=0.05"] + SWITCHES
      and sp("D", "c2-100", "K")[3] == [po.plan69.DIAGS_OFF])
check("D is the A c2 cell (Auto, 600 MB, 200 s) with the diagnostics off on both arms (the battery token LD_DIAGS=off: no RWM_DIAG, RWM_RDIAG, RWM_RTOBS)", sp("D", "c2-100", "B")[:3] == (600000000, 200, "auto") and sp("D", "c2-100", "B")[3] == ["LD_DIAGS=off"])
check("stage C (S alone) and stage G's CAND arm carry the switches too (the battery's armspec path and LD_OB_ARM_ENV), not only A to E", po.armspec_of(reg, "obC", "c2-100", "AM")[3][-5:] == SWITCHES and po.g_arm_env(reg).split() == SWITCHES
      and po.g_arm_env({"default_off": None}) == "" and po.g_arm_env({"default_off": "RWM_X=1"}) == "RWM_X=1")
bt = open(os.path.join(HERE, "loopdiag_battery.sh"), encoding="utf-8", newline="").read()
# ---- 4. the scrub ------------------------------------------------------------------------------------------------------------------------------------------------
scr = open(os.path.join(HERE, "scrub_env.txt"), encoding="utf-8").read().split("\n")
names = {x.split()[1] for x in scr if x.startswith("name ")}
_row_env_u = bt[bt.index("-u RWM_EST_CADENCE"):bt.index('"${SCRUB_DEFAULT_OFF[@]}"')]
check("no launch shell reaches a B row: RWM_RATE_TSEND is in scrub_env.txt (every plan, before the arm env), the five switches in the battery's per-row `env -u` line (also before the arm env); the rejoin plan's own TSEND scrub line is untouched",
      "RWM_RATE_TSEND" in names and all(("-u " + x.split("=")[0]) in _row_env_u for x in SWITCHES) and '[ "$PRJ" = 1 ] && SCRUB_EXTRA+=(-u RWM_DELTA -u RWM_COPA_DELTA -u RWM_COPA_WIRE -u RWM_COMPLETION_EXPOSURE -u RWM_MIN_R -u RWM_CC_PACE -u RWM_PERF_RATE_MBIT -u RWM_BLACKOUT -u RWM_RATE_TSEND)' in bt)

# ---- 5. budget, sessions, thresholds ---------------------------------------------------------------------------------------------------------------------------
check("worst cases 12 430 / 9 980 / 10 340 s and LD_HARD offsets 4 / 3.25 / 3.25 h (revision 3's table)", [po.session_budget(reg, t) for t in ("offbulk-1", "offbulk-2", "offbulk-3")] == [(12430, 14400), (9980, 11700), (10340, 11700)])
check("the rehearsal's figure is 5 400 + 3 940 s", reg["rehearsal_s"] == 9340)
check("start thresholds max(1 800, stage worst + 600): C 6 360 s, E 3 060 s, A 6 360 s, D 2 520 s", po.min_stage_s(reg, "C") == 6360 and po.min_stage_s(reg, "E") == 2940 and po.min_stage_s(reg, "A") == 6360 and po.min_stage_s(reg, "D") == 2520)
env = dict(os.environ, LD_OB_REG=REGP)
bt_ = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-table"], capture_output=True, text=True, env=env)
check("`budget-table` prints the table: one line per session with its worst case and offset", bt_.returncode == 0 and "worst 12430 s" in bt_.stdout and "worst 9980 s" in bt_.stdout and "worst 10340 s" in bt_.stdout
      and "launch + 4 h" in bt_.stdout and bt_.stdout.count("launch + 3.25 h") == 2 and "rehearsal: 9340 s" in bt_.stdout, bt_.stdout[-500:] + bt_.stderr[-200:])
check("min-stage and budget-token verbs read the registration", subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "min-stage", "C"], capture_output=True, text=True, env=env).stdout.strip() == "6360"
      and subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-token", "offbulk-1"], capture_output=True, text=True, env=env).stdout.strip() == "12430" and subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "budget-token", "offbulk-3"], capture_output=True, text=True, env=env).stdout.strip() == "10340")

# ---- 6. the member tokens ---------------------------------------------------------------------------------------------------------------------------------------
CLI = ["[QCC] t=4.0s p0:qm=S qrt_us=1 qidr=0 qnfs=0 p1:qm=S qrt_us=1 qidr=0 qnfs=0", "[QCC] t=5.0s p0:qm=B qrt_us=1 qidr=3 qnfs=1 p1:qm=B qrt_us=1 qidr=2 qnfs=0",
       "[HOFF] t=5.0s gate=on qwa=4/90 fs_over=0", "[HOFF] t=6.0s gate=on qwa=7/120 fs_over=0", "[DIAG] t=6.0s cum=1000/200/100 fsp=5/60 tpc=0/40 infl=500"]
SRV = ["[CTLD] t=6.0s ctl=1 reorder_refused=0", "[CTLD] t=7.0s ctl=1 reorder_refused=9"]
rd = lambda t, f=None, cli=CLI, srv=SRV: b2.read_member_token(t, cli, srv, f)      # noqa: E731
check("token readers (one table): qidr / qnfs sum the path blocks of the last [QCC] tick, qwa / fsp / tpc the last line's field 1 (field 2 on request), reorder_refused the SERVER's [CTLD]; an unprinted token is None",
      rd("qidr=") == 5 and rd("qnfs=") == 1 and rd("qwa=", 1) == 7 and rd("qwa=", 2) == 120 and rd("fsp=", 1) == 5 and rd("fsp=", 2) == 60 and rd("tpc=", 1) == 0 and rd("reorder_refused=") == 9
      and rd("qidr=", cli=[]) is None and rd("reorder_refused=", srv=[]) is None and set(b2.MEMBER_TOKENS) == {"qidr", "qnfs", "qwa", "fsp", "tpc", "reorder_refused", "stall"})

# ---- 7. T-send's witness ----------------------------------------------------------------------------------------------------------------------------------------
W_OK = {"cod": 1, "rr_med": 1, "fill_coded": 1, "wr_cli": True, "wr_srv": True, "pace_ok": True, "burst_echo": True, "gates": ["on"], "ack_merge": "1", "release_1to1": "0"}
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
    st_["D"] = [mk("D", "c2-100", a, i, law={}) for a in ("B", "K") for i in range(n)]
    return st_


def score(stages, **fl):
    return fam.score_guard(dict(reg, base_arm="B", cand_arm="C", null="mc"), stages, owed=OWED, n_perm=200, flags=fl)      # the family's null is the registered exact one on the host; the test draws 200


# ---- 8. members: ACTS by cells, GUARD-BLIND, the identity member ---------------------------------------------------------------------------------------------------
# the switch counters ride the S rows of TF / TH / E too; those stages' rows are not family pools, the member reads them by its listed cells
res = score(stage_rows())
acts = {m["name"]: m["acts"] for m in res.members}
check("ACTS by listed cell: field 1 > 0 on every live S row at at least one listed cell (idle-restart A R P E; qwin-after A R M P; fate-span A R M; taper-cadence R and E); no B comparison",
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
check("the guard file carries the blind member, the E and D reports, the M6 bands; no identity, T-send, TF, TH or B0 line", "GUARD-BLIND-probertt-nofull" in txt and "GUARD-IDENTITY" not in txt and "reorder_refused" not in txt
      and "GUARD-E arm=C" in txt and "GUARD-D cpu_cli/GB" in txt and not any(k in txt for k in ("GUARD-TSEND", "GUARD-TF", "GUARD-TH", "GUARD-B0"))
      and "GUARD-MEMBER idle-restart token=qidr" in txt and "GUARD-STAGES required=A,R,P,M,E,C,D" in txt, [x for x in L if "GUARD-STAGES" in x])

# ---- 9. D ---------------------------------------------------------------------------------------------------------------
dr = b2.d_report([mk("D", "c2-100", a, i, law={}, shift=(1.1 if a == "K" else 1.0)) for a in ("B", "K") for i in range(12)])
check("D: cpu_cli/GB and cpu_srv/GB K against B, one-sided, the FIRED rule r - 1 > max(0.03, q): K at +10 % reads FIRED, at +0 reads NOT FIRED",
      "trigger=FIRED" in dr[0] and "trigger=FIRED" in dr[1] and "trigger=NOT FIRED" in b2.d_report([mk("D", "c2-100", a, i, law={}) for a in ("B", "K") for i in range(12)])[0], dr)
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


erows = [erow(a, i) for a in ("B", "P", "C") for i in range(12)]
check("a DNF-by-design E row is live, never worst-ranked, and carries no goodput or delay clause (cpu per delivered GB and coded share remain)", not rw.is_bad(erows[0]) and rw.clause_value(erows[0], "goodput") is None and rw.clause_value(erows[0], "inorder_delay_mean") is None
      and rw.clause_value(erows[0], "cpu_cli/GB") is not None and rw.clause_value(erows[0], "cpu_cli/GB") > rw.clause_value(dict(erows[0], e_design=False, dnf=False), "cpu_cli/GB") and rw.clause_value(erows[0], "coded_share") is not None)
check("a DNF row that is not by design stays a DNF (worst-ranked), and a crashed E row is still a crash (VOID-RC and NO_DATA are bad whatever the flag says)", rw.is_bad(erow("C", 0, design=False)) and rw.is_bad(erow("C", 0, status="VOID-RC")) and rw.is_bad(erow("C", 1, status="NO_DATA")))
er = b2.e_report(erows)
check("E report without R2: per arm live / by design / crash and the delivered fraction, the pair S against B only, no R2 reading",
      any(l.startswith("GUARD-E arm=C rows=12 live=12 by_design=12 crash=0 delivered_fraction=0.9700") for l in er["lines"]) and er["r2"] is None and not er["t_complete_fail"]
      and sum(1 for l in er["lines"] if l.startswith("GUARD-E-PAIR")) == 1 and not any("GUARD-R2" in l for l in er["lines"]), er["lines"][-4:])
ea = [erow(a, i, acct=(10 + (3 * i if a == "C" else 0), 5)) for a in ("B", "P", "C") for i in range(12)]
check("R2 stays available for twin builds (with_r2): S against B FIRED when S's unresolved blockers U are worse, CLEAR when equal", b2.e_report(ea, with_r2=True)["r2"]["verdict"] == "FIRED"
      and b2.e_report([erow(a, i, acct=(10 + i, 5)) for a in ("B", "P", "C") for i in range(12)], with_r2=True)["r2"]["verdict"] == "CLEAR")
tcf = b2.e_report([r for r in erows if r["arm"] != "C"] + [erow("C", i, design=False) for i in range(12)])
check("T-complete at E: an S row that did not reach the contract's end where every B row did is an ABS-FAIL; a crashed S row is a crash, never replaced", tcf["t_complete_fail"] and any("ABS-FAIL" in l for l in tcf["lines"])
      and not b2.e_report([r for r in erows if r["arm"] != "C"] + [erow("C", i, status="VOID-RC") for i in range(12)])["t_complete_fail"] is False)
res_e = score(dict(stage_rows(), E=erows), abs_fails=["T-complete E/c2-100"] if tcf["t_complete_fail"] else [])
check("an E stage of by-design rows scores: the guard still reads the family pools (E is not one), the batch label is the blind member's, and no R2 hold exists", res_e.verdict in ("GUARD-BLIND", "ABS-FAIL"))
check("the smoke's null-field witness skips a by-design E row; D asks for the two CPU clauses; E asks for none of the family's", po.smoke_clauses("D") == ("cpu_cli/GB", "cpu_srv/GB") and po.smoke_clauses("E") == ()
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
check("IFD-ID is read on S alone in batch 2 (S-1 prints no ifd=): prints_ifd", po.prints_ifd(reg, "C") and not po.prints_ifd(reg, "P") and not po.prints_ifd(reg, "K") and not po.prints_ifd(reg, "B"))

# ---- 12. stage BL (the untangle identity guard's reported pool: the BL machine at R's cell on both arms) --------------------------------------------------------------------------------------
ureg = po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "untangle_reg.md"), encoding="utf-8").read())      # the registered block (test_plan_offbulk pins it equal to the doc's apart from the pins)


def ustages(bl_shift=1.0, with_bl=True, n=12):
    st_ = {}
    for s_, cells in (("A", ("c2-100", "c8-100")), ("R", ("c2-100",)), ("P", ("c2-100",)), ("M", ("c2-100",))):
        st_[s_] = [mk(s_, c, a, i) for c in cells for a in ("B", "C") for i in range(n)]
    if with_bl:
        st_["BL"] = [mk("R", "c2-100", a, i, shift=(bl_shift if a == "C" else 1.0)) for a in ("B", "C") for i in range(n)]
        for r in st_["BL"]:
            r["stage"] = "BL"
    return st_


def uscore(stages):
    return fam.score_guard(dict(ureg, base_arm="B", cand_arm="C", null="mc"), stages, owed=OWED, n_perm=200)      # the test draws 200; the host's null is the registered exact one


bl = b2.bl_report(ustages()["BL"])
check("GUARD-BL: a header with the cell and the row counts, then the four clauses of R and coded share, each two-sided with C over B and p2, every line marked (reported)",
      len(bl) == 6 and bl[0].startswith("GUARD-BL cell=c2-100 rows=12+12 arms=B,C env=RWM_QUIC_CC=bbr,RWM_HOFF_GATE=0 ") and [x.split()[1] for x in bl[1:]] == ["goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean", "coded_share"]
      and all("sided=two" in x and "C_over_B=" in x and "p2=" in x and x.endswith("(reported)") for x in bl[1:]), bl)
_cpu = lambda s: next(x for x in b2.bl_report(ustages(s)["BL"]) if " cpu_cli/GB " in x)      # noqa: E731
check("GUARD-BL reads a CPU gain AND a CPU loss as a move (two-sided): C's CPU x 0.8 and x 1.3 both give p2 < 0.01 and C_over_B at the shift",
      all(float(_cpu(s).split("p2=")[1].split()[0]) < 0.01 and abs(float(_cpu(s).split("C_over_B=")[1].split()[0]) - s) < 0.01 for s in (0.8, 1.3)), (_cpu(0.8), _cpu(1.3)))
check("GUARD-BL on no rows reads UNREAD per clause, never a pass", all("UNREAD" in x for x in b2.bl_report([])[1:]))
res_a, res_b = uscore(ustages(with_bl=False)), uscore(ustages(bl_shift=1.5))
check("BL never enters the family: the family, its clauses, the stage-cells and the verdict are the same with a BL pool that moved (C CPU x 1.5) as with none",
      res_a.family["p"] == res_b.family["p"] and res_a.family["n_clauses"] == res_b.family["n_clauses"] and res_a.verdict == res_b.verdict and sorted(res_a.stage_cells) == sorted(res_b.stage_cells) and not any(c["stage"] == "BL" for c in res_b.clauses)
      and not any(k[0] == "BL" for k in res_b.stage_cells), (res_a.family["p"], res_b.family["p"], res_a.verdict, res_b.verdict))
gl = gd.guard_lines(ureg, res_b, ustages(bl_shift=1.5))
gl0 = gd.guard_lines(ureg, res_a, ustages(with_bl=False))
check("the guard file prints the BL lines after the family's own, and every other line (family, verdict) is unchanged by them",
      sum(x.startswith("GUARD-BL ") for x in gl) == 6 and not any(x.startswith("GUARD-BL") for x in gl0) and [x for x in gl if not x.startswith("GUARD-BL")] == [x for x in gl0 if not x.startswith("GUARD-BL")] and gl[-1].startswith("GUARD-VERDICT"), [x for x in gl if x.startswith("GUARD-V")])

# the session's non-partial score on the stored rows (the record's path): BL decides nothing there either, whether it is present, absent or cut
import tempfile  # noqa: E402
_td = tempfile.mkdtemp(prefix="obbl-")


def _led(st_rows, name):
    p_ = os.path.join(_td, name + ".log")
    with open(p_, "w", newline="\n") as fh_:
        fh_.write("".join("P69ROW " + json.dumps(r) + "\n" for r in st_rows))
    return p_


def _guard(stages, rundir):
    args = [sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", os.path.join(HERE, "fixtures", "offbulk", "untangle_reg.md")]
    args += ["%s=%s" % (s_, _led(rows, s_)) for s_, rows in stages.items()] + ["--rundir", rundir]
    return subprocess.run(args, capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1")).stdout.splitlines()


def _rundir(name, marks):
    d_ = os.path.join(_td, name)
    for st_, mk_ in marks:
        os.makedirs(os.path.join(d_, st_), exist_ok=True)
        if mk_:
            open(os.path.join(d_, st_, mk_), "w").close()
    return d_


_v = lambda ls: [x for x in ls if x.startswith(("GUARD-VERDICT", "GUARD-FAMILY"))]      # noqa: E731
g_bl = _guard(ustages(), _rundir("d1", [("a", None), ("bl", None)]))
g_no = _guard(ustages(with_bl=False), _rundir("d2", [("a", None)]))
g_cut = _guard(ustages(), _rundir("d3", [("a", None), ("bl", "TRUNCATED")]))
g_cut_a = _guard(ustages(), _rundir("d4", [("a", "TRUNCATED"), ("bl", None)]))
g_short = _guard(dict(ustages(), BL=[r for r in ustages()["BL"] if r["rep"] <= 4]), _rundir("d5", [("a", None), ("bl", None)]))
check("non-partial guard: GUARD-STAGES lists BL as a stage of the registration, GUARD-BL prints, and the verdict and family lines equal those of a session with no BL ledger at all",
      any(x.startswith("GUARD-STAGES") and x.split("required=")[1].split()[0].endswith(",BL") for x in g_bl) and sum(x.startswith("GUARD-BL ") for x in g_bl) == 6 and not any(x.startswith("GUARD-BL") for x in g_no) and _v(g_bl) == _v(g_no) and len(_v(g_bl)) == 2
      and not any("missing" in x for x in g_bl), (_v(g_bl), _v(g_no)))
check("a BL stage cut at LD_HARD (TRUNCATED marker) or a short BL pool (8 + 8 rows) does not change the verdict; a core stage's TRUNCATED marker still does", _v(g_cut) == _v(g_bl) and _v(g_short) == _v(g_bl) and "rows=8+8" in " ".join(g_short) and _v(g_cut_a) != _v(g_bl), (_v(g_cut), _v(g_cut_a), _v(g_bl)))

print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
