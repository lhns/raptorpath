#!/usr/bin/env python3
"""retire-dup-send witness (docs/derivations/reg-retire-dup-send.md, 3): the slow leg's share of egress datagrams per arm, from the rows of a guard stage's ld.log ([TRUTH] egress_dgrams per leg).
Reported, never a clause: egress counts source and repair (the engine prints no per-path source counter).
usage: dupsend_share.py LD_LOG [LD_LOG ...]   -> one `DUPSEND-SHARE cell=.. arm=.. rows=.. slow_leg_share_median=.. min=.. max=..` line per two-path cell and arm."""
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def shares_by_arm(rows):
    """rows (the ledger's P69ROW json) -> {(cell, arm): [slow-leg share, ...]} over live two-leg rows that read both legs."""
    out = {}
    for r in rows:
        sh = r.get("shares") or []
        if len(sh) < 2 or r.get("status") != "LIVE" or r.get("dnf") or sh[-1] is None:
            continue
        out.setdefault((r.get("cell"), r.get("arm")), []).append(sh[-1])
    return out


def lines(by):
    return ["DUPSEND-SHARE cell=%s arm=%s rows=%d slow_leg_share_median=%.4f min=%.4f max=%.4f" % (c, a, len(v), statistics.median(v), min(v), max(v)) for (c, a), v in sorted(by.items())]


def main(argv):
    import json
    rows = []
    for path in argv:
        with open(path, encoding="utf-8", errors="replace") as f:
            rows += [json.loads(ln[len("P69ROW "):]) for ln in f if ln.startswith("P69ROW ")]
    ls = lines(shares_by_arm(rows))
    print("\n".join(ls) if ls else "DUPSEND-SHARE none (no live two-leg row)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
