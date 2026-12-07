#!/usr/bin/env python3
"""Tests for s_rejoin_r.py (stage R of the leg-rejoin guard: the Realtime goodput claim of the T-send candidate) on synthetic rows (stub_rows_rejoin.make_row_r): the readings, every void token firing on exactly its defect,
the machine witness of the legacy arms, the T-send witness, the stage clause (HOLDS / REFUTED / NOT SHOWN, DNF as 0, the 2/3 rule), the STOP, the reported lines, the smoke and the row CLI. Run: python3 test_s_rejoin_r.py"""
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
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402
import s_rejoin_r as srr  # noqa: E402
import stub_rows_rejoin as g  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


def run(arm, defects=(), seed="101", rep="1", sha=None, want_sha=None, tweak=None, **kw):
    r = g.make_row_r(arm, seed, defects, int(rep), **kw)
    cli = tweak(r["cli"]) if tweak else r["cli"]
    return srr.analyse(arm, seed, rep, r["rc"], r["drv"], cli, r["srv"], sha, want_sha)[0]


# ── readings on clean rows ──
for arm in pr.STAGE_ARMS["r"]:
    row = run(arm)
    check(f"clean {arm}: VALID, REPORT (the verdict is the stage's), goodput {g.R_GOODPUT[arm]}, completed, no dnf, no trace", row["status"] == "VALID" and row["verdict"] == "REPORT" and row["goodput"] == g.R_GOODPUT[arm] and row["completed"] is True and row["dnf"] is False and row["fails"] == [], (row["status"], row["void_why"], row["goodput"]))
row = run("S")
check("S reads: client CPU per GB (CPUCLI 11 s over 100 MB = 110), start-up cod/src 0.1, the in-order delay (a number), the first rsat < 1 and the first tsend x > 0 at 0.6 s, the [SPAN] lines counted, fs_over 0",
      row["cpu_gb"] == 110.0 and row["cod_src"] == 0.1 and row["inorder_ms"] is not None and row["first_rsat"] == 0.6 and row["first_tsend"] == 0.6 and row["spans"] > 10 and row["gate_w"]["fs_over"] == 0, {k: row[k] for k in ("cpu_gb", "cod_src", "inorder_ms", "first_rsat", "first_tsend", "spans")})
row_m, row_bl = run("M"), run("BL")
check("M and BL read the same fields: first rsat < 1 at 4.1 s (reported; the prediction is >= 3.5 s), no tsend ever, goodput 79.5 / 80", row_m["first_rsat"] == 4.1 and row_bl["first_rsat"] == 4.1 and row_m["first_tsend"] is None and row_bl["first_tsend"] is None and not row_m["tsend_any"] and not row_bl["tsend_any"])
check("an M row whose rsat leaves 1 early is NOT a void (the first-rsat of M and BL is only reported)", run("M", tweak=lambda c: c.replace("rsat=1.0000", "rsat=0.5000"))["status"] == "VALID" and run("BL", tweak=lambda c: c.replace("rsat=1.0000", "rsat=0.5000"))["first_rsat"] == 0.6)
sp = srr.span_readings("[SPAN] t=0.6s ack=0 win=[0,0] wsize=0 retx_buf=0 | shim enq=1 ge=0 tail=0 ok=1 err=0 q=0 tsend=x0/h200/s160 rsat=1.0000 rlaw=1 pfec=0.01\n[SPAN] t=1.1s ack=0 retx_buf=0 tsend=x900/h200/s160 rsat=0.7000 rlaw=1 pfec=0.01\n")
check("span_readings: the first [SPAN] with tsend x > 0 (1.1 s, not the x = 0 line at 0.6 s), the first with rsat < 1 (1.1 s), a [SPAN] line with transit gauges before the tokens still parses, the count", sp == {"n": 2, "first_rsat": 1.1, "first_tsend": 1.1, "tsend_lines": 2}, sp)
two = "[SPAN] t=5.0s tsend=x1/h2/s3 rsat=0.1\n[SPAN] t=0.6s rsat=1.0000\n[SPAN] t=1.1s rsat=1.0000\n"
check("span_readings keeps the last monotonic segment (a warm-up axis then the timed run)", srr.span_readings(two)["n"] == 2 and srr.span_readings(two)["first_rsat"] is None)
dg = lambda t, a, b: f"[DIAG] t={t}s win=1/1 src=1sym/s cum={a}/{b}/{a} np=1 np_act=1\n"  # noqa: E731
check("startup_ratio: cod / src (the second over the first cum number) at the LAST client [DIAG] with t <= 2 s", srr.startup_ratio(dg(1.0, 100, 10) + dg(2.0, 200, 40) + dg(3.0, 1000, 500)) == 0.2 and srr.startup_ratio(dg(3.0, 1000, 500)) is None and srr.startup_ratio("") is None)

