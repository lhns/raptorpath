#!/usr/bin/env python3
"""The windowed fed-vs-truth reader (batched guard 6.1, the loss-feed member's witness): per 2 s window of a single-leg row, the loss rate the rate law was FED against the loss rate the WIRE had, and the share
of windows with enough losses whose ratio is in [0.8, 1.25]. In-episode windows are included (no exclusion): the claim is that the feed is honest during loss episodes, not only on average.

    offbulk_windows.py <client-log> <wire-file> [--leg N]        one line: windows, qualifying windows, share in band

FED (the client's `[DIAG] t=<s>` lines, `t=` = engine-start seconds at 0.1 s; branch lossfeed-build): the estimator's cumulative fed counters `lfe<i>=<expected>` and `lfl<i>=<loss>` of the DATA-SENDER line only
(`offbulk_gauge.read_field` rule: of the lines at a tick, the one with the largest `dgq<i>[hand=`). Windowed fed rate = delta lfl / delta lfe between the window's edges; counts, not `plc=` (4 decimals).
LAG: a datagram lost on the wire is fed to the estimator about one round trip later (the loss is learnt from the peer's ack), so the fed window is the truth window shifted by the leg's RTT (the median `rtt=` of the
[DIAG] lines, capped at LAG_MAX_S; 440 ms on leg 0 of c8). Without a shift every window would compare this window's wire with the previous window's feed, which is wrong exactly in a loss episode.
TRUTH (the harness, per leg, owed to the driver: NOT in any stored row): a sidecar of one line per sample, `WIRE epoch=<unix s, 3 decimals> leg=<i> egress=<cum datagrams> lost=<cum netem drops>`, sampled by
wire_sample.sh (netem `tc -s qdisc` drops and the egress counter the [TRUTH] block reads) at 0.5 s. Windowed truth rate = delta lost / delta egress.
DILUTION: egress counts every UDP packet on the leg, the data the engine handed to the socket and the ACK/control datagrams alike; the fed rate is per DATA datagram. A window whose non-data share
1 - (delta hand - delta dgev) / delta egress exceeds DILUTION_MAX (2 %) is UNREAD (not scored, counted in n_diluted): `hand=` of the data-sender's `dgq<i>[` is the cumulative datagrams handed to quinn and `dgev<i>=` the
cumulative evictions among them (docs of the lossfeed-build branch; full == 0 rows have dgev 0). A row with no `hand=` at all cannot bound the dilution and reads UNREAD.
ALIGNMENT of the two clocks: the engine's `t=` is seconds since engine start; the sidecar is wall-clock epoch. The engine's [DIAG] lines are bare (the stored logs carry no wall stamp on them), so the sampler (wire_sample.sh, same host) writes `TICK epoch=<wall> t=<the latest [DIAG] t= in the client log>` beside every
sample; wall - t is the engine's start epoch plus the age of that tick, so the offset is the MINIMUM over the TICK lines (the sample read right after a tick). A [DIAG] line that does carry an ISO stamp
(a log through a stamping pipe) gives the same estimate and takes precedence (median). A sidecar sample at epoch `e` is engine time `e - offset`.
ROW RULE: a window QUALIFIES when its truth loss is >= MIN_LOSSES (200) and it is not diluted; a row READS only when at least MIN_QUAL_WINDOWS (5) windows qualify and they are at least MIN_COVERAGE (0.5) of the
windows the row has; otherwise the row is UNREAD with the reason (never a pass; the clause counts an UNREAD row against the cell, offbulk_family). share = qualifying windows with fed/truth in [LO, HI] over qualifying
windows. The thresholds are provisional until the S-vs-S calibration (docs/derivations/guard-offbulk.md, the calibration session) has measured the clause's false-fail rate."""
import bisect
import datetime
import re
import sys

import l1common as lc

WINDOW_S = 2.0
MIN_LOSSES = 200
LO, HI = 0.8, 1.25
DILUTION_MAX = 0.02
MIN_QUAL_WINDOWS = 5
MIN_COVERAGE = 0.5
LAG_MAX_S = 1.0
STAMP = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z")
HAND = re.compile(r"dgq(\d+)\[hand=(\d+)")
WIRE = re.compile(r"WIRE epoch=([\d.]+) leg=(\d+) egress=(\d+) lost=(\d+)")
TICK = re.compile(r"TICK epoch=([\d.]+) t=([\d.]+)")
LEGRTT = re.compile(r"rtt=(%sd+)/wrtt=(%sd+)" % (chr(92), chr(92)))      # the per-leg `p<i>:infl=.. rtt=<ms>/wrtt=<ms>/..` (the top-level rtt=<x>ms is the SLOW leg: 0.86-1.43 s at c8, not leg 0)
LEGSPLIT = re.compile(r"(?= p%sd+:infl=)" % chr(92))


def _epoch(ln):
    m = STAMP.search(ln)
    if not m:
        return None
    s = m.group(1)
    fmt = "%Y-%m-%dT%H:%M:%S.%f" if "." in s else "%Y-%m-%dT%H:%M:%S"
    return datetime.datetime.strptime(s, fmt).replace(tzinfo=datetime.timezone.utc).timestamp()


