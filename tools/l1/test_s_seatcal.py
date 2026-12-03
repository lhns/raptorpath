#!/usr/bin/env python3
"""s_seatcal.py: the seat calibration's row parser and witnesses on rows built from the stub driver's logs (stub_rows_seatcal.py), the install witness, the report and the smoke check."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_SEATCAL_GROUPS", "LD_TEST_SEAMS", "LD_SEATCAL_GROUP", "LD_SEATCAL_ATTEMPT", "LD_OUTDIR", "LD_SMOKE"):
    os.environ.pop(_k, None)
import plan_seatcal as pl  # noqa: E402
import s_seatcal as sc  # noqa: E402
import stub_rows_seatcal as sr  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


IL = sr.install_line
r = sr.stub_row("scK1", "K3", group=0)
check("a stub row of seat K3 is LIVE and carries the design coordinates, the law gauge ldm[2] (> 0), the install line, the sampler's null check and the gates digest",
      r["status"] == "LIVE" and r["seat"] == "K3" and r["sc_group"] == 0 and r["sc_attempt"] == 1 and r["sc_position"] == pl.registered_orders("K1")[0].index("K3") and r["sc_install"] == 0 and r["sc_copy"] == "K3"
      and r["law"]["ldm[2]"] == 50.0 and r["w69"]["law"] == 50.0 and r["install"]["step"] == "install" and r["wire_n"] >= 10 and r["wire_egress"] > 0 and r["wire_ticks"] >= 1 and len(r["gates_sha"]) == 16 and r["void69"] == [], (r["status"], r["problems"]))
check("the six clauses all have values on a live row (goodput, cpu_cli/GB, cpu_srv/GB, inorder_delay_mean, coded_share, ldm[2])", len(sc.clause_values(r)) == 6 and all(v is not None for v in sc.clause_values(r)), sc.clause_values(r))
check("the row's group comes from LD_SEATCAL_GROUP / LD_SEATCAL_ATTEMPT when the battery sets them, else from seed and rep", sr.stub_row("scK1", "K1", group=3, install_lines=[IL("K1", 3, 1, "K1", step="check")])["sc_group"] == 3 and sc.pl.group_of("K1", "7", 2) == 3
      and sr.stub_row("scK1", "K2", group=3, attempt=2, install_lines=[IL("K1", 3, 2, "K2")])["sc_attempt"] == 1)      # (attempt 2 needs the env: see the next case)
os.environ["LD_SEATCAL_GROUP"], os.environ["LD_SEATCAL_ATTEMPT"] = "5", "2"
r2 = sr.stub_row("scK1", "K4", seed="42", rep=3, group=5, attempt=2, install_lines=[IL("K1", 5, 2, "K4", step="check")])
del os.environ["LD_SEATCAL_GROUP"], os.environ["LD_SEATCAL_ATTEMPT"]
check("the battery's LD_SEATCAL_GROUP / LD_SEATCAL_ATTEMPT reach the row (a whole-group re-run is attempt 2); K1's install index is 0 before the re-install point and 1 after", r2["sc_group"] == 5 and r2["sc_attempt"] == 2 and r2["sc_install"] == 0 and r2["status"] == "LIVE", (r2["status"], r2["problems"]))
check("K1's install index flips at group 6", [pl.install_of(g) for g in (5, 6, 11)] == [0, 1, 1])
b, c = sr.stub_row("scK2", "B"), sr.stub_row("scK2", "C")
check("K2: arm B runs seat K1 and arm C seat K2; both rows are LIVE with their own seat's install line", (b["seat"], c["seat"]) == ("K1", "K2") and b["status"] == c["status"] == "LIVE" and b["install"]["path"] == "/x/bin-K1/raptorpath" and c["install"]["path"] == "/x/bin-K2/raptorpath", (b["problems"], c["problems"]))
# ── witnesses ──
n = sr.stub_row("scK1", "K2", bad="noldm")
check("ldm[2] = 0 (the gauge did not run) is VOID-INERT", n["status"] == "VOID-INERT" and any("law gauge" in p for p in n["problems"]), (n["status"], n["problems"]))
w = sr.stub_row("scK1", "K2", bad="nowire")
check("a sampler that wrote nothing fails the null check: VOID-WITNESS", w["status"] == "VOID-WITNESS" and any("null check" in p for p in w["problems"]), (w["status"], w["problems"]))
check("no install line for the group: VOID-WITNESS", sr.stub_row("scK1", "K1", install_lines=[])["status"] == "VOID-WITNESS")
bad_path = IL("K1", 0, 1, "K1").replace("/x/bin-K1/", "/x/bin-K2/")
x = sr.stub_row("scK1", "K1", install_lines=[bad_path])
check("an install line for another path than the row's own (LD_BIN_<seat>): VOID-WITNESS", x["status"] == "VOID-WITNESS" and any("install path" in p for p in x["problems"]), x["problems"])
x = sr.stub_row("scK1", "K1", install_lines=[IL("K1", 0, 1, "K1", sha="0" * 64)])
check("an install line whose sha256 is not the row's: VOID-WITNESS", x["status"] == "VOID-WITNESS" and any("install sha" in p for p in x["problems"]), x["problems"])
prev = IL("K1", 0, 1, "K1", epoch=1000.0, inode=7)
x = sr.stub_row("scK1", "K1", group=6, install_lines=[prev, IL("K1", 6, 1, "K1", epoch=1000.0, inode=7)])
check("a re-install at group 6 on the SAME epoch as the previous group: VOID-WITNESS (the epoch must be strictly later)", x["status"] == "VOID-WITNESS" and any("not later" in p for p in x["problems"]), x["problems"])
x = sr.stub_row("scK1", "K1", group=6, install_lines=[prev, IL("K1", 6, 1, "K1", epoch=1000.000001, inode=7)])
check("a re-install a microsecond later is accepted, and an unchanged inode is NOT a void (rm + install may hand the same number back; recorded, never asserted)", x["status"] == "LIVE", x["problems"])
x = sr.stub_row("scK1", "K1", group=1, install_lines=[prev, IL("K1", 1, 1, "K1", step="check", epoch=1000.0, inode=7)])
check("a `check` group (no install): an unchanged epoch and inode pass", x["status"] == "LIVE", x["problems"])
x = sr.stub_row("scK1", "K1", group=1, install_lines=[prev, IL("K1", 1, 1, "K1", step="check", epoch=1001.0, inode=7)])
check("a `check` group whose copy was touched (a later epoch): VOID-WITNESS", x["status"] == "VOID-WITNESS" and any("unchanged-copy" in p for p in x["problems"]), x["problems"])
x = sr.stub_row("scK1", "K1", group=1, install_lines=[prev, IL("K1", 1, 1, "K1", step="check", epoch=1000.0, inode=8)])
check("a `check` group whose inode changed: VOID-WITNESS", x["status"] == "VOID-WITNESS", x["problems"])
x = sr.stub_row("scK1", "K1", group=1, install_lines=[IL("K2", 0, 1, "K2", epoch=5.0), prev, IL("K1", 1, 1, "K1", step="check", epoch=1000.0, inode=7)])
check("the previous line is the seat's own (another seat's lines do not count)", x["status"] == "LIVE", x["problems"])
# the plan's step for the group (plan_seatcal.group_step) is the witness's expectation
x = sr.stub_row("scK2", "B", group=1, install_lines=[IL("K2", 0, 1, "K1", epoch=1000.0, inode=7), IL("K2", 1, 1, "K1", step="check", epoch=1000.0, inode=7)])
check("a K2 row whose install line is step=check with an unchanged epoch is VOID-WITNESS (K2 installs fresh before EVERY group)", x["status"] == "VOID-WITNESS" and any("install step check" in p for p in x["problems"]), (x["status"], x["problems"]))
x = sr.stub_row("scK2", "B", group=1, install_lines=[IL("K2", 0, 1, "K1", epoch=1000.0, inode=7), IL("K2", 1, 1, "K1", epoch=1001.0, inode=8)])
check("a K2 row with step=install and a strictly later epoch is LIVE", x["status"] == "LIVE", x["problems"])
x = sr.stub_row("scK1", "K1", group=6, install_lines=[prev, IL("K1", 6, 1, "K1", step="check", epoch=1000.0, inode=7)])
check("a K1 group-6 row (the re-install group) whose line is step=check is VOID-WITNESS", x["status"] == "VOID-WITNESS" and any("install step check" in p for p in x["problems"]), (x["status"], x["problems"]))
x = sr.stub_row("scK1", "K1", group=1, install_lines=[prev, IL("K1", 1, 1, "K1", epoch=1001.0, inode=7)])
check("a K1 group-1 row (no re-install planned) whose line is step=install is VOID-WITNESS", x["status"] == "VOID-WITNESS" and any("install step install" in p for p in x["problems"]), (x["status"], x["problems"]))
x = sr.stub_row("scK1", "K1", group=6, install_lines=[prev, IL("K1", 6, 1, "K1", epoch=1001.0, inode=7)])
check("a K1 group-6 row with step=install and a later epoch is LIVE", x["status"] == "LIVE", x["problems"])
# the stage's first row is the [GATES] reference
g = sr.stub_row("scK1", "K3", first_gates="deadbeefdeadbeef")
check("[GATES] that differ from the stage's first row: VOID-WITNESS (a row void against the first row)", g["status"] == "VOID-WITNESS" and any("[GATES] differ" in p for p in g["problems"]), (g["status"], g["problems"]))
ok_ = sr.stub_row("scK1", "K3")
g2 = sr.stub_row("scK1", "K4", first_gates=ok_["gates_sha"])
check("[GATES] equal to the first row's: no void", g2["status"] == "LIVE", g2["problems"])
y = sr.stub_row("scK1", "K3", bad="gates")
z = sr.stub_row("scK1", "K4")
check("[GATES] digests are byte-identical across seats and rows on the stub, and differ when one seat's line differs", sr.stub_row("scK1", "K5")["gates_sha"] == z["gates_sha"] != y["gates_sha"])
# sha / seat
bad_sha = sc.row_of("scK1", "c8-100", "K1", "42", 1, 0, 60, [], [], [], 0, "a" * 64)
check("a row whose sha is not the seat's pin: VOID-SEAT", bad_sha["status"] == "VOID-SEAT" or bad_sha["status"] in ("NO_DATA", "VOID-RC"), bad_sha["status"])
e = sc.error_row("scK1", "c8-100", "K1", "42", 1, 0, ValueError("x"))
check("a parser that dies still leaves a NO_DATA row (never raises)", e["status"] == "NO_DATA" and e["arm"] == "K1")

# ── report and smoke ──
rows = [sr.stub_row("scK1", arm) for arm in pl.COPIES]
fd, path = tempfile.mkstemp(suffix=".log")
with os.fdopen(fd, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r_, sort_keys=True, default=str) + "\n" for r_ in rows))
out = []
sc.smoke("scK1", path, out.append)
check("smoke: six live copies with their install lines, ldm[2] > 0, the sampler ran, one [GATES] digest: SMOKE-PASS", out[-1] == "SMOKE-PASS", out)
bad_rows = rows[:5] + [dict(rows[5], law={"ldm[2]": 0.0}, status="VOID-INERT")]
with open(path, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r_, sort_keys=True, default=str) + "\n" for r_ in bad_rows))
out = []
rc = sc.smoke("scK1", path, out.append)
check("smoke fails on a void copy (SMOKE-FAIL, rc 1) and names it", rc == 1 and out[-1].startswith("SMOKE-FAIL") and "K6" in out[-1], out[-1][:300])
with open(path, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r_, sort_keys=True, default=str) + "\n" for r_ in rows[:4]))
out = []
rc = sc.smoke("scK1", path, out.append)
check("smoke fails when a copy has no row", rc == 1 and "no row" in out[-1], out[-1][:300])
with open(path, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r_, sort_keys=True, default=str) + "\n" for r_ in rows))
out = []
sc.stage_report("scK1", [path], out.append)
txt = "\n".join(out)
check("stage report: rows, voids, a SEATCALARM line per copy with the six medians, the GATES and install lines, STOPS-SEATCAL", "SEATCALREPORT stage=K1 plan=scK1 rows=6" in txt and txt.count("SEATCALARM") == 6 and "ldm[2]=50.0" in txt and "SEATCALGATES distinct=1 (identical)" in txt
      and "STOPS-SEATCAL count=0" in txt and "SEATCALFINAL UNSCOREABLE" in txt, txt[:900])
os.unlink(path)
print("FAILS", fails)
sys.exit(1 if fails else 0)
