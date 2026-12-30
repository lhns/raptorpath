#!/usr/bin/env python3
"""Rig test for intake_rows.sh row O2 (both paths dark, a long lost tail). Exit code = number of failures.

Run: python3 tools/soak/test_intake_rows.py. Needs bash; creates nothing, runs nothing as root.
"""
import pathlib
import re
import subprocess
import sys

SH = pathlib.Path(__file__).resolve().parent / "intake_rows.sh"
src = SH.read_text()
fails = []


def check(name, cond):
    if not cond:
        fails.append(name)
        print("FAIL", name)


check("syntax", subprocess.run(["bash", "-n", str(SH)]).returncode == 0)
check("O2 row defined with the cut flag", re.search(r"^\s*O2\) rate=18M; cut=1 ;;", src, re.M) is not None)
m = re.search(r'if \[ "\$cut" = 1 \]; then(.*?)\n    fi\n', src, re.S)
blk = m.group(1) if m else ""
check("cut block drops both paths", "drop 0 on; drop 1 on" in blk and "drop 0 off; drop 1 off" in blk)
check("cut length is --cut-s", 'sleep "$CUT_S"' in blk and "--cut-s)" in src and "CUT_S=4" in src)
check("cut writes the two events scorers read", blk.count("events.txt") == 2 and "dark" in blk and "back" in blk)
check("client start stamp written", '>"$D/client-start.txt"' in src)
check("O1 outage block unchanged (path 0 only, 30 s)", "sleep 40; drop 0 on; echo" in src and "sleep 30; drop 0 off" in src)
sys.exit(len(fails))