# ── every void token fires on exactly its defect ──
VOID_CASES = [
    ("VOID-SHA", "S", (), {"sha": "a" * 64, "want_sha": "b" * 64}),
    ("VOID-HARNESS", "S", ("rc127",), {}),
    ("VOID-HARNESS", "BL", ("nodiag",), {}),
    ("VOID-MACHINE-ROW", "BL", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "BL", ("ccleak",), {}),
    ("VOID-MACHINE-ROW", "SL", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "SL", ("srvgateleak",), {}),
    ("VOID-MACHINE-ROW", "S", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "M", ("ccleak",), {}),
    ("VOID-WITNESS", "S", ("nogates",), {}),
    ("VOID-WITNESS", "M", ("nohoff",), {}),
    ("VOID-WITNESS", "S", ("notsend",), {}),
    ("VOID-WITNESS", "SL", ("notsend",), {}),
    ("VOID-WITNESS", "S", ("lateTsend",), {}),
    ("VOID-WITNESS", "SL", ("latersat",), {}),
    ("VOID-WITNESS", "S", ("latersat",), {}),
    ("VOID-WITNESS", "M", ("tsendleak",), {}),
    ("VOID-WITNESS", "BL", ("tsendleak",), {}),
]
for tok, arm, d, kw in VOID_CASES:
    row = run(arm, d, **kw)
    check(f"{tok} fires on {arm} {sorted(d) or 'sha mismatch'}, the row verdict is VOID", row["status"] == tok and row["verdict"] == "VOID" and row["void_why"], (row["status"], row["void_why"]))
check("every void token of stage R has a case above", {c[0] for c in VOID_CASES} == {"VOID-SHA", "VOID-HARNESS", "VOID-MACHINE-ROW", "VOID-WITNESS"})
check("no blackout is read or needed: a clean row has no stamp file and is VALID (no VOID-NO-OUTAGE / VOID-SHORT / VOID-STALL at stage R), and the void tokens are the scorer's tuple", run("S")["status"] == "VALID" and {c[0] for c in VOID_CASES} <= set(s.VOIDS))
check("precedence: sha beats harness beats the machine beats the witness", run("S", ("rc127",), sha="a" * 64, want_sha="b" * 64)["status"] == "VOID-SHA" and run("S", ("rc127", "gateleak"))["status"] == "VOID-HARNESS" and run("S", ("gateleak", "notsend"))["status"] == "VOID-MACHINE-ROW")
check("the legacy arms echo the legacy machine: BL and SL are VALID with [GATES] gate 0 and stock BBR at both ends (no [HOFF] line expected), M and S with gate 1 and burst-robust BBR", all(run(a)["status"] == "VALID" for a in ("BL", "SL", "M", "S")) and "RWM_HOFF_GATE=0" in g.make_row_r("BL")["cli"] and "RWM_HOFF_GATE=1" in g.make_row_r("S")["cli"]
      and "quinn congestion controller: BBR" in g.make_row_r("SL")["srv"] and "burst-robust BBR" in g.make_row_r("M")["srv"] and "[HOFF]" not in g.make_row_r("BL")["cli"] and "[HOFF]" in g.make_row_r("S")["cli"])
