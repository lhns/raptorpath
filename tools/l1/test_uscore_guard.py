#!/usr/bin/env python3
"""Form offbulk-v3 in the off-Bulk guard (paper 9.1, guard-offbulk.md 3.7): U@delta replaces goodput and in-order delay in the scored pools, the class routes a U failure (HOLD-LADDER and its exit),
a broken rail is TRADE, goodput becomes a readout, and an offbulk-v2 registration scores exactly as before with GUARD-U as a report. Exit code = number of failures."""
import hermetic  # noqa: F401
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
LAW = {"token": "g=", "ran": "present", "direction": "up"}


def synth(cell, n=12, shift=None, seed=1, stage="A"):
    """B and C rows at a cell with the same noise (test_offbulk.synth's shape); C scaled by `shift` (mbps, inorder_mean, cpu_cli, cpu_srv); the gauge acts (1 -> 5)."""
    rng = random.Random(seed)
    base = [{"mbps": 80 + rng.random(), "cpu_cli": 20 + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + 5 * rng.random(), "coded_share": 0.2 + 0.001 * rng.random(), "tr": 0.025 + 0.0002 * rng.random()} for _ in range(n)]
    rows = []
    for arm in ("B", "C"):
        m = (shift or {}) if arm == "C" else {}
        for i, b in enumerate(base):
            rows.append({"arm": arm, "cell": cell, "stage": stage, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": b["mbps"] * m.get("mbps", 1),
                         "cpu_cli": b["cpu_cli"] * m.get("cpu_cli", 1), "cpu_srv": b["cpu_srv"] * m.get("cpu_srv", 1), "inorder_mean": b["inorder_mean"] * m.get("inorder_mean", 1),
                         "coded_share": b["coded_share"], "src": 500000, "cod": 90000, "truth_loss_p0": b["tr"], "plc_p0": b["tr"], "truth_lost_p0": 15000, "truth_egress_p0": 600000, "w67": {"rr_med": 0.2},
                         "law": {"g": (1.0 if arm == "B" else 5.0) + 0.01 * i}})
    return rows


REG = {"variant": "law", "base_arm": "B", "cand_arm": "C", "law": LAW, "trade": [], "readouts": {}, "fixes_input": None, "base_commit": "a" * 40, "cand_commit": "b" * 40, "default_off": None, "extensions": [], "form": po.FORM_U}
NP = 1000


def run(shift=None, reg=None, stage="A", **kw):
    st_ = {stage: synth("c2-100", shift=shift, stage=stage)}
    r = dict(REG, **(reg or {}))
    return fam.score_guard(r, st_, owed=OWED, n_perm=NP, **kw), r, st_


# ---- the price table: one formula, the named points and the stage's RWM_DELTA -----------------------------------------------------------------------
check("stage price: A 0.5, R 50, M 0.05 (RWM_DELTA), P 0.5, L 50", [po.stage_price(s) for s in "ARMPL"] == [0.5, 50.0, 0.05, 0.5, 50.0], [po.stage_price(s) for s in "ARMPL"])
check("STAGE_DELTA (the env and echo table) is unchanged: M only", po.STAGE_DELTA == {"M": "0.05"})