def fed_series(lines, leg=0):
    """-> ([(t, cum lfe, cum lfl, cum hand or None, cum dgev, leg rtt ms or None, leg wrtt ms or None)] of the data-sender line per tick for path `leg`, [offset estimates: wall - t])."""
    pe = re.compile(r"(?:^|\s)lfe%d=(\d+)" % leg)
    pl = re.compile(r"(?:^|\s)lfl%d=(\d+)" % leg)
    ph = re.compile(r"dgq%d\[hand=(\d+)" % leg)
    pv = re.compile(r"(?:^|\s)dgev%d=(\d+)" % leg)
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
            h, v = ph.search(ln), pv.search(ln)
            lr = next((LEGRTT.search(part) for part in LEGSPLIT.split(ln) if part.startswith(" p%d:infl=" % leg)), None)
            best[t] = (key, int(a.group(1)), int(b.group(1)), int(h.group(1)) if h else None, int(v.group(1)) if v else 0, float(lr.group(1)) if lr else None, float(lr.group(2)) if lr else None)
    return [(t, *v[1:]) for t, v in sorted(best.items())], off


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
    """The cumulative counter at time t, LINEARLY interpolated between the two samples around it (clamped at the ends). A step at the last sample at or before t would read a window of a 0.53 s sampler as 0.0-0.5 s short at one
    edge and not at the other, and a perfect feed would read out of band on every row."""
    ts = [x[0] for x in series]
    i = bisect.bisect_right(ts, t) - 1
    if i < 0:
        return series[0][idx] or 0 if series else 0
    if i >= len(series) - 1:
        return series[-1][idx] or 0
    a, b = series[i], series[i + 1]
    va, vb = a[idx] or 0, b[idx] or 0
    return va + (vb - va) * ((t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0)


def _median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2]))


def _empty(why, off=None):
    return {"n_windows": 0, "n_qualifying": 0, "n_diluted": 0, "in_band": 0, "share": None, "coverage": None, "lag_s": 0.0, "period_s": None, "rtt_ms": None, "wrtt_ms": None, "ratios": [], "unread": why, "offset": off}


def windows(cli_lines, wire_lines, leg=0, window_s=WINDOW_S, min_losses=MIN_LOSSES, min_qual=MIN_QUAL_WINDOWS, min_coverage=MIN_COVERAGE, lag_s=None):
    """-> dict(n_windows, n_qualifying, n_diluted, in_band, share (None when unread), coverage, lag_s, ratios [..], unread (why) or None, offset)."""
    fed, offs = fed_series(cli_lines, leg)
    wire = wire_series(wire_lines, leg)
    off = _median(offs) if offs else tick_offset(wire_lines)      # stamped [DIAG] lines (median), else the sampler's TICK lines (minimum)
    if not fed:
        return _empty("no lfe/lfl on the data-sender [DIAG] lines", off)
    if off is None:
        return _empty("no wall-clock stamp on a [DIAG] line and no TICK line in the sidecar: the clocks cannot be aligned", off)
    if not wire:
        return _empty("no WIRE sidecar samples", off)
    if all(x[3] is None for x in fed):
        return _empty("no dgq hand= on the [DIAG] lines: the non-data share of the wire cannot be bounded", off)
    if lag_s is None:
        rtts = [x[5] for x in fed if x[5] is not None]      # leg `leg`'s own rtt (ms), not the top-level slow-leg one
        lag_s = min(LAG_MAX_S, (_median(rtts) or 0.0) / 1000.0)
    period = _median([b[0] - a[0] for a, b in zip(wire, wire[1:])])      # the sampler's measured period (s), reported per row
    rt, wt = _median([x[5] for x in fed if x[5] is not None]), _median([x[6] for x in fed if x[6] is not None])
    tw = [(e - off, eg, lo) for e, eg, lo in wire]      # the sidecar on the engine's clock
    end = min(fed[-1][0] - lag_s, tw[-1][0])
    start = max(fed[0][0] - lag_s, tw[0][0])
    k = int(start // window_s) + (0 if start % window_s == 0 else 1)
    ratios, nwin, ndil = [], 0, 0
    while (k + 1) * window_s <= end + 1e-9:
        a, b = k * window_s, (k + 1) * window_s
        dlo = _at(tw, b, 2) - _at(tw, a, 2)
        deg = _at(tw, b, 1) - _at(tw, a, 1)
        dle = _at(fed, b + lag_s, 1) - _at(fed, a + lag_s, 1)
        dll = _at(fed, b + lag_s, 2) - _at(fed, a + lag_s, 2)
        dhand = (_at(fed, b, 3) or 0) - (_at(fed, a, 3) or 0) - ((_at(fed, b, 4) or 0) - (_at(fed, a, 4) or 0))
        nwin += 1
        k += 1
        if deg <= 0 or dhand <= 0 or abs(1.0 - dhand / deg) > DILUTION_MAX:      # two-sided: the handed count must agree with the wire's within 2 % either way (evictions are taken out; a hand count above the wire is as much a mismatch as below)
            ndil += 1
            continue
        if dlo >= min_losses and dle > 0:
            ratios.append((dll / dle) / (dlo / deg))
    inb = sum(1 for r in ratios if LO <= r <= HI)
    cov = (len(ratios) / nwin) if nwin else 0.0
    out = {"n_windows": nwin, "n_qualifying": len(ratios), "n_diluted": ndil, "in_band": inb, "share": (inb / len(ratios)) if ratios else None, "coverage": cov, "lag_s": lag_s, "period_s": period, "rtt_ms": rt, "wrtt_ms": wt, "ratios": ratios, "unread": None, "offset": off}
    if len(ratios) < min_qual or cov < min_coverage:
        out["share"] = None
        out["unread"] = "%d of %d windows qualify (%d diluted; need >= %d and coverage >= %.2f)" % (len(ratios), nwin, ndil, min_qual, min_coverage)
    return out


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
    print("TWINDOW leg=%d windows=%d qualifying=%d diluted=%d in_band=%d share=%s%s" % (leg, w["n_windows"], w["n_qualifying"], w["n_diluted"], w["in_band"], "-" if w["share"] is None else "%.3f" % w["share"], " UNREAD: " + w["unread"] if w["unread"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
