#!/usr/bin/env python3
"""The windowed fed-vs-truth reader (batched guard 6.1, the loss-feed member's witness): per 2 s window of a single-leg row, the loss rate the rate law was FED against the loss rate the WIRE had, and the share
of windows with enough losses whose ratio is in [0.8, 1.25]. In-episode windows are included (no exclusion): the claim is that the feed is honest during loss episodes, not only on average.

    offbulk_windows.py <client-log> <wire-file> [--leg N]        one line: windows, qualifying windows, share in band

FED (the client's `[DIAG] t=<s>` lines, `t=` = engine-start seconds at 0.1 s; branch lossfeed-build): the estimator's cumulative fed counters `lfe<i>=<expected>` and `lfl<i>=<loss>` of the DATA-SENDER line only
(`offbulk_gauge.read_field` rule: of the lines at a tick, the one with the largest `dgq<i>[hand=`). Windowed fed rate = delta lfl / delta lfe between the window's edges; counts, not `plc=` (4 decimals).
TRUTH (the harness, per leg, owed to the driver: NOT in any stored row): a sidecar of one line per sample, `WIRE epoch=<unix s, 3 decimals> leg=<i> egress=<cum datagrams> lost=<cum netem drops>`, sampled by the
driver (netem `tc -s qdisc` drops and the egress counter the [TRUTH] block already reads) at 0.5 s or finer. Windowed truth rate = delta lost / delta egress. Caveat: egress counts every UDP packet on the leg; where
ACK-only QUIC packets dilute it (stage L, 42-43 %), the driver samples the engine's datagram counts as `egress` instead (the truth_check.py basis); the reader takes the sidecar's `egress` as the denominator whatever it counts.
ALIGNMENT of the two clocks: the engine's `t=` is seconds since engine start; the sidecar is wall-clock epoch. The engine's [DIAG] lines are bare (the stored logs carry no wall stamp on them), so the sampler (wire_sample.sh, same host) writes `TICK epoch=<wall> t=<the latest [DIAG] t= in the client log>` beside every
sample; wall - t is the engine's start epoch plus the age of that tick, so the offset is the MINIMUM over the TICK lines (the sample read right after a tick). A [DIAG] line that does carry an ISO stamp
(a log through a stamping pipe) gives the same estimate and takes precedence (median). A sidecar sample at epoch `e` is engine time `e - offset`. A row with neither stamp nor TICK lines, no sidecar or no `lfe`/`lfl`, reads UNREAD (never a pass); a window QUALIFIES when its truth loss is >= MIN_LOSSES (200). share = qualifying windows with
fed/truth in [LO, HI] over qualifying windows; the clause wants share >= 0.90 (offbulk_family.WINDOW_SHARE)."""
import bisect
import datetime
import re
import sys

import l1common as lc

WINDOW_S = 2.0
MIN_LOSSES = 200
LO, HI = 0.8, 1.25
STAMP = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z")
HAND = re.compile(r"dgq(\d+)\[hand=(\d+)")
WIRE = re.compile(r"WIRE epoch=([\d.]+) leg=(\d+) egress=(\d+) lost=(\d+)")
TICK = re.compile(r"TICK epoch=([\d.]+) t=([\d.]+)")


def _epoch(ln):
    m = STAMP.search(ln)
    if not m:
        return None
    s = m.group(1)
    fmt = "%Y-%m-%dT%H:%M:%S.%f" if "." in s else "%Y-%m-%dT%H:%M:%S"
    return datetime.datetime.strptime(s, fmt).replace(tzinfo=datetime.timezone.utc).timestamp()


def fed_series(lines, leg=0):
    """-> ([(t, cum lfe, cum lfl)] of the data-sender line per tick for path `leg`, [offset estimates: wall - t])."""
    pe = re.compile(r"(?:^|\s)lfe%d=(\d+)" % leg)
    pl = re.compile(r"(?:^|\s)lfl%d=(\d+)" % leg)
    best, off = {}, []
    for raw in lines:
        ln = lc.strip(raw)
        if "[DIAG] t=" not in ln:
            continue
        t = lc.numeric_prefix(lc.field(ln, "t"))
        e = _epoch(raw)
        if t is not None and e is not None:
            off.append(e - t)
        a, b = pe.search(ln), pl.search(ln)
        if t is None or not a or not b:
            continue
        hands = [int(m.group(2)) for m in HAND.finditer(ln)]
        key = max(hands) if hands else 0
        if t not in best or key >= best[t][0]:
            best[t] = (key, int(a.group(1)), int(b.group(1)))
    return [(t, v[1], v[2]) for t, v in sorted(best.items())], off