check("the void reason names the end, the value and the expectation (a leaked gate on the legacy arm BL: gate 1, want 0)", "RWM_HOFF_GATE=1 at the client end on BL (want 0)" in run("BL", ("gateleak",))["void_why"] and "controller echo bbr_rs at the client end on BL (want bbr)" in run("BL", ("ccleak",))["void_why"], run("BL", ("gateleak",))["void_why"])
check("T-send witness voids name the numbers: S's late gauge (first at 2.1 s of a 0.6 s bound) and a M row's token", "by 0.6 s" in run("S", ("lateTsend",))["void_why"] and "first 2.1" in run("S", ("lateTsend",))["void_why"] and "no [SPAN] with rsat < 1 by 1.1 s" in run("S", ("latersat",))["void_why"] and "tsend= token on a M row" in run("M", ("tsendleak",))["void_why"])
check("the witness bounds are the registered 0.6 s (tsend) and 1.1 s (rsat < 1)", srr.WITNESS_TSEND_S == 0.6 and srr.WITNESS_RSAT_S == 1.1)
check("a tsend token on the SERVER's log of an M row is a void too (any line of either log)", run("M", tweak=lambda c: c)["status"] == "VALID" and srr.analyse("M", "1", "1", 0, g.make_row_r("M")["drv"], g.make_row_r("M")["cli"], g.make_row_r("M")["srv"] + " tsend=x1/h2/s3\n")[0]["status"] == "VOID-WITNESS")
row = run("S", ("dnf",))
check("a DNF / died S row is VALID (never void for it), completed False, goodput 0 (counts against S), dnf True", row["status"] == "VALID" and row["completed"] is False and row["dnf"] is True and row["goodput"] == 0.0, (row["status"], row["void_why"], row["goodput"]))
check("a gate-on arm's fs_over is read (3), a void row's too; the legacy arm has none", run("S", ("fsover",))["gate_w"]["fs_over"] == 3 and run("S", ("fsover", "latersat"))["status"] == "VOID-WITNESS" and run("S", ("fsover", "latersat"))["gate_w"]["fs_over"] == 3 and run("SL")["gate_w"]["fs_over"] == 0)


# ── the stage: HOLDS / REFUTED / NOT SHOWN ──
def ledger(spec, groups=12, tail="LD-BATTERY-DONE tag=ld blocks=1"):
    """spec(arm, rep) -> dict(defects=(), goodput=None, cpu_gb=None) of one row (rows for reps 1..groups, the four arms)."""
    lines = ["=== LOOP-DIAG BATTERY tag=ld smoke=0"]
    for rep in range(1, groups + 1):
        for arm in pr.STAGE_ARMS["r"]:
            kw = dict(spec(arm, rep) or {})
            d = kw.pop("defects", ())
            r = g.make_row_r(arm, str(100 + rep), d, rep, **kw)
            row, _ = srr.analyse(arm, str(100 + rep), str(rep), r["rc"], r["drv"], r["cli"], r["srv"])
            lines.append("RJROW " + json.dumps(row, sort_keys=True))
    return "\n".join(lines) + "\n" + tail + "\n"


def score_text(text):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(text)
    buf = io.StringIO()
    s.score(pr.R_PLAN, fh.name, buf)
    os.unlink(fh.name)
    return buf.getvalue()


def label(t):
    return [x for x in t.splitlines() if x.startswith("REJOINSTAGE stage=r")][0]


def s_good(vals):
    """S's goodput per rep from a list (80 elsewhere)."""
    return lambda arm, rep: {"goodput": vals[rep - 1]} if arm == "S" else None