# ---- the pools: U@delta in place of goodput and in-order delay ----------------------------------------------------------------------------------------
res, reg, stg = run()
cl = [c for c, _, _ in res.stage_cells[("A", "c2-100")]["pool_clauses"]]
check("v3 A c2 pool: U@0.5, cpu_cli/GB, cpu_srv/GB", cl == ["U@0.5", "cpu_cli/GB", "cpu_srv/GB"], cl)
res_r, _, _ = run(stage="R")
check("v3 R c2 pool: U@50 first", [c for c, _, _ in res_r.stage_cells[("R", "c2-100")]["pool_clauses"]][0] == "U@50")
res_m, _, _ = run(stage="M")
check("v3 M c2 pool: U@0.05 first", [c for c, _, _ in res_m.stage_cells[("M", "c2-100")]["pool_clauses"]][0] == "U@0.05")
res_p, _, _ = run(stage="P")
check("v3 P (paced) keeps wire overhead and in-order delay", [c for c, _, _ in res_p.stage_cells[("P", "c2-100")]["pool_clauses"]] == ["wire_overhead", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean"])
check("no move: PASS, GUARD-U SAME, rails ok", res.verdict == "PASS" and res.u[("A", "c2-100")]["class"] == "SAME" and res.u[("A", "c2-100")]["rails"]["ok"], (res.verdict, res.fired))
lines = gd.guard_lines(reg, res, stg)
uln = [ln for ln in lines if ln.startswith("GUARD-U ")]
check("guard.txt: GUARD-FORM offbulk-v3", lines[0].startswith("GUARD-FORM offbulk-v3 "), lines[0])
check("guard.txt: one GUARD-U line, decides=yes", len(uln) == 1 and uln[0].endswith("role=scored decides=yes") and " class=SAME " in uln[0], uln)
ucl = [ln for ln in lines if ln.startswith("GUARD-CLAUSE A/c2-100/U@0.5 ")]
check("guard.txt: the U clause prints no d80 and no ratio", len(ucl) == 1 and " d80=- cand_base=- " in ucl[0], ucl)
check("guard.txt: a goodput readout in v3", any(ln.startswith("GUARD-READOUT goodput A/c2-100 ") for ln in lines))
rl = gd.guard_lines(REG, res_r, {"R": synth("c2-100", stage="R")})
check("guard.txt at R: the Realtime floor line, unread without a BL arm", "GUARD-FLOOR stage=R cell=c2-100 floor=0.98 bl=unread bind=unread implied_delta=unread" in rl)
rp = gd.guard_lines(REG, res_p, {"P": synth("c2-100", stage="P")})
check("guard.txt at P: GUARD-RAIL, no GUARD-U", any(ln.startswith("GUARD-RAIL stage=P ") for ln in rp) and not any(ln.startswith("GUARD-U ") for ln in rp))

# ---- WORSE: the confirmation run as before --------------------------------------------------------------------------------------------------------------
W = {"mbps": 0.97, "inorder_mean": 1.10}
for conf, want in ((None, "HOLD-CONFIRM"), ({"p": 0.001}, "FAIL"), ({"p": 0.4}, "PASS-AFTER-CONFIRMATION")):
    r_, _, _ = run(W, reg={"readouts": {("A", "c2-100"): {"goodput": "down", "inorder_delay": "up"}}}, confirm=conf)
    check(f"WORSE (g 0.97, d 1.10): argmin U@0.5, class WORSE, {want} with confirmation {conf}", r_.verdict == want and r_.family["argmin_label"] == "A/c2-100/U@0.5" and r_.u[("A", "c2-100")]["class"] == "WORSE",
          (r_.verdict, r_.family.get("argmin_label"), r_.u[("A", "c2-100")]["class"]))

# ---- TRADE loses at the stage's delta: HOLD-LADDER and its pre-registered exit ----------------------------------------------------------------------------
T = {"mbps": 1.02, "inorder_mean": 1.10}      # dU(0.05) = +0.015, dU(0.5) = -0.028, dU(5) = -0.457: signs +/-/-
RO = {"readouts": {("A", "c2-100"): {"goodput": "up", "inorder_delay": "up"}}}
r_, rg_, st_ = run(T, reg=RO)
u_ = r_.u[("A", "c2-100")]
check("trade (g 1.02, d 1.10): signs +/-/-, TRADE reads loses, dstar 0.208", u_["signs"] == (1, -1, -1) and (u_["class"], u_["reads"]) == ("TRADE", "loses") and abs(u_["dstar"] - 0.2078) < 5e-4, (u_["signs"], u_["class"], u_["dstar"]))
check("... the family fails on U@0.5: HOLD-LADDER (not HOLD-CONFIRM)", r_.verdict == "HOLD-LADDER" and r_.family["argmin_label"] == "A/c2-100/U@0.5", (r_.verdict, r_.fired))
gl = gd.guard_lines(rg_, r_, st_)
check("... GUARD-LADDER state=pending", any(ln.startswith("GUARD-LADDER state=pending argmin=A/c2-100/U@0.5 ") for ln in gl), [ln for ln in gl if "LADDER" in ln])
for lad, want in (({"p": 0.4, "dprime": "5", "dprime_p": 0.01, "rails": True}, "PASS-AFTER-CONFIRMATION"), ({"p": 0.01, "dprime": "5", "dprime_p": 0.3, "rails": True}, "TRADE"),
                  ({"p": 0.01, "dprime": "5", "dprime_p": 0.3, "rails": False}, "FAIL"), ({"p": 0.01, "dprime": "5", "dprime_p": 0.01, "rails": True}, "FAIL")):
    r2, _, _ = run(T, reg=RO, confirm={"ladder": lad})
    check(f"HOLD-LADDER exit {lad} -> {want}", r2.verdict == want, (r2.verdict, r2.fired))
r3, _, _ = run(T, reg=RO, confirm={"p": 0.001})
check("a plain confirmation p does not exit the ladder (still HOLD-LADDER)", r3.verdict == "HOLD-LADDER", (r3.verdict, r3.fired))

# ---- a broken rail is TRADE, never a silent pass ----------------------------------------------------------------------------------------------------------
X2 = {"mbps": 0.93, "inorder_mean": 0.72}      # the note's Auto example: U wins at 0.5, the goodput rail breaks
RX = {"readouts": {("A", "c2-100"): {"goodput": "down", "inorder_delay": "down"}}}
r4, _, _ = run(X2, reg=RX)
check("example 2 at A: U passes, goodput rail 0.93 < 0.95: TRADE", r4.verdict == "TRADE" and r4.family["rails_broken"] == ["A/c2-100:goodput"] and r4.family["p"] > 0.05, (r4.verdict, r4.fired, r4.family["p"]))
r5, _, _ = run(X2)
check("... with the moves not predicted: HOLD-UNPREDICTED on the goodput and delay readouts (above TRADE)", r5.verdict == "HOLD-UNPREDICTED" and any(x["name"] == "goodput" and x["verdict"] == "HOLD-UNPREDICTED" for x in r5.readouts), (r5.verdict, r5.readouts))
r6, _, _ = run({"mbps": 1.0, "inorder_mean": 1.30}, reg={"readouts": {("A", "c2-100"): {"inorder_delay": "up"}}})
check("delay rail 1.30 > 1.25 breaks (U fails too: the family decides first)", r6.family["rails_broken"] == ["A/c2-100:delay"], r6.family["rails_broken"])

# ---- the identity variant keeps each axis two-sided (a goodput-only move at R is invisible to U at 50) ------------------------------------------------------
ri, _, _ = run({"mbps": 0.96}, reg={"variant": "identity"}, stage="R")
cli = [c for c, _, _ in ri.stage_cells[("R", "c2-100")]["pool_clauses"]]
check("v3 identity: the R pool keeps goodput and in-order delay two-sided (no U@50 clause)", cli[:4] == ["goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean"] and not any(c.startswith("U@") for c in cli), cli)
check("v3 identity: a 4 % goodput loss at R reads NOT-IDENTICAL (or its hold), never IDENTICAL", ri.verdict != "IDENTICAL", (ri.verdict, ri.fired))

# ---- a trade that names a folded clause is refused in v3 -------------------------------------------------------------------------------------------------
try:
    run(reg={"trade": [("A", "c2-100", "goodput", 0.95, "owner")]})
    check("v3 refuses a trade on goodput at a U pool", False)
except ValueError as e:
    check("v3 refuses a trade on goodput at a U pool", "folds" in str(e), e)

# ---- offbulk-v2 scores as before; GUARD-U is a report -------------------------------------------------------------------------------------------------------
r7, rg7, st7 = run(X2, reg=dict(RX, form=po.FORM))
cl7 = [c for c, _, _ in r7.stage_cells[("A", "c2-100")]["pool_clauses"]]
check("v2: the pool keeps goodput and in-order delay", cl7 == ["goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean"], cl7)
check("v2: the goodput loss fails the family as before (HOLD-CONFIRM), no rail TRADE", r7.verdict == "HOLD-CONFIRM" and r7.family["rails_broken"] == [], (r7.verdict, r7.fired))
l7 = gd.guard_lines(rg7, r7, st7)
check("v2 guard.txt: GUARD-FORM offbulk-v2, GUARD-U decides=no, no goodput readout", l7[0].startswith("GUARD-FORM offbulk-v2 ") and any(ln.startswith("GUARD-U ") and ln.endswith("decides=no") for ln in l7)
      and not any(ln.startswith("GUARD-READOUT goodput") for ln in l7), [ln for ln in l7 if "GUARD-U" in ln or "FORM" in ln])

# ---- the registration heading and the goodput readout parse --------------------------------------------------------------------------------------------------
txt = open(os.path.join(HERE, "fixtures", "offbulk", "cleanup_a_reg.md"), encoding="utf-8").read()
check("parse: an offbulk-v2 heading reads form offbulk-v2", po.parse_registration(txt)["form"] == "offbulk-v2")
t3 = txt.replace("offbulk-v2)", "offbulk-v3)")
check("parse: an offbulk-v3 heading reads form offbulk-v3", po.parse_registration(t3)["form"] == "offbulk-v3")
t3r = t3.replace("- Trade clauses: none", "- Trade clauses: none\n- Decision readouts: A/c2-100 coded_share=none inorder_delay=down goodput=up")
check("parse: a goodput readout", po.parse_registration(t3r)["readouts"].get(("A", "c2-100")) == {"coded_share": "none", "inorder_delay": "down", "goodput": "up"}, po.parse_registration(t3r)["readouts"])
try:
    po.parse_registration(txt.replace("offbulk-v2)", "offbulk-v9)"))
    check("parse: an unknown form is refused", False)
except ValueError:
    check("parse: an unknown form is refused", True)

print("uscore guard: %d failed" % fails)
sys.exit(fails)
