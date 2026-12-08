#!/usr/bin/env python3
"""Tests for s_brake_dial.py (the brake-dial guard's row parser, void rules, clauses and decision) on the stub rows of stub_rows_brake_dial.py: the clean session, every witness and void rule, the HARD line's
band arithmetic at its edges, the scored stages' findings, the minimum-rows rule and the decision text.
Run: python3 test_s_brake_dial.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_brake_dial as pb  # noqa: E402
import s_brake_dial as sb  # noqa: E402
import stub_rows_brake_dial as g  # noqa: E402

fails = 0
TMP = tempfile.mkdtemp(prefix="bd-s-")


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


def row_of(stage, arm, defects=(), **over):
    r = g.make_row(stage, arm, "101", defects, 1, **over)
    row, _ = sb.analyse(stage, arm, "101", 1, r["rc"], r["drv"], r["cli"], r["srv"])
    return row


def score_of(stage, **kw):
    """-> (the stage's score text, its BDSTAGE label)."""
    path = os.path.join(TMP, f"{stage}-{len(os.listdir(TMP))}.ledger")
    open(path, "w").write(g.ledger(stage, **kw))
    buf = io.StringIO()
    rc = sb.score(pb.STAGE_PLAN[stage], path, buf)
    txt = buf.getvalue()
    lab = [ln for ln in txt.splitlines() if ln.startswith("BDSTAGE ")]
    return rc, txt, (lab[0].split(" ", 2)[2] if lab else None)


def decide(texts):
    paths = []
    for st, t in texts.items():
        p = os.path.join(TMP, f"score-{st}-{len(os.listdir(TMP))}.txt")
        open(p, "w").write(t)
        paths.append(p)
    buf = io.StringIO()
    sb.final(paths, buf)
    return buf.getvalue()


def label_of(stage, **kw):
    return score_of(stage, **kw)[2]


def decision(txt):
    return [ln for ln in txt.splitlines() if ln.startswith("BD-DECISION")][0]


# ── the clean session ──
clean = {st: score_of(st) for st in pb.STAGES}
check("clean session: every stage scores rc 0 and reads HOLDS (IA, IR, Irho) / WITNESS-HOLDS (MA, MR)",
      all(rc == 0 for rc, _, _ in clean.values()) and {st: lab for st, (_, _, lab) in clean.items()} == {"ia": "HOLDS", "ir": "HOLDS", "irho": "HOLDS", "ma": "WITNESS-HOLDS", "mr": "WITNESS-HOLDS"},
      {st: lab for st, (_, _, lab) in clean.items()})
fin = decide({st: t for st, (_, t, _) in clean.items()})
check("clean session: BD-DECISION MERGE-OK, five BD-FINAL lines, no finding", decision(fin) == "BD-DECISION MERGE-OK" and fin.count("BD-FINAL") == 5 and "BDFINDING" not in fin, fin)
check("clean session: every HARD clause is `ok`, none UNREAD", all(f"{c}=ok" in clean["ia"][1] for c in ("goodput", "cs", "inorder_ms", "spare_bind")) and "UNREAD" not in "".join(t for _, t, _ in clean.values()),
      clean["ia"][1][:1500])
check("score text carries the pieces the envelope greps: BDREPORT, BDVOIDS, BDCLAUSE, BDECHO, BDMEDIAN, BDSTAGE", all(k in clean["ia"][1] for k in ("BDREPORT stage=ia plan=bdIA", "BDVOIDS", "BDCLAUSE", "BDECHO", "BDMEDIAN", "BDSTAGE")))

# ── the readings of a row ──
r = row_of("ia", "S")
check("reading: coded share is cod / (src + cod) at the last growth tick (0.0122), goodput the summary's mean_mbps, end the last growing tick",
      abs(r["cs"] - 0.0122) < 2e-4 and r["goodput"] == 90.6 and r["end"] is not None and abs(r["end"] - 53.0) < 0.6, (r["cs"], r["goodput"], r["end"]))
check("reading: spare_bind is the median over [HOFF] p0 spare_bind at t >= 2 s (0.979); full_share / full_time are read on S", r["spare_bind"] == 0.979 and r["full_share"] == 0.95 and r["full_time"] == 0.94, (r["spare_bind"], r["full_share"]))
check("reading: in-order delay from threadp1_parse (about 47 ms)", r["inorder_ms"] is not None and 40 < r["inorder_ms"] < 55, r["inorder_ms"])
cli = g.make_row("ia", "S")["cli"].replace("spare_bind=0.979", "spare_bind=0.500", 1)      # the first [HOFF] line (t = 1.0 s) is before the start-up cut
check("reading: a [HOFF] line before t = 2 s does not move the median", sb.readings(cli)["spare_bind"] == 0.979)
check("reading: B has no full_share / full_time (None, reported only)", row_of("ia", "B")["full_share"] is None and row_of("ia", "B")["full_time"] is None)
rr = row_of("irho", "S")
check("Irho row: never completes (dnf, goodput 0) yet VALID; its goodput reading is the sending-phase rate over source symbols (1400 sym/s) and its end the last growth tick (about 59.5 s, not the 150 s timeout)",
      rr["status"] == "VALID" and rr["dnf"] and not rr["completed"] and rr["goodput"] == 0.0 and abs(rr["send_rate"] - 1400.0) < 4 and abs(rr["end"] - 59.5) < 0.6 and rr["wr"]["cli"] is False, (rr["status"], rr["send_rate"], rr["end"], rr["wr"]))
check("a timed-out rho = 1 row is VALID with goodput 0 (counts against S), not a void", row_of("ir", "S", ("dnf",))["status"] == "VALID" and row_of("ir", "S", ("dnf",))["goodput"] == 0.0)

# ── the echo witness ──
check("echo parse: the colour codes of a real log are stripped; turn=64 pack_hold_us=0 on IA, 1 / 1000 on IR and Irho, 8 / 500 on MA and MR",
      all(row_of(st, "S")["echo"]["cli"] == [pb.ECHO_WANT[st]] and row_of(st, "S")["echo_ok"] for st in pb.STAGES), {st: row_of(st, "S")["echo"] for st in pb.STAGES})
rn = row_of("ia", "S", ("noecho",))
check("an S row without the echo is VOID-WITNESS (replaceable)", rn["status"] == "VOID-WITNESS" and "turn from the dial" in rn["void_why"], rn["status"])
rw = row_of("ia", "S", ("badecho",))
check("an S row with other values is VALID with echo_ok false (not a void, so never replaced)", rw["status"] == "VALID" and rw["echo_ok"] is False and rw["echo"]["cli"] == [(7, 0)], (rw["status"], rw["echo"]))
rs = row_of("ia", "S", ("echo_srv_bad",))
check("an echo with other values at the SERVER end also fails the row's echo", rs["status"] == "VALID" and rs["echo_ok"] is False)
rb = row_of("ia", "B", ("becho",))
check("a B row that prints the echo is VOID-SEAT; so is a P row; so is a B row with full_share=", rb["status"] == "VOID-SEAT" and row_of("ia", "Bp", ("becho",))["status"] == "VOID-SEAT" and row_of("ia", "B", ("bfull",))["status"] == "VOID-SEAT")
check("clean B and P rows print no echo and are VALID", row_of("ia", "B")["status"] == "VALID" and row_of("ia", "Bp")["status"] == "VALID" and row_of("ia", "B")["echo_ok"] is None)
check("two echo lines (warm-up and timed run): both must hold; one wrong value fails the row", sb.echoes(g._echo(64, 0) + "\n" + g._echo(64, 0)) == [(64, 0), (64, 0)] and sb.echoes(g._echo(64, 0) + "\n" + g._echo(8, 500)) == [(64, 0), (8, 500)])

# ── the usual row voids ──
for label, arm, defects, want in (("gate leak (client RWM_HOFF_GATE=0)", "S", ("gateleak",), "VOID-MACHINE-ROW"), ("controller leak", "B", ("ccleak",), "VOID-MACHINE-ROW"), ("no [GATES]", "S", ("nogates",), "VOID-WITNESS"),
                                  ("no [HOFF] gate=on", "B", ("nohoff",), "VOID-WITNESS"), ("no client [DIAG]", "B", ("nodiag",), "VOID-HARNESS"), ("driver rc 127", "S", ("rc127",), "VOID-HARNESS"),
                                  ("rho witness wrong (rho 1 row says false)", "S", ("wrongrho",), "VOID-RHO"), ("the stage's RWM_DELTA did not reach a B row", "B", ("nodelta",), "VOID-WITNESS")):
    check(f"void: {label} -> {want}", row_of("ir", arm, defects)["status"] == want, row_of("ir", arm, defects)["status"])
rn_ = row_of("ir", "B", ("norho",))
check("a log without the perf configuration line is NOT a void (a trimmed log must not void every row): it is VALID, rho_witness false, and counted in BDREPORT", rn_["status"] == "VALID" and rn_["rho_witness"] is False and row_of("ir", "B")["rho_witness"] is True
      and "rho_witness=12" in clean["ir"][1])
check("delta witness: MA and MR rows (B too) echo RWM_DELTA=5, the named points `unset`; the other value is VOID-WITNESS on every arm and stage",
      all(row_of(st, a)["status"] == "VALID" for st in pb.STAGES for a in pb.STAGE_ARMS[st]) and all(row_of(st, a, ("nodelta",))["status"] == "VOID-WITNESS" and "RWM_DELTA" in row_of(st, a, ("nodelta",))["void_why"] for st in pb.STAGES for a in pb.STAGE_ARMS[st]))
check("the stub echo carries the colour codes of a real log (the strip runs): ESC bytes in the line, turn= only after the strip", chr(27) in g._echo(64, 0) and "turn=64" not in g._echo(64, 0) and "turn=64" in sb.clean(g._echo(64, 0)))
check("void: the Irho row's rho witness wants false (a rho = 1 log there is VOID-RHO)", row_of("irho", "S", ("wrongrho",))["status"] == "VOID-RHO")
r = g.make_row("ir", "S")
row, _ = sb.analyse("ir", "S", "101", 1, 0, r["drv"], r["cli"], r["srv"], "a" * 64, "b" * 64)
check("void: a row binary sha that is not the seat's pin is VOID-SHA (first rule)", row["status"] == "VOID-SHA")

# ── the HARD line: edges ──
IA_B = {"goodput": 90.5, "cs": 0.0120, "inorder_ms": 47.0, "spare_bind": 0.980}


def ia_label(s=None, bp=None, stage="ia", n_s=None):
    over = {}
    for rep in range(1, 13):
        if s:
            over[("S", rep)] = {"goodput": s.get("goodput", CLEAN_GP[stage]), **{k: v for k, v in s.items() if k != "goodput"}}
        if bp:
            over[("Bp", rep)] = bp
    rc, txt, lab = score_of(stage, over=over)
    return lab, txt


CLEAN_GP = {"ia": 90.6, "ir": 74.7}
lab, txt = ia_label({"goodput": 90.5 * 1.0095})
check("HARD IA: S goodput +0.95 % (inside the 1 % floor) HOLDS", lab == "HOLDS", txt[-900:])
lab, txt = ia_label({"goodput": 90.5 * 1.0125})
check("HARD IA: S goodput +1.25 % (outside the floor and B' spread 0.22 %) is HARD-FAIL on goodput", lab.startswith("HARD-FAIL") and "goodput" in lab, lab)
lab, txt = ia_label({"goodput": 90.5 * 1.0125}, bp={"goodput": 90.5 * 1.02})
check("HARD IA: the same S +1.25 % with B' +2 % (a wide A/A spread) HOLDS: the bound is max(|B'/B - 1|, floor)", lab == "HOLDS", lab)
lab, txt = ia_label({"cs": 0.0120 + 0.0019})
check("HARD IA: coded share +0.0019 (absolute, inside 0.002) HOLDS", lab == "HOLDS", lab)
lab, txt = ia_label({"cs": 0.0120 + 0.0030})
check("HARD IA: coded share +0.0030 is HARD-FAIL (cs)", lab.startswith("HARD-FAIL") and "cs:" in lab, lab)
lab, txt = ia_label({"inorder_ms": 47.0 * 0.91})
check("HARD IA: in-order delay -9 % (inside 10 %) HOLDS", lab == "HOLDS", lab)
lab, txt = ia_label({"inorder_ms": 47.0 * 1.15})
check("HARD IA: in-order delay +15 % is HARD-FAIL (inorder_ms)", lab.startswith("HARD-FAIL") and "inorder_ms" in lab, lab)
lab, txt = ia_label({"spare_bind": 0.980 - 0.018})
check("HARD IA: spare_bind -0.018 (absolute, inside 0.02) HOLDS", lab == "HOLDS", lab)
lab, txt = ia_label({"spare_bind": 0.980 - 0.060})
check("HARD IA: spare_bind -0.060 is HARD-FAIL (spare_bind)", lab.startswith("HARD-FAIL") and "spare_bind" in lab, lab)
lab, txt = ia_label({"goodput": 90.5 * 0.95})
fin = decide({"ia": txt, **{st: clean[st][1] for st in ("ir", "irho", "ma", "mr")}})
check("an IA HARD-line failure outside the B'/B spread: the session decision is STOP naming IA HARD-FAIL", decision(fin).startswith("BD-DECISION STOP -- IA HARD-FAIL") and "MERGE-OK" not in fin, decision(fin))
lab, _ = ia_label({"goodput": 74.6 * 1.03}, stage="ir")
check("HARD IR: S goodput +3 % is HARD-FAIL", lab.startswith("HARD-FAIL"), lab)
# Irho (no P arm): send_rate 2 %, cs 0.005, spare_bind 0.01 against the floor itself
ov = lambda **k: {("S", rep): k for rep in range(1, 13)}  # noqa: E731
check("HARD Irho: send_rate +1.5 % HOLDS, +2.5 % is HARD-FAIL", label_of("irho", over=ov(send_rate=1400.0 * 1.015)) == "HOLDS" and label_of("irho", over=ov(send_rate=1400.0 * 1.025)).startswith("HARD-FAIL"))
check("HARD Irho: coded share +0.004 HOLDS, +0.006 is HARD-FAIL", label_of("irho", over=ov(cs=0.1500 + 0.004)) == "HOLDS" and label_of("irho", over=ov(cs=0.1500 + 0.006)).startswith("HARD-FAIL"))
check("HARD Irho: spare_bind +0.008 HOLDS, +0.012 is HARD-FAIL", label_of("irho", over=ov(spare_bind=0.005 + 0.008)) == "HOLDS" and label_of("irho", over=ov(spare_bind=0.005 + 0.012)).startswith("HARD-FAIL"))
# a wrong echo fails the stage at any n, and a replacement never hides it
lab = label_of("ir", defects={("S", 3): ("badecho",)})
check("a single S row with other echo values fails the stage's line (HARD-FAIL naming the echo), whatever the medians say", lab.startswith("HARD-FAIL") and "echo" in lab, lab)

# ── the scored stages ──
ma_over = lambda **k: {("S", rep): k for rep in range(1, 13)}  # noqa: E731
rc, txt, lab = score_of("ma", over=ma_over(goodput=90.5 * 0.90))
check("MA band miss (goodput S/B 0.90 < 0.94) with the witness holding: a FINDING, the stage still reads WITNESS-HOLDS", lab == "WITNESS-HOLDS" and "BDFINDING stage=ma goodput" in txt, (lab, txt[-700:]))
fin = decide({st: (txt if st == "ma" else clean[st][1]) for st in pb.STAGES})
check("MA band miss: the session decision stays MERGE-OK and the finding is carried into BD-FINDING", decision(fin) == "BD-DECISION MERGE-OK" and "BDFINDING stage=ma" in fin, fin)
rc, txt, lab = score_of("mr", over=ma_over(spare_bind=0.60))
check("MR S spare_bind 0.60 above its band [0.12, 0.45]: WITNESS-FAIL naming spare_bind (not a finding), BD-DECISION STOP", lab.startswith("WITNESS-FAIL") and "spare_bind" in lab and "BDFINDING stage=mr spare_bind" not in txt
      and decision(decide({st: (txt if st == "mr" else clean[st][1]) for st in pb.STAGES})).startswith("BD-DECISION STOP -- MR WITNESS-FAIL"), lab)
rc, txt, lab = score_of("ma", over=ma_over(spare_bind=0.30))
check("MA S spare_bind 0.30 below its band [0.35, 0.70]: WITNESS-FAIL", lab.startswith("WITNESS-FAIL"), lab)
check("MA S spare_bind at the band edges 0.35 and 0.70 holds", label_of("ma", over=ma_over(spare_bind=0.35)) == "WITNESS-HOLDS" and label_of("ma", over=ma_over(spare_bind=0.70)) == "WITNESS-HOLDS")
rc, txt, lab = score_of("ma", over=ma_over(cs=0.0120 * 7.5))
check("MA coded share S/B 7.5 above [1.8, 6]: FINDING", "BDFINDING stage=ma cs" in txt and lab == "WITNESS-HOLDS")
check("clean MA / MR readings sit inside every band (no finding)", "BDFINDING" not in clean["ma"][1] + clean["mr"][1])
lab = label_of("ma", defects={("S", 5): ("badecho",)})
check("MA witness failure (one S row echoes turn=7): WITNESS-FAIL", lab.startswith("WITNESS-FAIL"), lab)
fin = decide({st: (score_of("ma", defects={("S", 5): ("badecho",)})[1] if st == "ma" else clean[st][1]) for st in pb.STAGES})
check("MA witness failure: the decision is STOP (the merge stops)", decision(fin).startswith("BD-DECISION STOP -- MA WITNESS-FAIL"), decision(fin))
check("MA / MR report the in-order delay and the full reading beside the label (BDREPORTED)", "BDREPORTED stage=ma inorder_ms" in clean["ma"][1] and "full_share S=0.950" in clean["ma"][1])

# ── minimum valid rows, truncation, a missing stage ──
lab = label_of("ia", defects={("S", r): ("noecho",) for r in (1, 2, 3)})
check("IA with 3 S rows void (9 valid < 10): NOT SHOWN", lab.startswith("NOT SHOWN") and "S: 9 valid" in lab, lab)
lab = label_of("ia", defects={("S", r): ("noecho",) for r in (1, 2)})
check("IA with 2 S rows void (10 valid): still scored, HOLDS", lab == "HOLDS", lab)
fin = decide({st: (score_of("ia", defects={("S", r): ("noecho",) for r in (1, 2, 3)})[1] if st == "ia" else clean[st][1]) for st in pb.STAGES})
check("a NOT SHOWN stage is never MERGE-OK: the decision is STOP naming it", decision(fin).startswith("BD-DECISION STOP -- IA NOT SHOWN"), decision(fin))
rc, txt, lab = score_of("mr", truncated=True)
check("a battery cut at LD_HARD reads NOT SHOWN (TRUNCATED), never a label", lab.startswith("NOT SHOWN") and "TRUNCATED" in lab, lab)
fin = decide({st: clean[st][1] for st in ("ia", "ir", "ma", "mr")})
check("a stage that did not run (no score line) is STOP, NOT RUN", decision(fin).startswith("BD-DECISION STOP -- Irho NOT RUN"), decision(fin))
lab = label_of("ia", defects={("Bp", r): ("becho",) for r in (1, 2, 3)})
check("VOID-SEAT rows count against the minimum (B' 9 valid): NOT SHOWN", lab.startswith("NOT SHOWN") and "Bp: 9 valid" in lab, lab)
lab = label_of("ia", defects={("B", 1): ("becho",)})
check("the one VOID-SEAT row (11 valid B rows) does not stop the stage", lab == "HOLDS", lab)
# an UNREAD reading (a B median of 0 in-order delay cannot form a ratio) is NOT SHOWN, never a pass
lab = label_of("ia", over={("B", r): {"inorder_ms": 0.0} for r in range(1, 13)} | {("Bp", r): {"inorder_ms": 0.0} for r in range(1, 13)} | {("S", r): {"inorder_ms": 0.0} for r in range(1, 13)})
check("an unreadable ratio (B in-order delay 0) reads NOT SHOWN (UNREAD), not HOLDS and not a crash", lab.startswith("NOT SHOWN") and "unread" in lab, lab)

# ── replaceability (plan_brake_dial.replace reads the same ledger) ──
led = os.path.join(TMP, "repl.ledger")
rows = [row_of("ia", "S", ("noecho",)), row_of("ia", "S", ("badecho",))]
for i, rw_ in enumerate(rows):
    rw_["seed"], rw_["rep"] = "100", str(i + 1)
open(led, "w").write("\n".join("RJROW " + json.dumps(x, sort_keys=True) for x in rows) + "\n")
check("replace: a VOID-WITNESS slot is re-run once; a wrong-echo slot (VALID) never is",
      pb.replace("bdIA", led, "c2-100", "S", "100", "1") == 0 and pb.replace("bdIA", led, "c2-100", "S", "100", "2") == 1)

# ── the CLI row call (the battery's) ──
d = tempfile.mkdtemp(prefix="bd-row-")
r = g.make_row("ma", "S")
for k in ("drv", "cli", "srv"):
    open(os.path.join(d, k), "w").write(r[k])
env = dict(os.environ, LD_PLAN="bdMA", LD_SHA_S="f" * 64)
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_brake_dial.py"), "row", "c2-100", "S", "101", "1", "0", "88", os.path.join(d, "drv"), os.path.join(d, "cli"), os.path.join(d, "srv"), "0", "f" * 64], capture_output=True, text=True, env=env)
line = cp.stdout.strip()
js = json.loads(line[len("RJROW "):]) if line.startswith("RJROW ") else {}
check("battery row call: prints one RJROW line with the arm, seat S, status VALID, echo_ok and the wall", cp.returncode == 0 and js.get("arm") == "S" and js.get("seat") == "S" and js.get("status") == "VALID" and js.get("echo_ok") is True and js.get("wall") == 88, cp.stdout + cp.stderr)
env["LD_SHA_S"] = "e" * 64
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_brake_dial.py"), "row", "c2-100", "S", "101", "1", "0", "88", os.path.join(d, "drv"), os.path.join(d, "cli"), os.path.join(d, "srv"), "0", "f" * 64], capture_output=True, text=True, env=env)
check("battery row call: a row sha that differs from LD_SHA_<seat> is VOID-SHA", '"status": "VOID-SHA"' in cp.stdout, cp.stdout[:300])
env["LD_SHA_P"] = "d" * 64
cp = subprocess.run([sys.executable, os.path.join(HERE, "s_brake_dial.py"), "row", "c2-100", "Bp", "101", "1", "0", "88", os.path.join(d, "drv"), os.path.join(d, "cli"), os.path.join(d, "srv"), "0", "c" * 64], capture_output=True, text=True, env=env)
check("battery row call: the B' arm is checked against seat P's pin", '"status": "VOID-SHA"' in cp.stdout and '"seat": "P"' in cp.stdout, cp.stdout[:300])

# ── smoke and stops ──
sm = os.path.join(TMP, "smoke.log")
open(sm, "w").write("\n".join(f"RJROW {json.dumps(dict(row_of('ir', a), seed=sd, rep=str(rp)), sort_keys=True)}" for _, _, a, sd, rp in pb.smoke_table("ir")) + "\n")
buf = io.StringIO()
check("smoke: every arm VALID, the S echo right, no B echo -> SMOKE-PASS rc 0", sb.smoke("bdIR", sm, buf) == 0 and "SMOKE-PASS" in buf.getvalue(), buf.getvalue())
open(sm, "w").write("\n".join(f"RJROW {json.dumps(dict(row_of('ir', a, ('badecho',) if a == 'S' else ()), seed=sd, rep=str(rp)), sort_keys=True)}" for _, _, a, sd, rp in pb.smoke_table("ir")) + "\n")
buf = io.StringIO()
check("smoke: an S row with the wrong echo is SMOKE-FAIL (the rehearsal stops before any scored row)", sb.smoke("bdIR", sm, buf) == 1 and "SMOKE-FAIL" in buf.getvalue() and "echo" in buf.getvalue(), buf.getvalue())
open(sm, "w").write("\n".join(f"RJROW {json.dumps(dict(row_of('ir', a, ('becho',) if a == 'B' else ()), seed=sd, rep=str(rp)), sort_keys=True)}" for _, _, a, sd, rp in pb.smoke_table("ir")) + "\n")
buf = io.StringIO()
check("smoke: a B row that prints the echo (VOID-SEAT) is SMOKE-FAIL", sb.smoke("bdIR", sm, buf) == 1 and "VOID-SEAT" in buf.getvalue(), buf.getvalue())
led = os.path.join(TMP, "stops.ledger")
open(led, "w").write(g.ledger("ir", defects={("S", 2): ("noecho",)}))
buf = io.StringIO()
sb.stops("bdIR", led, buf)
check("stops: STOPS-BD names the slot without a valid row", buf.getvalue().startswith("STOPS-BD") and "slots-without-a-valid-row" in buf.getvalue(), buf.getvalue())

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