t = score_text(ledger(lambda a, r: None))
check("12 clean groups: REJOINSTAGE stage=r HOLDS (S = BL), every row valid, the report lists the four arms and the clause lines", label(t) == "REJOINSTAGE stage=r HOLDS" and "REJOINREPORT stage=r arm=S rho=1 scored=1 rows=12 valid=12" in t and "REJOINCLAUSE stage=r goodput_median=ok" in t and "REJOINCLAUSE stage=r goodput_paired=ok" in t, t[-400:])
t = score_text(ledger(s_good([80.0 * 0.7] * 12)))
check("S at 0.7 x BL in every group: REFUTED, both clauses named (median 56 < 0.98 x 80; 0 of 12 groups)", label(t).startswith("REJOINSTAGE stage=r REFUTED") and "goodput_median=FAIL" in t and "goodput_paired=FAIL" in t and "0 of 12 groups (need 8)" in t, t[-500:])
t = score_text(ledger(s_good([76.0] * 5 + [80.0] * 7)))
check("the paired rule alone refutes: median S 80 (5 groups at 0.95, 7 at 1.0: the median is fine) but 7 of 12 groups meet 0.98 (need ceil(2/3 x 12) = 8): REFUTED through goodput_paired only",
      label(t).startswith("REJOINSTAGE stage=r REFUTED") and "goodput_median=ok" in t and "goodput_paired=FAIL" in t, t[-500:])
t = score_text(ledger(s_good([76.0] * 4 + [80.0] * 8)))
check("exactly the 2/3 of the groups (8 of 12 at >= 0.98 x BL, 4 at 0.95): HOLDS", label(t) == "REJOINSTAGE stage=r HOLDS", t[-300:])
t = score_text(ledger(s_good([79.2 * 1.0] * 12)))
check("the per-group bound is inclusive: S = 0.99 x BL everywhere HOLDS (>= 0.98), S exactly 0.98 x BL (78.4) HOLDS", label(t) == "REJOINSTAGE stage=r HOLDS" and label(score_text(ledger(s_good([78.4] * 12)))) == "REJOINSTAGE stage=r HOLDS" and label(score_text(ledger(s_good([78.3] * 12)))).startswith("REJOINSTAGE stage=r REFUTED"))
for k_dnf, want in ((5, "REFUTED"), (4, "HOLDS")):
    t = score_text(ledger(lambda a, r, k=k_dnf: {"defects": ("dnf",)} if (a == "S" and r <= k) else None))
    check(f"a valid S row that DNFs counts goodput 0: {k_dnf} DNF groups of 12 leave {12 - k_dnf} groups meeting 0.98 (need 8): {want}", label(t).startswith("REJOINSTAGE stage=r " + want), t[-400:])
t = score_text(ledger(lambda a, r: {"defects": ("dnf",)} if (a == "S" and r <= 6) else None))
check("six DNF groups of 12: the median S goodput is 40: REFUTED through the median too", label(t).startswith("REJOINSTAGE stage=r REFUTED") and "goodput_median=FAIL" in t, t[-400:])
# pairs: the minimum
t = score_text(ledger(lambda a, r: {"defects": ("latersat",)} if (a == "S" and r <= 3) else None))
check("S voided (VOID-WITNESS) in 3 groups: 9 valid pairs < MIN_VALID_R (10): NOT SHOWN, never HOLDS, the voids counted", label(t).startswith("REJOINSTAGE stage=r NOT SHOWN") and "9 valid (S, BL) pairs" in t and "VOID-WITNESS=3" in t, t[-500:])
t = score_text(ledger(lambda a, r: {"defects": ("gateleak",)} if (a == "BL" and r <= 3) else None))
check("BL voided (VOID-MACHINE-ROW) in 3 groups: the pair needs BOTH rows valid: 9 pairs, NOT SHOWN", label(t).startswith("REJOINSTAGE stage=r NOT SHOWN") and "VOID-MACHINE-ROW=3" in t, t[-400:])
t = score_text(ledger(lambda a, r: {"defects": ("latersat",)} if (a == "S" and r <= 2) else None))
check("S voided in 2 groups: 10 pairs: the clause is read and HOLDS", label(t) == "REJOINSTAGE stage=r HOLDS", t[-300:])
t = score_text(ledger(lambda a, r: ({"defects": ("latersat",)} if r <= 2 else {"goodput": 56.0}) if a == "S" else None))
check("10 pairs and a failing S: REFUTED (the minimum is met), 9 pairs and a failing S: NOT SHOWN (never REFUTED on fewer than the minimum)", label(t).startswith("REJOINSTAGE stage=r REFUTED")
      and label(score_text(ledger(lambda a, r: ({"defects": ("latersat",)} if r <= 3 else {"goodput": 56.0}) if a == "S" else None))).startswith("REJOINSTAGE stage=r NOT SHOWN"))
