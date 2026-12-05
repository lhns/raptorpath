#!/usr/bin/env python3
"""T-count reader (docs/derivations/guard-offbulk.md 5.1; inflight-count.md section 4.2): the engine's in-flight count over the honest count, per row, on flat-outstanding tick pairs.

    tcount.py <client-log>...        one line per log: the per-row median ratio, the pairs it read and the gauge it came from

Per [DIAG] line of the client log (single path: c2 only, at c8 `sout=` is the whole store): t, `p0:infl=<I>` (the engine's count), `sout=<O>` (store outstanding) and, on a build that prints it,
`ifd=<I>/<n - E>` (inflight-count.md section 6: the count as charged over n - E, `n` the sequencer's sequences and E the expired). A tick PAIR is flat when two consecutive lines both have sout > MIN_OUT and
|d sout| <= FLAT (20). The pair's ratio is the later line's I / (n - E) from `ifd=` when the build prints it (the fixed input, CAND of the E15 fix), else infl / sout (BASE: about 35 against about 2 000,
about 0.02). The row's reading is the median over its pairs, None when no pair is flat. The `count above 100` filter of 4.2 (a transient finder) is NOT applied: it would drop every BASE tick, and the
ratio is read where the outstanding is flat whatever the count. The guard bands the CAND reading in [0.90, 1.10] in the E15 fix's guard only; elsewhere it is printed UNBANDED."""
import re
import sys

MIN_OUT = 100
FLAT = 20
T_RE = re.compile(r"\[DIAG\] t=([\d.]+)s")
INFL_RE = re.compile(r"(?:^|\s)p0:infl=(\d+)")
SOUT_RE = re.compile(r"(?:^|\s)sout=(\d+)")
IFD_RE = re.compile(r"(?:^|\s)ifd=(\d+)/(\d+)")


def _median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2]))


def read_tcount(lines, source=None):
    """-> dict(ratio median or None, pairs, source 'ifd' | 'infl/sout' | None)."""
    ticks = []
    for ln in lines:
        if not T_RE.search(ln):
            continue
        so, inf, ifd = SOUT_RE.search(ln), INFL_RE.search(ln), IFD_RE.search(ln)
        if not so or not (inf or ifd):
            continue
        ticks.append((int(so.group(1)), int(inf.group(1)) if inf else None, (int(ifd.group(1)), int(ifd.group(2))) if ifd else None))
    ratios, src = [], None
    for a, b in zip(ticks, ticks[1:]):
        if a[0] <= MIN_OUT or b[0] <= MIN_OUT or abs(b[0] - a[0]) > FLAT:
            continue
        if source != "infl" and b[2] and b[2][1] > 0:
            ratios.append(b[2][0] / b[2][1])
            src = "ifd"
        elif b[1] is not None and source != "ifd":
            ratios.append(b[1] / b[0])
            src = src or "infl/sout"
    return {"ratio": _median(ratios), "pairs": len(ratios), "source": src}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    for p in argv:
        r = read_tcount(open(p, encoding="utf-8", errors="replace").read().splitlines())
        print("TCOUNT %s ratio=%s pairs=%d source=%s" % (p, "-" if r["ratio"] is None else "%.4f" % r["ratio"], r["pairs"], r["source"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
