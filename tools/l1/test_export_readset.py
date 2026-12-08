#!/usr/bin/env python3
"""The VM's trees are `git archive` exports, and .gitattributes export-ignores docs/l1-raw except a kept read set. A tools/l1 test or scorer that
reads an l1-raw file the export drops fails on the VM (batch 1's rehearsal: test_mbar59.py block E read s51e-session.tgz -> ABORT-TESTS).

  1. every file in REQUIRED (the l1-raw files a test cannot run without) must survive the export;
  2. every l1-raw file named by a literal in tools/l1/*.py (a `l1-raw/<dir>/<file>` string, or a `"<sNN>", "<file>"` join) must survive it, or be on
     OPTIONAL_UNSHIPPED: the reads that SKIP when the file is absent (size-driven, documented in .gitattributes).
A new test that reads a ledger adds its file to .gitattributes AND (if it cannot skip) to REQUIRED.
Needs a git repo (the host); in an extracted archive it checks that the REQUIRED files exist.
Run: python3 test_export_readset.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name, "" if ok else detail)
    fails += not ok


REQUIRED = [
    "docs/l1-raw/s51e/s51e-session.tgz",            # test_mbar59.py block E (the measured W1 against the old and new bound)
    "docs/l1-raw/bbr48b/diag-ld-full.tgz",          # test_tail52.py, tail52_score.py
    "docs/l1-raw/s52/guard-ld.log",                 # test_guard_v2.py
    "docs/l1-raw/bbr48b/run/bbr48/ld.log",          # test_guard_v2.py
    "docs/l1-raw/hoff69/69a/g1/ld.log",             # test_guard_v3.py (v2 reproduces G1's registered p; v3 read on the same rows)
    "docs/l1-raw/bbrrs69c/69c1/g3/ld.log",          # test_guard_v3.py (v2 reproduces G3's registered p)
]
# literals whose reads skip (or print UNAVAILABLE) when the file is absent: too big to ship, the checks run on the host
OPTIONAL_UNSHIPPED = {
    "docs/l1-raw/s53/rep53-diag-ld.tgz": "9 MB; test_pool54.py / pool54_score.py skip",
    "docs/l1-raw/s54/rep54b-diag-ld.tgz": "test_pool56.py / pool56_score.py skip the calibration",
    "docs/l1-raw/s52/rep52-diag-ld.tgz": "test_snap53.py: named in a docstring",
    "docs/l1-raw/s60/rep60a-diag-ld.tgz": "pinned_summary.py replay: PINNED_FULL=1 on the host only; test_s61.py recomputes when the host has it",
    "docs/l1-raw/s60/rep60b-diag-ld.tgz": "same",
    "docs/l1-raw/s51b/full/b51c2-full.tgz": "pinned_gauges.py: host-side gauge rebuild",
    "docs/l1-raw/s51b/full/b51c8-full.tgz": "same",
    "docs/l1-raw/s51b/recopy/acct-c8.txt": "s67_score.py: cited in a comment / message, not read",
    "docs/l1-raw/s53/BINSHA.txt": "s51_d80.py reads the section-53 / 54 ledgers when the host has them",
    "docs/l1-raw/s53/rep53-ld.log": "same",
    "docs/l1-raw/s54/54b-BINSHA.txt": "same",
    "docs/l1-raw/s54/rep54b-ld.log": "same",
    "docs/l1-raw/s54/guard-diag-ld.tgz": "test_harness64.py / test_pool57.py / test_pool56.py: `if os.path.exists` guarded",
    "docs/l1-raw/s56/rep56-diag-ld.tgz": "test_pool57.py: `if os.path.exists` guarded",
    "docs/l1-raw/s61/rep61a-diag-ld.tgz": "test_s62.py: runs only when all its tgz exist",
    "docs/l1-raw/s61/rep61c-diag-ld.tgz": "same",
    "docs/l1-raw/s63/rep63-diag-ld.tgz": "test_harness64.py: `if os.path.exists` guarded",
    "docs/l1-raw/s64/s64-session.tgz": "test_harness64.py: `if os.path.exists` guarded",
    "docs/l1-raw/s65/s65-session.tgz": "test_s51.py: `if os.path.exists` guarded",
    "docs/l1-raw/hoff69/69a/g2/host-score.txt": "s69c_report.py: cited in a comment and a printed note as a reference, never read",
    "docs/l1-raw/hoff69/69b/rt/ld.log": "155 KB; cited in a test_plan69c.py comment (its numbers are inlined) and read only by the host-side fixture generator mk_offbulk_fixtures.py, whose output ships",
    "docs/l1-raw/hoff69/post/ltruth.py": "truth_check.py: named as the reference reader in a docstring; the file is not in this tree (branch lossfeed-design)",
    "docs/l1-raw/hoff69/post/stage69b.py": "s69c_report.py: named in a docstring (ranksum_p reference); not in this tree",
}


def literals():
    out = set()
    for fn in sorted(os.listdir(HERE)):
        if not fn.endswith(".py") or fn == os.path.basename(__file__):
            continue
        src = open(os.path.join(HERE, fn), encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"l1-raw/([A-Za-z0-9_@./+-]+\.[A-Za-z0-9]+)", src):
            out.add("docs/l1-raw/" + m.group(1))
        for m in re.finditer(r'"(s\d+[a-z]*)"\s*,\s*"([A-Za-z0-9_@.+-]+\.(?:tgz|log|txt|out|json))"', src):
            out.add("docs/l1-raw/%s/%s" % m.groups())
    return out


def in_git():
    return subprocess.run(["git", "-C", ROOT, "rev-parse", "--git-dir"], capture_output=True).returncode == 0


def dropped(paths):
    """paths the export drops: tracked files whose export-ignore attribute is set."""
    cp = subprocess.run(["git", "-C", ROOT, "check-attr", "export-ignore", "--stdin", "-z"], input="\0".join(paths).encode(), capture_output=True)
    parts = cp.stdout.decode().split("\0")
    return sorted(parts[i] for i in range(0, len(parts) - 2, 3) if parts[i + 2] == "set")


if in_git():
    lits = literals()
    check("the literal scan finds the l1-raw files the tests name (s51e-session.tgz among them)", "docs/l1-raw/s51e/s51e-session.tgz" in lits, sorted(lits))
    missing = [p for p in REQUIRED if p in dropped(REQUIRED)]
    check("REQUIRED l1-raw reads survive `git archive` (not export-ignored)", not missing, "dropped by .gitattributes: %s" % missing)
    unshipped = sorted(p for p in dropped(sorted(lits)) if p not in OPTIONAL_UNSHIPPED)
    check("every l1-raw literal a tools/l1 file names survives the export or is on OPTIONAL_UNSHIPPED", not unshipped, "dropped and not optional: %s" % unshipped)
    stale = sorted(p for p in OPTIONAL_UNSHIPPED if p not in dropped([p]))
    check("OPTIONAL_UNSHIPPED lists only files the export drops (a shipped one leaves the list)", not stale, stale)
else:
    missing = [p for p in REQUIRED if not os.path.exists(os.path.join(ROOT, p))]
    check("REQUIRED l1-raw reads exist in this export", not missing, missing)
sys.exit(1 if fails else 0)