t = score_text(ledger(lambda a, r: None, groups=9))
check("only 9 groups in the ledger (a cut battery): NOT SHOWN", label(t).startswith("REJOINSTAGE stage=r NOT SHOWN"))
t = score_text(ledger(lambda a, r: None, tail="LD-BATTERY-TRUNCATED at LD_HARD 0\nLD-BATTERY-DONE"))
check("a battery cut at LD_HARD: a would-be HOLDS reads NOT SHOWN (TRUNCATED)", label(t) == "REJOINSTAGE stage=r NOT SHOWN -- TRUNCATED at LD_HARD", label(t))
# the STOP
t = score_text(ledger(lambda a, r: {"defects": ("fsover",)} if (a == "S" and r == 4) else None))
check("fs_over > 0 on an S row of stage R is a STOP: HOLDS becomes NOT SHOWN naming the row; FSOVER-REPORT counts it", label(t).startswith("REJOINSTAGE stage=r NOT SHOWN -- STOP: fs_over > 0 on S s104 r4 (fs_over=3)") and "FSOVER-REPORT stage=r S=1 M=0 B=0" in t, t[-500:])
t = score_text(ledger(lambda a, r: {"defects": ("fsover", "latersat")} if (a == "S" and r == 4) else None))
check("a seat-S row voided for another reason still stops the stage (the gate was read before the void)", label(t).startswith("REJOINSTAGE stage=r NOT SHOWN -- STOP"), label(t))
t = score_text(ledger(lambda a, r: {"defects": ("fsover",)} if (a == "M" and r <= 3) else None))
check("fs_over > 0 on M rows does not stop the stage (reported only): HOLDS, FSOVER-REPORT counts M=3", label(t) == "REJOINSTAGE stage=r HOLDS" and "FSOVER-REPORT stage=r S=0 M=3 B=0" in t, t[-400:])
t = score_text(ledger(lambda a, r: ({"defects": ("fsover",)} if r == 5 else {"goodput": 56.0}) if a == "S" else None))
check("a REFUTED stage stays REFUTED beside a STOP (the STOP only withholds HOLDS)", label(t).startswith("REJOINSTAGE stage=r REFUTED"), label(t))
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger(lambda a, r: {"defects": ("fsover",)} if (a == "S" and r == 4) else None))
s.stops(pr.R_PLAN, fh.name, buf)
check("stops names the STOP for the S row", "STOP-fs_over>0=S/s104/r4/" in buf.getvalue(), buf.getvalue())
# reported lines
t = score_text(ledger(lambda a, r: {"goodput": 90.0} if a == "SL" else None))
check("R-LEGACY-ONLY: the stage HOLDS (S = BL) but S / SL = 0.89 < 0.98: the flag is printed, the label is untouched", label(t) == "REJOINSTAGE stage=r HOLDS" and "R-LEGACY-ONLY" in t and "RRATIO stage=r S/SL reported=1 pairs=12 median_ratio=0.8889" in t, t[-900:])
t = score_text(ledger(lambda a, r: None))
check("no R-LEGACY-ONLY flag when S / SL holds; the four reported ratios print their paired counts (S/SL, S/M, M/BL, SL/BL) and are marked reported", "R-LEGACY-ONLY" not in t and all(f"RRATIO stage=r {x} reported=1 pairs=12" in t for x in ("S/SL", "S/M", "M/BL", "SL/BL")) and "RRATIO stage=r S/M reported=1 pairs=12 median_ratio=1.0063" in t, [x for x in t.splitlines() if x.startswith("RRATIO")])
check("per-arm medians are reported: in-order delay, CPU per GB (100 / 105 / 110 / 105), start-up cod/src (0.1), first rsat (BL, M 4.1; S, SL 0.6), goodput",
      "RMEDIAN stage=r metric=cpu_gb reported=1 BL=100.00 M=105.00 S=110.00 SL=105.00" in t and "metric=cod_src reported=1 BL=0.1000" in t and "metric=first_rsat reported=1 BL=4.1 M=4.1 S=0.6 SL=0.6" in t and "metric=inorder_ms reported=1" in t and "metric=goodput reported=1 BL=80.000 M=79.500 S=80.000 SL=80.000" in t, [x for x in t.splitlines() if x.startswith("RMEDIAN")])
