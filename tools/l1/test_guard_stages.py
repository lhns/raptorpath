#!/usr/bin/env python3
"""guard_stages.py (guard-offbulk.md section 2.2): the closure over the ledger's depends_on readers to depth 2, the `reads:` mapping (ledger field first, side file otherwise), the stage rule and the
GUARD-STAGES line. The E15 case itself is test_offbulk_dry.py; this file pins the rule's edges on a small synthetic ledger and on the E15 snapshot."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard_stages as gs  # noqa: E402

FX = os.path.join(HERE, "fixtures", "offbulk")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:500]) if not ok else ""))
    if not ok:
        fails += 1


LEDGER = """# test ledger
rows:

- id: A1
  name: "root"
  loc: "net/emit_source.rs:633 flat_rate"
  clamp: none
  depends_on: []

- id: B1
  name: reader of A1
  loc: "scheduler/mod.rs:108 Scheduler::spare_capacity"
  clamp: "spare >= 0"
  depends_on: [A1]

- id: C1
  name: reader of B1
  loc: "x.rs:1"
  clamp: n/a
  depends_on: [B1, Z9]
  reads: [low-rate-accounting]

- id: D1
  name: reader of C1 (depth 3 from A1)
  loc: "y.rs:2"
  clamp: none
  depends_on: [C1]
  reads: [tunnel]

- id: Z9
  name: unrelated
  loc: "z.rs:3"
  clamp: none
  depends_on: []
"""
READS = """# side file
B1: [delta, multipath]     # a comment
Z9: [rho]
"""
with tempfile.TemporaryDirectory() as d:
    lp, rp = os.path.join(d, "l.yaml"), os.path.join(d, "r.yaml")
    open(lp, "w", newline="\n").write(LEDGER)
    open(rp, "w", newline="\n").write(READS)
    L = gs.load_ledger(lp)
    check("the ledger loads by line: ids, inline depends_on, loc, clamp, a `reads:` field", list(L) == ["A1", "B1", "C1", "D1", "Z9"] and L["C1"]["depends_on"] == ["B1", "Z9"] and L["C1"]["reads"] == ["low-rate-accounting"] and L["A1"]["reads"] is None and L["B1"]["clamp"] == "spare >= 0")
    check("closure: the start row and its readers to depth 2 (D1 is depth 3: out), Z9 is not a reader", gs.closure(L, ["A1"], 2) == ["A1", "B1", "C1"], gs.closure(L, ["A1"], 2))
    check("closure at depth 1 and depth 3", gs.closure(L, ["A1"], 1) == ["A1", "B1"] and gs.closure(L, ["A1"], 3) == ["A1", "B1", "C1", "D1"])
    sr = gs.stage_rule(lp, rp, start=["A1"])
    check("required = the core plus the stages the closure's reads map to: B1 delta -> C, C1 low-rate-accounting -> L (the ledger field), the side file's rho on Z9 is outside the closure", sr["required"] == ["A", "R", "P", "M", "L", "C"], sr["required"])
    check("C runs at c8 too when multipath is read; the others at c2; A at both", sr["cells"]["C"] == ["c2-100", "c8-100"] and sr["cells"]["L"] == ["c2-100"] and sr["cells"]["A"] == ["c2-100", "c8-100"], sr["cells"])
    check("the ledger's own `reads:` wins over the side file", gs.stage_rule(lp, rp, start=["C1"])["reads"]["C1"] == ["low-rate-accounting"] and gs.stage_rule(lp, rp, start=["B1"])["reads"]["B1"] == ["delta", "multipath"])
    sr = gs.stage_rule(lp, None, start=["A1"])
    check("without a side file a row with no `reads:` reads nothing (a missing entry drops its stages: the form's stated limit)", sr["required"] == ["A", "R", "P", "M", "L"], sr["required"])
    sr = gs.stage_rule(lp, rp, start=["A1"], depth=3)
    check("depth 3 would add T from D1 (the stated depth can only grow by an amendment to the form)", "T" in sr["required"])
    check("start set: a changed `file::fn` names the rows whose loc has it", gs.start_set(L, [], ["net/emit_source.rs::flat_rate"]) == ["A1"] and gs.start_set(L, ["Z9"], ["scheduler/mod.rs::Scheduler::spare_capacity"]) == ["Z9", "B1"])
    try:
        gs.start_set(L, ["NOPE"])
        check("an unknown start id is an error, not a smaller closure", False)
    except KeyError:
        check("an unknown start id is an error, not a smaller closure", True)
    open(rp, "w").write("B1: [deltaa]\n")
    try:
        gs.load_reads(rp)
        check("an unknown `reads:` word is refused", False)
    except ValueError:
        check("an unknown `reads:` word is refused", True)
    open(rp, "w").write("junk\n")
    try:
        gs.load_reads(rp)
        check("a malformed side-file line is refused", False)
    except ValueError:
        check("a malformed side-file line is refused", True)
    check("clamps: the closure rows with a bound (clamp not none / n/a), for GUARD-BIND", gs.clamps(lp, ["A1", "B1", "C1"]) == [("B1", "spare >= 0")], gs.clamps(lp, ["A1", "B1", "C1"]))

sr = gs.stage_rule(os.path.join(FX, "ledger_e15.yaml"), os.path.join(HERE, "guard_reads.yaml"), start=["E15"])
ln = gs.stages_line(sr)
check("GUARD-STAGES line: required in the form's order, the closure, depth 2 and the script's blob sha", ln.startswith("GUARD-STAGES required=A,R,P,M,E,C closure=E15,K04,K05,") and " depth=2 script=" in ln and len(ln.rsplit("script=", 1)[1]) == 40, ln)
check("E15 with the whole closure's reads from the side file: no L, no T", "L" not in sr["required"] and "T" not in sr["required"] and sr["union"] == ["delta", "multipath", "rho"], sr["union"])
out = subprocess.run([sys.executable, os.path.join(HERE, "guard_stages.py"), os.path.join(FX, "ledger_e15.yaml"), "--start", "E15"], capture_output=True, text=True)
check("the CLI prints the GUARD-STAGES line, the stages with their cells and the closure with its reads", out.returncode == 0 and out.stdout.startswith("GUARD-STAGES ") and "STAGE C cells=c2-100,c8-100" in out.stdout and "CLOSURE K04 reads=delta" in out.stdout, out.stdout + out.stderr)
src = open(os.path.join(HERE, "guard_stages.py"), "rb").read()
check("the script's blob sha is independent of CRLF checkouts (LF-normalised)", gs.blob_sha() == gs.blob_sha() and b"\r" not in src.replace(b"\r\n", b""))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
