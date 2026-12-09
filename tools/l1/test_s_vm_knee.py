#!/usr/bin/env python3
"""Tests for s_vm_knee.py (the vm-knee session's row parser, void rules and readings) on the stub rows of stub_rows_vm_knee.py: the clean session, every witness and void rule, the readings of a row, the hole-wait model and
the knee rule on hand-made medians, Stage AD's U, the minimum-rows rule, and the report text (reported only: no PASS / FAIL, no decision).
Run: python3 test_s_vm_knee.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import io
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_vm_knee as pk  # noqa: E402
import s_vm_knee as sk  # noqa: E402
import stub_rows_vm_knee as g  # noqa: E402

fails = 0
TMP = tempfile.mkdtemp(prefix="kn-s-")


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


def row_of(stage, arm, defects=(), **over):
    r = g.make_row(stage, arm, "101", defects, 1, **over)
    row, _ = sk.analyse(stage, arm, "101", 1, r["rc"], r["drv"], r["cli"], r["srv"])
    return row


def score_of(stage, **kw):
    """-> (rc, the stage's score text, its KNSTAGE status)."""
    path = os.path.join(TMP, f"{stage}-{len(os.listdir(TMP))}.ledger")
    open(path, "w").write(g.ledger(stage, **kw))
    buf = io.StringIO()
    rc = sk.score(pk.STAGE_PLAN[stage], path, buf)
    txt = buf.getvalue()
    lab = [ln for ln in txt.splitlines() if ln.startswith("KNSTAGE ")]
    return rc, txt, (lab[0].split(" ", 2)[2] if lab else None)


def line(txt, prefix):
    return [ln for ln in txt.splitlines() if ln.startswith(prefix)]


# ── the clean session ──
clean = {st: score_of(st) for st in pk.STAGES}
check("clean session: every stage reads rc 0 and KNSTAGE SHOWN, no void", all(rc == 0 and lab == "SHOWN" for rc, _, lab in clean.values()) and all(f"VOID-WITNESS=0 VOID-SEAT=0" in line(t, "KNVOIDS")[0] for _, t, _ in clean.values()),
      {st: lab for st, (_, _, lab) in clean.items()})
check("clean session: 42 / 12 / 42 rows, every arm n = 6", [int(line(clean[s][1], "KNREPORT")[0].split("rows=")[1].split()[0]) for s in pk.STAGES] == [42, 18, 42] and all("valid=6 void=0" in ln for s in pk.STAGES for ln in line(clean[s][1], "KNREPORT stage=%s arm=" % s)))
# ── the readings of a row ──
r = row_of("kr", "r04")
check("reading: r is the realised repair over the sending phase (cap 0.04: 0.037), goodput the summary's mean_mbps, end the last growing tick",
      abs(r["r"] - 0.037) < 5e-4 and abs(r["goodput"] - g.clean("kr", "r04")["goodput"]) < 1e-9 and r["end"] is not None and r["end"] >= 8, (r["r"], r["goodput"], r["end"]))
check("reading: W = the median [SPAN] a_star, SRTT = the median [DIAG] rtt, spare_bind = the median [HOFF] p0 value", r["W"] == 120 and r["srtt_ms"] == 10.0 and abs(r["spare_bind"] - 0.005) < 1e-9, (r["W"], r["srtt_ms"], r["spare_bind"]))
check("reading: in-order delay is the mean of the inorder_delay series over t >= 2 s to end (the model's d at the cap's r, within 0.3 ms)", abs(r["inorder_ms"] - g.clean("kr", "r04")["inorder_ms"]) < 0.3, (r["inorder_ms"], g.clean("kr", "r04")["inorder_ms"]))
check("reading: x_src = source symbols per second over the window (goodput / 8 / 1200 B, within 3 %)", abs(r["x_src"] / (g.clean("kr", "r04")["goodput"] * 1e6 / 8 / 1200) - 1) < 0.03, r["x_src"])
check("reading: the per-kind rates are the kc= deltas (first = x_src, repair = r x first, ctrl = 500/s) and the Mbit/s the kb= deltas; the staged total is the four kinds' sum",
      abs(r["first_s"] / r["x_src"] - 1) < 0.01 and abs(r["repair_s"] / r["first_s"] - r["r"]) < 0.01 and abs(r["ctrl_s"] - 500) < 1 and abs(r["resend_s"] / r["first_s"] - 0.02) < 0.001
      and abs(r["first_mbit"] - r["first_s"] * (1200 + 48) * 8 / 1e6) < 0.01 and abs(r["repair_mbit"] - r["repair_s"] * (1200 + 56) * 8 / 1e6) < 0.01
      and abs(r["total_mbit"] - sum(r[f"{k}_mbit"] for k in sk.KINDS)) < 1e-3, {k: r[k] for k in ("first_s", "repair_s", "ctrl_s", "first_mbit", "repair_mbit", "total_mbit")})
check("row bookkeeping: seat T, cap, the DIAL's turn (1 at Realtime, 64 in every Auto row: RWM_EMIT_BATCH is not an input of the echo), rho 1, status VALID", r["seat"] == "T" and r["cap"] == 0.04 and r["turn_want"] == 1 and r["rho"] == "1" and r["status"] == "VALID"
      and [row_of(st, a)["turn_want"] for st, a in (("ad", "t64"), ("ad", "t1"), ("ad", "t1c02"), ("ka", "r04"), ("ka", "rN"))] == [64] * 5 and row_of("kr", "rN")["cap"] is None and row_of("ad", "t1c02")["cap"] == 0.02)
check("the uncapped arm and AD's uncapped arms are never cap-voided (a high r is its reading)", row_of("kr", "rN")["status"] == "VALID" and row_of("ad", "t1")["status"] == "VALID" and row_of("ka", "rN")["r"] > 0.15)
rp = row_of("kr", "r04")
check("S1 reading: r_pro = the pslot delta over the source delta (0.034), r_react = r - r_pro (0.003); bind = the share of [SPAN] rr samples above the cap (1.0: the law's rate 0.19 against 0.04); an uncapped row has no bind",
      abs(rp["r_pro"] - 0.034) < 5e-4 and abs(rp["r_react"] - 0.003) < 5e-4 and abs(rp["r_pro"] + rp["r_react"] - rp["r"]) < 1e-4 and rp["bind"] == 1.0 and row_of("kr", "rN")["bind"] is None and row_of("kr", "rN")["uncapped_replicate"] is False and rp["uncapped_replicate"] is False, (rp["r_pro"], rp["r_react"], rp["bind"]))
rs_ = row_of("kr", "r04", ("slack",))
check("S1 bind gauge: a capped row whose [SPAN] rr never exceeds the cap (bind 0) is VALID and LABELLED uncapped_replicate, not void", rs_["status"] == "VALID" and rs_["bind"] == 0.0 and rs_["uncapped_replicate"] is True, (rs_["status"], rs_["bind"]))
rh = row_of("kr", "r04", r=0.08, react=0.04)
check("S1 witness: the cap is read on the proactive quantity: a row whose r is 0.08 but whose reactive share is 0.04 (r_pro 0.04) is VALID at cap 0.04 (the old cod/src reading would void it); r_react is reported",
      rh["status"] == "VALID" and abs(rh["r_pro"] - 0.04) < 5e-4 and abs(rh["r_react"] - 0.04) < 5e-4 and row_of("kr", "r04", r=0.065, react=0.003)["status"] == "VOID-WITNESS", (rh["status"], rh["void_why"], rh["r_pro"]))
rt = row_of("kr", "r04", gso=2.5, loss=0.03)
check("S2 reading: gso and loss come from the driver's [TRUTH] (egress datagrams / skbs, lost / datagrams)", abs(rt["gso"] - 2.5) < 0.01 and abs(rt["loss"] - 0.03) < 1e-4 and abs(r["gso"] - 1.0) < 1e-6 and abs(r["loss"] - 0.0253) < 1e-4, (rt["gso"], rt["loss"], r["gso"], r["loss"]))
rn = row_of("kr", "r04", ("notruth",))
check("S2: a row without [TRUTH] is VALID with gso / loss unread (the stage then reads NOT SHOWN: see below)", rn["status"] == "VALID" and rn["gso"] is None and rn["loss"] is None)
check("D readings: fullness = the staged total / 100 Mbit/s and the bytes per datagram of each kind (kb over kc: 1248 / 1248 / 1256 / 64) are read", abs(r["full"] - r["total_mbit"] / 100.0) < 1e-3 and [round(r[f"{k}_bpd"]) for k in sk.KINDS] == [1248, 1248, 1256, 64], {k: r.get(k) for k in ("full", "first_bpd", "repair_bpd", "ctrl_bpd")})
# ── void rules ──
cases = [("capviol", "kr", "r04", "VOID-WITNESS", "RWM_TEST_R_CAP"), ("capviol", "ka", "r12", "VOID-WITNESS", "cap"), ("nokc", "kr", "r04", "VOID-SEAT", "kc="), ("nokc", "ad", "t1", "VOID-SEAT", "research build"),
         ("wrongturn", "kr", "r06", "VOID-WITNESS", "turn=1"), ("wrongturn", "ka", "rN", "VOID-WITNESS", "turn=64"), ("wrongturn", "ad", "t64", "VOID-WITNESS", "turn=64"), ("wrongturn", "ad", "t1", "VOID-WITNESS", "turn=64"),
         ("wrongbatch", "kr", "r04", "VOID-WITNESS", "RWM_EMIT_BATCH=0 at the server end (want 1)"), ("wrongbatch", "ka", "r02", "VOID-WITNESS", "RWM_EMIT_BATCH=1 at the server end (want 0)"), ("wrongbatch", "ad", "t1", "VOID-WITNESS", "RWM_EMIT_BATCH=1 at the server"),
         ("wrongbatch", "ad", "t64", "VOID-WITNESS", "RWM_EMIT_BATCH=0 at the server end (want 1)"), ("wrongbatch", "ad", "t1c02", "VOID-WITNESS", "RWM_EMIT_BATCH"),
         ("nobatchline", "ka", "r02", "VOID-WITNESS", "emission batching OFF (RWM_EMIT_BATCH=0: per-symbol emission)"), ("nobatchline", "ad", "t1", "VOID-WITNESS", "emission batching OFF"), ("nobatchline", "ad", "t1c02", "VOID-WITNESS", "emission batching OFF"),
         ("nobatchline", "ad", "t64", "VOID-WITNESS", "emission batching ACTIVE"), ("noactiveburst", "ad", "t64", "VOID-WITNESS", "burst=64"), ("nopslot", "kr", "r04", "VOID-WITNESS", "pslot"), ("nopslot", "ad", "t1c02", "VOID-WITNESS", "pslot"),
         ("noecho", "kr", "r04", "VOID-WITNESS", "echo"), ("nodelta", "kr", "r04", "VOID-WITNESS", "RWM_DELTA"), ("nogates", "ka", "r02", "VOID-WITNESS", "[GATES]"), ("gateleak", "kr", "r04", "VOID-MACHINE-ROW", "RWM_HOFF_GATE"),
         ("ccleak", "ad", "t64", "VOID-MACHINE-ROW", "controller echo"), ("nohoff", "kr", "r04", "VOID-WITNESS", "gate=on"), ("nodiag", "kr", "r04", "VOID-HARNESS", "[DIAG]"), ("rc127", "kr", "r04", "VOID-HARNESS", "rc 127"),
         ("wrongrho", "kr", "r04", "VOID-RHO", "window_reliable")]
for d, st, arm, tok, why in cases:
    rw = row_of(st, arm, (d,))
    check(f"void {d} at {st}/{arm}: {tok} (reason names '{why}'), verdict VOID", rw["status"] == tok and why in rw["void_why"] and rw["verdict"] == "VOID", (rw["status"], rw["void_why"]))
check("KR needs only the RWM_EMIT_BATCH gate, not a batching echo; an uncapped row without pslot= is not void (r_pro unread)", row_of("kr", "r04", ("nobatchline",))["status"] == "VALID" and row_of("kr", "rN", ("nopslot",))["status"] == "VALID" and row_of("kr", "rN", ("nopslot",))["r_pro"] is None)
check("the one-symbol witness is the gate and the echo, not the turn: a KA row prints turn=64 and is VALID with RWM_EMIT_BATCH=0; AD t64 with the ACTIVE line (burst=64) is VALID", row_of("ka", "r04")["status"] == "VALID" and row_of("ad", "t64")["status"] == "VALID" and row_of("ad", "t1c02")["status"] == "VALID")
check("void precedence: no kc= AND a wrong turn reads VOID-SEAT first (the build is the first question)", row_of("kr", "r04", ("nokc", "wrongturn"))["status"] == "VOID-SEAT")
check("VOID-SHA: a row binary that is not the seat's pin", sk.analyse("kr", "r04", "1", 1, 0, *(lambda r: (r["drv"], r["cli"], r["srv"]))(g.make_row("kr", "r04")), sha="a" * 64, want_sha="b" * 64)[0]["status"] == "VOID-SHA")
check("no rho line is not a void (reported: rho_witness False); a DNF is not a void (goodput 0)", row_of("kr", "r04", ("norho",))["status"] == "VALID" and row_of("kr", "r04", ("norho",))["rho_witness"] is False
      and row_of("kr", "rN", ("dnf",))["status"] == "VALID" and row_of("kr", "rN", ("dnf",))["goodput"] == 0.0 and row_of("kr", "rN", ("dnf",))["dnf"])
check("the cap witness edge (r_pro = r - 0.003): r 0.049 is valid, r 0.06 (pslot 0.057 above 0.05) is VOID-WITNESS; an unreadable r (no sending phase) is VOID-HARNESS", row_of("kr", "r04", r=0.049)["status"] == "VALID" and row_of("kr", "r04", r=0.06)["status"] == "VOID-WITNESS"
      and row_of("kr", "r04", ("nodiag",))["status"] == "VOID-HARNESS")
# ── the model (formula first: each term against its hand value) ──
eps, s2 = pk.EPS, pk.SIGMA2
z = math.sqrt(100) * (0.1 * (1 - eps) - eps) / math.sqrt(eps * (1 - eps) * (0.1 + s2))
check("P_fec(r) = Phi(sqrt(W) (r (1 - eps) - eps) / sqrt(eps (1 - eps) (r + sigma2))): the hand value at r = 0.1, W = 100; zero where the numerator is not positive; Phi(0) = 0.5 just above eps / (1 - eps)",
      abs(sk.pfec(0.1, 100) - 0.5 * math.erfc(-z / math.sqrt(2))) < 1e-12 and sk.pfec(0.02, 100) == 0.0 and sk.pfec(0, 100) == 0.0 and abs(sk.pfec(eps / (1 - eps) + 1e-9, 100) - 0.5) < 1e-4 and sk.pfec(0.3, 100) > 0.99)
inp = {"d_inf": 31.0, "W": 120, "srtt": 10.0, "x_src": 8000.0}
th = (10.0 + 1.0) / (1 - eps)
lam = (1 - sk.pfec(0.05, 120)) * 8000.0 / 120 / 1e3
check("d(r) = d_inf + T_h - (1 - exp(-lam T_h)) / lam, T_h = (SRTT + 1 ms) / (1 - eps), lam = (1 - P_fec) x_src / W per ms: the hand value at r = 0.05; d_inf where P_fec = 1 (lam 0)",
      abs(sk.hole_delay(0.05, inp) - (31.0 + th - (1 - math.exp(-lam * th)) / lam)) < 1e-9 and abs(sk.hole_delay(0.5, inp) - 31.0) < 1e-6 and sk.hole_delay(0.03, inp) > sk.hole_delay(0.07, inp) > sk.hole_delay(0.2, inp) >= 31.0)
rs = sk.derived_rate(inp, 1.05, 50.0)
dd = lambda r: sk.hole_delay(r, inp)  # noqa: E731
lhs = lambda r: -(dd(r + 1e-4) - dd(r - 1e-4)) / 2e-4 / dd(r)  # noqa: E731
check("derived rate: the first r (step 0.001) above eps / (1 - eps) with -d'/d <= D / (delta (1 + D r)); the condition fails one step below and holds at r*; it moves down as delta falls (Auto 0.5)",
      rs is not None and rs > eps / (1 - eps) and lhs(rs) <= 1.05 / (50.0 * (1 + 1.05 * rs)) and lhs(rs - 0.001) > 1.05 / (50.0 * (1 + 1.05 * (rs - 0.001))) - 1e-12 and sk.derived_rate(inp, 1.02, 0.5) < rs, (rs, sk.derived_rate(inp, 1.02, 0.5)))
kr = clean["kr"][1]
mrows = {ln.split()[2]: ln for ln in line(kr, "KNMODEL stage=kr arm=")}
check("clean KR: the model's per-point error is the readers' rounding (every point within 1 %), the knee is read (0.037, the first cap whose delay is at or below the half-way point), r* and the model G ratio are printed",
      all(abs(float(ln.split("err_pct=")[1])) < 1.0 for ln in mrows.values()) and len(mrows) == 7 and "fitted=0.0370" in line(kr, "KNKNEE")[0] and "r_star=0.105" in line(kr, "KNMODEL stage=kr derived")[0] and "G_ratio=1.08" in line(kr, "KNMODEL stage=kr derived")[0], kr[-1800:])
# the knee rule on hand-made medians (stage_eval over rows): d0 = the smallest cap's delay, d_inf = the uncapped arm's
def synth(stage, delays, rs_, extra=None):
    rows = []
    for arm, dl, rv in zip(pk.STAGE_ARMS[stage], delays, rs_):
        for k in range(6):
            rows.append({"stage": stage, "arm": arm, "status": "VALID", "r": rv, "inorder_ms": dl, "goodput": 70.0 + (extra or {}).get(arm, 0), "W": 120, "srtt_ms": 10.0, "x_src": 8000.0, "spare_bind": 0.0, "gso": 1.0, "loss": pk.EPS, "r_pro": rv, "r_react": 0.0, "bind": 1.0})
    return rows


caps_r = [0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.19]
ev = sk.stage_eval("kr", synth("kr", [40, 36, 33, 31.5, 31, 31, 31], caps_r))
check("knee rule: d0 = 40, d_inf = 31, half = 35.5: the smallest median r with delay <= half is 0.06", ev["knee"]["knee"] == 0.06 and ev["knee"]["half"] == 35.5 and ev["knee"]["d0"] == 40 and ev["knee"]["d_inf"] == 31, ev["knee"])
ev = sk.stage_eval("kr", synth("kr", [40, 36, 30, 31.5, 31, 31, 31], [0.02, 0.04, 0.08, 0.06, 0.10, 0.12, 0.19]))
check("knee rule: the SMALLEST median r among the qualifying arms (a non-monotone r of two arms reads 0.06, not the first in cap order)", ev["knee"]["knee"] == 0.06, ev["knee"])
ev = sk.stage_eval("kr", synth("kr", [40, 39, 38, 37, 36.5, 36, 31], caps_r))
check("knee rule: only the uncapped arm below the half-way point reads no knee (NA), the stage is still SHOWN", ev["knee"]["knee"] is None and not ev["notes"])
# ── S2: the registered model line (the VM's loss and GSO) beside the sim-constants line ──
def with_truth(gso, loss, arms_=("rN",)):
    return {(a, k): {"gso": gso, "loss": loss} for a in arms_ for k in range(1, 7)}


_, t_s2, lab_s2 = score_of("kr", over={k: v for k, v in with_truth(2.0, 0.04).items()})
inp_l = line(t_s2, "KNMODEL stage=kr inputs")[0]
sim_l = line(t_s2, "KNMODEL stage=kr sim-constants inputs")[0]
check("S2: the registered line has eps = the uncapped arm's median [TRUTH] loss and sig2 = 2.90 x its median gso (gso 2.0: 5.80); the sim-constants line keeps 0.0253 / 2.90; both carry per-arm and derived lines; the stage is SHOWN",
      lab_s2 == "SHOWN" and "eps=0.0400 sig2=5.8000" in inp_l and "eps=0.0253 sig2=2.9000" in sim_l and len(line(t_s2, "KNMODEL stage=kr arm=")) == 7 and len(line(t_s2, "KNMODEL stage=kr sim-constants arm=")) == 7
      and len(line(t_s2, "KNMODEL stage=kr derived")) == 1 and len(line(t_s2, "KNMODEL stage=kr sim-constants derived")) == 1 and "registered: eps" in " ".join(line(t_s2, "KNMODEL stage=kr registered")) and "declared assumption" in t_s2
      and "sim-constants: eps = 0.0253" in t_s2, (inp_l, sim_l))
check("S2: with the clean stub (gso 1, the sim's loss) the registered and sim-constants models read the same numbers", line(clean["kr"][1], "KNMODEL stage=kr arm=") == [ln.replace("sim-constants ", "") for ln in line(clean["kr"][1], "KNMODEL stage=kr sim-constants arm=")])
_, t_nt, lab_nt = score_of("kr", over={("rN", k): {} for k in range(1, 7)}, defects={("rN", k): ("notruth",) for k in range(1, 7)})
check("S2: an uncapped arm without [TRUTH] reads NOT SHOWN naming gso and loss as unread inputs (no model line)", lab_nt.startswith("NOT SHOWN") and "gso, loss" in lab_nt and not line(t_nt, "KNMODEL"), lab_nt)
_, t_sl, lab_sl = score_of("kr", over={("r04", 2): {"rr": 0.01}})
check("S1 report: KNROW carries `uncapped-replicate`, KNREPORT counts it (stage line and arm line), the arm keeps n = 6, the stage is SHOWN, KNMEDIAN prints the arm's bind (median)",
      lab_sl == "SHOWN" and sum(1 for ln in line(t_sl, "KNROW") if "uncapped-replicate" in ln) == 1 and "uncapped_replicates=1" in line(t_sl, "KNREPORT")[0] and "uncapped_replicate=1" in " ".join(line(t_sl, "KNREPORT stage=kr arm=r04"))
      and "KNMEDIAN stage=kr arm=r04 cap=0.04 n=6 " in t_sl and " bind=1.0000 " in line(t_sl, "KNMEDIAN stage=kr arm=r04")[0] and " r_pro=" in line(t_sl, "KNMEDIAN stage=kr arm=r04")[0], t_sl[:400])
# ── Stage AD ──
ad = clean["ad"][1]
check("AD report: both arms' delay, goodput and spare_bind, and U = dlog x - 0.5 dlog d (t1 against t64) with its sign (+: the stub's t1 has 31.5 ms for 86 against 47 ms for 90.5)",
      "t64 inorder_ms=47.064" in line(ad, "KNAD")[0] and "t1 inorder_ms=31.584" in line(ad, "KNAD")[0] and "sign=+" in line(ad, "KNAD")[1] and abs(float(line(ad, "KNAD")[1].split("U=")[1].split()[0]) - (math.log(86.0 / 90.5) - 0.5 * math.log(31.584 / 47.064))) < 5e-3, line(ad, "KNAD"))
u02 = float(line(ad, "KNAD")[2].split("U=")[1].split()[0])
check("AD report (S3): all three arms in the first KNAD line (t1c02: one-symbol at the cap 0.02, r_pro / r_react / bind per arm); U for t1c02 against t64 on its own line (+: 90.0 Mbit/s at 36 ms against 90.5 at 47)",
      "t1c02 inorder_ms=" in line(ad, "KNAD")[0] and "r_pro=" in line(ad, "KNAD")[0] and "t1c02 against t64" in line(ad, "KNAD")[2] and "sign=+" in line(ad, "KNAD")[2] and len(line(ad, "KNAD")) == 3
      and abs(u02 - (math.log(90.0 / 90.5) - 0.5 * math.log(36.0 / 47.064))) < 1e-2, line(ad, "KNAD"))
ev = sk.stage_eval("ad", synth("ad", [47, 31.5, 36], [0.012, 0.07, 0.017], {"t1": -30.0}))
check("AD: U is negative when the one-symbol arm loses more goodput than the delay buys (40 against 70 Mbit/s at 47 / 31.5 ms: U = -0.57 + 0.20)", ev["ad"]["U"] < 0 and abs(ev["ad"]["dlogx"] - math.log(40 / 70)) < 1e-9 and abs(ev["ad"]["dlogd"] - math.log(31.5 / 47)) < 1e-9 and ev["ad_c02"]["U"] > 0 and abs(ev["ad_c02"]["dlogx"]) < 1e-9, ev["ad"])
ev = sk.stage_eval("ad", synth("ad", [47, 31.5, None], [0.012, 0.07, 0.017]))
check("AD: an unread t1c02 delay makes the stage NOT SHOWN naming the arm", ev["ad"] is None and any("t1c02 inorder_ms" in n for n in ev["notes"]), ev["notes"])
# ── the minimum-rows rule, voids replaced once, a cut stage ──
rc, t_, lab = score_of("kr", defects={("r04", 2): ("nokc",)})
check("a voided slot (VOID-SEAT) with no replacement in the ledger still leaves 5 valid rows (minimum 5): SHOWN, the void is listed", lab == "SHOWN" and "VOID-SEAT=1" in line(t_, "KNVOIDS")[0] and len(line(t_, "KNVOID stage=kr")) == 1)
rc, t_, lab = score_of("kr", defects={("r04", 2): ("nokc",), ("r04", 3): ("capviol",)})
check("two voided rows of one arm (4 valid of 6, minimum 5): the stage reads NOT SHOWN naming the arm; the medians are still printed", lab.startswith("NOT SHOWN") and "r04: 4 valid of 6 (minimum 5)" in lab and "KNMEDIAN stage=kr arm=r04 cap=0.04 n=4 short" in t_ and not line(t_, "KNKNEE"))
rc, t_, lab = score_of("ad", truncated=True)
check("a stage cut at LD_HARD (LD-BATTERY-TRUNCATED) reads NOT SHOWN; no knee, model or AD line is printed", lab.startswith("NOT SHOWN") and "TRUNCATED at LD_HARD" in lab and not line(t_, "KNAD") and "truncated=1" in t_)
rc, t_, lab = score_of("kr", groups=[0, 1, 2], truncated=True)
check("a truncated KR ledger with half its groups: NOT SHOWN, medians of what ran, no model line", lab.startswith("NOT SHOWN") and not line(t_, "KNMODEL") and "n=3 short" in t_)
ev = sk.stage_eval("kr", synth("kr", [40, 36, 33, 31.5, 31, 31, None], caps_r))
check("an uncapped arm whose delay cannot be read: the stage is NOT SHOWN with the unread reading named (never a fabricated knee)", ev["knee"] is None and any("uncapped arm unread: inorder_ms" in n for n in ev["notes"]), ev["notes"])
# ── reported only ──
alltxt = "\n".join(t for _, t, _ in clean.values())
paths = []
for st, (_, t, _) in clean.items():
    p = os.path.join(TMP, f"final-{st}.txt")
    open(p, "w").write(t)
    paths.append(p)
buf = io.StringIO()
sk.final(paths, buf)
fin = buf.getvalue()
check("final: KN-FINAL for KR, AD, KA, the knee / model / AD lines carried over, the closing KN-SESSION line; no decision, no PASS / FAIL / HOLDS label anywhere in the report text",
      fin.count("KN-FINAL") == 3 and "KN-FINAL stage=kr SHOWN" in fin and "KNAD" in fin and "KNKNEE stage=kr" in fin and "KN-SESSION reported only" in fin
      and not any(w in (alltxt + fin) for w in ("PASS", "FAIL", "HOLDS", "DECISION", "MERGE")), fin[:600])
buf = io.StringIO()
sk.final([paths[0]], buf)
check("final: a stage without a score line reads NOT RUN", "KN-FINAL stage=ad NOT RUN (no score line)" in buf.getvalue())
# ── smoke, stops, the row command ──
smoke_ledger = os.path.join(TMP, "smoke.log")
rows_ = []
for cell, _, arm, seed, rep in pk.smoke_table("kr"):
    r_ = g.make_row("kr", arm, seed)
    row, _ = sk.analyse("kr", arm, seed, rep, 0, r_["drv"], r_["cli"], r_["srv"])
    rows_.append("RJROW " + json.dumps(row, sort_keys=True))
open(smoke_ledger, "w").write("\n".join(rows_) + "\n")
buf = io.StringIO()
check("smoke: every arm VALID (capped rows under their caps, the echo, kc=) is SMOKE-PASS", sk.smoke("knKR", smoke_ledger, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
bad = rows_[:]
r_ = g.make_row("kr", pk.smoke_table("kr")[0][2], "1", ("capviol",) if pk.arm_capped("kr", pk.smoke_table("kr")[0][2]) else ("nokc",))
row, _ = sk.analyse("kr", pk.smoke_table("kr")[0][2], "1", 1, 0, r_["drv"], r_["cli"], r_["srv"])
bad[0] = "RJROW " + json.dumps(dict(row, seed=pk.smoke_table("kr")[0][3]), sort_keys=True)
open(smoke_ledger, "w").write("\n".join(bad) + "\n")
buf = io.StringIO()
check("smoke: a void arm (the cap did not act / no kc=) is SMOKE-FAIL naming it", sk.smoke("knKR", smoke_ledger, buf) == 1 and "SMOKE-FAIL" in buf.getvalue() and "VOID-" in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
path = os.path.join(TMP, "stops.ledger")
open(path, "w").write(g.ledger("ad", defects={("t64", 1): ("nokc",)}))
sk.stops("knAD", path, buf)
check("stops: the clean ledger lists none; a stage with a slot that never got a valid row names it", buf.getvalue().strip().startswith("STOPS-KN slots-without-a-valid-row=t64 s") and "no-LD-BATTERY-DONE" not in buf.getvalue(), buf.getvalue())
r_ = g.make_row("kr", "r04")
for nm, k in (("drv", "drv"), ("cli", "cli"), ("srv", "srv")):
    open(os.path.join(TMP, f"row.{nm}"), "w").write(r_[k])
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_vm_knee.py"), "row", "c2-100", "r04", "101", "1", "0", "30", os.path.join(TMP, "row.drv"), os.path.join(TMP, "row.cli"), os.path.join(TMP, "row.srv"), "0", "a" * 64],
                    capture_output=True, text=True, env=dict(os.environ, LD_PLAN="knKR", LD_SHA_T="a" * 64))
rj = json.loads(cp.stdout.split("RJROW ", 1)[1]) if "RJROW " in cp.stdout else {}
check("row command: prints RJROW <json> for the plan in LD_PLAN with the seat's pin from LD_SHA_T (VALID; a different pin is VOID-SHA)", rj.get("status") == "VALID" and rj.get("arm") == "r04" and rj.get("cap") == 0.04, cp.stdout + cp.stderr)
# the data-sender flag of knee_read.py: a [SPAN] line after a non-sender [DIAG] tick (source total below the running maximum) is not read (W would mix two emitters' counters)
r_ = g.make_row("kr", "r04")
mixed = []
for ln in r_["cli"].splitlines():
    if ln.startswith("[DIAG]"):
        mixed += ["[DIAG] t=%s cum=0/0/0 rtt=99.0ms" % ln.split("t=")[1].split("s")[0] + "s", "[SPAN] t=0.0s ack=0 win=[0,0] wsize=0 a_star=Some(999) delta=None"]
    mixed.append(ln)
row_m, _ = sk.analyse("kr", "r04", "1", 1, 0, r_["drv"], "\n".join(mixed) + "\n", r_["srv"])
check("the data-sender flag: [SPAN] lines after a non-sender [DIAG] tick are not read (W stays 120, not 999; SRTT stays 10 ms)", row_m["status"] == "VALID" and row_m["W"] == 120 and row_m["srtt_ms"] == 10.0, (row_m["status"], row_m["W"], row_m["srtt_ms"]))
# the rehearsal's smoke reads the model inputs: a row without [SPAN] (W unread: the stage would end NOT SHOWN after the whole session) fails the smoke
nospan = "\n".join(ln for ln in r_["cli"].splitlines() if not ln.startswith("[SPAN]")) + "\n"
row_ns, _ = sk.analyse("kr", "r04", "1", 1, 0, r_["drv"], nospan, r_["srv"])
smk = os.path.join(TMP, "smoke-nospan.log")
open(smk, "w").write("\n".join("RJROW " + json.dumps(dict(row_ns, arm=a_, seed=sd_, rep=str(rp_), cell=c_), sort_keys=True) for c_, _, a_, sd_, rp_ in pk.smoke_table("kr")) + "\n")
buf = io.StringIO()
check("a valid row without [SPAN] reads W = None; the smoke then fails naming the unread input (the rehearsal catches an env that does not print [SPAN])", row_ns["status"] == "VALID" and row_ns["W"] is None and sk.smoke("knKR", smk, buf) == 1 and "unread model input(s) W" in buf.getvalue(), buf.getvalue())
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