check("the machine-readable RSTAGE lines `final` reads: goodput (medians, ratio, pairs, ge, need), cpu (medians and the S/M and S/BL ratios), l3 (valid S rows, incomplete), l4 (collapse count, the floor = 0.5 x BL's median)",
      "RSTAGE goodput med_s=80.000 med_bl=80.000 ratio=1.0000 pairs=12 ge=12 need=8" in t and "s_over_m=1.0476 s_over_bl=1.1000 m_over_bl=1.0500" in t and "RSTAGE goodput_m med_m=79.500 med_bl=80.000 ratio=0.9938 pairs=12" in t and "RSTAGE l3 s_valid=12 s_incomplete=0 m_valid=12 m_incomplete=0" in t and "RSTAGE l4 collapse=0 m_collapse=0 floor=40.000" in t, [x for x in t.splitlines() if x.startswith("RSTAGE")])
t = score_text(ledger(lambda a, r: {"defects": ("dnf",)} if (a == "S" and r == 2) else ({"goodput": 30.0} if (a == "S" and r == 3) else None)))
check("RSTAGE l3 / l4 count the DNF S row as incomplete and a valid S row below 0.5 x BL's median as a collapse (the DNF row at goodput 0 is one too)", "RSTAGE l3 s_valid=12 s_incomplete=1 m_valid=12" in t and "RSTAGE l4 collapse=2 m_collapse=0 floor=40.000" in t, [x for x in t.splitlines() if x.startswith("RSTAGE l")])
# a ledger with the battery's machine witness line: the row is voided and the slot counts as replaced
txt = ledger(lambda a, r: None).splitlines()
i_ = [k for k, ln in enumerate(txt) if ln.startswith("RJROW ")][2]
nm = json.loads(txt[i_][6:])
txt.insert(i_ + 1, f"VOID-MACHINE-ROW {nm['arm']} s{nm['seed']} rep={nm['rep']} machine=new")
t = score_text("\n".join(txt) + "\n")
check("the battery's VOID-MACHINE-ROW ledger line voids the row it names (stage R reads the same ledger lines): VOID-MACHINE-ROW=1 and a REJOINVOID line", "VOID-MACHINE-ROW=1" in t and "REJOINVOID stage=r" in t, t[-400:])
# smoke
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger(lambda a, r: None, groups=1))
check("smoke: one VALID row per arm (witnesses read): SMOKE-PASS", srr.smoke(fh.name, buf) == 0 and buf.getvalue().startswith("SMOKE-PASS") and s.smoke(pr.R_PLAN, fh.name, io.StringIO()) == 0, buf.getvalue())
for tag, spec, want in (("a void smoke row", lambda a, r: {"defects": ("notsend",)} if a == "S" else None, "S: VOID-WITNESS"), ("an M row printing the gauge", lambda a, r: {"defects": ("tsendleak",)} if a == "M" else None, "M: VOID-WITNESS")):
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger(spec, groups=1))
    check(f"smoke: {tag} -> SMOKE-FAIL naming it (rc 1)", srr.smoke(fh.name, buf) == 1 and "SMOKE-FAIL" in buf.getvalue() and want in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write("\n".join(ledger(lambda a, r: None, groups=1).splitlines()[:-2]) + "\n")
check("smoke: a missing arm -> SMOKE-FAIL naming it", srr.smoke(fh.name, buf) == 1 and "SL: no row" in buf.getvalue(), buf.getvalue())
# the CLI the battery calls
td = tempfile.mkdtemp()
rr = g.make_row_r("S", "101")
for n, k in (("drv", "drv"), ("cli", "cli"), ("srv", "srv")):
    open(os.path.join(td, n + ".txt"), "w").write(rr[k])
env = dict(os.environ, LD_PLAN="rjR", LD_SHA_S="d" * 64)
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c2-100", "S", "101", "1", "0", "30", os.path.join(td, "drv.txt"), os.path.join(td, "cli.txt"), os.path.join(td, "srv.txt"), "0", "d" * 64], env=env, capture_output=True, text=True)
first = cp.stdout.splitlines()[0] if cp.stdout else ""
js = json.loads(first[6:]) if first.startswith("RJROW ") else {}
check("CLI row (LD_PLAN=rjR, no LD_BLK, no stamp file): prints one `RJROW <json>` (stage r, arm S, VALID, the arm's seat sha checked from LD_SHA_S)", cp.returncode == 0 and js.get("status") == "VALID" and js.get("stage") == "r" and js.get("arm") == "S" and js.get("goodput") == 80.0, cp.stderr[-300:] + cp.stdout[:200])
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c2-100", "SL", "101", "1", "0", "30", os.path.join(td, "drv.txt"), os.path.join(td, "cli.txt"), os.path.join(td, "srv.txt"), "0", "e" * 64], env=dict(env, LD_SHA_S="d" * 64), capture_output=True, text=True)
check("CLI row: SL is a seat-S arm: a binary that is not LD_SHA_S is VOID-SHA; and the machine echo of an S row read as SL is VOID-MACHINE-ROW once the sha fits", json.loads(cp.stdout.splitlines()[0][6:])["status"] == "VOID-SHA"
      and json.loads(subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c2-100", "SL", "101", "1", "0", "30", os.path.join(td, "drv.txt"), os.path.join(td, "cli.txt"), os.path.join(td, "srv.txt"), "0", "d" * 64], env=env, capture_output=True, text=True).stdout.splitlines()[0][6:])["status"] == "VOID-MACHINE-ROW")
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c2-100", "BL", "101", "1", "0", "30", os.path.join(td, "nodrv"), os.path.join(td, "nocli"), os.path.join(td, "nosrv"), "0", "d" * 64], env=env, capture_output=True, text=True)
check("CLI row: missing log files never crash the parser (VOID-HARNESS)", cp.returncode == 0 and json.loads(cp.stdout.splitlines()[0][6:])["status"] == "VOID-HARNESS", cp.stderr[-300:])
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin_r.py"), "score", os.path.join(td, "no-such-ledger.log")], capture_output=True, text=True)
check("the score verb: a scorer fault (unreadable ledger) prints ABORT-SCORE stage=r and exits 4, never a label", cp.returncode == 4 and cp.stdout.startswith("ABORT-SCORE stage=r plan=rjR "), (cp.returncode, cp.stdout))
check("the pair rule's arithmetic: need = ceil(2/3 x pairs): 10 pairs need 7, 12 need 8, 11 need 8", [math.ceil(srr.PAIR_FRAC * n - 1e-9) for n in (10, 11, 12)] == [7, 8, 8] and srr.RATIO == 0.98 and pr.MIN_VALID_R == 10)
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
