#!/usr/bin/env python3
"""Tests for s_rejoin.py on synthetic rows (stub_rows_rejoin.py): the parser, every VOID token firing on exactly its defect and not on a clean row, every absolute clause passing on a
clean S row and failing on a row built to violate just it, the B-row and rho 0.99 'reported' path, the void precedence, NOT SHOWN under the minimum, the stage / final labels, the
smoke and stops verbs, and the `row` CLI the battery calls. Run: python3 test_s_rejoin.py"""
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
    r = g.make_row(stage, arm, seed, defects, **kw)
    return s.analyse(stage, arm, seed, rep, r["rc"], r["drv"], r["cli"], r["srv"], r["blk"], sha, want_sha)


# ── the parser on real formats ──
r = g.make_row("o2", "SR1")
pc, ps = s.parse_log(r["cli"]), s.parse_log(r["srv"])
check("parse_log: [DIAG] fields (t, win len/cap, src, cum's second number, np, np_act) and [RJ] legs / refused; the server's own axis",
      len(pc["diag"]) > 400 and pc["diag"][0]["np"] == 2 and "cap" in pc["diag"][0] and pc["diag"][-1]["cum_b"] > 0 and pc["rj"] and pc["rj"][-1]["legs"][0]["deaths"] == 1 and "unread_dropped" in pc["rj"][-1]["legs"][0]
      and pc["rj"][-1]["refused"] == 0 and ps["diag"][0]["t"] > 37 and ps["rj"], (len(pc["diag"]), pc["rj"][-1:] if pc["rj"] else None))
real = "[DIAG] t=2.1s win=0/128 paused=0% good=0.0Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src=0sym/s cod=0sym/s cum=1/0/1 sidle=0ms/0/mx0ms cwnd=20 infl=0 np=2 np_act=2 rtt=50.0ms bdp100=521sym"
check("parse_log reads a [DIAG] line copied from a committed real log (docs/l1-raw)", s.parse_log(real)["diag"] == [{"t": 2.1, "len": 0, "cap": 128, "src": 0.0, "cum_b": 0, "np": 2, "np_act": 2}], s.parse_log(real))
rj_real = "[RJ] t=26.0s leg0=gen:0,deaths:1,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0 leg1=gen:0,deaths:0,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0 refused=0"
check("parse_log reads the engine's [RJ] format (quic.rs rejoin_readout)", s.parse_log(rj_real)["rj"][0]["legs"][0]["deaths"] == 1 and s.parse_log(rj_real)["rj"][0]["refused"] == 0)
two = "[DIAG] t=5.0s win=1/1 src=1sym/s cum=1/1/1 np=1 np_act=1\n[DIAG] t=0.2s win=1/1 src=1sym/s cum=1/9/1 np=1 np_act=1\n[DIAG] t=0.4s win=1/1 src=1sym/s cum=1/9/1 np=1 np_act=1\n"
check("parse_log keeps the LAST monotonic segment (a process that printed a warm-up axis and then the timed run's)", [d["t"] for d in s.parse_log(two)["diag"]] == [0.2, 0.4])

# ── clean rows: every stage and arm VALID; S rows PASS (scored) or REPORT (rho 0.99) ──
CLEAN = [("o2", "SR1", "PASS"), ("o2", "SR99", "REPORT"), ("o2", "BR1", "REPORT"), ("o2s", "S", "PASS"), ("o2s", "B", "REPORT"), ("o1s", "S-c2s", "PASS"), ("o1s", "S-s2c", "PASS"), ("o1s", "B-c2s", "REPORT"), ("o1s", "B-s2c", "REPORT")]
for stage, arm, want in CLEAN:
    row, tr = run(stage, arm)
    check(f"clean {stage} {arm}: VALID, {want}, no failed clause, no void token", row["status"] == "VALID" and row["verdict"] == want and not row["fails"], (row["status"], row["void_why"], row["verdict"], row["fails"], {k: v["detail"] for k, v in row["clauses"].items() if not v["ok"]}))
