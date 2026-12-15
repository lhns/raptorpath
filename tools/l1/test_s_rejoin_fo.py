#!/usr/bin/env python3
"""Session rejoin-6 (rel-failover, the stalled-leg term): the plan (session, arms, hint, duration, strings, budget) and the O2 recovery reading (s_rejoin.fo_recovery / fo_row) on synthetic acked series.
Run: python3 test_s_rejoin_fo.py"""
import hermetic  # noqa: F401
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["RJ_SESSION"] = "rejoin-6"
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


check("session rejoin-6 is active with the stage o2 alone, seats B and M", pr.SESSION_NAME == "rejoin-6" and pr.SESSION["rejoin-6"] == ("o2",) and pr.SEAT_ORDER == ("B", "M") and pr.FO_SESSION)
check("O2 at Auto, c8, leg 0 c2s dark 27 s, onset 20 s + jitter, arms MR1 (scored) and BR1 (reported), 12 + 12 rows",
      pr.STAGE_HINT["o2"] == "auto" and pr.STAGE_CELL["o2"] == "c8-100" and pr.D_LO[("o2", "c2s")] == 27.0 and pr.STAGE_ARMS["o2"] == ("MR1", "BR1") and pr.SCORED_ARMS["o2"] == ("MR1",)
      and pr.n_rows("o2") == 24 and all(g == ["MR1", "BR1"] for g in pr.registered_groups("o2")) and len(pr.registered_groups("o2")) == 12)
out = subprocess.run([sys.executable, os.path.join(HERE, "plan_rejoin.py"), "armspec", "rjO2", "c8-100", "MR1", "111", "1"], capture_output=True, text=True, env=dict(os.environ, RJ_SESSION="rejoin-6")).stdout.split()
check("armspec: 82.5 MB, timeout 200 s, auto, blackout 0:c2s:<onset>:27, pacing 6 Mbit/s", out[:3] == ["82500000", "200", "auto"] and out[3].startswith("0:c2s:2") and out[3].endswith(":27") and "RWM_PERF_RATE_MBIT=6" in out, out)
check("both arms share the onset (the pair differs by the seat alone)", pr.jitter("o2", "MR1", 3) == pr.jitter("o2", "BR1", 3))
check("seat strings: M needs stall_mean_us=, B forbids it; both need the [RJ] readout and T-send", ("need", "stall_mean_us=") in pr.strings("M") and ("forbid", "stall_mean_us=") in pr.strings("B")
      and all(("need", x) in pr.strings(sd) for sd in ("B", "M") for x in pr.RJ_STRINGS) and all(("need", pr.TSEND_STRING) in pr.strings(sd) for sd in ("B", "M")))
check("budget: the session's worst case is within the 5 h cap and below its hard offset (5 400 s)", pr.worst_s("rejoin-6") <= pr.HARD_OFFSET_S["rejoin-6"] - pr.HARD_RESERVE_S // 2 and pr.HARD_OFFSET_S["rejoin-6"] <= pr.SESSION_CAP_S, (pr.worst_s("rejoin-6"), pr.HARD_OFFSET_S["rejoin-6"]))
check("the rejoin seats include B in this session (main rejoins)", s.rj_seats() == ("M", "S", "B") or set(s.rj_seats()) >= {"M", "B"}, s.rj_seats())

# ── the recovery reading on synthetic series: 0.25 s ticks, 640 sym/s before the outage at t = 20 ──
def series(rec_at, dark_rate=3.0, t_end=60.0):
    out, c, t = [], 1000, 0.0
    while t <= t_end:
        out.append((round(t, 2), c))
        r = 640.0 if (t < 20.0 or t >= 20.0 + rec_at) else dark_rate
        c += int(r * 0.25)
        t += 0.25
    return out


for rec, ok_bound in ((0.0, True), (0.5, True), (1.2, True), (1.5, False), (14.0, False)):
    r, thr, pre, sp = s.fo_recovery(series(rec), 20.0, 20.0, s.FO_LEG1_SYM)
    want = rec
    check(f"recovery {rec} s reads {want} s within one tick; threshold half the pre-outage rate; bound {'holds' if ok_bound else 'fails'}",
          r is not None and abs(r - want) <= 0.5 and abs(thr - 320.0) < 5 and abs(pre - 640.0) < 5 and (r <= s.FO_BOUND_S + sp) == ok_bound, (r, thr, pre, sp))
r, thr, pre, sp = s.fo_recovery(series(99.0), 20.0, 20.0, s.FO_LEG1_SYM)
check("a series that never recovers reads infinity", r == float("inf"))
check("fewer than two points before the onset: no pre-outage rate, UNKNOWN", s.fo_recovery([(19.9, 1), (20.1, 2), (21.0, 30)], 20.0, 20.0, 2000.0)[0] is None)
check("the ceiling is the surviving leg: a pre-outage rate above leg 1 is capped (threshold = half of leg 1's rate)", abs(s.fo_recovery(series(0.0), 20.0, 20.0, 400.0)[1] - 200.0) < 1)


class P:      # a parsed client log: diag lines with the cum fields
    pass


def parsed(ser, src=1000):
    return {"diag": [{"t": t, "cum_s": src, "cum_a": c} for t, c in ser]}


cli_eta = "[ETA] site=sender fhat_us=1950 n=4 zero=0.25 place_n=1 cold_r=0 cold_ge=0 ref_fl=0 w_cold=0 w_n=0 w_calls=9 stall=0.0900 stall_mean_us=218000\n"
base = {"status": "VALID", "clauses": {}, "fails": [], "unknown": [], "verdict": "REPORT", "rep_vals": {}}
m = s.fo_row(dict(base, clauses={}), parsed(series(0.5)), cli_eta, 0.0, 0.0, 20.0, 47.0, "M")
check("an M row recovering in 0.5 s with the stall gauge above 0 is PASS", m["verdict"] == "PASS" and m["clauses"]["recovery"]["ok"] and m["clauses"]["stall"]["ok"], m)
m = s.fo_row(dict(base, clauses={}), parsed(series(14.0)), cli_eta, 0.0, 0.0, 20.0, 47.0, "M")
check("an M row recovering in 14 s is REFUTED on `recovery`", m["verdict"] == "REFUTED" and m["fails"] == ["recovery"], m)
m = s.fo_row(dict(base, clauses={}), parsed(series(0.5)), "", 0.0, 0.0, 20.0, 47.0, "M")
check("an M row whose stall gauge never printed is UNKNOWN (the mechanism did not execute), not PASS", m["verdict"] == "UNKNOWN" and m["unknown"] == ["stall"], m)
b = s.fo_row(dict(base, clauses={}), parsed(series(14.0)), "", 0.0, 0.0, 20.0, 47.0, "B")
check("a B row is reported: its recovery is read, no clause, no verdict", b["verdict"] == "REPORT" and not b["clauses"] and abs(b["fo"]["recovery"] - 14.0) <= 0.5, b)
check("a series the engine's exit cut (the count falls) ends at the fall", len(s.fo_series(parsed([(0, 5), (1, 9), (2, 3), (3, 4)]), 0.0, 0.0)) == 2)
print("FAILS", fails)
sys.exit(1 if fails else 0)
