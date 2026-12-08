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
check("clean session: 42 / 12 / 42 rows, every arm n = 6", [int(line(clean[s][1], "KNREPORT")[0].split("rows=")[1].split()[0]) for s in pk.STAGES] == [42, 12, 42] and all("valid=6 void=0" in ln for s in pk.STAGES for ln in line(clean[s][1], "KNREPORT stage=%s arm=" % s)))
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
check("row bookkeeping: seat T, cap, the wanted turn, rho 1, status VALID; AD's t64 wants turn 64", r["seat"] == "T" and r["cap"] == 0.04 and r["turn_want"] == 1 and r["rho"] == "1" and r["status"] == "VALID"
      and row_of("ad", "t64")["turn_want"] == 64 and row_of("ad", "t1")["turn_want"] == 1 and row_of("kr", "rN")["cap"] is None)
check("the uncapped arm and AD's arms are never cap-voided (a high r is its reading)", row_of("kr", "rN")["status"] == "VALID" and row_of("ad", "t1")["status"] == "VALID" and row_of("ka", "rN")["r"] > 0.15)
# ── void rules ──
cases = [("capviol", "kr", "r04", "VOID-WITNESS", "RWM_TEST_R_CAP"), ("capviol", "ka", "r12", "VOID-WITNESS", "cap"), ("nokc", "kr", "r04", "VOID-SEAT", "kc="), ("nokc", "ad", "t1", "VOID-SEAT", "research build"),
         ("wrongturn", "kr", "r06", "VOID-WITNESS", "turn=1"), ("wrongturn", "ka", "rN", "VOID-WITNESS", "turn=1"), ("wrongturn", "ad", "t64", "VOID-WITNESS", "turn=64"), ("wrongturn", "ad", "t1", "VOID-WITNESS", "turn=1"),
         ("noecho", "kr", "r04", "VOID-WITNESS", "echo"), ("nodelta", "kr", "r04", "VOID-WITNESS", "RWM_DELTA"), ("nogates", "ka", "r02", "VOID-WITNESS", "[GATES]"), ("gateleak", "kr", "r04", "VOID-MACHINE-ROW", "RWM_HOFF_GATE"),
         ("ccleak", "ad", "t64", "VOID-MACHINE-ROW", "controller echo"), ("nohoff", "kr", "r04", "VOID-WITNESS", "gate=on"), ("nodiag", "kr", "r04", "VOID-HARNESS", "[DIAG]"), ("rc127", "kr", "r04", "VOID-HARNESS", "rc 127"),
         ("wrongrho", "kr", "r04", "VOID-RHO", "window_reliable")]
for d, st, arm, tok, why in cases:
    rw = row_of(st, arm, (d,))
    check(f"void {d} at {st}/{arm}: {tok} (reason names '{why}'), verdict VOID", rw["status"] == tok and why in rw["void_why"] and rw["verdict"] == "VOID", (rw["status"], rw["void_why"]))
check("void precedence: no kc= AND a wrong turn reads VOID-SEAT first (the build is the first question)", row_of("kr", "r04", ("nokc", "wrongturn"))["status"] == "VOID-SEAT")
check("VOID-SHA: a row binary that is not the seat's pin", sk.analyse("kr", "r04", "1", 1, 0, *(lambda r: (r["drv"], r["cli"], r["srv"]))(g.make_row("kr", "r04")), sha="a" * 64, want_sha="b" * 64)[0]["status"] == "VOID-SHA")
check("no rho line is not a void (reported: rho_witness False); a DNF is not a void (goodput 0)", row_of("kr", "r04", ("norho",))["status"] == "VALID" and row_of("kr", "r04", ("norho",))["rho_witness"] is False
      and row_of("kr", "rN", ("dnf",))["status"] == "VALID" and row_of("kr", "rN", ("dnf",))["goodput"] == 0.0 and row_of("kr", "rN", ("dnf",))["dnf"])
check("the cap witness edge: r at cap + 0.009 is valid, r at cap + 0.02 is VOID-WITNESS; an unreadable r (no sending phase) is VOID-HARNESS", row_of("kr", "r04", r=0.049)["status"] == "VALID" and row_of("kr", "r04", r=0.06)["status"] == "VOID-WITNESS"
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
            rows.append({"stage": stage, "arm": arm, "status": "VALID", "r": rv, "inorder_ms": dl, "goodput": 70.0 + (extra or {}).get(arm, 0), "W": 120, "srtt_ms": 10.0, "x_src": 8000.0, "spare_bind": 0.0})
    return rows


caps_r = [0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.19]
ev = sk.stage_eval("kr", synth("kr", [40, 36, 33, 31.5, 31, 31, 31], caps_r))
check("knee rule: d0 = 40, d_inf = 31, half = 35.5: the smallest median r with delay <= half is 0.06", ev["knee"]["knee"] == 0.06 and ev["knee"]["half"] == 35.5 and ev["knee"]["d0"] == 40 and ev["knee"]["d_inf"] == 31, ev["knee"])
ev = sk.stage_eval("kr", synth("kr", [40, 36, 30, 31.5, 31, 31, 31], [0.02, 0.04, 0.08, 0.06, 0.10, 0.12, 0.19]))
check("knee rule: the SMALLEST median r among the qualifying arms (a non-monotone r of two arms reads 0.06, not the first in cap order)", ev["knee"]["knee"] == 0.06, ev["knee"])
ev = sk.stage_eval("kr", synth("kr", [40, 39, 38, 37, 36.5, 36, 31], caps_r))
check("knee rule: only the uncapped arm below the half-way point reads no knee (NA), the stage is still SHOWN", ev["knee"]["knee"] is None and not ev["notes"])
# ── Stage AD ──
ad = clean["ad"][1]
check("AD report: both arms' delay, goodput and spare_bind, and U = dlog x - 0.5 dlog d (t1 against t64) with its sign (+: the stub's t1 has 31.5 ms for 86 against 47 ms for 90.5)",
      "t64 inorder_ms=47.064" in line(ad, "KNAD")[0] and "t1 inorder_ms=31.584" in line(ad, "KNAD")[0] and "sign=+" in line(ad, "KNAD")[1] and abs(float(line(ad, "KNAD")[1].split("U=")[1].split()[0]) - (math.log(86.0 / 90.5) - 0.5 * math.log(31.584 / 47.064))) < 5e-3, line(ad, "KNAD"))
ev = sk.stage_eval("ad", synth("ad", [47, 31.5], [0.012, 0.07], {"t1": -30.0}))
check("AD: U is negative when the one-symbol arm loses more goodput than the delay buys (40 against 70 Mbit/s at 47 / 31.5 ms: U = -0.57 + 0.20)", ev["ad"]["U"] < 0 and abs(ev["ad"]["dlogx"] - math.log(40 / 70)) < 1e-9 and abs(ev["ad"]["dlogd"] - math.log(31.5 / 47)) < 1e-9, ev["ad"])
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