want_clauses = {("o2", "SR1"): {"return", "repair", "cap", "bytes", "refused", "complete"}, ("o2", "SR99"): {"return", "repair", "bytes", "refused", "complete"}, ("o2s", "S"): {"dwell", "refused", "complete"}, ("o1s", "S-c2s"): {"return", "complete", "refused", "complete"}}
for (stage, arm), want in want_clauses.items():
    row, _ = run(stage, arm)
    check(f"clean {stage} {arm}: exactly the clauses {sorted(want)} are evaluated (the cap clause at rho 1 only, repair / cap / bytes at o2 only, dwell at o2s, complete on every stage)", set(row["clauses"]) == want, sorted(row["clauses"]))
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
]
for tok, stage, arm, d, kw in VOID_CASES:
    row, tr = run(stage, arm, d, **kw)
    check(f"{tok} fires on {stage} {arm} {sorted(d) or 'sha mismatch'} (and no other token), the row verdict is VOID", row["status"] == tok and row["verdict"] == "VOID" and row["void_why"] and not row["clauses"], (row["status"], row["void_why"]))
check("every one of the five void tokens has a case above", {c[0] for c in VOID_CASES} == set(s.VOIDS), {c[0] for c in VOID_CASES})
# the void rules do not fire on the neighbouring clean rows
for stage, arm, _ in CLEAN:
    row, _ = run(stage, arm, sha="a" * 64, want_sha="a" * 64)
    check(f"{stage} {arm}: a clean row with its pinned sha is not void", row["status"] == "VALID")
# precedence: SHA > HARNESS > SHORT > STALL > NO-OUTAGE
check("precedence: sha mismatch beats a driver failure", run("o2", "SR1", ("rc127",), sha="a" * 64, want_sha="b" * 64)[0]["status"] == "VOID-SHA")
check("precedence: a harness fault beats a short row", run("o2", "SR1", ("rc127", "short"))[0]["status"] == "VOID-HARNESS")
check("precedence: a short row (the client ended inside the blackout, the injector TERM'd) is VOID-SHORT, not NO-OUTAGE", run("o2", "SR1", ("short", "nodeath"))[0]["status"] == "VOID-SHORT")
check("precedence: a stall beats a missing death", run("o2", "SR1", ("stall", "nodeath"))[0]["status"] == "VOID-STALL")
row, _ = run("o2", "SR1", ("cap_other",))
check("the np_act witness at the OTHER end is accepted and noted (np_end), not a void", row["status"] == "VALID" and row["np_end"] == {"s": "c"}, (row["status"], row["void_why"], row.get("np_end")))

# ── every absolute clause fails on a row built to violate just it ──
CLAUSE_CASES = [
    ("o2", "SR1", ("noback",), {"return", "cap"}, "the leg never comes back (the cap has nothing to be read against)"),
    ("o2", "SR1", ("lateback",), {"return"}, "back 4.8 s after the restore, past the 2.5 s bound"),
    ("o2", "SR1", ("norepair",), {"repair"}, "coded symbols flat between the client's death + 2 s and restore - 2 s"),
    ("o2", "SR1", ("caplow",), {"cap"}, "the cap stays at 500 of 800"),
    ("o2", "SR1", ("bytes",), {"bytes"}, "client rejoin bytes 65x"),
    ("o2", "SR1", ("refused",), {"refused"}, "refused=1"),
    ("o2s", "S", ("dwellshort",), {"dwell"}, "server dwell 0.5 s, below H - 2 ticks"),
    ("o2s", "S", ("dwelllong",), {"dwell"}, "server dwell 14 s, above H + 3 ticks + 2 RTT"),
    ("o2s", "S", ("refused",), {"refused"}, "refused=1"),
    ("o1s", "S-c2s", ("noback",), {"return"}, "the leg never comes back"),
    ("o1s", "S-s2c", ("lateback",), {"return"}, "late"),
    ("o1s", "S-c2s", ("dnf",), {"complete"}, "the transfer did not complete"),
    ("o2", "SR1", ("dnf",), {"complete"}, "a DNF summary on o2 fails complete too"),
    ("o2", "SR1", ("died",), {"complete"}, "the session dies 6 s after the restore (rc 1, no summary): REFUTED, not void"),
    ("o2s", "S", ("died",), {"complete"}, "same on o2s"),
    ("o1s", "S-s2c", ("died",), {"complete"}, "same on o1s"),
    ("o2", "SR1", ("rcfail",), {"complete"}, "rc 1 with a summary line: the transfer did not complete"),
    ("o2", "SR1", ("nosummary",), {"complete"}, "no summary line: the transfer did not complete"),
    ("o2", "SR1", ("died", "noback"), {"complete", "return", "cap"}, "died and the leg never came back: return false as well"),
]
for stage, arm, d, want, why in CLAUSE_CASES:
    row, tr = run(stage, arm, d)
    check(f"{stage} {arm} {list(d)}: VALID, REFUTED, failing exactly {sorted(want)} ({why})", row["status"] == "VALID" and row["verdict"] == "REFUTED" and set(row["fails"]) == want, (row["status"], row["void_why"], row["fails"], {k: v["detail"] for k, v in row["clauses"].items() if not v["ok"]}))
    check(f"... and the failing clause's detail names its numbers; the row has its [RJ] trace for the report", all(row["clauses"][k]["detail"] for k in want) and len(tr) > 0)