def tick_offset(lines):
    """The engine's start epoch from the sampler's own `TICK epoch=<wall> t=<latest [DIAG] t= in the client log>` lines: the engine's [DIAG] lines are bare (no wall stamp in the stored logs), so wire_sample.sh reads the
    log it shares a host with at each sample. wall - t is the start epoch PLUS how long ago that tick was printed (>= 0); the MINIMUM over the samples is the one read right after a tick, so within the poll's
    jitter plus the tick's 0.1 s rounding of the true start. None without TICK lines."""
    v = [float(m.group(1)) - float(m.group(2)) for ln in lines for m in [TICK.search(ln)] if m]
    return min(v) if v else None


def wire_series(lines, leg=0):
    out = []
    for ln in lines:
        m = WIRE.search(ln)
        if m and int(m.group(2)) == leg:
            out.append((float(m.group(1)), int(m.group(3)), int(m.group(4))))
    return sorted(out)


def _at(series, t, idx):
    ts = [x[0] for x in series]
    i = bisect.bisect_right(ts, t) - 1
    return series[i][idx] if i >= 0 else 0


def _median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2]))


def windows(cli_lines, wire_lines, leg=0, window_s=WINDOW_S, min_losses=MIN_LOSSES):
    """-> dict(n_windows, n_qualifying, in_band, share (None when unread or nothing qualifies), ratios [..], unread (why) or None, offset)."""
    fed, offs = fed_series(cli_lines, leg)
    wire = wire_series(wire_lines, leg)
    off = _median(offs) if offs else tick_offset(wire_lines)      # stamped [DIAG] lines (median), else the sampler's TICK lines (minimum)
    why = "no lfe/lfl on the data-sender [DIAG] lines" if not fed else ("no wall-clock stamp on a [DIAG] line and no TICK line in the sidecar: the clocks cannot be aligned" if off is None else ("no WIRE sidecar samples" if not wire else None))
    if why:
        return {"n_windows": 0, "n_qualifying": 0, "in_band": 0, "share": None, "ratios": [], "unread": why, "offset": off}
    tw = [(e - off, eg, lo) for e, eg, lo in wire]      # the sidecar on the engine's clock
    end = min(fed[-1][0], tw[-1][0])
    start = max(fed[0][0], tw[0][0])
    k = int(start // window_s) + (0 if start % window_s == 0 else 1)
    ratios, nwin = [], 0
    while (k + 1) * window_s <= end + 1e-9:
        a, b = k * window_s, (k + 1) * window_s
        dlo = _at(tw, b, 2) - _at(tw, a, 2)
        deg = _at(tw, b, 1) - _at(tw, a, 1)
        dle = _at(fed, b, 1) - _at(fed, a, 1)
        dll = _at(fed, b, 2) - _at(fed, a, 2)
        nwin += 1
        if dlo >= min_losses and deg > 0 and dle > 0:
            ratios.append((dll / dle) / (dlo / deg))
        k += 1
    inb = sum(1 for r in ratios if LO <= r <= HI)
    return {"n_windows": nwin, "n_qualifying": len(ratios), "in_band": inb, "share": (inb / len(ratios)) if ratios else None, "ratios": ratios, "unread": None, "offset": off}


def main(argv):
    leg = 0
    a = list(argv)
    if "--leg" in a:
        i = a.index("--leg")
        leg = int(a[i + 1])
        a = a[:i] + a[i + 2:]
    if len(a) != 2:
        print(__doc__)
        return 2
    cli = open(a[0], encoding="utf-8", errors="replace").read().splitlines()
    wire = open(a[1], encoding="utf-8", errors="replace").read().splitlines()
    w = windows(cli, wire, leg)
    print("TWINDOW leg=%d windows=%d qualifying=%d in_band=%d share=%s%s" % (leg, w["n_windows"], w["n_qualifying"], w["in_band"], "-" if w["share"] is None else "%.3f" % w["share"], " UNREAD: " + w["unread"] if w["unread"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
