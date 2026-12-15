#!/usr/bin/env python3
"""Tests for s_rejoin.py on synthetic rows (stub_rows_rejoin.py): the parser, every VOID token firing on exactly its defect and not on a clean row, every absolute clause passing on a
clean S row and failing on a row built to violate just it, the B-row and rho 0.99 'reported' path, the void precedence, NOT SHOWN under the minimum, the stage / final labels, the
smoke and stops verbs, and the `row` CLI the battery calls. Run: python3 test_s_rejoin.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402
import stub_rows_rejoin as g  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


def run(stage, arm, defects=(), sha=None, want_sha=None, seed="101", rep="1", **kw):
    r = g.make_row(stage, arm, seed, defects, rep=int(rep), **kw)
    return s.analyse(stage, arm, seed, rep, r["rc"], r["drv"], r["cli"], r["srv"], r["blk"], sha, want_sha)


# ── the parser on real formats ──
r = g.make_row("o2", "SR1")
pc, ps = s.parse_log(r["cli"]), s.parse_log(r["srv"])
check("parse_log: [DIAG] fields (t, win len/cap, src, cum's second number, np, np_act) and [RJ] legs / refused; the server's own axis",
      len(pc["diag"]) > 400 and pc["diag"][0]["np"] == 2 and "cap" in pc["diag"][0] and pc["diag"][-1]["cum_b"] > 0 and pc["rj"] and pc["rj"][-1]["legs"][0]["deaths"] == 1 and "unread_dropped" in pc["rj"][-1]["legs"][0]
      and pc["rj"][-1]["refused"] == 0 and ps["diag"][0]["t"] > 37 and ps["rj"], (len(pc["diag"]), pc["rj"][-1:] if pc["rj"] else None))
real = "[DIAG] t=2.1s win=0/128 paused=0% good=0.0Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src=0sym/s cod=0sym/s cum=1/0/1 sidle=0ms/0/mx0ms cwnd=20 infl=0 np=2 np_act=2 rtt=50.0ms bdp100=521sym"
check("parse_log reads a [DIAG] line copied from a committed real log (docs/l1-raw)", s.parse_log(real)["diag"] == [{"t": 2.1, "len": 0, "cap": 128, "src": 0.0, "cum_b": 0, "cum_s": 1, "cum_a": 1, "np": 2, "np_act": 2}], s.parse_log(real))
rj_real = "[RJ] t=26.0s leg0=gen:0,deaths:1,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0 leg1=gen:0,deaths:0,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0 refused=0"
check("parse_log reads the engine's [RJ] format (quic.rs rejoin_readout)", s.parse_log(rj_real)["rj"][0]["legs"][0]["deaths"] == 1 and s.parse_log(rj_real)["rj"][0]["refused"] == 0)
two = "[DIAG] t=5.0s win=1/1 src=1sym/s cum=1/1/1 np=1 np_act=1\n[DIAG] t=0.2s win=1/1 src=1sym/s cum=1/9/1 np=1 np_act=1\n[DIAG] t=0.4s win=1/1 src=1sym/s cum=1/9/1 np=1 np_act=1\n"
# ADR-0091: a build whose hand-off gate is the only sender prints no RWM_HOFF_GATE token; the controller echo says gate 1.
_brs, _stock = g.BRS_LINE, g.STOCK_LINE
_g_new, _g_tok = "[GATES] RWM_STORE_PATH_POOL=2048 RWM_DIAG=1", "[GATES] RWM_STORE_PATH_POOL=2048 RWM_DIAG=1 RWM_HOFF_GATE=1"
check("parse_log: an absent RWM_HOFF_GATE token reads as 1 when the controller echo says burst-robust BBR and not quinn's; a printed token wins; no echo, no token",
      s.parse_log(_brs + "\n" + _g_new)["gates"]["RWM_HOFF_GATE"] == "1"
      and "RWM_HOFF_GATE" not in s.parse_log(_g_new)["gates"]
      and "RWM_HOFF_GATE" not in s.parse_log(_stock + "\n" + _g_new)["gates"]
      and s.parse_log(_brs + "\n" + _g_tok.replace("HOFF_GATE=1", "HOFF_GATE=0"))["gates"]["RWM_HOFF_GATE"] == "0")
check("parse_log keeps the LAST monotonic segment (a process that printed a warm-up axis and then the timed run's)", [d["t"] for d in s.parse_log(two)["diag"]] == [0.2, 0.4])

# ── clean rows: every stage and arm VALID; S rows PASS (scored) or REPORT (rho 0.99) ──
CLEAN = [("o2", "SR1", "PASS"), ("o2", "MR1", "PASS"), ("o2", "BR1", "REPORT"), ("o2s", "S", "PASS"), ("o2s", "M", "PASS"), ("o2s", "B", "REPORT"), ("o1s", "S-c2s", "PASS"), ("o1s", "S-s2c", "PASS"), ("o1s", "M-c2s", "PASS"), ("o1s", "M-s2c", "PASS"), ("o1s", "B-c2s", "REPORT"), ("o1s", "B-s2c", "REPORT"), ("o1v", "S", "PASS"), ("o1v", "M", "PASS"), ("o1v", "B", "REPORT")]
for stage, arm, want in CLEAN:
    row, tr = run(stage, arm)
    check(f"clean {stage} {arm}: VALID, {want}, no failed clause, no void token", row["status"] == "VALID" and row["verdict"] == want and not row["fails"], (row["status"], row["void_why"], row["verdict"], row["fails"], {k: v["detail"] for k, v in row["clauses"].items() if not v["ok"]}))
want_clauses = {("o2", "SR1"): {"return", "repair", "repair_rx", "bytes", "deaths", "leg1", "refused", "complete", "swap"}, ("o2", "MR1"): {"return", "repair", "repair_rx", "bytes", "deaths", "leg1", "refused", "complete", "swap"},
                ("o2s", "S"): {"dwell", "deaths", "leg1", "refused", "complete", "swap"},
                ("o1s", "S-c2s"): {"return", "deaths", "complete", "refused"}, ("o1s", "S-s2c"): {"return", "deaths", "complete", "refused", "swap"},
                ("o1v", "S"): {"return", "deaths", "complete", "refused", "swap"}}      # o1s is a single-leg cell: no leg 1 to leave untouched
for (stage, arm), want in want_clauses.items():
    row, _ = run(stage, arm)
    check(f"clean {stage} {arm}: exactly the clauses {sorted(want)} are evaluated (NO cap clause at any rho or stage: it is a reported reading, Amendment 2; repair / bytes at o2 only, dwell at o2s, complete on every stage)", set(row["clauses"]) == want, sorted(row["clauses"]))
row, tr = run("o2", "SR1")
check("S rows carry the [RJ] trace into the ledger (the lines where a counter changed, both ends)", any("side=c" in t for t in tr) and any("side=s" in t for t in tr) and all(t.startswith("RJTRACE SR1 s101 r1 ") for t in tr), tr[:2])
row, tr = run("o2", "BR1")
check("B rows have no trace and report the np_act witness only (no [RJ] death)", tr == [] and row["rep_vals"]["s"]["died"] is None and row["np_end"] == {"s": "s"}, (row["np_end"], row["rep_vals"]["s"]))

# ── every VOID token fires on exactly its defect ──
VOID_CASES = [
    ("VOID-SHA", "o2", "SR1", (), {"sha": "a" * 64, "want_sha": "b" * 64}),
    ("VOID-HARNESS", "o2", "SR1", ("rc127",), {}),
    ("VOID-HARNESS", "o1s", "B-c2s", ("rc127",), {}),
    ("VOID-HARNESS", "o2", "SR1", ("abort",), {}),
    ("VOID-HARNESS", "o2", "SR1", ("nostamps",), {}),
    ("VOID-HARNESS", "o2", "SR1", ("noserver",), {}),
    ("VOID-SHORT", "o2", "SR1", ("short",), {}),
    ("VOID-STALL", "o2", "SR1", ("stall",), {}),
    ("VOID-NO-OUTAGE", "o2", "SR1", ("nooutage_rc",), {}),
    ("VOID-NO-OUTAGE", "o2", "SR1", ("nodeath",), {}),
    ("VOID-NO-OUTAGE", "o2", "SR1", ("nonp",), {}),
    ("VOID-NO-OUTAGE", "o2", "BR1", ("nonp",), {}),
    ("VOID-NO-OUTAGE", "o2", "SR1", ("forced",), {}),
    ("VOID-SHORT", "o2s", "S", ("short",), {}),
    ("VOID-NO-OUTAGE", "o1s", "S-s2c", ("nodeath",), {}),
    ("VOID-NO-OUTAGE", "o1s", "B-c2s", ("nooutage_rc",), {}),
    ("VOID-NO-OUTAGE", "o1v", "S", ("nodeath",), {}),
    ("VOID-SHORT", "o1v", "S", ("short",), {}),
    ("VOID-STALL", "o1v", "B", ("stall",), {}),
    ("VOID-HARNESS", "o1v", "B", ("rc127",), {}),
    ("VOID-WITNESS", "o2", "SR1", ("nogates",), {}),
    ("VOID-MACHINE-ROW", "o2s", "B", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "o2", "SR1", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "o2", "SR1", ("srvgateleak",), {}),
    ("VOID-MACHINE-ROW", "o2", "SR1", ("ccleak",), {}),
    ("VOID-MACHINE-ROW", "o2", "MR1", ("gateleak",), {}),
    ("VOID-MACHINE-ROW", "o2", "MR1", ("ccleak",), {}),
    ("VOID-MACHINE-ROW", "o1s", "S-c2s", ("gateleak",), {}),
]
for tok, stage, arm, d, kw in VOID_CASES:
    row, tr = run(stage, arm, d, **kw)
    check(f"{tok} fires on {stage} {arm} {sorted(d) or 'sha mismatch'} (and no other token), the row verdict is VOID", row["status"] == tok and row["verdict"] == "VOID" and row["void_why"] and not row["clauses"], (row["status"], row["void_why"]))
check("every void token has a case above", {c[0] for c in VOID_CASES} == set(s.VOIDS), {c[0] for c in VOID_CASES})
# the void rules do not fire on the neighbouring clean rows
for stage, arm, _ in CLEAN:
    row, _ = run(stage, arm, sha="a" * 64, want_sha="a" * 64)
    check(f"{stage} {arm}: a clean row with its pinned sha is not void", row["status"] == "VALID")
# precedence: SHA > HARNESS > MACHINE-ROW > SHORT > STALL > NO-OUTAGE
check("precedence: a harness fault beats a machine void; a machine void beats a short row and a missing death", run("o2", "SR1", ("rc127", "gateleak"))[0]["status"] == "VOID-HARNESS"
      and run("o2", "SR1", ("short", "gateleak"))[0]["status"] == "VOID-MACHINE-ROW" and run("o2", "SR1", ("nodeath", "ccleak"))[0]["status"] == "VOID-MACHINE-ROW")
row, _ = run("o2", "SR1", ("gateleak",))
check("a gate echo of 0 on an S row (the client's) voids it, naming the end, the value and the expectation", row["status"] == "VOID-MACHINE-ROW" and "RWM_HOFF_GATE=0 at the client end on SR1 (want 1)" in row["void_why"], row["void_why"])
row, _ = run("o2", "SR1", ("ccleak",))
check("a controller echo of stock BBR on an S row voids it", row["status"] == "VOID-MACHINE-ROW" and "controller echo bbr at the client end on SR1 (want bbr_rs)" in row["void_why"], row["void_why"])
check("precedence: sha mismatch beats a driver failure", run("o2", "SR1", ("rc127",), sha="a" * 64, want_sha="b" * 64)[0]["status"] == "VOID-SHA")
check("precedence: a harness fault beats a short row", run("o2", "SR1", ("rc127", "short"))[0]["status"] == "VOID-HARNESS")
check("precedence: a short row (the client ended inside the blackout, the injector TERM'd) is VOID-SHORT, not NO-OUTAGE", run("o2", "SR1", ("short", "nodeath"))[0]["status"] == "VOID-SHORT")
check("precedence: a stall beats a missing death", run("o2", "SR1", ("stall", "nodeath"))[0]["status"] == "VOID-STALL")
row, _ = run("o2", "SR1", ("cap_other",))
check("the np_act witness at the OTHER end is accepted and noted (np_end), not a void", row["status"] == "VALID" and row["np_end"] == {"s": "c"}, (row["status"], row["void_why"], row.get("np_end")))

# ── every absolute clause fails on a row built to violate just it ──
CLAUSE_CASES = [
    ("o2", "SR1", ("noback",), {"return", "swap"}, "the leg never comes back (no swap either)"),
    ("o2", "SR1", ("lateback",), {"return"}, "back 4.8 s after the restore, past the 2.5 s bound"),
    ("o2", "SR1", ("norepair",), {"repair"}, "coded symbols flat between the client's death + 2 s and restore - 2 s"),
    ("o2", "SR1", ("bytes",), {"bytes"}, "client rejoin bytes 65x"),
    ("o2", "SR1", ("refused",), {"refused"}, "refused=1"),
    ("o2s", "S", ("dwellshort",), {"dwell"}, "server dwell 0.5 s, below H - 2 ticks"),
    ("o2s", "S", ("dwelllong",), {"dwell"}, "server dwell 14 s, above H + 3 ticks + 2 RTT"),
    ("o2s", "S", ("refused",), {"refused"}, "refused=1"),
    ("o1s", "S-c2s", ("noback",), {"return"}, "the leg never comes back"),
    ("o1s", "S-s2c", ("lateback",), {"return"}, "late"),
    ("o1s", "S-c2s", ("dnf",), {"complete"}, "the transfer did not complete"),
    ("o1v", "S", ("noback",), {"return", "swap"}, "o1v: neither end's leg comes back (no swap either)"),
    ("o1v", "S", ("lateback",), {"return"}, "o1v: back 4.8 / 5.0 s after the restore"),
    ("o1v", "S", ("death2",), {"deaths"}, "o1v: a second death at each end"),
    ("o1v", "S", ("refused",), {"refused"}, "o1v: refused=1"),
    ("o1v", "S", ("dnf",), {"complete"}, "o1v: the transfer did not complete"),
    ("o1v", "S", ("died",), {"complete"}, "o1v: the session dies 6 s after the restore: REFUTED, not void"),
    ("o1v", "S", ("diedin",), {"complete", "return", "swap"}, "o1v: the session dies INSIDE the blackout (TERM-forced restore): REFUTED, never void"),
    ("o2", "SR1", ("dnf",), {"complete"}, "a DNF summary on o2 fails complete too"),
    ("o2", "SR1", ("died",), {"complete"}, "the session dies 6 s after the restore (rc 1, no summary): REFUTED, not void"),
    ("o2s", "S", ("died",), {"complete"}, "same on o2s"),
    ("o1s", "S-s2c", ("died",), {"complete"}, "same on o1s"),
    ("o2", "SR1", ("rcfail",), {"complete"}, "rc 1 with a summary line: the transfer did not complete"),
    ("o2", "SR1", ("nosummary",), {"complete"}, "no summary line: the transfer did not complete"),
    ("o2", "SR1", ("died", "noback"), {"complete", "return", "swap"}, "died and the leg never came back: return false as well"),
]
for stage, arm, d, want, why in CLAUSE_CASES:
    row, tr = run(stage, arm, d)
    check(f"{stage} {arm} {list(d)}: VALID, REFUTED, failing exactly {sorted(want)} ({why})", row["status"] == "VALID" and row["verdict"] == "REFUTED" and set(row["fails"]) == want, (row["status"], row["void_why"], row["fails"], {k: v["detail"] for k, v in row["clauses"].items() if not v["ok"]}))
    check(f"... and the failing clause's detail names its numbers; the row has its [RJ] trace for the report", all(row["clauses"][k]["detail"] for k in want) and len(tr) > 0)
# the reported paths: the same violation is REPORTED, never REFUTED
for stage, arm, d in (("o2", "BR1", ("noback",)), ("o2s", "B", ("noback",)), ("o1s", "B-s2c", ("lateback",))):
    row, _ = run(stage, arm, d)
    check(f"{stage} {arm} {list(d)}: VALID and REPORT (B rows are never scored); the clause result is still listed", row["status"] == "VALID" and row["verdict"] == "REPORT", (row["verdict"], row["fails"]))
# a session that dies after the blackout: S REFUTED (never void), B reported only (VALID, so the rehearsal smoke reads the stamps / np witness alone)
for stage, arm in (("o2", "BR1"), ("o2s", "B"), ("o1s", "B-c2s"), ("o1v", "B")):
    row, _ = run(stage, arm, ("died",))
    check(f"{stage} {arm} died after the blackout: VALID and REPORT, completed=False, np witness read (not void; at O1s c2s unwitnessed)", row["status"] == "VALID" and row["verdict"] == "REPORT" and row["completed"] is False and (row["np_end"] or row["unwitnessed"]) and row["rj_lines"] == {"c": 0, "s": 0}, (row["status"], row["void_why"]))
row, _ = run("o2", "SR1", ("died",))
check("a died S row names the death in the complete clause and still carries its [RJ] trace", "did not complete" in row["clauses"]["complete"]["detail"] and "rc 1" in row["clauses"]["complete"]["detail"] and row["rj_lines"]["c"] > 0)
row, _ = run("o2", "SR1", ("died", "forced"))
check("a TERM-forced restore on a row that did not complete is the session dying inside the blackout: VALID, REFUTED via complete", row["status"] == "VALID" and row["verdict"] == "REFUTED" and "complete" in row["fails"] and row["died_in_blackout"] is True and "inside the blackout" in row["clauses"]["complete"]["detail"], (row["status"], row["void_why"], row["fails"]))
check("a TERM-forced restore on a row that completed is still VOID-NO-OUTAGE", run("o2", "SR1", ("forced",))[0]["status"] == "VOID-NO-OUTAGE")
check("a died row before the death verdict (no [RJ] death inside onset + H + 2 ticks) is VOID-NO-OUTAGE, not a refutation", run("o2", "SR1", ("died", "nodeath"))[0]["status"] == "VOID-NO-OUTAGE")
row, _ = run("o2", "SR1", ("short",))
check("an S row that ENDS EARLY WITH a summary is VOID-SHORT (the return cannot be read)", row["status"] == "VOID-SHORT")
row, _ = run("o2", "MR1", ("caplow",))
check("the cap is a reported reading at rho 0.99 as at rho 1 (no clause, the ratio is reported)", "cap" not in row["clauses"] and row["rep_vals"]["cap"]["ratio"] is not None and row["rep_vals"]["cap"]["ratio"] < 0.95, (row["clauses"].keys(), row["rep_vals"].get("cap")))
row, _ = run("o2", "SR1", ("caplow",))
check("Amendment 2: a scored SR1 row whose cap stays at 500 of 800 after the return (ratio 0.625 < 0.95) is VALID and PASS, no clause named cap, nothing UNKNOWN: the cap is REPORTED, never scored",
      row["status"] == "VALID" and row["verdict"] == "PASS" and not row["fails"] and not row["unknown"] and "cap" not in row["clauses"] and row["rep_vals"]["cap"]["ratio"] == 0.625, (row["verdict"], row["fails"], row["rep_vals"]["cap"]))
check("... and the REJOINROW line prints it as `cap=0.625 (reported)`", "cap=0.625 (reported)" in s._fmt(row), s._fmt(row))

row, _ = run("o1s", "S-c2s")
check("an end that never saw the leg die is not asked (o1s c2s: the client keeps its leg, only the server is asked)", row["rep_vals"]["c"]["died"] is None and row["rep_vals"]["s"]["died"] is not None and row["verdict"] == "PASS")

# ── stage labels: HOLDS / REFUTED / NOT SHOWN ──


def ledger(rows_spec):
    lines = ["=== LOOP-DIAG BATTERY tag=ld smoke=0"]
    n = 0
    for stage, arm, d in rows_spec:
        n += 1
        row, tr = run(stage, arm, d, seed=str(100 + n), rep=str(n))
        lines.append(f"=== rep={n} seed={100 + n} cell={row['cell']} arm={arm} attempt=1")
        lines.append("RJROW " + json.dumps(row, sort_keys=True))
        lines += tr
    lines.append("LD-BATTERY-DONE tag=ld blocks=1")
    return "\n".join(lines) + "\n"


def score_raw(plan, text):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(text)
    buf = io.StringIO()
    s.score(plan, fh.name, buf)
    os.unlink(fh.name)
    return buf.getvalue()


def score_text(plan, text):
    """The score text in the S-LABEL VIEW the older checks read: `REJOINSTAGE stage=<s> arm=S <label>` is shown as `REJOINSTAGE stage=<s> <label>` and the M label line is dropped (score_raw keeps both)."""
    import re as _re
    out = []
    for ln in score_raw(plan, text).splitlines():
        m = _re.match(r"REJOINSTAGE stage=(\S+) arm=(\S+) (.*)$", ln)
        if m:
            if m.group(2) == "S":
                out.append(f"REJOINSTAGE stage={m.group(1)} {m.group(3)}")
            continue
        out.append(ln)
    return "\n".join(out) + "\n"


ok_o2 = [("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 6 + [("o2", "BR1", ())] * 6
t = score_text("rjO2", ledger(ok_o2))
check("o2 with 12 clean S rho 1 rows: REJOINSTAGE HOLDS; the tokens REJOINREPORT / REJOINROW / REJOINVOIDS are printed", "REJOINSTAGE stage=o2 HOLDS" in t and "REJOINREPORT stage=o2 arm=SR1" in t and "REJOINROW" in t and "REJOINVOIDS stage=o2" in t, t[-400:])
t = score_text("rjO2", ledger(ok_o2[:11] + [("o2", "SR1", ("lateback",))] + ok_o2[12:]))      # indices 0-11 are the SR1 rows
check("one valid S row violating a bound: REFUTED, with the row's [RJ] trace (REJOINTRACE + RJTRACE lines) in the report", "REJOINSTAGE stage=o2 REFUTED" in t and "REJOINTRACE stage=o2 arm=SR1" in t and "RJTRACE SR1" in t and "fails=return" in t, t[-600:])
t = score_text("rjO2", ledger(ok_o2[:9] + [("o2", "SR1", ("nodeath",))] * 3 + ok_o2[12:]))
check("3 void S rows leave 9 valid of 12 (minimum 10): NOT SHOWN, never HOLDS, and the voids are counted by token", "REJOINSTAGE stage=o2 NOT SHOWN" in t and "VOID-NO-OUTAGE=3" in t and "REJOINVOID stage=o2 arm=SR1" in t, t[-500:])
t = score_text("rjO2", ledger(ok_o2[:9] + [("o2", "SR1", ("nodeath",))] * 3 + [("o2", "SR1", ("lateback",))] + ok_o2[13:]))
t = score_text("rjO2", ledger([("o2", "SR1", ("died",))] + [("o2", "SR1", ())] * 6 + [("o2", "BR1", ("died",))] * 2))
check("a stage whose S row died after the blackout reads REFUTED (the complete clause, with its trace), no void, the B row that died is reported only", "REJOINSTAGE stage=o2 REFUTED" in t and "fails=complete" in t and "VOID-HARNESS=0" in t and "VOID-SHORT=0" in t, t[-400:])
check("a REFUTED row beats the shortfall (the 4.4 order: REFUTED, then NOT SHOWN, then HOLDS)", "REJOINSTAGE stage=o2 REFUTED" in t, t[-300:])
t = score_text("rjO2", ledger(ok_o2).replace("LD-BATTERY-DONE", "LD-BATTERY-TRUNCATED at LD_HARD 0\nLD-BATTERY-DONE"))
check("a battery cut at LD_HARD: a would-be HOLDS reads NOT SHOWN (TRUNCATED)", "REJOINSTAGE stage=o2 NOT SHOWN -- TRUNCATED" in t, t[-200:])
t = score_text("rjO2s", ledger([("o2s", "S", ())] * 6 + [("o2s", "B", ())] * 6))
check("o2s: 6 clean S rows HOLDS", "REJOINSTAGE stage=o2s HOLDS" in t)
t = score_text("rjO2s", ledger([("o2s", "S", ())] * 4 + [("o2s", "S", ("short",))] * 2 + [("o2s", "B", ())] * 6))
check("o2s: 4 valid S rows of 6 (minimum 5): NOT SHOWN, VOID-SHORT=2", "REJOINSTAGE stage=o2s NOT SHOWN" in t and "VOID-SHORT=2" in t)
t = score_text("rjO1s", ledger([("o1s", "S-c2s", ())] * 6 + [("o1s", "S-s2c", ())] * 6 + [("o1s", "B-c2s", ())] * 3 + [("o1s", "B-s2c", ())] * 3))
check("o1s: 6 + 6 clean S rows (two directions) HOLDS", "REJOINSTAGE stage=o1s HOLDS" in t)
t = score_text("rjO1s", ledger([("o1s", "S-c2s", ())] * 6 + [("o1s", "S-s2c", ())] * 4 + [("o1s", "S-s2c", ("stall",))] * 2 + [("o1s", "B-c2s", ())] * 3))
check("o1s: the minimum is per direction (s2c 4 valid of 6): NOT SHOWN", "REJOINSTAGE stage=o1s NOT SHOWN" in t and "VOID-STALL=2" in t)
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "BR1", ("noback",))] * 6))
check("B rows are only reported: a B row that never returns does not change the label (HOLDS)", "REJOINSTAGE stage=o2 HOLDS" in t and "arm=BR1" in t)

# ── final ──
d = tempfile.mkdtemp()
paths = []
for st, lab in (("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS")):
    p = os.path.join(d, st + ".txt")
    open(p, "w").write(f"REJOINSTAGE stage={st} arm=M {lab}\nREJOINSTAGE stage={st} arm=S {lab}\n")
    paths.append(p)


def final_of(labels):
    ps = []
    for st, lab in labels:
        p = os.path.join(d, "f" + st + ".txt")
        open(p, "w").write(f"REJOINSTAGE stage={st} {lab}\n" if st in ("t", "r") else f"REJOINSTAGE stage={st} arm=M {lab}\nREJOINSTAGE stage={st} arm=S {lab}\n")      # the two labels of an outage stage (M: the rejoin decision, S: T-send's reading), equal here
        ps.append(p)
    buf = io.StringIO()
    s.final(ps, buf)
    return buf.getvalue()


check("final: all HOLDS -> HOLDS (the five rejoin stages t o2 o2s o1s o1v; stage R is the T-send claim, not a REJOINFINAL stage)", final_of([("t", "HOLDS"), ("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS"), ("o1v", "HOLDS")]).startswith("REJOINFINAL HOLDS t=HOLDS o2=HOLDS o2s=HOLDS o1s=HOLDS o1v=HOLDS")
      and final_of([("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS")]).startswith("REJOINFINAL NOT SHOWN") and "o1v=UNREAD" in final_of([("t", "HOLDS"), ("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS")])
      and final_of([("t", "HOLDS"), ("r", "REFUTED"), ("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS"), ("o1v", "HOLDS")]).startswith("REJOINFINAL HOLDS"))
check("final: one REFUTED -> REFUTED", final_of([("o2", "HOLDS"), ("o2s", "REFUTED"), ("o1s", "NOT SHOWN")]).startswith("REJOINFINAL REFUTED"))
check("final: no REFUTED, one NOT SHOWN -> NOT SHOWN", final_of([("o2", "HOLDS"), ("o2s", "NOT SHOWN"), ("o1s", "HOLDS")]).startswith("REJOINFINAL NOT SHOWN"))
check("final: a stage that was never scored (cut, ABORT-BUDGET) -> NOT SHOWN, listed UNREAD", "NOT SHOWN" in final_of([("o2", "HOLDS"), ("o2s", "HOLDS")]) and "o1s=UNREAD" in final_of([("o2", "HOLDS"), ("o2s", "HOLDS")]))

check("final: a stage whose score file does not exist (never started, ABORT-BUDGET) reads UNREAD and the session NOT SHOWN, no crash",
      (lambda b: (s.final([os.path.join(d, "o2.txt"), os.path.join(d, "nonexistent.txt")], b), b.getvalue())[1])(io.StringIO()).startswith("REJOINFINAL NOT SHOWN"))

# ── smoke ──
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ()), ("o2", "MR1", ()), ("o2", "BR1", ())]))
check("smoke o2: S rho 1 / S rho 0.99 / B rho 1 / S gate on, each VALID, [RJ] on the S rows and none on the B row: SMOKE-PASS", s.smoke("rjO2", fh.name, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
for tag, rows, want in (("a void smoke row", [("o2", "SR1", ()), ("o2", "MR1", ("nodeath",)), ("o2", "BR1", ())], "VOID-NO-OUTAGE"),
                        ("a missing arm", [("o2", "SR1", ()), ("o2", "BR1", ())], "MR1: no row"),
                        ("B printing [RJ] (not main's build)", [("o2", "SR1", ()), ("o2", "MR1", ()), ("o2", "BR1", ("bpr",))], "B printed [RJ]")):
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger(rows))
    check(f"smoke: {tag} -> SMOKE-FAIL naming it", s.smoke("rjO2", fh.name, buf) == 1 and "SMOKE-FAIL" in buf.getvalue() and want in buf.getvalue(), buf.getvalue())
row_s, _ = run("o2", "SR1")
row_s["rj_lines"] = {"c": 0, "s": 0}
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write("RJROW " + json.dumps(row_s) + "\n" + "\n".join("RJROW " + json.dumps(run("o2", a)[0]) for a in ("MR1", "BR1")) + "\n")
buf = io.StringIO()
check("smoke: an S row with no [RJ] line at the end the direction names (the candidate's readout did not execute) -> SMOKE-FAIL", s.smoke("rjO2", fh.name, buf) == 1 and "no [RJ] line" in buf.getvalue(), buf.getvalue())

# ── stops ──
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ("nodeath",))]).replace("LD-BATTERY-DONE tag=ld blocks=1\n", "ABORT-RC o2-SR1 s101 rep=1 rc=1\n"))
s.stops("rjO2", fh.name, buf)
check("stops: names the ABORT-RC marker, the missing LD-BATTERY-DONE and a slot without a valid row", "ABORT-RC=1" in buf.getvalue() and "no-LD-BATTERY-DONE" in buf.getvalue() and "slots-without-a-valid-row" in buf.getvalue(), buf.getvalue())

# ── the CLI the battery calls: row <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha> ──
td = tempfile.mkdtemp()
rr = g.make_row("o2", "SR1", "101")
for n, k in (("drv", "drv"), ("cli", "cli"), ("srv", "srv"), ("blk", "blk")):
    open(os.path.join(td, n + ".txt"), "w").write(rr[k])
env = dict(os.environ, LD_PLAN="rjO2", LD_BLK=os.path.join(td, "blk.txt"), LD_SHA_S="d" * 64)
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c8-100", "SR1", "101", "1", "0", "130", os.path.join(td, "drv.txt"), os.path.join(td, "cli.txt"), os.path.join(td, "srv.txt"), "0", "d" * 64],
                    env=env, capture_output=True, text=True)
first = cp.stdout.splitlines()[0] if cp.stdout else ""
js = json.loads(first[6:]) if first.startswith("RJROW ") else {}
check("CLI row: prints one `RJROW <json>` (VALID, PASS, the arm's seat sha checked from LD_SHA_S) followed by its RJTRACE lines", cp.returncode == 0 and js.get("status") == "VALID" and js.get("verdict") == "PASS" and any(x.startswith("RJTRACE") for x in cp.stdout.splitlines()), cp.stderr[-300:] + cp.stdout[:200])
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c8-100", "SR1", "101", "1", "0", "130", os.path.join(td, "drv.txt"), os.path.join(td, "cli.txt"), os.path.join(td, "srv.txt"), "0", "e" * 64],
                    env=env, capture_output=True, text=True)
check("CLI row: a binary whose sha is not LD_SHA_S is VOID-SHA", json.loads(cp.stdout.splitlines()[0][6:])["status"] == "VOID-SHA")
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "row", "c8-100", "SR1", "101", "1", "0", "130", os.path.join(td, "nodrv"), os.path.join(td, "nocli"), os.path.join(td, "nosrv"), "0", "d" * 64],
                    env=dict(env, LD_BLK=os.path.join(td, "noblk")), capture_output=True, text=True)
check("CLI row: missing log files never crash the parser (VOID-HARNESS)", cp.returncode == 0 and json.loads(cp.stdout.splitlines()[0][6:])["status"] == "VOID-HARNESS", cp.stderr[-300:])

# ═══ harness v2 (review of the registration): rho 0.99 reported only, the receiver-side repair witness, the cap readings (reported only, Amendment 2), deaths / leg 1, an early crash, the verdict names, [GATES], the exact null, the gate arm ═══
import itertools

# ── 1. rho 0.99 is REPORTED only: no scored clause, no B arm at rho 0.99, one table says which arms score ──
check("scored arms are one table (plan_rejoin.SCORED_ARMS): per outage stage the S and the M arms (M: the rejoin decision, S: T-send's outage reading), S at stage R; B arms are reported",
      pr.SCORED_ARMS == {"r": ("S",), "o2": ("SR1", "MR1"), "o2s": ("S", "M"), "o1s": ("S-c2s", "S-s2c", "M-c2s", "M-s2c"), "o1v": ("S", "M")} and [pr.arm_scored("o2", a) for a in pr.STAGE_ARMS["o2"]] == [True, True, False])
check("no B arm is ever scored; rho is 1 on every arm; each seat's scored arms are what its label is computed over", all(not pr.arm_scored(st, a) for st in pr.STAGES for a in pr.STAGE_ARMS[st] if pr.arm_seat(a) == "B") and all(pr.arm_rho(a) == "1" for st in pr.STAGES for a in pr.STAGE_ARMS[st]) and pr.scored_arms("o1s", "M") == ("M-c2s", "M-s2c"))
row, _ = run("o2", "MR1", ("lateback", "norepair", "caplow", "death2", "leg1death", "norx"))
check("an MR1 row violating every clause is REFUTED (M is scored), its clauses are listed with their numbers", row["verdict"] == "REFUTED" and row["scored"] is True and len(row["fails"]) >= 5 and not row["unknown"], (row["verdict"], row["fails"]))
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ("lateback", "norepair", "death2", "leg1death"))] * 6 + [("o2", "BR1", ())] * 6))
check("a stage whose MR1 rows all violate clauses: `arm=M` REFUTED (the rejoin decision) while `arm=S` still HOLDS (the labels are per seat); the REJOINREPORT line of MR1 says scored=1 and counts the refutations",
      "REJOINSTAGE stage=o2 arm=M REFUTED" in score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ("lateback", "norepair", "death2", "leg1death"))] * 6 + [("o2", "BR1", ())] * 6)) and "REJOINSTAGE stage=o2 HOLDS" in t and "arm=MR1 rho=1 scored=1" in t, t[-300:])

# ── 2. the receiver-side repair witness (measurement-discipline rule 6) ──
row, _ = run("o2", "SR1")
rx = row["rep_vals"]["rx"]
check("clean o2: repair_rx is ok and reads the receiver's [RFA] over the window: repair symbols arrived and fill_coded rose at the server (the c2s receiver)", row["clauses"]["repair_rx"]["ok"] is True and rx["end"] == "s" and rx["rep_n"] > 0 and rx["fill_coded"] > 0, rx)
row, _ = run("o2", "SR1", ("norx",))
check("norx: the sender's coded symbols rise (repair ok) while nothing arrives at the receiver: repair_rx FAILS, the row is REFUTED through exactly that clause (repair was emitted, not delivered)",
      row["clauses"]["repair"]["ok"] is True and row["clauses"]["repair_rx"]["ok"] is False and row["fails"] == ["repair_rx"] and row["verdict"] == "REFUTED", (row["fails"], row["clauses"]["repair_rx"]))
row, _ = run("o2", "SR1", ("nofa",))
check("nofa: no [RFA] at the receiver -> repair_rx is UNKNOWN (witness not live), the row is UNKNOWN, neither PASS nor REFUTED", row["clauses"]["repair_rx"]["ok"] is None and row["unknown"] == ["repair_rx"] and row["verdict"] == "UNKNOWN" and not row["fails"], (row["verdict"], row["unknown"]))
pt = s.parse_log(g.make_row("o2", "SR1")["srv"])
check("parse_log: [RFA] counters carry the t of the [DIAG] line printed before them (the line has no clock)", pt["rfa"] and all(x["t"] > 37 for x in pt["rfa"]) and pt["rfa"][-1]["rep_n"] > pt["rfa"][0]["rep_n"] and "fill_coded" in pt["rfa"][0])
real_rfa = "[DIAG] t=3.0s win=1/9 src=1sym/s cum=1/1/1 np=2 np_act=2\n[RFA] gen=1 fires=3 false=0 false_frac=0.0000 fill_coded=7 fill_src=1 dup_src=0 preempt_src=0 src_n=100 rep_n=33 nu_recv=0.0 fa_class=0.01 rep_redundant=0 late_after_aban=0\n"
check("parse_log reads an [RFA] line in the engine's format (report.rs rfa_report_line)", s.parse_log(real_rfa)["rfa"] == [{"rep_n": 33, "fill_coded": 7, "src_n": 100, "t": 3.0}], s.parse_log(real_rfa)["rfa"])

# ── 3. the cap readings (Amendment 2): reported, never a clause, never a verdict input ──
row, _ = run("o2", "SR1", ("capfixed",))
check("capfixed (the cap never moves): no cap clause, the row is VALID and PASS, the reading says the cap never fell below 0.95 x the median (a pinned cap), cap_min reported", "cap" not in row["clauses"] and row["verdict"] == "PASS" and row["rep_vals"]["cap"]["min_ratio"] >= 0.95 and "pinned" in row["rep_vals"]["cap"]["why"], row["rep_vals"]["cap"])
row, _ = run("o2", "SR1")
cr = row["rep_vals"]["cap"]
check("clean o2: the cap reading carries the ratio 1.0 and the minimum 0.5 of the median during the outage (reported)", cr["ratio"] == 1.0 and cr["min_ratio"] == 0.5 and "minimum 400" in cr["why"], cr)
check("clean o2: the structural identity holds on every line of every phase (live, dead, post) and the outage leg's estimate is back within 4 s of the return",
      all(cr["struct"][k][0] == cr["struct"][k][1] > 0 for k in ("live", "dead", "post")) and cr["est"]["yes"] is True and 0.0 <= cr["est"]["delay"] <= 4.0, cr)
check("the REJOINROW line prints cap=<ratio> (reported), cap_min, cap_struct[live= dead= post= ok/checked] and est_return[yes <delay> s]", all(x in s._fmt(row) for x in ("cap=1.0 (reported)", "cap_min=0.5", "cap_struct[live=", " dead=", " post=", "est_return[yes ")), s._fmt(row))
row, _ = run("o2", "SR1", ("capbreak",))
cr = row["rep_vals"]["cap"]
check("capbreak: the structural identity misses on the post-return lines (reported as ok < checked), the live and dead phases still hold, and the row is still VALID and PASS", cr["struct"]["post"][0] < cr["struct"]["post"][1] and cr["struct"]["live"][0] == cr["struct"]["live"][1]
      and cr["struct"]["dead"][0] == cr["struct"]["dead"][1] and row["verdict"] == "PASS", cr["struct"])
for defect, want_yes in (("estlate", False), ("noest", False)):
    row, _ = run("o2", "SR1", (defect,))
    e = row["rep_vals"]["cap"]["est"]
    check(f"{defect}: the outage leg's est=Y is {'6 s after the return, past 4 s' if defect == 'estlate' else 'never back'}: est_return reads no, reported only, the row still PASSes", e["yes"] is False and (e["delay"] is None) == (defect == "noest") and row["verdict"] == "PASS" and "est_return[no" in s._fmt(row), (e, s._fmt(row)[-80:]))
nodiag_terms = "\n".join(ln.split(" p0:infl=")[0] for ln in g.make_row("o2", "SR1")["cli"].splitlines())
rr = s.analyse("o2", "SR1", "101", "1", 0, "", nodiag_terms, g.make_row("o2", "SR1")["srv"], g.make_row("o2", "SR1")["blk"], None, None)[0]
check("a client log with no per-leg terms: the structural and est readings are UNREAD (empty / None), nothing else changes, the verdict is untouched", rr["rep_vals"]["cap"]["est"] is None and all(v == [0, 0] for v in rr["rep_vals"]["cap"]["struct"].values()) and "est_return[UNREAD]" in s._fmt(rr) and rr["verdict"] == "PASS", (rr["rep_vals"]["cap"], rr["verdict"]))
t = score_text("rjO2", ledger([("o2", "SR1", ("capfixed",))] * 12))
check("a stage whose scored rows all hold a pinned cap HOLDS (the cap is not read by the verdict): no GUARD-BLIND, no cap clause named", "REJOINSTAGE stage=o2 HOLDS" in t and "clause cap" not in t and "cap=" in t, t[-400:])
t = score_text("rjO2", ledger([("o2", "SR1", ("caplow",))] * 12))
check("a stage whose scored rows all read the cap at 0.625 after the return HOLDS too, and each REJOINROW prints cap=0.625 (reported)", "REJOINSTAGE stage=o2 HOLDS" in t and t.count("cap=0.625 (reported)") == 12, t[-400:])
t = score_text("rjO2", ledger([("o2", "SR1", ("nofa",))] * 12))
check("a stage whose receiver witness is never live reads GUARD-BLIND naming repair_rx", "REJOINSTAGE stage=o2 GUARD-BLIND" in t and "clause repair_rx" in t, t[-300:])
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 11 + [("o2", "SR1", ("nofa",))]))
check("one UNKNOWN row among 11 live ones (live >= the minimum 10): the stage still HOLDS; the row is listed UNKNOWN in its REJOINREPORT count", "REJOINSTAGE stage=o2 HOLDS" in t and "unknown=1" in t, t[-300:])
t = score_text("rjO2", ledger([("o2", "SR1", ("nofa",)), ("o2", "SR1", ("lateback",))] * 6))
check("REFUTED outranks GUARD-BLIND", "REJOINSTAGE stage=o2 REFUTED" in t, t[-200:])

# ── 4. deaths == 1 and leg 1 untouched ──
row, _ = run("o2", "SR1")
check("clean: deaths ok (1 at each end that saw the leg die) and leg1 ok", row["clauses"]["deaths"]["ok"] is True and row["clauses"]["leg1"]["ok"] is True and "c 1, s 1" in row["clauses"]["deaths"]["detail"], row["clauses"]["deaths"])
for stage, arm, dd2, want in (("o2", "SR1", ("death2",), {"deaths"}), ("o2", "SR1", ("leg1death",), {"leg1"}), ("o2s", "S", ("death2",), {"deaths"}), ("o2s", "S", ("leg1death",), {"leg1"}), ("o1s", "S-c2s", ("death2",), {"deaths"}), ("o1s", "S-s2c", ("death2",), {"deaths"})):
    row, _ = run(stage, arm, dd2)
    check(f"{stage} {arm} {list(dd2)}: a finding, not a void: VALID, REFUTED through exactly {sorted(want)}", row["status"] == "VALID" and row["verdict"] == "REFUTED" and set(row["fails"]) == want, (row["status"], row["fails"], {k: v["detail"] for k, v in row["clauses"].items() if v["ok"] is not True}))
row, _ = run("o2", "SR1", ("leg1death",))
check("the leg1 detail names the leg and the death / generation change", "death on leg 1" in row["clauses"]["leg1"]["detail"], row["clauses"]["leg1"]["detail"])
check("o1s (one leg) has no leg1 clause; B rows have no deaths clause", "leg1" not in run("o1s", "S-c2s")[0]["clauses"] and "deaths" not in run("o2", "BR1")[0]["clauses"])

# ── 5. a session that crashes before the death verdict window ──
for dd, when in (("early", "before the onset (15 s)"), ("early2", "after the onset, before onset + H + 2 ticks (28 s)")):
    row, tr = run("o2", "SR1", (dd,))
    check(f"S crash {when}: NOT VOID-NO-OUTAGE; VALID and REFUTED through `complete` (the engine ended the session), no other clause read", row["status"] == "VALID" and row["verdict"] == "REFUTED" and row["fails"] == ["complete"] and row["early_end"] is True and set(row["clauses"]) == {"complete"}
          and "ended the session" in row["clauses"]["complete"]["detail"], (row["status"], row["void_why"], row["fails"]))
    for stage, arm in (("o2", "BR1"), ("o2s", "B"), ("o1s", "B-s2c")):
        row, _ = run(stage, arm, (dd,))
        check(f"{stage} {arm} crash {when}: VALID, REPORT (a B row is reported: no clauses)", row["status"] == "VALID" and row["verdict"] == "REPORT" and row["early_end"] is True and row["completed"] is False and not row["clauses"], (row["status"], row["void_why"], row["fails"]))
check("an early crash with an injector that aborted on its own stays VOID-HARNESS, and with rc 127 too (the crash must be harness-valid)", run("o2", "SR1", ("early", "abort"))[0]["status"] == "VOID-HARNESS" and run("o2", "SR1", ("early", "rc127"))[0]["status"] == "VOID-HARNESS")
check("an early crash with no [GATES] line is VOID-WITNESS (the witness rule precedes the crash reading)", run("o2", "SR1", ("early", "nogates"))[0]["status"] == "VOID-WITNESS")
check("a crash AFTER the death window with no death seen is still VOID-NO-OUTAGE (the engine outlived the window: the outage did not reach it)", run("o2", "SR1", ("died", "nodeath"))[0]["status"] == "VOID-NO-OUTAGE")
t = score_text("rjO2", ledger([("o2", "SR1", ("early",))] + [("o2", "SR1", ())] * 11))
check("a stage with one early S crash reads REFUTED (complete), the row is not replaced as a void", "REJOINSTAGE stage=o2 REFUTED" in t and "fails=complete" in t and "VOID-NO-OUTAGE=0" in t, t[-300:])

# ── 6. verdict names: GUARD-BLIND, the final aggregator, ABORT-SCORE, ABORT-RJSEAM ──
t = score_text("rjO2", ledger([("o2", "SR1", ("nodeath",))] * 12))
check("GUARD-BLIND: every scored row VOID-NO-OUTAGE (the named leg never died): the stage reads GUARD-BLIND, not NOT SHOWN", "REJOINSTAGE stage=o2 GUARD-BLIND" in t and "the named leg never died on 12" in t, t[-300:])
check("a stage with some valid rows and some no-death voids stays NOT SHOWN (the leg died where it was read)", "REJOINSTAGE stage=o2 NOT SHOWN" in score_text("rjO2", ledger([("o2", "SR1", ())] * 9 + [("o2", "SR1", ("nodeath",))] * 3)))
check("final: GUARD-BLIND outranks NOT SHOWN and HOLDS, REFUTED outranks it", final_of([("o2", "HOLDS"), ("o2s", "GUARD-BLIND"), ("o1s", "NOT SHOWN")]).startswith("REJOINFINAL GUARD-BLIND") and final_of([("o2", "GUARD-BLIND"), ("o2s", "REFUTED"), ("o1s", "HOLDS")]).startswith("REJOINFINAL REFUTED"))
check("final: a label the aggregator does not know is UNKNOWN, never HOLDS (ABORT-REHEARSAL-RJ, a made-up name)", final_of([("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "ABORT-REHEARSAL-RJ")]).startswith("REJOINFINAL UNKNOWN") and final_of([("o2", "HOLDS"), ("o2s", "FROBNICATED"), ("o1s", "HOLDS")]).replace("t=UNREAD ", "").startswith("REJOINFINAL UNKNOWN o2=HOLDS o2s=FROBNICATED"))
check("final: REFUTED outranks UNKNOWN", final_of([("o2", "REFUTED"), ("o2s", "FROBNICATED"), ("o1s", "HOLDS")]).startswith("REJOINFINAL REFUTED"))
pa = os.path.join(d, "abortscore.txt")
open(pa, "w").write("ABORT-SCORE stage=o2s plan=rjO2s KeyError: 'x'\n")
buf = io.StringIO()
s.final([paths[0], pa, paths[2]], buf)
check("final: a score file holding ABORT-SCORE reads that stage as ABORT-SCORE and the session UNKNOWN (never HOLDS)", buf.getvalue().startswith("REJOINFINAL UNKNOWN") and "o2s=ABORT-SCORE" in buf.getvalue(), buf.getvalue())
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "score", "rjO2", os.path.join(td, "no-such-ledger.log")], capture_output=True, text=True)
check("the score verb: a scorer fault (unreadable ledger) prints ABORT-SCORE and exits 4, never a label", cp.returncode == 4 and cp.stdout.startswith("ABORT-SCORE stage=o2 plan=rjO2 "), (cp.returncode, cp.stdout, cp.stderr[-200:]))
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ("nooutage_rc",)), ("o2", "MR1", ()), ("o2", "BR1", ())]))
check("smoke: a smoke row whose blackout stamps are wrong (the seam did not execute) prints ABORT-RJSEAM beside SMOKE-FAIL", s.smoke("rjO2", fh.name, buf) == 1 and buf.getvalue().startswith("ABORT-RJSEAM ") and "SMOKE-FAIL" in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ("nodeath",)), ("o2", "MR1", ()), ("o2", "BR1", ())]))
check("smoke: no death on the S smoke row (the engine never saw the blackout) is ABORT-RJSEAM too", s.smoke("rjO2", fh.name, buf) == 1 and buf.getvalue().startswith("ABORT-RJSEAM ") and "no [RJ] death" in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ()), ("o2", "MR1", ()), ("o2", "BR1", ("bpr",))]))
check("smoke: a failure that is not the blackout seam (B printing [RJ]) is SMOKE-FAIL alone, no ABORT-RJSEAM", s.smoke("rjO2", fh.name, buf) == 1 and "ABORT-RJSEAM" not in buf.getvalue(), buf.getvalue())
check("ABORT-SEAM is not a verdict or abort name of this scorer (it means the test-seam abort of the other plans); the rejoin harness's blackout-seam abort is ABORT-RJSEAM", "ABORT-SEAM" not in open(os.path.join(HERE, "s_rejoin.py")).read().replace("ABORT-RJSEAM", ""))

# ── 7. [GATES]: per row (VOID-WITNESS) and between arms ──
check("the flip: every arm echoes the default RWM_HOFF_GATE=1 at both ends; an arm whose client echoes the other value (a leaked env) is VOID-MACHINE-ROW naming both values",
      run("o2", "MR1")[0]["rep_vals"]["gate"]["gates_tok"] == ["1", "1"] and run("o2", "SR1")[0]["rep_vals"]["gate"]["gates_tok"] == ["1", "1"] and run("o2", "SR1", ("gateleak",))[0]["status"] == "VOID-MACHINE-ROW"
      and "RWM_HOFF_GATE=0" in run("o2", "SR1", ("gateleak",))[0]["void_why"] and "want 1" in run("o2", "SR1", ("gateleak",))[0]["void_why"] and run("o2", "MR1", ("gateleak",))[0]["status"] == "VOID-MACHINE-ROW")
row, _ = run("o2", "SR1")
check("a row stores both ends' [GATES] tokens without the arm's own gate key (for the cross-arm comparison)", set(row["gates"]) == {"c", "s"} and "RWM_HOFF_GATE" not in row["gates"]["c"] and row["gates"]["c"]["RWM_PERF_RATE_MBIT"] == "6")
rows_g = [run("o2", a, d_, seed=str(101 + i), rep=str(i + 1))[0] for i, (a, d_) in enumerate([("SR1", ()), ("SR1", ()), ("BR1", ()), ("SG", ()), ("SR1", ("gatesdiff",))])]
gd = s.gates_diff(rows_g)
check("gates_diff: the row whose client [GATES] differs from the stage's modal tokens is named with the key and both values; the gate arm's own key never counts", list(gd) == [("SR1", "105", "5")] and "RWM_STORE=0 (ref 1)" in gd[("SR1", "105", "5")][0], gd)
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 11 + [("o2", "SR1", ("gatesdiff",))]))
check("score: the differing row is voided post hoc as VOID-WITNESS naming the key (REJOINGATES line, REJOINVOID line); 11 valid of 12 still HOLDS", "REJOINGATES stage=o2" in t and "differing=1" in t and "VOID-WITNESS=1" in t and "REJOINVOID stage=o2 arm=SR1" in t and "RWM_STORE=0" in t and "REJOINSTAGE stage=o2 HOLDS" in t, t[-500:])
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "BR1", ())] * 6))
check("score: the arms' [GATES] agree (the gate arm differs only in its own key): REJOINGATES differing=0", "REJOINGATES stage=o2 rows_compared=18 differing=0" in t, [x for x in t.splitlines() if "REJOINGATES" in x])

# ── 8. the gate witnesses (REPORT only), read on every row now that the gate is the default; the legacy gate-off arm SG reads gate_on False ──
row, _ = run("o2", "SR1")
gw = row["rep_vals"]["gate"]
check("every default arm reads the gate witnesses ([HOFF] gate=on, hand_bind, fs_over, bbr_rs echo, the [GATES] tokens) and keeps its verdict and clauses", gw["gate_on"] is True and gw["hand_bind"] == 0.12 and gw["fs_over"] == 0 and gw["bbr_rs_echo"] is True and gw["gates_tok"] == ["1", "1"]
      and row["verdict"] == "PASS" and all("gate" in run(st, a)[0]["rep_vals"] for st, a in (("o2", "BR1"), ("o2s", "S"), ("o1s", "S-c2s"), ("o1v", "S"), ("o1v", "B"))), gw)
row, _ = run("o2", "SG")
row, _ = run("o2", "SR1", ("fsover",))
check("fs_over > 0 on a default arm is read (3); the row keeps its clause verdict, the STOP is the stage's (stops line, HOLDS withheld)", row["rep_vals"]["gate"]["fs_over"] == 3 and row["verdict"] == "PASS" and row["gate_w"]["fs_over"] == 3, row["rep_vals"]["gate"])
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ("fsover",))]))
s.stops("rjO2", fh.name, buf)
check("stops names the STOP for the row", "STOP-fs_over>0=SR1/s101/r1/(fs_over=3)" in buf.getvalue(), buf.getvalue())
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "SR1", ("fsover",))]))
check("fs_over > 0 on a seat-S row is a STOP of the stage: HOLDS is withheld (NOT SHOWN naming it), the FSOVER-REPORT counts it, the STOPS line prints it", "REJOINSTAGE stage=o2 NOT SHOWN -- STOP: fs_over > 0 on SR1" in t and "FSOVER-REPORT stage=o2 S=1 M=0 B=0" in t, t[-500:])
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "MR1", ("fsover",)), ("o2", "SR1", ("fsover", "nodeath"))]))
s.stops("rjO2", fh.name, buf)
check("a STOP counts on a seat-S VOID row too (the gate read before the void); an M row's fs_over does not stop", "SR1/s102/r2/(fs_over=3)" in buf.getvalue() and "MR1" not in buf.getvalue().split("STOP-fs_over>0=")[1], buf.getvalue())
row, _ = run("o2", "SR1", ("nodeath", "fsover"))
check("hand_bind is read on every row, a void included, and printed on every REJOINROW line", row["status"] == "VOID-NO-OUTAGE" and row["gate_w"]["hand_bind"] == 0.12
      and all(" hand_bind=" in ln for ln in score_text("rjO2", ledger([("o2", "SR1", ()), ("o2", "SR1", ("nodeath",))])).splitlines() if ln.startswith("REJOINROW")))
check("the outage arms' env is the pacer only: no gate or controller env on any outage arm (the legacy override lives at stage R's BL / SL)",
      all(pr.armspec(p, c, a, "1", 1)[4] == ["RWM_PERF_RATE_MBIT=6"] for p, c in (("rjO2", "c8-100"), ("rjO2s", "c8-100"), ("rjO1s", "c2-100"), ("rjO1v", "c2-100")) for a in pr.STAGE_ARMS[pr.PLAN_STAGE[p]]))

# ── 9. the exact null of a paired comparison (replaces a Monte Carlo draw) ──
def brute(ds):
    ds = [x for x in ds if x != 0]
    if not ds:
        return 1.0
    obs = sum(ds)
    allv = [sum(sg * x for sg, x in zip(sgn, ds)) for sgn in itertools.product((1, -1), repeat=len(ds))]
    return sum(1 for v in allv if v >= obs) / len(allv)


import random as _r
rg = _r.Random(5)
cases = [[1] * 4, [1, 1, 1, -1], [2, -1, 1], [0, 0, 1], [], [1, -1], [3, 1, -2, 1, 1, -1]] + [[rg.choice((-2, -1, 0, 1, 2)) for _ in range(rg.randint(1, 8))] for _ in range(20)]
check("exact_sign_flip_p equals the enumerated null on 27 small cases (the exact null, no draw)", all(abs(s.exact_sign_flip_p(c) - brute(c)) < 1e-12 for c in cases), [(c, s.exact_sign_flip_p(c), brute(c)) for c in cases if abs(s.exact_sign_flip_p(c) - brute(c)) > 1e-12][:2])
check("exact null closed forms: 4 pairs all in S's favour p = 1/16; {+1,+1,+1,-1} p = 5/16; no non-zero pair p = 1; deterministic", s.exact_sign_flip_p([1] * 4) == 1 / 16 and s.exact_sign_flip_p([1, 1, 1, -1]) == 5 / 16 and s.exact_sign_flip_p([0, 0]) == 1.0 and s.exact_sign_flip_p([1, 1]) == s.exact_sign_flip_p([1, 1]))


def paired_ledger(stage, s_arm, b_arm, n, b_kw):
    lines = ["=== LOOP-DIAG BATTERY tag=ld smoke=0"]
    for i in range(n):
        for arm, df in ((s_arm, ()), (b_arm, b_kw)):
            row, tr = run(stage, arm, df, seed=str(300 + i), rep=str(i + 1))
            lines.append("RJROW " + json.dumps(row, sort_keys=True))
            lines += tr
    lines.append("LD-BATTERY-DONE tag=ld blocks=1")
    return "\n".join(lines) + "\n"


t = score_text("rjO2s", paired_ledger("o2s", "S", "B", 6, ("noback",)))
pl = [x for x in t.splitlines() if x.startswith("REJOINPAIR") and "S-B metric=swapped" in x]
check("REJOINPAIR (reported, never a verdict): S swapped (an [RJ] generation / swap) and B did not on 6 of 6 seed-paired groups: diffs 1 x 6, p_exact = 1/64; the stage label is untouched", len(pl) == 1 and "pairs=6" in pl[0] and "reported=1" in pl[0] and "p_exact=0.015625" in pl[0] and "REJOINSTAGE stage=o2s HOLDS" in t, pl)

# ── the return readout basis (coordinator decision, sim seed 301): return = the end's own [DIAG] np_act back to its pre-outage value; death = [RJ] deaths == 1; swap only where the cell gives a dial / incoming ──
row, _ = run("o1s", "S-c2s")
check("o1s c2s: the dead end (server) has deaths 1, gen 0, swaps 0 (no rejoin needed) and the client prints NO [RJ] line: VALID, PASS, no swap clause, `no_rejoin_needed` reported on the server",
      row["status"] == "VALID" and row["verdict"] == "PASS" and "swap" not in row["clauses"] and row["rep_vals"]["no_rejoin_needed"] == ["s"] and row["rep_vals"]["s"]["swaps"] == 0 and row["rep_vals"]["s"]["np_back"] is not None
      and row["rep_vals"]["c"]["gen"] is None and row["clauses"]["deaths"]["ok"] is True and row["clauses"]["return"]["ok"] is True, (row["status"], row["verdict"], row["clauses"], row["rep_vals"]))
mr = g.make_row("o1s", "S-c2s")
check("o1s c2s stub row at D = 8 s: the stamp and the planned restore at onset + 8, the server's death verdict at onset + 6.4 s, its return 0.4 s after the restore, no swap, no client death",
      abs(mr["restore"] - mr["onset"] - 8.0) < 1e-9 and f"onset_s={mr['onset']:g} dur_s=8" in mr["blk"] and list(mr["death"]) == ["s"] and abs(mr["death"]["s"] - mr["onset"] - 6.4) < 1e-9 and abs(mr["back"]["s"] - mr["restore"] - 0.4) < 1e-9 and "[RJ]" not in mr["cli"], (mr["restore"], mr["death"], mr["back"]))
mr = g.make_row("o1s", "S-s2c")
check("o1s s2c stub row: the blackout lasts 12 s from the jittered onset", abs(mr["restore"] - mr["onset"] - 12.0) < 1e-9 and f"onset_s={mr['onset']:g} dur_s={mr['restore'] - mr['onset']:g}" in mr["blk"], (mr["onset"], mr["restore"]))
row, _ = run("o1s", "S-s2c")
check("o1s s2c: the client dies and swaps (swap clause live and true), the server prints [RJ] with deaths 0 (not asked to die, swap reported only): PASS",
      row["verdict"] == "PASS" and row["clauses"]["swap"]["ok"] is True and row["clauses"]["deaths"]["ok"] is True and row["rep_vals"]["s"]["swaps"] == 1 and row["rep_vals"]["no_rejoin_needed"] == [], (row["clauses"], row["rep_vals"]["s"]))
row, _ = run("o1s", "S-s2c", ("norj_other",))
check("o1s s2c: the server with NO [RJ] line at all is normal (absence of an end not expected to die): still PASS", row["verdict"] == "PASS" and row["clauses"]["deaths"]["ok"] is True, row["clauses"])
row, _ = run("o1s", "S-s2c", ("otherdeath",))
check("o1s s2c: one server death is allowed (registration 2, 6.4: S2C_SERVER_DEATHS_MAX = 1); the 0 case is checked with the constant below", "deaths" not in row["fails"], (row["fails"], row["clauses"]["deaths"]))
row, _ = run("o1s", "S-s2c", ("noswap",))
check("o1s s2c: the client died once and came back on gen 0 (swaps 0) with its return holding: `swap` passes via revival (registration 2, 6.3b)", row["verdict"] == "PASS" and row["rep_vals"]["swap_via"] == {"c": "revival"}, (row["fails"], row["clauses"]))
row, _ = run("o1s", "S-s2c", ("noswap", "noback"))
check("o1s s2c: a client on gen 0 whose return does NOT hold fails `swap` (no revival without the return)", "swap" in row["fails"], (row["fails"], row["clauses"].get("swap")))
row, _ = run("o2", "SR1", ("noswap",))
check("o2: a client without its swap is REFUTED through `swap` (the dial's own end), the return clause (np_act) still true", row["fails"] == ["swap"] and row["clauses"]["return"]["ok"] is True, (row["fails"], row["clauses"]))
row, _ = run("o2", "SR1", ("cap_other",))
check("the return of an end whose own np_act never read the drop (< 2 lines) is UNKNOWN (not true, not false): the verdict reads UNKNOWN, never PASS", row["clauses"]["return"]["ok"] is None and row["verdict"] == "UNKNOWN", (row["verdict"], row["clauses"]["return"]))
row, _ = run("o2s", "S")
check("o2s: the report carries the dwell expectation as the FORMULA (H + delta_tick + 2 RTT), not a constant, and the sim's 8.0 s server dwell shape is inside the bounds",
      "H + delta_tick + 2 RTT" in row["rep_vals"]["dwell_expected"] and "6.4" not in row["rep_vals"]["dwell_expected"] and row["clauses"]["dwell"]["ok"] is True, row["rep_vals"].get("dwell_expected"))
check("the return reads np_act, not [RJ]: a row whose [RJ] swaps but whose np_act stays down is REFUTED `return` (noback shape) and the lag is the np_act line's",
      run("o2", "SR1", ("noback",))[0]["rep_vals"]["s"]["np_back"] is not None and "return" in run("o2", "SR1", ("noback",))[0]["fails"])

# ═══ O1v: the flip's N = 1 outage-survival stage (c2s, D = 27 s): both ends die and swap; the B arm's death is a reported reading ═══
mr = g.make_row("o1v", "S")
check("o1v stub row: the blackout lasts 27 s from the jittered onset, the server's death verdict at onset + 6.4 s, the client's H later, both back within 0.5 s of the restore",
      abs(mr["restore"] - mr["onset"] - 27.0) < 1e-9 and abs(mr["death"]["s"] - mr["onset"] - 6.4) < 1e-9 and abs(mr["death"]["c"] - mr["onset"] - 12.4) < 1e-9 and abs(mr["back"]["s"] - mr["restore"] - 0.4) < 1e-9 and abs(mr["back"]["c"] - mr["restore"] - 0.5) < 1e-9, (mr["restore"], mr["death"], mr["back"]))
row, tr = run("o1v", "S")
check("o1v S clean: VALID, PASS; BOTH ends died exactly once (the sim: client deaths 1 gen 1, server deaths 1 gen 1) and swapped (gen, swaps >= 1), both returned by np_act within the bound, complete; no no_rejoin_needed",
      row["status"] == "VALID" and row["verdict"] == "PASS" and row["rep_vals"]["c"]["died"] is not None and row["rep_vals"]["s"]["died"] is not None and row["rep_vals"]["c"]["gen"] == 1 and row["rep_vals"]["s"]["gen"] == 1 and row["rep_vals"]["c"]["swaps"] == 1
      and row["rep_vals"]["s"]["swaps"] == 1 and row["clauses"]["swap"]["ok"] is True and row["clauses"]["return"]["ok"] is True and row["clauses"]["deaths"]["ok"] is True and "c 1, s 1" in row["clauses"]["deaths"]["detail"]
      and row["rep_vals"]["no_rejoin_needed"] == [] and "base_death" not in row and any("side=c" in x for x in tr) and any("side=s" in x for x in tr), (row["clauses"], row["rep_vals"]))
# the B arm: its session death is a REPORTED reading
for dd, died, why in ((("diedin",), True, "dies inside the blackout (TERM-forced restore, 25 s after the onset)"), (("died",), True, "dies 6 s after the restore"), ((), False, "completes")):
    # (a B row that hangs to the driver's timeout, rc 124, is read below)
    row, tr = run("o1v", "B", dd)
    bd = row.get("base_death")
    check(f"o1v B that {why}: VALID (never VOID-SHORT / VOID-STALL / any void), REPORT, base_death.died={died}" + (", the time of the end recorded" if died else ""),
          row["status"] == "VALID" and row["verdict"] == "REPORT" and not row["fails"] and row["completed"] is (not died) and bd is not None and bd["died"] is died and ((bd["t"] is not None and bd["after_onset"] is not None) if died else bd["t"] is None), (row["status"], row["void_why"], bd))
r_to = g.make_row("o1v", "B", "101", ("diedin",), row_end=190.0)
row_to, _ = s.analyse("o1v", "B", "101", "1", 124, r_to["drv"], r_to["cli"], r_to["srv"], r_to["blk"])
check("o1v B that hangs to the driver's timeout (rc 124, no summary): VALID, REPORT, kind=timeout (not `died`), counted apart in REJOINBASE", row_to["status"] == "VALID" and row_to["base_death"]["kind"] == "timeout" and row_to["base_death"]["rc"] == 124 and row_to["verdict"] == "REPORT", (row_to["status"], row_to["void_why"], row_to["base_death"]))
check("o1v B death kinds: completed / died (rc 1, with in_blackout) are told apart; the row carries rc and dnf", run("o1v", "B")[0]["base_death"]["kind"] == "completed" and run("o1v", "B", ("diedin",))[0]["base_death"]["kind"] == "died" and run("o1v", "B", ("diedin",))[0]["base_death"]["in_blackout"] is True
      and run("o1v", "B", ("died",))[0]["base_death"]["in_blackout"] is False and run("o1v", "B", ("diedin",))[0]["base_death"]["rc"] == 1)
row, _ = run("o1v", "B", ("diedin",))
check("o1v B death: the time is the session's end on the transfer axis (onset + 25 s) and the row has no [RJ] line", abs(row["base_death"]["after_onset"] - 25.0) < 0.5 and abs(row["base_death"]["t"] - row["onset_p"] - 25.0) < 0.5 and row["rj_lines"] == {"c": 0, "s": 0} and row["died_in_blackout"] is True, row["base_death"])
check("a B death with a TERM-forced restore on a row that COMPLETED is still the scorer's VOID-NO-OUTAGE fault (only a dying session is a reading)", run("o1v", "B", ("forced",))[0]["status"] == "VOID-NO-OUTAGE")
check("the base_death reading exists on o1v B rows only (no other stage or seat carries it)", all("base_death" not in run(st, a, dd)[0] for st, a, dd in (("o1s", "B-c2s", ("diedin",)), ("o2", "BR1", ()), ("o2s", "B", ("died",)), ("o1v", "S", ()), ("o1v", "S", ("diedin",)))))
okv = [("o1v", "S", ())] * 6
t = score_text("rjO1v", ledger(okv + [("o1v", "B", ("diedin",))] * 2 + [("o1v", "B", ())]))
check("o1v: 6 clean S + B rows that die (x2) / complete (x1): REJOINSTAGE HOLDS (the B deaths are readings, no verdict input, no void), REJOINBASE prints `BASE-DEATH: died at ...` per dead B row, `BASE-DEATH: completed` for the other and the counts",
      "REJOINSTAGE stage=o1v HOLDS" in t and sum(1 for x in t.splitlines() if x.startswith("REJOINBASE") and "BASE-DEATH: died at" in x) == 2 and sum(1 for x in t.splitlines() if x.startswith("REJOINBASE") and "BASE-DEATH: completed" in x) == 1 and "REJOINBASE stage=o1v reported=1 rows=3 died=2 timeout=0 completed=1" in t and "inside the blackout; t = the client's last [DIAG]" in t and "rc 1, dnf=0" in t and "VOID-SHORT=0" in t and "VOID-STALL=0" in t and "VOID-NO-OUTAGE=0" in t
      and "slots_replaced=0" in t and "arm=B s" in t, t[-1500:])
t = score_text("rjO1v", ledger(okv[:5] + [("o1v", "S", ("noback",))] + [("o1v", "B", ("diedin",))] * 3))
check("o1v: one S row that does not return -> REFUTED (return, swap) with the row's [RJ] trace; the B deaths stay readings", "REJOINSTAGE stage=o1v REFUTED" in t and "REJOINTRACE stage=o1v arm=S" in t and "fails=return,swap" in t and "BASE-DEATH: died at" in t and "BASE-DEATH: died at" not in "".join(x for x in t.splitlines() if x.startswith("REJOINSTAGE")), t[-900:])
t = score_text("rjO1v", ledger(okv[:4] + [("o1v", "S", ("short",)), ("o1v", "S", ("short",))] + [("o1v", "B", ())] * 3))
check("o1v: 4 valid of 6 S rows (minimum 5): NOT SHOWN, VOID-SHORT=2", "REJOINSTAGE stage=o1v NOT SHOWN" in t and "VOID-SHORT=2" in t, t[-500:])
t = score_text("rjO1v", ledger([("o1v", "S", ())] * 6))
check("o1v with no B rows: HOLDS and no REJOINBASE line", "REJOINSTAGE stage=o1v HOLDS" in t and "REJOINBASE" not in t)
t = score_text("rjO1v", paired_ledger("o1v", "S", "B", 3, ("diedin",)))
pl = [x for x in t.splitlines() if x.startswith("REJOINPAIR") and "S-B metric=completed" in x]
check("o1v REJOINPAIR (reported): S completed, B did not on 3 of 3 seed-paired groups: p_exact = 1/8; the label is untouched", len(pl) == 1 and "pairs=3" in pl[0] and "reported=1" in pl[0] and "p_exact=0.125" in pl[0], pl)
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o1v", "S", ()), ("o1v", "M", ()), ("o1v", "B", ("diedin",))]))
check("smoke o1v: S (the [RJ] line at the server, the end the direction names) and a B row that DIES are both VALID: SMOKE-PASS (a dying B session is not a smoke failure)", s.smoke("rjO1v", fh.name, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
check("o1v: every outage stage has a MIN_VALID entry, a PAIRS entry, a stage plan and clean stub rows", all(st in s.MIN_VALID and st in s.PAIRS and st in pr.STAGE_PLAN for st in pr.OUTAGE_STAGES) and s.MIN_VALID["o1v"]() == 5)

# ── B1: O1s c2s (D = 8 s) has ONE server tick of dead window: the [RJ] death is the S witness, return = the first server [DIAG] back at its pre-outage value ──
import re  # noqa: E402


def doctor(row_logs, srv_low=None, cli_low=None):
    """The sim-shaped variants of a stub row: `srv_low` = how many of the server's np_act=0 lines to keep (the rest read np), `cli_low` = (t0, t1) the client's np_act=0 window (a saturated client)."""
    cli, srv = row_logs["cli"], row_logs["srv"]
    if srv_low is not None:
        n = [0]
        out = []
        for ln in srv.splitlines():
            if "[DIAG] t=" in ln and re.search(r"np_act=0\b", ln):
                n[0] += 1
                if n[0] > srv_low:
                    ln = ln.replace("np_act=0", "np_act=1")
            out.append(ln)
        srv = "\n".join(out) + "\n"
    if cli_low:
        out = []
        for ln in cli.splitlines():
            m = re.search(r"\[DIAG\] t=([\d.]+)s", ln)
            if m and cli_low[0] <= float(m.group(1)) <= cli_low[1]:
                ln = re.sub(r"np_act=\d+", "np_act=0", ln)
            out.append(ln)
        cli = "\n".join(out) + "\n"
    return dict(row_logs, cli=cli, srv=srv)


def o1s(arm, mr):
    return s.analyse("o1s", arm, "101", "1", mr["rc"], mr["drv"], mr["cli"], mr["srv"], mr["blk"])[0]


mr = g.make_row("o1s", "S-c2s")
low = lambda t: len([ln for ln in t.splitlines() if "[DIAG] t=" in ln and "np_act=0" in ln])  # noqa: E731
mr20 = g.make_row("o1s", "S-c2s", onset=20.0)
check("the stub's O1s c2s row at the sim's phase (onset 20 s) has the sim's shape: the server one low np_act line, the client none (an end that never dies keeps np_act); a jittered onset may show two (the server's 2 s tick: the knife edge)", low(mr20["srv"]) == 1 and low(mr20["cli"]) == 0 and 1 <= low(mr["srv"]) <= 2, (low(mr20["srv"]), low(mr20["cli"]), low(mr["srv"])))
row = o1s("S-c2s", mr)
check("O1s c2s sim-shaped S row (server one low line, client none): VALID, PASS, return HOLDS (ok True, not UNKNOWN)", row["status"] == "VALID" and row["verdict"] == "PASS" and row["clauses"]["return"]["ok"] is True, (row["status"], row["void_why"], row["clauses"]["return"]))
row = o1s("S-c2s", doctor(mr, srv_low=0))
check("O1s c2s S row with ZERO server low lines and the [RJ] death: VALID (the death alone witnesses the outage), return HOLDS", row["status"] == "VALID" and row["verdict"] == "PASS" and row["clauses"]["return"]["ok"] is True, (row["status"], row["void_why"], row["clauses"]["return"]))
row = o1s("S-c2s", doctor(mr, srv_low=1, cli_low=(27.0, 30.0)))
check("O1s c2s S row with a saturated client (low lines at the end that never died): VALID, return HOLDS (the server reads it), the client is not asked", row["status"] == "VALID" and row["verdict"] == "PASS" and row["clauses"]["return"]["ok"] is True, (row["status"], row["clauses"]["return"]))
check("O1s c2s: the return detail states each end's bound and the sampling (the server's cadence)", "np_act back: s " in row["clauses"]["return"]["detail"] and "(bound 8.52 + " in row["clauses"]["return"]["detail"], row["clauses"]["return"]["detail"])
row = o1s("S-c2s", g.make_row("o1s", "S-c2s", defects=("noback",)))
check("O1s c2s S row whose server never comes back: still REFUTED through return (the relaxed witness does not hide a dead leg)", row["status"] == "VALID" and "return" in row["fails"], (row["status"], row["fails"]))
row = o1s("S-c2s", g.make_row("o1s", "S-c2s", defects=("lateback",)))
check("O1s c2s S row whose server returns 5 s after the restore: PASS under amendment 1 (inside H + T_back_bound = 8.52 s + sampling)", row["status"] == "VALID" and "return" not in row["fails"], (row["status"], row["fails"]))
row = o1s("S-c2s", g.make_row("o1s", "S-c2s", defects=("dwelllong",)))
check("O1s c2s S row whose server returns about 12 s after the restore: REFUTED through return (beyond 8.52 s + sampling)", row["status"] == "VALID" and "return" in row["fails"], (row["status"], row["fails"], row["clauses"].get("return")))
row = o1s("S-c2s", g.make_row("o1s", "S-c2s", defects=("nodeath",)))
check("O1s c2s S row with no [RJ] death at the server: VOID-NO-OUTAGE naming the death (the witness)", row["status"] == "VOID-NO-OUTAGE" and "no [RJ] death" in row["void_why"], (row["status"], row["void_why"]))
mrb = g.make_row("o1s", "B-c2s")
for label, m_ in (("one server low line", mrb), ("zero low lines", doctor(mrb, srv_low=0)), ("saturated client", doctor(mrb, srv_low=1, cli_low=(27.0, 30.0)))):
    row = o1s("B-c2s", m_)
    check(f"O1s c2s B row ({label}): VALID and REPORT, `unwitnessed` (reported, NOT void), no return reading", row["status"] == "VALID" and row["verdict"] == "REPORT" and row["unwitnessed"] is True and row["rep_vals"]["s"]["back"] is None, (row["status"], row["void_why"], row.get("unwitnessed")))
t = score_text("rjO1s", ledger([("o1s", "S-c2s", ())] * 6 + [("o1s", "S-s2c", ())] * 6 + [("o1s", "B-c2s", ())] * 3 + [("o1s", "B-s2c", ())] * 3))
check("score: the B-c2s rows print UNWITNESSED, the report counts them (unwitnessed=3 on B-c2s), none void, the stage HOLDS", "UNWITNESSED" in t and re.search(r"REJOINREPORT stage=o1s arm=B-c2s .* void=0 .* unwitnessed=3", t) is not None and "REJOINSTAGE stage=o1s HOLDS" in t, t[-600:])
row = o1s("B-s2c", g.make_row("o1s", "B-s2c", defects=("nonp",)))
check("the other O1s cells keep their rules: B-s2c without np lines is still VOID-NO-OUTAGE; S-s2c needs its np lines", row["status"] == "VOID-NO-OUTAGE" and o1s("S-s2c", g.make_row("o1s", "S-s2c", defects=("nonp",)))["status"] == "VOID-NO-OUTAGE")
row = o1s("B-c2s", g.make_row("o1s", "B-c2s", defects=("nooutage_rc",)))
check("O1s c2s B: a failed blackout call is still VOID-NO-OUTAGE (the injector is witnessed by its stamps)", row["status"] == "VOID-NO-OUTAGE")
check("every stage other than o1s c2s has no unwitnessed rows (o2s B keeps its np rule)", all(not run(st, a)[0]["unwitnessed"] for st, a, _ in CLEAN if st != "o1s" or a.endswith("s2c")))

# ── B3: the battery's ledger line VOID-MACHINE-ROW voids the row it names; a replacement sees it ──
text = ledger([("o2", "SR1", ())] * 2)
lines_ = text.splitlines()
i_ = [k for k, ln in enumerate(lines_) if ln.startswith("RJROW ")][0]
lines_.insert(i_ + 1, "VOID-MACHINE gate-cli=0 (want 1)")
lines_.insert(i_ + 2, "VOID-MACHINE-ROW SR1 s101 rep=1 machine=new")
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write("\n".join(lines_) + "\n")
rows_m = s.rows_of(fh.name)
check("the ledger line `VOID-MACHINE-ROW <name> s<seed> rep=<n>` voids that row (status VOID-MACHINE-ROW, the witness text kept); the next row is untouched", rows_m[0]["status"] == "VOID-MACHINE-ROW" and "gate-cli=0" in rows_m[0]["void_why"] and rows_m[0]["verdict"] == "VOID" and rows_m[1]["status"] == "VALID", [(r["status"], r["void_why"]) for r in rows_m])
check("plan_rejoin.replace re-runs the slot of a VOID-MACHINE-ROW row (reason `void-machine-row`), under the cap like any void", pr.replace("rjO2", fh.name, rows_m[0]["cell"], "SR1", "101", "1") == 0)
lines_[i_ + 2] = "VOID-MACHINE-ROW SR1 s999 rep=7 machine=new"
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh2:
    fh2.write("\n".join(lines_) + "\n")
check("a VOID-MACHINE-ROW line for another seed / rep (a stale previous row after a parse failure) voids nothing", [r["status"] for r in s.rows_of(fh2.name)] == ["VALID", "VALID"])
t = score_text("rjO2", "\n".join(lines_[:i_ + 1] + ["VOID-MACHINE-ROW SR1 s101 rep=1 machine=new"] + lines_[i_ + 3:]) + "\n")
check("score: the voided row is counted under REJOINVOIDS (VOID-MACHINE-ROW=1) and printed as a REJOINVOID line", "VOID-MACHINE-ROW=1" in t and "REJOINVOID stage=o2 arm=SR1" in t, t[-500:])

# ── the rehearsal smoke reads every clause of the scored S row as HOLDS ──
for defect in ("caplow", "capfixed", "capbreak", "noest"):
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger([("o2", "SR1", (defect,)), ("o2", "MR1", ()), ("o2", "BR1", ())]))
    check(f"smoke: a scored S row with the reported cap readings off (`{defect}`: a low cap ratio, a pinned cap, a broken identity, no est=Y) is still SMOKE-PASS (Amendment 2: reported, never scored, never UNKNOWN-blocking)", s.smoke("rjO2", fh.name, buf) == 0 and "SMOKE-PASS" in buf.getvalue() and "REHEARSAL-FAIL" not in buf.getvalue(), buf.getvalue())
for defect, clause_ in (("nofa", "repair_rx"),):
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger([("o2", "SR1", (defect,)), ("o2", "MR1", ()), ("o2", "BR1", ())]))
    check(f"smoke: a scored S row whose `{clause_}` clause reads UNKNOWN fails the rehearsal: REHEARSAL-FAIL naming the clause, SMOKE-FAIL, rc 1", s.smoke("rjO2", fh.name, buf) == 1 and f"REHEARSAL-FAIL SR1 clause {clause_} reads UNKNOWN" in buf.getvalue() and "SMOKE-FAIL" in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o1s", a_, ()) for a_ in pr.STAGE_ARMS["o1s"]]))
check("smoke o1s: the sim-shaped S c2s row (return HOLDS) and the unwitnessed B c2s row pass the rehearsal", s.smoke("rjO1s", fh.name, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
for st_ in pr.OUTAGE_STAGES:
    arms_ = pr.STAGE_ARMS[st_]
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger([(st_, a_, ()) for a_ in arms_]))
    check(f"smoke {st_}: clean stub rows pass with every scored clause HOLDS", s.smoke(pr.STAGE_PLAN[st_], fh.name, buf) == 0, buf.getvalue())

# ── the gate witness at the sending end: no [HOFF] line, or none reading gate=on, on a non-SG arm is VOID-WITNESS (a stop must not hide behind a missing line) ──
def strip_hoff(t):
    return chr(10).join(ln for ln in t.splitlines() if not ln.startswith("[HOFF]"))
for st_, arm_ in (("o2", "SR1"), ("o2", "MR1"), ("o2", "B"), ("o2s", "S"), ("o1v", "S"), ("o1s", "S-s2c")):
    mr_ = g.make_row(st_, arm_, "101", ())
    row_, _ = s.analyse(st_, arm_, "101", "1", mr_["rc"], mr_["drv"], strip_hoff(mr_["cli"]), mr_["srv"], mr_["blk"])
    check(f"{st_} {arm_}: every [HOFF] line stripped from the client log is VOID-WITNESS (the gate witnesses are unreadable)", row_["status"] == "VOID-WITNESS" and "[HOFF]" in (row_["void_why"] or ""), (row_["status"], row_["void_why"]))
    gate_off_ = mr_["cli"].replace(" gate=on", " gate=off")
    row2_, _ = s.analyse(st_, arm_, "101", "1", mr_["rc"], mr_["drv"], gate_off_, mr_["srv"], mr_["blk"])
    check(f"{st_} {arm_}: [HOFF] lines that never read gate=on are VOID-WITNESS", row2_["status"] == "VOID-WITNESS", (row2_["status"], row2_["void_why"]))

# ═══ session rejoin-3: M rows, the O1v revival, cands / displaced, RJFIX, jitter readings, TSEND-ECHO, the session lines ═══
# ── the M seat is a rejoin seat: every [RJ]-based reading reads it like S, but it is never scored ──
row, tr = run("o2", "MR1")
check("M rows are SCORED like S: VALID, PASS on a clean row, the same clauses evaluated and passing, the [RJ] trace kept (an M end prints [RJ] like S)", row["status"] == "VALID" and row["verdict"] == "PASS" and row["scored"] is True and not row["fails"] and set(row["clauses"]) == set(run("o2", "SR1")[0]["clauses"]) and tr and row["rj_lines"]["c"] > 0)
for tok, d_ in (("VOID-NO-OUTAGE", ("nodeath",)), ("VOID-SHORT", ("short",)), ("VOID-STALL", ("stall",)), ("VOID-HARNESS", ("rc127",)), ("VOID-MACHINE-ROW", ("gateleak",))):
    check(f"M row void {tok}: the death witness and every void read an M row like an S row", run("o2", "MR1", d_)[0]["status"] == tok, run("o2", "MR1", d_)[0]["void_why"])
row, _ = run("o2", "MR1", ("lateback", "death2"))
check("an M row that violates clauses is REFUTED (scored), with the failed clauses listed", row["verdict"] == "REFUTED" and set(row["fails"]) == {"return", "deaths"}, row["fails"])
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ("lateback",))] * 6 + [("o2", "BR1", ())] * 6))
tm_ = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ("lateback", "norepair", "death2", "leg1death"))] * 6 + [("o2", "BR1", ())] * 6))
check("a stage whose M rows all fail a clause: `arm=M` REFUTED (the rejoin decision) while `arm=S` HOLDS: the labels are per seat", "REJOINSTAGE stage=o2 arm=M REFUTED" in tm_ and "REJOINSTAGE stage=o2 arm=S HOLDS" in tm_ and "arm=MR1 rho=1 scored=1" in tm_, tm_[-300:])
# ── O1v: swap OR revival ──
row, _ = run("o1v", "S", ("revive",))
check("o1v revival: both ends back on the OLD generation (gen 0, swaps 0, deaths 1, return holding): `swap` holds via revival at each end, the row is PASS and reports via=c:revival,s:revival",
      row["status"] == "VALID" and row["verdict"] == "PASS" and row["clauses"]["swap"]["ok"] is True and row["rep_vals"]["swap_via"] == {"c": "revival", "s": "revival"} and "via=c:revival,s:revival" in s._fmt(row), (row["fails"], row["clauses"].get("swap"), row["rep_vals"].get("swap_via")))
row, _ = run("o1v", "S")
check("o1v swap: a generation >= 1 with swaps >= 1 reads via=swap at both ends", row["rep_vals"]["swap_via"] == {"c": "swap", "s": "swap"} and "via=c:swap,s:swap" in s._fmt(row))
row, _ = run("o1v", "S", ("noswap",))
check("o1v: the client came back without a swap (gen 0, swaps 0, deaths 1, its return holding) holds by revival (the old reading REFUTED it); the server still swaps", row["verdict"] == "PASS" and row["rep_vals"]["swap_via"] == {"c": "revival", "s": "swap"}, (row["fails"], row["rep_vals"].get("swap_via")))
row, _ = run("o1v", "S", ("revive", "noback"))
check("o1v: a gen-0 row WITHOUT a return fails swap (a revival needs the end's return reading to hold) and return", row["verdict"] == "REFUTED" and {"swap", "return"} <= set(row["fails"]) and "revival" in row["clauses"]["swap"]["detail"], (row["fails"], row["clauses"]["swap"]))
row, _ = run("o1v", "S", ("revive", "death2"))
check("o1v: a revival with two deaths is not a revival (deaths must be exactly 1): swap fails", "swap" in row["fails"] and "deaths" in row["fails"], row["fails"])
row, _ = run("o2", "SR1", ("revive",))
check("a revival holds ONLY at o1v: at o2 a gen-0 end still fails swap", "swap" in row["fails"] and row["rep_vals"]["swap_via"] == {}, (row["fails"], row["rep_vals"].get("swap_via")))
# ── cands / displaced ──
rj_new = "[RJ] t=26.0s leg0=gen:0,deaths:1,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0,cands:2,displaced:1 leg1=gen:0,deaths:0,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0,cands:0,displaced:0 refused=0"
lg_ = s.parse_log(rj_new)["rj"][0]["legs"]
check("parse_log reads the rejoin-fix gauges (the engine's `,unread_dropped:N,cands:N,displaced:N` tail)", lg_[0]["cands"] == 2 and lg_[0]["displaced"] == 1 and lg_[1]["cands"] == 0 and "cands" in s.LEG_FIELDS and "displaced" in s.LEG_FIELDS)
check("an [RJ] line without them (a build before rejoin-fix2) reads None, not 0: absence is not a count", s.parse_log(rj_real)["rj"][0]["legs"][0]["cands"] is None and s.parse_log(rj_real)["rj"][0]["legs"][0]["displaced"] is None and s.parse_log(rj_real)["rj"][0]["legs"][0]["deaths"] == 1)
row, tr = run("o2", "SR1", ("cands2",))
check("the row carries the most candidates held at each end (cands_max) and the displaced count; a cands:2 S row reads 2 at the client, 1 at the server; the REJOINROW line prints them and the RJTRACE lines hold the raw fields",
      row["rep_vals"]["c"]["cands"] == 2 and row["rep_vals"]["s"]["cands"] == 1 and row["rep_vals"]["c"]["displaced"] == 0 and "cands=2 displaced=0" in s._fmt(row) and any("cands:2" in x for x in tr), row["rep_vals"]["c"])
check("a B row has no [RJ] line: its cands / displaced read None, never 0", run("o2", "BR1")[0]["rep_vals"]["c"]["cands"] is None and run("o2", "BR1")[0]["rep_vals"]["s"]["displaced"] is None and "cands=None" in s._fmt(run("o2", "BR1")[0]))
# ── RJFIX witness ──
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 6))
check("RJFIX GUARD-BLIND: no valid S row ever held two candidates (clean rows hold one): the witness line says so, the stage label stays HOLDS (reported, not a clause)", "RJFIX stage=o2 witness=GUARD-BLIND cands_max=1 rows_cands_ge2=0/12 cands2_at=- displaced_sum=0" in t and "REJOINSTAGE stage=o2 HOLDS" in t, [x for x in t.splitlines() if "RJFIX" in x])
t = score_text("rjO2", ledger([("o2", "SR1", ("cands2",))] * 2 + [("o2", "SR1", ())] * 10 + [("o2", "MR1", ("cands2",))] * 6))
check("RJFIX LIVE: at least one valid S row showed two candidates AFTER the restore: LIVE with the count and the times (cands2_at); the M rows' witness is its own line (RJFIX-M); the stage label is untouched",
      re.search(r"RJFIX stage=o2 witness=LIVE cands_max=2 rows_cands_ge2=2/12 cands2_at=[\d.]+,[\d.]+ displaced_sum=0", t) is not None and "RJFIX-M stage=o2 witness=LIVE cands_max=2 rows_cands_ge2=6/6" in t and "REJOINSTAGE stage=o2 HOLDS" in t, [x for x in t.splitlines() if "RJFIX" in x])
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 11 + [("o2", "SR1", ("cands2", "nodeath"))]))
check("a VOID S row does not count toward the witness (only valid rows)", "witness=GUARD-BLIND" in [x for x in t.splitlines() if x.startswith("RJFIX stage")][0], [x for x in t.splitlines() if "RJFIX" in x])
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", a_, ()) for a_ in pr.STAGE_ARMS["o2"]]))
check("the rehearsal smoke does NOT require the RJFIX witness (clean smoke rows, GUARD-BLIND by construction, still SMOKE-PASS)", s.smoke("rjO2", fh.name, buf) == 0 and "RJFIX" not in buf.getvalue(), buf.getvalue())
# ── onset / dur / phase on every REJOINROW line ──
row, _ = run("o2", "SR1")
on_, du_ = pr.jitter("o2", "SR1", 1)
want_phase = round((du_ - (pr.H_S + 0.4 + pr.H_S) + 0.02) % 2.0, 3)      # the stub's death-verdict line is at onset + 12.4 s, the restore stamp's wall_after 20 ms after the planned restore
t = score_text("rjO2", ledger([("o2", "SR1", ())]))
ln_ = [x for x in t.splitlines() if x.startswith("REJOINROW")][0]
check("the row carries the jittered onset and duration (the same function the armspec uses) and prints onset=, dur=, phase= (the injector's restore stamp minus the engine's own death-verdict line, modulo T_a: not the [RJ] print)",
      row["onset_p"] == on_ and row["dur_p"] == du_ and f"onset={on_} dur={du_} phase=" in ln_ and abs(row["phase"] - want_phase) < 0.011 and 0 <= row["phase"] < 2.0, (ln_[:200], row["phase"], want_phase))
t = score_text("rjO1s", ledger([("o1s", "S-c2s", ()), ("o1s", "B-c2s", ())]))
check("phase is `-` where the client did not die (o1s c2s: the client keeps its leg)", all(" phase=- " in x for x in t.splitlines() if x.startswith("REJOINROW")) and run("o1s", "S-c2s")[0]["phase"] is None, [x[:140] for x in t.splitlines() if x.startswith("REJOINROW")])
check("a void row also prints onset= and dur=", "onset=" in [x for x in score_text("rjO2", ledger([("o2", "SR1", ("nodeath",))])).splitlines() if x.startswith("REJOINROW")][0])
check("the o1s c2s dur is exactly 8 s on every rep (the knife-edge cell: only the onset moves its phase against the server's 2 s tick)", all(run("o1s", "S-c2s", rep=str(k))[0]["dur_p"] == 8.0 for k in range(1, 7)) and len({run("o1s", "S-c2s", rep=str(k))[0]["onset_p"] for k in range(1, 7)}) == 6)
# ── S2C_SERVER_DEATHS_MAX drives the o1s s2c server clause ──
check("S2C_SERVER_DEATHS_MAX is the one constant of the s2c server's death clause (registered 1: one server death passes `deaths`)", s.S2C_SERVER_DEATHS_MAX == 1 and "deaths" not in run("o1s", "S-s2c", ("otherdeath",))[0]["fails"])
s.S2C_SERVER_DEATHS_MAX = 0
row_0, _ = run("o1s", "S-s2c", ("otherdeath",))
s.S2C_SERVER_DEATHS_MAX = 1
row_1, _ = run("o1s", "S-s2c", ("otherdeath",))
row_c, _ = run("o1s", "S-c2s", ("death2",))
check("at 0 the same row fails `deaths`", "deaths" in row_0["fails"], row_0["fails"])
check("with the constant at 1 the s2c server may show one death (deaths passes) and nothing else moves: the c2s client's extra death still fails", row_1["clauses"]["deaths"]["ok"] is True and "deaths" not in row_1["fails"] and "deaths" in row_c["fails"], (row_1["fails"], row_c["fails"]))
# ── the T-send echo (reported) and the fs_over report ──
t = score_text("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 6 + [("o2", "BR1", ())] * 6))
check("TSEND-ECHO: every valid S row's client log has the token, no M or B row does (expected S all, M none, B none); reported only", "TSEND-ECHO stage=o2 S=12/12 M=6/6".replace("M=6/6", "M=0/6") in t and "B=0/6" in t and "expected=S:all,M:none,B:none" in t, [x for x in t.splitlines() if "TSEND-ECHO" in x])
t = score_text("rjO2", ledger([("o2", "SR1", ("notsend",))] * 2 + [("o2", "SR1", ())] * 10 + [("o2", "MR1", ("tsendleak",))] * 2 + [("o2", "MR1", ())] * 4 + [("o2", "BR1", ("tsendleak",))] * 6))
check("TSEND-ECHO counts an S row without the token (10/12), an M row with one (2/6) and the B rows with it (6/6): reported, the stage label is unchanged (HOLDS)", "TSEND-ECHO stage=o2 S=10/12 M=2/6 B=6/6" in t and "REJOINSTAGE stage=o2 HOLDS" in t, [x for x in t.splitlines() if "TSEND-ECHO" in x])
check("the smoke does not require the T-send token at the outage stages (reported only: an S smoke row without it still passes)", (lambda b: (s.smoke("rjO2s", [f.name for f in [tempfile.NamedTemporaryFile("w", suffix=".log", delete=False)] if f.write(ledger([("o2s", a_, ("notsend",) if a_ == "S" else ()) for a_ in pr.STAGE_ARMS["o2s"]])) is not None and not f.close()][0], b), b.getvalue())[1])(io.StringIO()).startswith("SMOKE-PASS"))
check("fs_over is read per row at every seat: the REJOINROW line prints it for an M or B row, FSOVER-REPORT names the rows by seat", all(("fs_over=3" in [x for x in score_text("rjO2", ledger([("o2", a_, ("fsover",))] + [("o2", "SR1", ())] * 12)).splitlines() if x.startswith("REJOINROW") and f"arm={a_} " in x][0]) for a_ in ("MR1", "BR1")))

# ── the session lines: REJOINFINAL, TSENDFINAL, RJFIX-SUMMARY, PROMOTION L1-L4, MERGE-RULE ──
import s_rejoin_r as srr  # noqa: E402


def outage_text(stage, spec):
    plan = pr.STAGE_PLAN[stage]
    return score_raw(plan, ledger(spec))


CLEAN_N = {"o2": [("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6, "o2s": [("o2s", a_, ()) for a_ in ("S", "M", "B") for _ in range(6)],
           "o1s": [("o1s", a_, ()) for a_ in ("S-c2s", "S-s2c", "M-c2s", "M-s2c") for _ in range(6)] + [("o1s", a_, ()) for a_ in ("B-c2s", "B-s2c") for _ in range(3)], "o1v": [("o1v", "S", ())] * 6 + [("o1v", "M", ())] * 6 + [("o1v", "B", ())] * 3}
T_OK = "REJOINSTAGE stage=t HOLDS" + chr(10) + "".join(f"REJOINROW stage=t seat=S hint={h} reps_done=5/5 bringup_fail=0" + chr(10) + f"REJOINCLAUSE stage=t completes/{h}=ok S completed 5 of 5 (B 5)" + chr(10) for h in ("auto", "realtime"))


def r_text(s_good=None, s_cpu=None, s_defects=(), n=12, m_good=None, m_cpu=None, m_defects=()):
    lines = []
    for rep in range(1, n + 1):
        for arm in pr.STAGE_ARMS["r"]:
            kw = {}
            if arm == "S" and s_good is not None:
                kw["goodput"] = s_good(rep) if callable(s_good) else s_good
            if arm == "S" and s_cpu is not None:
                kw["cpu_gb"] = s_cpu
            if arm == "M" and m_good is not None:
                kw["goodput"] = m_good(rep) if callable(m_good) else m_good
            if arm == "M" and m_cpu is not None:
                kw["cpu_gb"] = m_cpu
            r_ = g.make_row_r(arm, str(100 + rep), s_defects if arm == "S" else (m_defects if arm == "M" else ()), rep, **kw)
            row_, _ = srr.analyse(arm, str(100 + rep), str(rep), r_["rc"], r_["drv"], r_["cli"], r_["srv"])
            lines.append("RJROW " + json.dumps(row_, sort_keys=True))
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write("\n".join(lines) + "\nLD-BATTERY-DONE\n")
    b_ = io.StringIO()
    s.score(pr.R_PLAN, fh.name, b_)
    return b_.getvalue()


_CLEAN_TXT = {}


def session(r_txt, over=None, drop=()):
    over = over or {}
    texts = {"t": T_OK, "r": r_txt}
    for st in pr.OUTAGE_STAGES:
        if st not in _CLEAN_TXT:
            _CLEAN_TXT[st] = outage_text(st, CLEAN_N[st])
    texts.update({st: _CLEAN_TXT[st] for st in pr.OUTAGE_STAGES})
    texts.update(over)
    ps = []
    for st, tx in texts.items():
        if st in drop:
            continue
        p_ = os.path.join(d, "sess-" + st + ".txt")
        open(p_, "w").write(tx)
        ps.append(p_)
    b_ = io.StringIO()
    s.final(ps, b_)
    return b_.getvalue()


R_OK = r_text()
sess = session(R_OK)
check("final over a clean session: REJOINFINAL = stage T + the M labels of the four outage stages, TSENDFINAL = stage R + the S labels; RJFIX-SUMMARY per seat and CAPFIX-SUMMARY (GUARD-BLIND on clean rows); PROMOTION L1-L4 (rejoin, read on M) and PROMOTION-S (T-send, read on S) all HOLD; MERGE-RULE rejoin=MERGE tsend=MERGE",
      sess.splitlines()[0] == "REJOINFINAL HOLDS t=HOLDS o2=HOLDS o2s=HOLDS o1s=HOLDS o1v=HOLDS" and "TSENDFINAL HOLDS r=HOLDS o2=HOLDS o2s=HOLDS o1s=HOLDS o1v=HOLDS" in sess and "RJFIX-SUMMARY seat=M o2=GUARD-BLIND o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=GUARD-BLIND" in sess
      and "RJFIX-SUMMARY seat=S o2=GUARD-BLIND o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=GUARD-BLIND" in sess and "CAPFIX-SUMMARY o2=GUARD-BLIND o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=GUARD-BLIND" in sess
      and all(f"PROMOTION L{k} HOLDS" in sess and f"PROMOTION-S L{k} HOLDS" in sess for k in (1, 2, 3, 4)) and "MERGE-RULE rejoin=MERGE tsend=MERGE" in sess, sess)
check("PROMOTION L1 (rejoin) = client CPU per GB M/BL (bound 1.12) with S/M reported; L2 the goodput ratio M/BL (bound 0.95); PROMOTION-S L1 = S/BL, L2 = S/BL (T-send's legs)",
      "PROMOTION L1 HOLDS client CPU per GB median M/BL=1.0500 (bound 1.12), S/M=1.0476 reported" in sess and "PROMOTION L2 HOLDS Realtime goodput median M/BL=0.9938 (bound 0.95)" in sess
      and "PROMOTION-S L1 HOLDS client CPU per GB median S/BL=1.1000 (bound 1.12), S/M=1.0476 reported" in sess and "PROMOTION-S L2 HOLDS Realtime goodput median S/BL=1.0000 (bound 0.95)" in sess, sess)
o2_m_bad = outage_text("o2", [("o2", "SR1", ())] * 12 + [("o2", "MR1", ("lateback",))] + [("o2", "MR1", ())] * 11 + [("o2", "BR1", ())] * 6)
sess = session(R_OK, over={"o2": o2_m_bad})
check("an M outage row fails a clause: `arm=M` REFUTED (the rejoin decision), `arm=S` HOLDS; REJOINFINAL REFUTED, TSENDFINAL HOLDS; rejoin=NO-MERGE, tsend=ASK (the rejoin rule is not MERGE)",
      "REJOINSTAGE stage=o2 arm=M REFUTED" in o2_m_bad and "REJOINSTAGE stage=o2 arm=S HOLDS" in o2_m_bad and sess.startswith("REJOINFINAL REFUTED") and "TSENDFINAL HOLDS r=HOLDS o2=HOLDS" in sess and "MERGE-RULE rejoin=NO-MERGE tsend=ASK" in sess, sess)
o2_s_bad = outage_text("o2", [("o2", "SR1", ("lateback",))] + [("o2", "SR1", ())] * 11 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6)
sess = session(R_OK, over={"o2": o2_s_bad})
check("an S-ONLY outage clause failure (the T-send arm; M passes): `arm=S` REFUTED, `arm=M` HOLDS; REJOINFINAL HOLDS, TSENDFINAL REFUTED (r=HOLDS o2=REFUTED); MERGE-RULE rejoin=MERGE tsend=NO-MERGE: it does not block the rejoin merge",
      "REJOINSTAGE stage=o2 arm=S REFUTED" in o2_s_bad and "REJOINSTAGE stage=o2 arm=M HOLDS" in o2_s_bad and sess.startswith("REJOINFINAL HOLDS") and "TSENDFINAL REFUTED r=HOLDS o2=REFUTED" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
o2_s_short = outage_text("o2", [("o2", "SR1", ())] * 8 + [("o2", "SR1", ("nodeath",))] * 4 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6)
sess = session(R_OK, over={"o2": o2_s_short})
check("an S label that is only NOT SHOWN (8 valid S rows of 12, minimum 10) does not block the merge: TSENDFINAL NOT SHOWN (not REFUTED), rejoin=MERGE, tsend=MERGE (R holds, every S leg holds)", "REJOINSTAGE stage=o2 arm=S NOT SHOWN" in o2_s_short and "TSENDFINAL NOT SHOWN r=HOLDS o2=NOT SHOWN" in sess and "MERGE-RULE rejoin=MERGE tsend=MERGE" in sess, sess)
sess = session(r_text(s_good=lambda rep: 80.0 * 0.7))
check("stage R REFUTED (S at 0.7 of BL): TSENDFINAL REFUTED, PROMOTION-S L2 FAILS, the rejoin legs on M HOLD: rejoin=MERGE tsend=NO-MERGE (T-send fails alone)", "TSENDFINAL REFUTED r=REFUTED" in sess and "PROMOTION-S L2 FAILS" in sess and "PROMOTION L2 HOLDS" in sess and sess.startswith("REJOINFINAL HOLDS") and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(r_text(s_good=lambda rep: 80.0 * 0.96))
check("stage R at 0.96 x BL: the tsend clause (>= 0.98) is REFUTED although PROMOTION-S L2 (>= 0.95) HOLDS: rejoin=MERGE tsend=NO-MERGE", "TSENDFINAL REFUTED r=REFUTED" in sess and "PROMOTION-S L2 HOLDS" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(r_text(s_cpu=140.0))
check("PROMOTION-S L1 FAILS when S's client CPU per GB is 140 against BL's 100 (1.4 > 1.12) though stage R holds: rejoin=MERGE tsend=NO-MERGE (a T-send line failing)", "PROMOTION-S L1 FAILS" in sess and "PROMOTION L1 HOLDS" in sess and "TSENDFINAL HOLDS r=HOLDS" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(r_text(s_good=lambda rep: 32.0 if rep == 3 else 80.0))
check("PROMOTION-S L4 FAILS on one valid S row below 0.5 x BL's median goodput (32 < 40) though the stage clause HOLDS (11 of 12 groups): rejoin=MERGE tsend=NO-MERGE", "TSENDFINAL HOLDS r=HOLDS" in sess and "PROMOTION-S L4 FAILS" in sess and "PROMOTION L4 HOLDS" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(r_text(s_defects=("dnf",), n=12))
check("PROMOTION-S L3 and L4 FAIL when every valid S row of stage R DNFs (counted 0 goodput): the stage is REFUTED, rejoin=MERGE tsend=NO-MERGE", "PROMOTION-S L3 FAILS" in sess and "PROMOTION-S L4 FAILS" in sess and "TSENDFINAL REFUTED" in sess and "PROMOTION L3 HOLDS" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(R_OK, over={"o2": outage_text("o2", [("o2", "SR1", ("died",))] + [("o2", "SR1", ())] * 11 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6)})
check("a valid S outage row that did not complete: PROMOTION-S L3 FAILS (and `arm=S` REFUTED), the rejoin line L3 (M rows) HOLDS: rejoin=MERGE tsend=NO-MERGE", "PROMOTION-S L3 FAILS o2: SR1 did not complete" in sess and "PROMOTION L3 HOLDS" in sess and "MERGE-RULE rejoin=MERGE tsend=NO-MERGE" in sess, sess)
sess = session(R_OK, over={"o2": outage_text("o2", [("o2", "SR1", ())] * 12 + [("o2", "MR1", ("died",))] + [("o2", "MR1", ())] * 11 + [("o2", "BR1", ())] * 6)})
check("a valid M outage row that did not complete: PROMOTION L3 FAILS o2: MR1 did not complete (the rejoin legs), `arm=M` REFUTED: rejoin=NO-MERGE", "PROMOTION L3 FAILS o2: MR1 did not complete" in sess and "MERGE-RULE rejoin=NO-MERGE" in sess, sess)
sess = session(r_text(m_cpu=140.0))
check("PROMOTION L1 FAILS on M (the rejoin line: M's client CPU 140 against BL's 100): rejoin=NO-MERGE although every stage holds; tsend=ASK (S's lines hold but the rejoin is not MERGE)", "PROMOTION L1 FAILS" in sess and "PROMOTION-S L1 HOLDS" in sess and sess.startswith("REJOINFINAL HOLDS") and "MERGE-RULE rejoin=NO-MERGE tsend=ASK" in sess, sess)
sess = session(r_text(m_good=lambda rep: 30.0))
check("M at 0.375 x BL's goodput (30 against the floor 40): PROMOTION L2 and L4 FAIL: rejoin=NO-MERGE", "PROMOTION L2 FAILS" in sess and "PROMOTION L4 FAILS" in sess and "MERGE-RULE rejoin=NO-MERGE" in sess, sess)
sess = session(r_text(m_defects=("tsendleak",)))
check("M's stage R rows all voided (the gauge on an M row): the rejoin legs cannot be read: PROMOTION L2 UNKNOWN, rejoin=ASK tsend=ASK", "PROMOTION L2 UNKNOWN" in sess and "MERGE-RULE rejoin=ASK tsend=ASK" in sess, sess)
sess = session(R_OK, drop=("r",))
check("stage R unread: TSENDFINAL NOT SHOWN r=UNREAD, the legs that read stage R UNKNOWN, rejoin=ASK, tsend=ASK (never MERGE on a stage that was not read)", "TSENDFINAL NOT SHOWN r=UNREAD" in sess and all(f"PROMOTION L{k} UNKNOWN" in sess for k in (1, 2, 4)) and "MERGE-RULE rejoin=ASK tsend=ASK" in sess, sess)
sess = session(R_OK, drop=("o1v",))
check("an outage stage unread (cut at LD_HARD): REJOINFINAL NOT SHOWN with o1v=UNREAD, L3 UNKNOWN, rejoin=ASK", sess.startswith("REJOINFINAL NOT SHOWN") and "o1v=UNREAD" in sess and "PROMOTION L3 UNKNOWN" in sess and "MERGE-RULE rejoin=ASK" in sess, sess)
sess = session(R_OK, over={"o2s": "ABORT-SCORE stage=o2s plan=rjO2s KeyError: 'x'" + chr(10)})
check("a scorer fault on a stage: REJOINFINAL UNKNOWN (o2s=ABORT-SCORE), TSENDFINAL UNKNOWN, rejoin=ASK tsend=ASK", sess.startswith("REJOINFINAL UNKNOWN") and "o2s=ABORT-SCORE" in sess and "TSENDFINAL UNKNOWN" in sess and "MERGE-RULE rejoin=ASK tsend=ASK" in sess, sess)
sess = session(R_OK, over={"o2": "REJOINSTAGE stage=o2 HOLDS" + chr(10)})
check("an outage stage line without arm= (the old format) reads UNKNOWN, never HOLDS: REJOINFINAL UNKNOWN o2=UNKNOWN, rejoin=ASK", sess.startswith("REJOINFINAL UNKNOWN") and "o2=UNKNOWN" in sess and "MERGE-RULE rejoin=ASK" in sess, sess)
t_o2 = outage_text("o2", [("o2", "SR1", ("cands2",))] * 3 + [("o2", "SR1", ())] * 9 + [("o2", "MR1", ("cands2",))] * 2 + [("o2", "MR1", ())] * 10 + [("o2", "BR1", ())] * 6)
check("RJFIX-SUMMARY reads each stage's witness per seat (o2: S LIVE and M LIVE here, the rest GUARD-BLIND)", "RJFIX-SUMMARY seat=S o2=LIVE o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=GUARD-BLIND" in session(R_OK, over={"o2": t_o2}) and "RJFIX-SUMMARY seat=M o2=LIVE o2s=GUARD-BLIND" in session(R_OK, over={"o2": t_o2}))
pcli = subprocess.run([sys.executable, os.path.join(HERE, "s_rejoin.py"), "final", "rejoin-3"] + [os.path.join(d, "sess-" + st + ".txt") for st in ("t", "r", "o2", "o2s", "o1s", "o1v")], capture_output=True, text=True)
check("the final CLI: `s_rejoin.py final rejoin-3 <score files>` prints REJOINFINAL, TSENDFINAL, two RJFIX-SUMMARY, CAPFIX-SUMMARY, four PROMOTION lines (M), four PROMOTION-S lines and the MERGE-RULE", pcli.returncode == 0 and [x.split()[0] for x in pcli.stdout.splitlines()] == ["REJOINFINAL", "TSENDFINAL", "RJFIX-SUMMARY", "RJFIX-SUMMARY", "CAPFIX-SUMMARY"] + ["PROMOTION"] * 4 + ["PROMOTION-S"] * 4 + ["ROUTE-SUMMARY", "MERGE-RULE"], pcli.stdout)

# ── L3 reads the S transfers themselves (stage T) and the VALID rows of the arm only ──
T_ROWS = "REJOINSTAGE stage=t HOLDS" + chr(10) + "".join(f"REJOINROW stage=t seat={sd_} hint={h_} reps_done=4/5 bringup_fail=0" + chr(10) + f"REJOINCLAUSE stage=t completes/{h_}=ok S completed 4 of 5 (B 4)" + chr(10) for h_ in ("auto", "realtime") for sd_ in ("B", "S"))
check("L3 (stage T, which runs on S): an S invocation that finished 4 of 5 transfers FAILS L3 on BOTH lines (rejoin and T-send) although the relative `completes` clause reads ok (B lost the same rep)", "PROMOTION L3 FAILS" in session(R_OK, over={"t": T_ROWS}) and "PROMOTION-S L3 FAILS" in session(R_OK, over={"t": T_ROWS}) and "S transfers" in session(R_OK, over={"t": T_ROWS}))
check("L3 (stage T): 5 of 5 holds; 0 of 0 (no tunnel) fails", "PROMOTION L3 HOLDS" in session(R_OK, over={"t": T_ROWS.replace("4/5", "5/5")}) and "PROMOTION L3 FAILS" in session(R_OK, over={"t": T_ROWS.replace("4/5", "0/0")}))
# ── stage T runs on B and S only: where it is the ONLY REFUTED input or the only failing part of L3 on M, rejoin reads ASK, not NO-MERGE ──
_st = session(R_OK, over={"t": T_ROWS})
check("stage T the only failing part of L3 on M (an S invocation 4 of 5): rejoin=ASK, not NO-MERGE (a T-send-only failure cannot be told apart); tsend=NO-MERGE (L3 fails on S)", "PROMOTION L3 FAILS" in _st and "MERGE-RULE rejoin=ASK tsend=NO-MERGE" in _st, [x for x in _st.splitlines() if x.startswith(("PROMOTION L3", "MERGE"))])
_tr = session(R_OK, over={"t": T_OK.replace("REJOINSTAGE stage=t HOLDS", "REJOINSTAGE stage=t REFUTED")})
check("stage T REFUTED and nothing else: REJOINFINAL REFUTED, rejoin=ASK (stage T is the only REFUTED input)", _tr.startswith("REJOINFINAL REFUTED t=REFUTED") and "MERGE-RULE rejoin=ASK" in _tr, _tr.splitlines()[0] + " | " + [x for x in _tr.splitlines() if x.startswith("MERGE")][0])
_tm = session(R_OK, over={"t": T_OK.replace("REJOINSTAGE stage=t HOLDS", "REJOINSTAGE stage=t REFUTED"), "o2": o2_m_bad})
check("stage T REFUTED together with an M outage stage REFUTED: rejoin=NO-MERGE (T is not the only REFUTED input)", "MERGE-RULE rejoin=NO-MERGE" in _tm, [x for x in _tm.splitlines() if x.startswith("MERGE")])
o2_txt = outage_text("o2", CLEAN_N["o2"])
for arm_, line_ in (("SR1", "PROMOTION-S L3"), ("MR1", "PROMOTION L3")):
    sr_ = re.search(r"REJOINROW stage=o2 arm=%s (s%sd+ r%sd+) status=VALID" % (arm_, chr(92), chr(92)), o2_txt).group(1)
    voided = o2_txt.replace(f"arm={arm_} {sr_} status=VALID", f"arm={arm_} {sr_} status=VOID-WITNESS", 1)
    key_ = f"REJOINCLAUSE stage=o2 arm={arm_} {sr_}"
    voided_bad = voided.replace(key_ + " complete=ok", key_ + " complete=FAIL", 1)
    valid_bad = o2_txt.replace(key_ + " complete=ok", key_ + " complete=FAIL", 1)
    check(f"L3 (outage stages, {arm_}): a REJOINCLAUSE complete FAIL on a row that is not VALID in the same score file (a post hoc void keeps its clauses) is skipped; on a VALID row it counts ({line_})",
          f"{line_} HOLDS" in session(R_OK, over={"o2": voided_bad}) and f"{line_} FAILS" in session(R_OK, over={"o2": valid_bad}), arm_)

# ═══ round 2: the server's return at O1s s2c, O2s without a client death, phase from the stamps, cands after the restore, the store-cap witness, per-arm promotion and the merge rule ═══
import gzip  # noqa: E402

FXD = os.path.join(HERE, "fixtures", "rejoin")


def fxr(n):
    if n.endswith(".gz"):
        return gzip.open(os.path.join(FXD, n), "rt", encoding="utf-8").read()
    return open(os.path.join(FXD, n), encoding="utf-8").read()


# ── 1. O1s s2c: a server that dies has its return read on its own 2 s cadence (session B's real row) ──
_jit = pr.jitter
pr.jitter = lambda stage, arm, rep: (20.0, pr.D_LO[(stage, pr.arm_dir(stage, arm))])      # session B ran every row at onset 20.00 (rescoreB.py does the same)
b_ = "sB_o1s_S-s2c_s574_r2"
row_b, _ = s.analyse("o1s", "S-s2c", "574", "2", 0, fxr(b_ + "-drv.out"), fxr(b_ + "-c.log.gz"), fxr(b_ + "-s.log.gz"), fxr(b_ + "-blk.txt"))
check("session B's real S-s2c s574 r2 (the server dies at te - 0.126 s on its 2 s tick, np_act below its base on one line): VALID, return HOLDS (it read UNKNOWN before the per-end free return), deaths ok, PASS",
      row_b["status"] == "VALID" and row_b["clauses"]["return"]["ok"] is True and row_b["clauses"]["deaths"]["ok"] is True and row_b["verdict"] == "PASS" and row_b["unknown"] == [] and row_b["rep_vals"]["s"]["died"] is not None, (row_b["status"], row_b["void_why"], row_b["clauses"], row_b["unknown"]))
s_free = s.FREE_RETURN_SERVER
s.FREE_RETURN_SERVER = ("none", "none")
row_nf, _ = s.analyse("o1s", "S-s2c", "574", "2", 0, fxr(b_ + "-drv.out"), fxr(b_ + "-c.log.gz"), fxr(b_ + "-s.log.gz"), fxr(b_ + "-blk.txt"))
s.FREE_RETURN_SERVER = s_free
check("... and without the per-end rule the same row reads return UNKNOWN (the rule is what reads it); the rule is for the server end of (o1s, s2c) only: the cell-wide `free` flag stays off", row_nf["clauses"]["return"]["ok"] is None and s.FREE_RETURN_SERVER == ("o1s", "s2c") and s.FREE_RETURN_CELL == ("o1s", "c2s"), row_nf["clauses"]["return"])
check("the real row's phase (the injector's restore stamp minus the engine's death-verdict line, mod T_a) is 0.118 s, the value rvB/tl.py printed from the same logs (the [RJ]-print basis read 1.95)", abs(row_b["phase"] - 0.118) < 0.002, row_b["phase"])
rb2 = "sB_o2_SR1_s872_r5"
check("session B's real SR1 s872 r5: phase 0.074 s (tl.py: phase(te-last_start)=0.074)", s.phase_from_stamps(fxr(rb2 + "-c.log.gz"), s.parse_blk(fxr(rb2 + "-blk.txt"))) == 0.074)
# ── O2s swap or revival at the client too: session B's real S s557 r3 (client died te - 0.066 s, old leg recovered +0.073 s, swap +0.965 s by the pending attempt) with the swap removed from both ends' [RJ] lines ──
import re as _re  # noqa: E402


def _noswap(txt):
    return chr(10).join(_re.sub(r"swaps:1,", "swaps:0,", _re.sub(r"leg0=gen:1,", "leg0=gen:0,", ln)) if ln.startswith("[RJ]") else ln for ln in txt.splitlines())


r5 = "sB_o2s_S_s557_r3"
for _arm in ("S", "M"):
    _asrun, _ = s.analyse("o2s", _arm, "557", "3", 0, fxr(r5 + "-drv.out"), fxr(r5 + "-c.log.gz"), fxr(r5 + "-s.log.gz"), fxr(r5 + "-blk.txt"))
    _rev, _ = s.analyse("o2s", _arm, "557", "3", 0, fxr(r5 + "-drv.out"), _noswap(fxr(r5 + "-c.log.gz")), _noswap(fxr(r5 + "-s.log.gz")), fxr(r5 + "-blk.txt"))
    check(f"session B's real O2s s557 r3 on arm {_arm}: as run (both ends swapped) PASS; with the swap removed (both ends back by revival: gen 0, deaths 1, return holding) still VALID PASS, via revival at both ends",
          _asrun["status"] == "VALID" and _asrun["verdict"] == "PASS" and _rev["status"] == "VALID" and _rev["verdict"] == "PASS" and _rev["rep_vals"]["swap_via"] == {"c": "revival", "s": "revival"},
          (_asrun["verdict"], _asrun["fails"], _rev["status"], _rev["verdict"], _rev["fails"], _rev["rep_vals"].get("swap_via"), _rev["clauses"].get("swap")))
_re_ends = s.REVIVAL_ENDS
s.REVIVAL_ENDS = {("o1v", "c"), ("o1v", "s"), ("o2s", "s")}
_old, _ = s.analyse("o2s", "M", "557", "3", 0, fxr(r5 + "-drv.out"), _noswap(fxr(r5 + "-c.log.gz")), _noswap(fxr(r5 + "-s.log.gz")), fxr(r5 + "-blk.txt"))
s.REVIVAL_ENDS = _re_ends
check("... and under round 3's rule (revival at the O2s server only) the same row read REFUTED on `swap` at the client: the per-end rule is what accepts it; the O1s s2c client is in the set too",
      _old["verdict"] == "REFUTED" and "swap" in _old["fails"] and ("o1s", "c") in s.REVIVAL_ENDS and ("o2s", "c") in s.REVIVAL_ENDS, (_old["verdict"], _old["fails"]))
# ── amendment 1 (O1s c2s): the rehearsal rj3r's real rows S-c2s and M-c2s s715 (onset 20.54): S' came back by client swap (client verdict +5.31 s, swap in 31 ms, server back read 7.32 s),
#    M by revival (+2.11 s). Under the amendment both PASS; the client's return is read from its own death, not from the first [DIAG] after the restore ──
_jo = pr.jitter
pr.jitter = lambda stage, arm, rep: (20.54, 8.0)
for _a, _route in (("S", "client-swap"), ("M", "revival")):
    _n = f"r3r_o1s_{_a}-c2s_s715_r1"
    _row, _ = s.analyse("o1s", f"{_a}-c2s", "715", "1", 0, fxr(_n + "-drv.out"), fxr(_n + "-c.log.gz"), fxr(_n + "-s.log.gz"), fxr(_n + "-blk.txt"))
    check(f"rj3r's real O1s c2s s715 on {_a}: VALID PASS by {_route} (amendment 1: server within H + T_back_bound, a client that died after the restore read from its own death)",
          _row["status"] == "VALID" and _row["verdict"] == "PASS" and _row["rep_vals"]["route"] == _route, (_row["status"], _row["void_why"], _row["verdict"], _row["fails"], _row["rep_vals"].get("route"), _row["clauses"]))
_n = "r3r_o1s_S-c2s_s715_r1"
_row, _ = s.analyse("o1s", "S-c2s", "715", "1", 0, fxr(_n + "-drv.out"), fxr(_n + "-c.log.gz"), fxr(_n + "-s.log.gz"), fxr(_n + "-blk.txt"))
check("... S's client return is read from its own death verdict (back 31 ms-ish after it, not the vacuous first [DIAG] after the restore) and the swap is asked of the client because it died", "c " in _row["clauses"]["return"]["detail"] and "after its own death verdict" in _row["clauses"]["return"]["detail"] and _row["clauses"]["swap"]["ok"] is True, _row["clauses"])
_hs = s.O1S_C2S_SERVER_EXTRA_S
s.O1S_C2S_SERVER_EXTRA_S = 0.0
_row0, _ = s.analyse("o1s", "S-c2s", "715", "1", 0, fxr(_n + "-drv.out"), fxr(_n + "-c.log.gz"), fxr(_n + "-s.log.gz"), fxr(_n + "-blk.txt"))
s.O1S_C2S_SERVER_EXTRA_S = _hs
check("... and with the server bound back at T_back_bound alone (H removed) the same row fails `return` at the server (7.32 s): the H term is what admits it", "return" in _row0["fails"] and "s: np_act back" in _row0["clauses"]["return"]["detail"], _row0["clauses"]["return"])
_ca = s.O1S_C2S_CLIENT_DEATH_AFTER_S
s.O1S_C2S_CLIENT_DEATH_AFTER_S = 6.0
_row6, _ = s.analyse("o1s", "S-c2s", "715", "1", 0, fxr(_n + "-drv.out"), fxr(_n + "-c.log.gz"), fxr(_n + "-s.log.gz"), fxr(_n + "-blk.txt"))
s.O1S_C2S_CLIENT_DEATH_AFTER_S = _ca
check("... a client death earlier than the allowed window fails `deaths` (shown by moving the window past this row's +5.31 s death)", "deaths" in _row6["fails"], _row6["clauses"]["deaths"])
pr.jitter = _jo
_sd, _ = run("o1s", "S-c2s", ("c2sdial",))
check("stub O1s c2s by client swap (client dies 5.3 s after the restore, swaps): PASS, route client-swap", _sd["verdict"] == "PASS" and _sd["rep_vals"]["route"] == "client-swap", (_sd["status"], _sd["fails"], _sd["clauses"]))
_se, _ = run("o1s", "S-c2s", ("c2sdial", "c2searly"))
check("stub O1s c2s with the client's death 1.2 s after the restore (before t_e + 2 s): `deaths` fails", "deaths" in _se["fails"], (_se["status"], _se["fails"], _se["clauses"].get("deaths")))
_sn, _ = run("o1s", "S-c2s", ("c2sdial", "noswap", "noback"))
check("stub O1s c2s: a client that died and neither swapped nor came back fails (swap or return)", _sn["verdict"] == "REFUTED", (_sn["fails"],))
_rows = [{"status": "VALID", "seat": "M", "rep_vals": {"route": x}} for x in ("client-swap", "client-swap", "revival")]
check("route tripwire: 2 of 3 valid M rows by client swap reads ASK; 1 of 3 reads OK", s.route_line("o1s", _rows, "M").endswith("reading=ASK") and s.route_line("o1s", _rows[1:2] + _rows[2:] * 2, "M").endswith("reading=OK"), s.route_line("o1s", _rows, "M"))
pr.jitter = _jit
mr_d = g.make_row("o1s", "S-s2c", "101", ("s2cdeath",), onset=20.0)
row_d, _ = s.analyse("o1s", "S-s2c", "101", "1", mr_d["rc"], mr_d["drv"], mr_d["cli"], mr_d["srv"], mr_d["blk"])
check("stub: an O1s s2c row whose server dies once too (one low server line at its 2 s cadence): VALID, return HOLDS (server and client), deaths ok with the one allowed server death, the server's [RJ] death witnesses it",
      row_d["status"] == "VALID" and row_d["clauses"]["return"]["ok"] is True and row_d["clauses"]["deaths"]["ok"] is True and row_d["rep_vals"]["s"]["died"] is not None and row_d["verdict"] == "PASS", (row_d["status"], row_d["clauses"], row_d["rep_vals"]["s"]))
s.FREE_RETURN_SERVER = ("none", "none")
row_d2, _ = s.analyse("o1s", "S-s2c", "101", "1", mr_d["rc"], mr_d["drv"], mr_d["cli"], mr_d["srv"], mr_d["blk"])
s.FREE_RETURN_SERVER = s_free
check("... the same stub row without the rule reads the server's return UNKNOWN (one low line only)", row_d2["clauses"]["return"]["ok"] is None, row_d2["clauses"]["return"])

# ── 2. O2s: the client may never die (the restore precedes its verdict); the server still dies once and returns by swap or revival ──
row, _ = run("o2s", "S", ("cnodie",))
check("O2s client never died (no [RJ] death line, np_act never dropped, leg live): VALID, PASS; `deaths` and `swap` are not asked of the client (the server swaps), the dwell is the server's alone and printed `-` for the client",
      row["status"] == "VALID" and row["verdict"] == "PASS" and row["rep_vals"]["client_never_died"] is True and row["clauses"]["deaths"]["ok"] is True and row["clauses"]["swap"]["ok"] is True and row["rep_vals"]["c"]["dwell"] is None and "dwell=-" in s._fmt(row)
      and "c[never died" in s._fmt(row) and "c no [RJ]" in row["clauses"]["deaths"]["detail"], (row["status"], row["void_why"], row["fails"], row["clauses"]))
row, _ = run("o2s", "S")
check("O2s client died once and swapped (the clean row): PASS, client_never_died False, deaths and swap asked of both ends", row["verdict"] == "PASS" and row["rep_vals"]["client_never_died"] is False and "c: " not in row["clauses"]["swap"]["detail"] and "c via swap" in row["clauses"]["swap"]["detail"] and "s via swap" in row["clauses"]["swap"]["detail"])
row, _ = run("o2s", "S", ("death2",))
check("O2s client died twice: `deaths` FAILS (REFUTED), as before", row["verdict"] == "REFUTED" and "deaths" in row["fails"])
row, _ = run("o2s", "S", ("nodeath",))
check("O2s server never died: VOID-NO-OUTAGE (no [RJ] death at the end the direction names), as before", row["status"] == "VOID-NO-OUTAGE" and "no [RJ] death" in row["void_why"])
row, _ = run("o2s", "S", ("cnodie", "nodeath"))
check("O2s with neither end dying: still VOID-NO-OUTAGE (the client's absence of a death is not a witness of the outage)", row["status"] == "VOID-NO-OUTAGE")
row, _ = run("o2s", "S", ("revive",))
check("O2s: both ends back by revival (gen 0, swaps 0, deaths 1, each end's return holding): `swap` passes via revival at both ends (registration 2, 6.3b)",
      row["rep_vals"]["swap_via"] == {"c": "revival", "s": "revival"} and "swap" not in row["fails"], (row["fails"], row["clauses"].get("swap"), row["rep_vals"]["swap_via"]))
row, _ = run("o2s", "S", ("revive", "cnodie"))
check("O2s: client never died AND the server revives: PASS (swap_via s: revival), no `return` clause is put at o2s (only the revival reads the server's return)", row["verdict"] == "PASS" and row["rep_vals"]["swap_via"] == {"s": "revival"} and "return" not in row["clauses"], (row["fails"], row["clauses"].keys()))
row, _ = run("o2s", "S", ("revive", "cnodie", "noback"))
check("O2s: a server gen-0 row WITHOUT its return fails swap (a revival needs the return reading)", "swap" in row["fails"], row["fails"])

# ── 4. witnesses: cands >= 2 counts only after the restore; the store-cap fix line ──
row, _ = run("o2", "SR1", ("cands2pre",))
t = score_text("rjO2", ledger([("o2", "SR1", ("cands2pre",))] * 12))
check("a second candidate DURING the blackout (cands:2 from the client's death verdict on) is not the race: cands_max reads 2, but the row has cands2_post False and the RJFIX witness stays GUARD-BLIND (rows_cands_ge2=0/12, cands2_at=-)", row["cands2_post"] is False and row["cands2_at"] is not None and row["rep_vals"]["c"]["cands"] == 2
      and "RJFIX stage=o2 witness=GUARD-BLIND cands_max=2 rows_cands_ge2=0/12 cands2_at=- displaced_sum=0" in t, [x for x in t.splitlines() if x.startswith("RJFIX stage")])
row, _ = run("o2", "SR1", ("cands2",))
check("cands:2 after the restore counts: cands2_post True, cands2_at at or after the restore, printed on the REJOINROW line", row["cands2_post"] is True and row["cands2_at"] >= row["t_off"] - 0.2 and f"cands2_at={row['cands2_at']}" in score_text("rjO2", ledger([("o2", "SR1", ("cands2",))])), (row["cands2_at"], row["t_off"]))
check("at the two-leg stages the client's last path never dies: CAPFIX reads GUARD-BLIND by construction (o2, o2s)", all(("CAPFIX stage=%s witness=GUARD-BLIND" % st) in score_text(pr.STAGE_PLAN[st], ledger(CLEAN_N[st])) for st in ("o2", "o2s")))

# ── two labels per outage stage: each seat's own scored arms, its own fs_over STOP, its own minimum of valid rows, its own smoke rows ──
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6))
check("a clean o2 prints TWO label lines, `arm=M` first (the rejoin decision) then `arm=S` (T-send's outage reading), no unlabeled REJOINSTAGE line for the stage", "REJOINSTAGE stage=o2 arm=M HOLDS" in t and "REJOINSTAGE stage=o2 arm=S HOLDS" in t and t.index("arm=M HOLDS") < t.index("arm=S HOLDS") and not [x for x in t.splitlines() if x.startswith("REJOINSTAGE stage=o2 ") and "arm=" not in x], [x for x in t.splitlines() if "REJOINSTAGE" in x])
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 11 + [("o2", "MR1", ("fsover",))] + [("o2", "BR1", ())] * 6))
check("fs_over > 0 on an M row stops the M label only (NOT SHOWN naming the row); the S label still HOLDS; FSOVER-REPORT counts it", "REJOINSTAGE stage=o2 arm=M NOT SHOWN -- STOP: fs_over > 0 on MR1" in t and "REJOINSTAGE stage=o2 arm=S HOLDS" in t and "FSOVER-REPORT stage=o2 S=0 M=1 B=0" in t, [x for x in t.splitlines() if "REJOINSTAGE" in x or "FSOVER" in x])
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 11 + [("o2", "SR1", ("fsover",))] + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ())] * 6))
check("fs_over > 0 on an S row stops the S label only; the M label (the rejoin decision) still HOLDS", "REJOINSTAGE stage=o2 arm=S NOT SHOWN -- STOP: fs_over > 0 on SR1" in t and "REJOINSTAGE stage=o2 arm=M HOLDS" in t, [x for x in t.splitlines() if "REJOINSTAGE" in x])
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 12 + [("o2", "BR1", ("fsover",))] * 6))
check("fs_over > 0 on a B row stops nothing (reported)", "REJOINSTAGE stage=o2 arm=M HOLDS" in t and "-- STOP" not in "".join(x for x in t.splitlines() if x.startswith("REJOINSTAGE")) and "REJOINSTAGE stage=o2 arm=S HOLDS" in t and "FSOVER-REPORT stage=o2 S=0 M=0 B=6" in t, [x for x in t.splitlines() if "REJOINSTAGE" in x])
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ("nodeath",))] * 12 + [("o2", "BR1", ())] * 6))
check("every M row VOID-NO-OUTAGE: `arm=M` GUARD-BLIND (the guard never saw its target), `arm=S` HOLDS: the labels are per seat", "REJOINSTAGE stage=o2 arm=M GUARD-BLIND" in t and "REJOINSTAGE stage=o2 arm=S HOLDS" in t, [x for x in t.splitlines() if "REJOINSTAGE" in x])
t = score_raw("rjO2", ledger([("o2", "SR1", ())] * 12 + [("o2", "MR1", ())] * 9 + [("o2", "MR1", ("short",))] * 3 + [("o2", "BR1", ())] * 6))
check("9 valid M rows of 12 (minimum 10): `arm=M` NOT SHOWN while `arm=S` HOLDS (the minimum is per scored arm of the seat)", "REJOINSTAGE stage=o2 arm=M NOT SHOWN" in t and "9 valid of 12" in t and "REJOINSTAGE stage=o2 arm=S HOLDS" in t)
t = score_raw("rjO1s", ledger([("o1s", a_, ()) for a_ in ("S-c2s", "S-s2c", "M-c2s", "M-s2c") for _ in range(6)] + [("o1s", a_, ()) for a_ in ("B-c2s", "B-s2c") for _ in range(3)]))
check("o1s: both seats HOLD at full n (S-c2s, S-s2c, M-c2s, M-s2c each 6 valid rows)", "REJOINSTAGE stage=o1s arm=M HOLDS" in t and "REJOINSTAGE stage=o1s arm=S HOLDS" in t, [x for x in t.splitlines() if "REJOINSTAGE" in x])
t = score_raw("rjO1s", ledger([("o1s", a_, ()) for a_ in ("S-c2s", "S-s2c", "M-c2s") for _ in range(6)] + [("o1s", "M-s2c", ())] * 4 + [("o1s", "M-s2c", ("stall",))] * 2))
check("o1s: the minimum is per direction AND per seat (M-s2c 4 valid of 6): `arm=M` NOT SHOWN, `arm=S` HOLDS", "REJOINSTAGE stage=o1s arm=M NOT SHOWN" in t and "REJOINSTAGE stage=o1s arm=S HOLDS" in t)
for stage_, arms_ in (("o2", ("SR1", "MR1")), ("o2s", ("S", "M")), ("o1s", ("S-c2s", "S-s2c", "M-c2s", "M-s2c")), ("o1v", ("S", "M"))):
    for arm_ in arms_:
        buf = io.StringIO()
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
            fh.write(ledger([(stage_, a_, ((("nofa",) if stage_ == "o2" else ("dwelllong",) if (stage_ == "o2s" or arm_.endswith("-c2s")) else ("lateback",)) if a_ == arm_ else ())) for a_ in pr.STAGE_ARMS[stage_]]))
        ok_ = s.smoke(pr.STAGE_PLAN[stage_], fh.name, buf) == 1 and f"REHEARSAL-FAIL {arm_} clause" in buf.getvalue()
        check(f"smoke {stage_}: every clause must HOLD on the scored {pr.arm_seat(arm_)} smoke row {arm_} (a clause that cannot be read or fails is REHEARSAL-FAIL naming it)", ok_, buf.getvalue()[-300:])
# ── CAPFIX needs every M and S row at 0 ──
CAP_ALL = [("o1v", "S", ())] * 6 + [("o1v", "M", ())] * 6
t = score_text("rjO1v", ledger(CAP_ALL + [("o1v", "B", ("fsover",))] * 3))
check("CAPFIX LIVE (o1v): B rows whose client dies at N = 1 read fs_over > 0 while every M and every S row reads 0: LIVE with the counts; the per-row store-cap reading (the client's cap before / after its death verdict) is printed",
      "CAPFIX stage=o1v witness=LIVE b_rows=3 b_fs_over=3 m_rows=6 m_fs_over=0 s_rows=6 s_fs_over=0" in t and "capfix[at=" in t and "cap_before=" in t and "cap_after=" in t, [x for x in t.splitlines() if "CAPFIX" in x])
t = score_text("rjO1v", ledger(CAP_ALL[:5] + [("o1v", "M", ("fsover",))] + CAP_ALL[6:] + [("o1v", "B", ("fsover",))] * 3))
t2 = score_text("rjO1v", ledger(CAP_ALL[:5] + [("o1v", "S", ("fsover",))] + CAP_ALL[6:] + [("o1v", "B", ("fsover",))] * 3))
check("CAPFIX GUARD-BLIND when an M row (or an S row) also reads fs_over > 0 (the fix did not hold), or when no B row does", "CAPFIX stage=o1v witness=GUARD-BLIND" in t and "m_fs_over=1" in t and "CAPFIX stage=o1v witness=GUARD-BLIND" in t2 and "s_fs_over=1" in t2
      and "CAPFIX stage=o1v witness=GUARD-BLIND b_rows=3 b_fs_over=0" in score_text("rjO1v", ledger(CAP_ALL + [("o1v", "B", ())] * 3)))
OS_ALL = [("o1s", a_, ()) for a_ in ("S-c2s", "S-s2c", "M-c2s", "M-s2c") for _ in range(6)]
t = score_text("rjO1s", ledger(OS_ALL + [("o1s", "B-s2c", ("fsover",))] * 3 + [("o1s", "B-c2s", ())] * 3))
t2 = score_text("rjO1s", ledger(OS_ALL + [("o1s", "B-s2c", ())] * 3 + [("o1s", "B-c2s", ("fsover",))] * 3))
check("CAPFIX at o1s counts only the B rows whose client dies (B-s2c): fs_over on B-s2c = LIVE, fs_over on B-c2s (the client keeps its leg) = GUARD-BLIND", "CAPFIX stage=o1s witness=LIVE b_rows=3 b_fs_over=3" in t and "CAPFIX stage=o1s witness=GUARD-BLIND b_rows=3 b_fs_over=0" in t2, ([x for x in t.splitlines() if "CAPFIX" in x], [x for x in t2.splitlines() if "CAPFIX" in x]))
check("CAPFIX-SUMMARY lists the four outage stages in the session's final", "CAPFIX-SUMMARY o2=GUARD-BLIND o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=GUARD-BLIND" in session(R_OK) and "CAPFIX-SUMMARY o2=GUARD-BLIND o2s=GUARD-BLIND o1s=GUARD-BLIND o1v=LIVE" in session(R_OK, over={"o1v": score_raw("rjO1v", ledger(CAP_ALL + [("o1v", "B", ("fsover",))] * 3))}))

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