# the reported paths: the same violation is REPORTED, never REFUTED
for stage, arm, d in (("o2", "SR99", ("norepair",)), ("o2", "SR99", ("lateback",)), ("o2", "BR1", ("noback",)), ("o2s", "B", ("noback",)), ("o1s", "B-s2c", ("lateback",))):
    row, _ = run(stage, arm, d)
    check(f"{stage} {arm} {list(d)}: VALID and REPORT (rho 0.99 and B rows are never scored); the clause result is still listed for S", row["status"] == "VALID" and row["verdict"] == "REPORT"
          and (row["fails"] if arm == "SR99" else True), (row["verdict"], row["fails"]))
# a session that dies after the blackout: S REFUTED (never void), B reported only (VALID, so the rehearsal smoke reads the stamps / np witness alone)
for stage, arm in (("o2", "BR1"), ("o2s", "B"), ("o1s", "B-c2s")):
    row, _ = run(stage, arm, ("died",))
    check(f"{stage} {arm} died after the blackout: VALID and REPORT, completed=False, np witness read (not void)", row["status"] == "VALID" and row["verdict"] == "REPORT" and row["completed"] is False and row["np_end"] and row["rj_lines"] == {"c": 0, "s": 0}, (row["status"], row["void_why"]))
row, _ = run("o2", "SR1", ("died",))
check("a died S row names the death in the complete clause and still carries its [RJ] trace", "did not complete" in row["clauses"]["complete"]["detail"] and "rc 1" in row["clauses"]["complete"]["detail"] and row["rj_lines"]["c"] > 0)
row, _ = run("o2", "SR1", ("died", "forced"))
check("a TERM-forced restore on a row that did not complete is the session dying inside the blackout: VALID, REFUTED via complete", row["status"] == "VALID" and row["verdict"] == "REFUTED" and "complete" in row["fails"] and row["died_in_blackout"] is True and "inside the blackout" in row["clauses"]["complete"]["detail"], (row["status"], row["void_why"], row["fails"]))
check("a TERM-forced restore on a row that completed is still VOID-NO-OUTAGE", run("o2", "SR1", ("forced",))[0]["status"] == "VOID-NO-OUTAGE")
check("a died row before the death verdict (no [RJ] death inside onset + H + 2 ticks) is VOID-NO-OUTAGE, not a refutation", run("o2", "SR1", ("died", "nodeath"))[0]["status"] == "VOID-NO-OUTAGE")
row, _ = run("o2", "SR1", ("short",))
check("an S row that ENDS EARLY WITH a summary is VOID-SHORT (the return cannot be read)", row["status"] == "VOID-SHORT")
row, _ = run("o2", "SR99", ("caplow",))
check("the cap clause is not asserted at rho 0.99 (the ratio is reported)", "cap" not in row["clauses"] and row["rep_vals"]["cap_ratio"] is not None and row["rep_vals"]["cap_ratio"] < 0.95, (row["clauses"].keys(), row["rep_vals"].get("cap_ratio")))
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


def score_text(plan, text):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(text)
    buf = io.StringIO()
    s.score(plan, fh.name, buf)
    os.unlink(fh.name)
    return buf.getvalue()


