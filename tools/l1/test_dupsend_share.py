#!/usr/bin/env python3
"""dupsend_share.py: the slow-leg share per (cell, arm) from rows; one-leg, DNF and unread rows are skipped."""
import hermetic  # noqa: F401
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dupsend_share as ds  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


mk = lambda cell, arm, sh, **k: dict({"cell": cell, "arm": arm, "shares": sh, "status": "LIVE"}, **k)  # noqa: E731
rows = [mk("c8-100", "B", [0.8, 0.2]), mk("c8-100", "B", [0.7, 0.3]), mk("c8-100", "C", [0.6, 0.4]), mk("c8-100", "C", [0.5, None]), mk("c8-100", "C", [0.5, 0.5], dnf=1),
        mk("c2-100", "B", [1.0]), mk("c8-100", "B", [0.9, 0.1], status="VOID")]
by = ds.shares_by_arm(rows)
check("only live, non-DNF two-leg rows with a read slow leg count", sorted(by) == [("c8-100", "B"), ("c8-100", "C")] and by[("c8-100", "B")] == [0.2, 0.3] and by[("c8-100", "C")] == [0.4], by)
ls = ds.lines(by)
check("one line per cell and arm with the median", ls[0].startswith("DUPSEND-SHARE cell=c8-100 arm=B rows=2 slow_leg_share_median=0.2500") and ls[1].startswith("DUPSEND-SHARE cell=c8-100 arm=C rows=1 slow_leg_share_median=0.4000"), ls)
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
