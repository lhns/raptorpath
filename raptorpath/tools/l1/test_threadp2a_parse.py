#!/usr/bin/env python3
"""Offline exercise of `threadp2a_parse.py` (docs/status.md §12) on SYNTHETIC
lines and rows.

    python3 test_threadp2a_parse.py        # exit 0 iff every check passes

NO ENGINE, NO VM. `[CTLD]` is transcribed from net/receiver.rs's format,
`[ACKDIAG]` from net/ackdiag.rs's. The scorer is checked on hand-built rows
whose verdict is known in advance (absolute checks, not ordinal ones).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import threadp2a_parse as tp  # noqa: E402

CHECKS = 0
FAILS = []


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)
        print("FAIL", msg)


TS = "\x1b[2m2026-10-05T10:00:00.000000Z\x1b[0m \x1b[32m INFO\x1b[0m raptorpath::net: "

# ── acks per datagram: the LAST [CTLD] line, Σ tx / Σ rx ─────────────────
srv = [
    TS + "[CTLD] p0 tx=10 rx=10 dgrx0[fr=10 rd=10 ev=0] rxdrop0=0",
    TS + "[CTLD] p0 tx=900 rx=1000 p1 tx=100 rx=1000 dgrx0[fr=1000 rd=1000 ev=0] rxdrop0=0 rxdrop1=0",
]
check(tp.ctld_ratio(srv) == 0.5, f"ctld ratio {tp.ctld_ratio(srv)}")
check(tp.ctld_ratio([TS + "nothing"]) is None, "no CTLD -> None")
check(tp.ctld_ratio([TS + "[CTLD] p0 tx=5 rx=0"]) is None, "rx 0 -> None")

# ── ack inter-arrival: last [ACKDIAG] gap_us per path ────────────────────
cli = [
    TS + "[ACKDIAG] p0 win=2.00s acks=10/z=0(0.0%) gap_us[p50=1 p90=2 p99=3 n=10] drecv[p50=1 p90=1 max=1 n=10 sum=10]",
    TS + "[ACKDIAG] p0 win=2.00s acks=20/z=0(0.0%) gap_us[p50=40 p90=90 p99=400 n=20] drecv[p50=1 p90=1 max=1 n=20 sum=20]",
    TS + "[ACKDIAG] p1 win=2.00s acks=7/z=0(0.0%) gap_us[p50=50 p90=60 p99=70 n=7] drecv[p50=1 p90=1 max=1 n=7 sum=7]",
]
g = tp.ackdiag_gaps(cli)
check(g.get(0) == {"p50": 40, "p90": 90, "p99": 400, "n": 20}, f"ackdiag p0 last line {g.get(0)}")
check(g.get(1) == {"p50": 50, "p90": 60, "p99": 70, "n": 7}, f"ackdiag p1 {g.get(1)}")

# ── the min-max rule ─────────────────────────────────────────────────────
r, _ = tp.reading([90, 91, 92], [100, 101, 102], 0.05, True)
check(r == "WORSE", f"disjoint and beyond the band -> WORSE ({r})")
r, _ = tp.reading([90, 91, 103], [100, 101, 102], 0.05, True)
check(r == "TREND-WORSE", f"beyond the band, ranges overlap -> TREND-WORSE ({r})")
r, _ = tp.reading([99, 100, 101], [100, 101, 102], 0.05, True)
check(r == "WITHIN", f"inside the band -> WITHIN ({r})")
r, _ = tp.reading([50, 51, 52], [100, 101, 102], 0.05, False)
check(r == "BETTER", f"lower-is-better, disjoint below -> BETTER ({r})")
check(tp.reading([1], [], 0.05, True)[0] == "VACUOUS", "no reference -> VACUOUS")
check(tp.reading([], [1], 0.05, True)[0] == "WORSE", "P2A has no value -> WORSE")

# ── the RTprop / [LAG] tolerance: max(5 %, MAIN half-range / median) ──────
check(abs(tp.spread_rel([100, 100, 100]) - 0.05) < 1e-12, "flat MAIN -> the 5 % floor")
check(abs(tp.spread_rel([80, 100, 120]) - 0.20) < 1e-12, f"half-range 20 / median 100 -> 0.20 ({tp.spread_rel([80, 100, 120])})")


# ── a cell verdict on hand-built rows ────────────────────────────────────
def row(arm, mbps, cli, srv, rtp, lag_c=1000, lag_s=1000, feed=1.0, seed="42", rep=1):
    r = {"cell": "c1s-400", "arm": arm, "seed": seed, "rep": rep, "status": "LIVE", "dnf": False,
         "mbps": mbps, "cpu_cli": cli, "cpu_srv": srv, "rtp_floor_p0": rtp,
         "cli_lag_p99_us": lag_c, "srv_lag_p99_us": lag_s, "feed_ratio_p0": feed, "problems": [],
         "bin": tp.ARM_BIN[arm], "bin_sha": None}
    return r


base = [row("MAIN", 500 + i, 5.8, 8.2, 2400 + 10 * i, rep=i) for i in range(6)]
same = [row("P2A", 501 + i, 5.8, 8.2, 2400 + 10 * i, rep=i) for i in range(6)]
lines = []
v = tp.cell_verdict(base + same, base + same, "c1s-400", [], lines.append)
check(v == "SAME", f"identical arms -> SAME ({v}): {lines[-1]}")
slow = [row("P2A", 400 + i, 5.8, 8.2, 2400, rep=i) for i in range(6)]
lines = []
v = tp.cell_verdict(base + slow, base + slow, "c1s-400", [], lines.append)
check(v == "WORSE", f"goodput disjoint -20 % -> WORSE ({v})")
lagged = [row("P2A", 501 + i, 5.8, 8.2, 2400, lag_c=5000, rep=i) for i in range(6)]
lines = []
v = tp.cell_verdict(base + lagged, base + lagged, "c1s-400", [], lines.append)
check(v == "WORSE" and any("lag_p99_cli: WORSE" in ln for ln in lines), f"[LAG] p99 x5 -> WORSE ({v})")
fed = [row("P2A", 501 + i, 5.8, 8.2, 2400, feed=1.5, rep=i) for i in range(6)]
lines = []
v = tp.cell_verdict(base + fed, base + fed, "c1s-400", [], lines.append)
check(v == "WORSE", f"feed 1.5 x MAIN -> WORSE ({v})")
few = same[:2]
lines = []
v = tp.cell_verdict(base + few, base + few, "c1s-400", [], lines.append)
check(v == "UNSCOREABLE", f"2 live P2A rows -> UNSCOREABLE ({v})")

print("test_threadp2a_parse: %d checks, %d failed" % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