ok_o2 = [("o2", "SR1", ())] * 12 + [("o2", "SR99", ())] * 6 + [("o2", "BR1", ())] * 6
t = score_text("rjO2", ledger(ok_o2))
check("o2 with 12 clean S rho 1 rows: REJOINSTAGE HOLDS; the tokens REJOINREPORT / REJOINROW / REJOINVOIDS are printed", "REJOINSTAGE stage=o2 HOLDS" in t and "REJOINREPORT stage=o2 arm=SR1" in t and "REJOINROW" in t and "REJOINVOIDS stage=o2" in t, t[-400:])
t = score_text("rjO2", ledger(ok_o2[:11] + [("o2", "SR1", ("lateback",))] + ok_o2[12:]))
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
    open(p, "w").write(f"REJOINSTAGE stage={st} {lab}\n")
    paths.append(p)


def final_of(labels):
    ps = []
    for st, lab in labels:
        p = os.path.join(d, "f" + st + ".txt")
        open(p, "w").write(f"REJOINSTAGE stage={st} {lab}\n")
        ps.append(p)
    buf = io.StringIO()
    s.final(ps, buf)
    return buf.getvalue()


check("final: all HOLDS -> HOLDS", final_of([("o2", "HOLDS"), ("o2s", "HOLDS"), ("o1s", "HOLDS")]).startswith("REJOINFINAL HOLDS"))
check("final: one REFUTED -> REFUTED", final_of([("o2", "HOLDS"), ("o2s", "REFUTED"), ("o1s", "NOT SHOWN")]).startswith("REJOINFINAL REFUTED"))
check("final: no REFUTED, one NOT SHOWN -> NOT SHOWN", final_of([("o2", "HOLDS"), ("o2s", "NOT SHOWN"), ("o1s", "HOLDS")]).startswith("REJOINFINAL NOT SHOWN"))
check("final: a stage that was never scored (cut, ABORT-BUDGET) -> NOT SHOWN, listed UNREAD", "NOT SHOWN" in final_of([("o2", "HOLDS"), ("o2s", "HOLDS")]) and "o1s=UNREAD" in final_of([("o2", "HOLDS"), ("o2s", "HOLDS")]))

check("final: a stage whose score file does not exist (never started, ABORT-BUDGET) reads UNREAD and the session NOT SHOWN, no crash",
      (lambda b: (s.final([os.path.join(d, "o2.txt"), os.path.join(d, "nonexistent.txt")], b), b.getvalue())[1])(io.StringIO()).startswith("REJOINFINAL NOT SHOWN"))

# ── smoke ──
buf = io.StringIO()
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write(ledger([("o2", "SR1", ()), ("o2", "SR99", ()), ("o2", "BR1", ())]))
check("smoke o2: S rho 1 / S rho 0.99 / B rho 1, each VALID, [RJ] on the S rows and none on the B row: SMOKE-PASS", s.smoke("rjO2", fh.name, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
for tag, rows, want in (("a void smoke row", [("o2", "SR1", ()), ("o2", "SR99", ("nodeath",)), ("o2", "BR1", ())], "VOID-NO-OUTAGE"),
                        ("a missing arm", [("o2", "SR1", ()), ("o2", "BR1", ())], "SR99: no row"),
                        ("B printing [RJ] (not main's build)", [("o2", "SR1", ()), ("o2", "SR99", ()), ("o2", "BR1", ("bpr",))], "B printed [RJ]")):
    buf = io.StringIO()
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
        fh.write(ledger(rows))
    check(f"smoke: {tag} -> SMOKE-FAIL naming it", s.smoke("rjO2", fh.name, buf) == 1 and "SMOKE-FAIL" in buf.getvalue() and want in buf.getvalue(), buf.getvalue())
S_NO_RJ = ledger([("o2", "SR1", ()), ("o2", "SR99", ()), ("o2", "BR1", ())]).replace("RJROW ", "RJROW ")
row_s, _ = run("o2", "SR1")
row_s["rj_lines"] = {"c": 0, "s": 0}
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write("RJROW " + json.dumps(row_s) + "\n" + "\n".join("RJROW " + json.dumps(run("o2", a)[0]) for a in ("SR99", "BR1")) + "\n")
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

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
