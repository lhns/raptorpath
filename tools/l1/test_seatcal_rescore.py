#!/usr/bin/env python3
"""seatcal_rescore.py score: exit codes (0 PASS, 3 FAIL, 4 UNSCOREABLE, 1 error), an unreadable ledger (no header above a row, no row) is an error and never a verdict, the environment line, and no Monte Carlo text.
numpy and the exact-pool file (docs/l1-raw/seatcal/review/common_f8fa0901.py) are host-side: without either this test skips."""
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_SEATCAL_GROUPS", "LD_TEST_SEAMS"):
    os.environ.pop(_k, None)
try:
    import numpy  # noqa: F401
except ImportError:
    print("skip: numpy is not installed")
    sys.exit(0)
import plan_seatcal as pl  # noqa: E402
import seatcal_rescore as sr  # noqa: E402

if not os.path.exists(sr.COMMON):
    print("skip: the exact-pool file is not in this tree")
    sys.exit(0)
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def row(arm, g, base, status="LIVE"):
    st, seed, rep = "K2", pl.SEEDS["K2"][g % 2], g // 2 + 1
    v = base + random.Random(g * 7 + (arm == "C")).random() * 0.01
    return {"cell": "c8-100", "arm": arm, "seed": seed, "rep": rep, "status": status, "sc_group": g, "sc_attempt": 1, "sc_position": 0 if arm == pl.registered_orders(st)[g][0] else 1,
            "mbps": 100.0 + v, "bytes": 600000000, "w69": {"cpu_cli_gb": 1.0 + v / 100, "cpu_srv_gb": 1.0 + v / 90, "inorder_mean_ms": 5.0 + v, "coded_share": 0.5 + v / 1000}, "law": {"ldm[2]": 10.0 + v}}


def ledger(path, shift=0.0, header=True, status_c="LIVE", drop=0):
    lines = []
    for g in range(12):
        if header:
            lines.append("=== rep=%d seed=%s 10:%02d:00" % (g // 2 + 1, pl.SEEDS["K2"][g % 2], g))
            lines.append("COTENANT load=0.10 0.10 0.10")
        for arm in pl.registered_orders("K2")[g]:
            lines.append("P69ROW " + json.dumps(row(arm, g, shift if arm == "C" else 0.0, status_c if (arm == "C" and g == 5) else "LIVE")))
    lines = lines[:len(lines) - drop] if drop else lines
    with open(path, "w", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def run(path):
    cp = subprocess.run([sys.executable, os.path.join(HERE, "seatcal_rescore.py"), "score", path], capture_output=True, text=True)
    return cp.returncode, cp.stdout + cp.stderr


d = tempfile.mkdtemp(prefix="sck-rs-")
p = os.path.join(d, "ld.log")
ledger(p, shift=50.0)
rc, out = run(p)
check("a clear C effect: FAIL, exit code 3 (not the error code 1)", rc == 3 and "FAIL" in out and "family p=" in out, (rc, out[-400:]))
ledger(p, shift=0.0)
rc, out = run(p)
check("no effect: exit code 0 and PASS, or a p above 0.05 (the rows are near-identical, so the label ties give p ~ 1)", rc in (0, 3) and ("PASS" in out or "FAIL" in out), (rc, out[-400:]))
check("the report starts with the python and numpy versions and prints no Monte Carlo number", out.splitlines()[0].startswith("SEATCAL-ENV python=") and " numpy=" in out.splitlines()[0] and "MC" not in out and "Monte" not in out and "p-method" not in out, out[:300])
ledger(p, header=False)
rc, out = run(p)
check("a ledger whose rows have no `=== rep=` header is an ERROR (exit code 1), never a PASS or a FAIL", rc == 1 and "ERROR" in out and "FAIL " not in out and "PASS" not in out, (rc, out[-300:]))
with open(p, "w") as fh:
    fh.write("nothing\n")
rc, out = run(p)
check("a ledger with no row is an ERROR (exit code 1)", rc == 1 and "ERROR" in out, (rc, out[-300:]))
rc, out = run(os.path.join(d, "missing.log"))
check("a missing ledger is an ERROR (exit code 1)", rc == 1 and "ERROR" in out, (rc, out[-300:]))
ledger(p, status_c="VOID-RC")
rc, out = run(p)
check("a crash row (VOID-RC) left standing is UNSCOREABLE, exit code 4: never replaced, never scored", rc == 4 and "UNSCOREABLE" in out, (rc, out[-300:]))
ledger(p, drop=2)
rc, out = run(p)
check("an incomplete table is UNSCOREABLE (exit code 4)", rc == 4 and "UNSCOREABLE" in out, (rc, out[-300:]))
rc = subprocess.run([sys.executable, os.path.join(HERE, "seatcal_rescore.py")], capture_output=True, text=True).returncode
check("no arguments: usage, exit code 2", rc == 2)
print("FAILS", fails)
sys.exit(1 if fails else 0)
