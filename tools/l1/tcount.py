#!/usr/bin/env python3
"""T-count reader (docs/derivations/guard-offbulk.md 5.1; inflight-count.md section 4.2): the engine's in-flight count over the outstanding, per row, on flat-outstanding tick pairs.

    tcount.py <client-log>...        one line per log: the per-row median ratio and the pairs it read

ONE quantity on EVERY arm: `p0:infl=<I>` over `sout=<O>` (store outstanding), single path (c2; at c8 `sout=` is the whole store). A tick PAIR is flat when the count `infl` is above 100 at BOTH ticks
and |d sout| <= 20 (offbulk_b1.FLAT_COUNT / FLAT_SOUT: the one definition, the count filter of inflight-count.md 4.2). The row's reading is the median over its pairs, None when no pair is flat (UNREAD,
never a pass). Reported only: the registration sets no band yet. There is no `ifd=` branch: `ifd=` is a signed n - E read by the IFD-ID clause (offbulk_b1.ifd_id)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_b1 as b1  # noqa: E402

MIN_COUNT = b1.FLAT_COUNT
FLAT = b1.FLAT_SOUT


def read_tcount(lines):
    """-> dict(ratio median or None, pairs)."""
    return b1.tcount(lines)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    for p in argv:
        r = read_tcount(open(p, encoding="utf-8", errors="replace").read().splitlines())
        print("TCOUNT %s ratio=%s pairs=%d" % (p, "-" if r["ratio"] is None else "%.4f" % r["ratio"], r["pairs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
