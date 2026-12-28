#!/usr/bin/env python3
"""Tests for score.py and schedule.py. Exit code = number of failures (like tools/l1/test_*.py).

A synthetic 1000 s run is written to a temp dir; each test breaks one thing and expects exactly
that criterion to FAIL, so every criterion has a case that fails without its check.
"""
import contextlib
import io
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import schedule  # noqa: E402
import score  # noqa: E402
import content_stream  # noqa: E402

cs_pct = content_stream.pct

T0 = 1_000_000.0
DUR = 1000
fails = []


def check(name, cond):
    if not cond:
        fails.append(name)
        print("FAIL", name)


def make_run(d, ping_hole=(), flow_fail=0, rss_growth=1.0, fds_end=40, panic=False, restore_ok=True,
             server_alive=1, restart_delay=3.0, both_delay=2.0, errors=0, comm="raptorpath", checks=True,
             hint=None, cfg_hint=None, cfg_extra="", content_pps=0, rss_step_at=None):
    """A passing run: outages at +100 (path 0, 30 s) and +300 (both, 20 s), kill at +500, outage at +700 (path 1), end +DUR."""
    ev = ([(T0 - 5, "pid_check", f"role=server pid=10 comm={comm} want=raptorpath"), (T0 - 4, "pid_check", f"role=client pid=11 comm={comm} want=raptorpath")]
          if checks else []) + [
        (T0, "run_start", f"duration={DUR}"),
        (T0 + 100, "outage_start", "path=0 dur=30"), (T0 + 130, "outage_end", "path=0"),
        (T0 + 300, "both_start", "dur=20"), (T0 + 320, "both_end", ""),
        (T0 + 500, "client_kill", "pid=11"), (T0 + 501, "pid_check", f"role=client pid=12 comm={comm} want=raptorpath"), (T0 + 501, "client_restart", "pid=12"),
        (T0 + 700, "outage_start", "path=1 dur=30"), (T0 + 730, "outage_end", "path=1"),
        (T0 + DUR, "run_end", f"server_alive={server_alive} client_alive=1"),
    ]
    (d / "events.tsv").write_text("".join(f"{t}\t{k}\t{v}\n" for t, k, v in ev))
    (d / "meta.txt").write_text(f"mode=smoke\nduration_s={DUR}\nbaseline_s=100\n" + (f"hint={hint}\n" if hint else "")
                                + f"content_pps={content_pps}\nmono_offset_ns={int(T0 * 1e9)}\nbin_version=raptorpath 0.2.0\n")
    # ping: 1/s, dark during outages (path outage keeps pinging; both and kill go dark), plus holes
    dark = [(T0 + 300, T0 + 320 + both_delay), (T0 + 500, T0 + 501 + restart_delay)]
    lines = []
    for s in range(1, DUR):
        t = T0 + s
        if any(a <= t < b for a, b in dark) or any(a <= t < b for a, b in ping_hole):
            continue
        lines.append(f"[{t:.6f}] 64 bytes from 10.99.0.1: icmp_seq={s} ttl=64 time=41.0 ms")
    (d / "ping.log").write_text("\n".join(lines) + "\n")
    flows = []
    for i in range(DUR // 5):
        bad = i < flow_fail
        flows.append(f"{T0 + 1 + 5 * i}\t{28 if bad else 0}\t{0 if bad else 200}\t{0 if bad else 1048576}\t{60.0 if bad else 0.9}")
    (d / "flows.tsv").write_text("\n".join(flows) + "\n")
    rows = []
    for role, pid in (("server", 10), ("client", 11)):
        for s in range(10, 500 if role == "client" else DUR, 10):
            rss = 50000 * (1 + (rss_growth - 1) * s / DUR) if rss_step_at is None else 50000 * (rss_growth if s >= rss_step_at else 1)
            rows.append(f"{T0 + s}\t{role}\t{pid}\t{rss:.0f}\t5.0\t{fds_end if s > 0.75 * DUR else 40}\t9")
    for s in range(510, DUR, 10):
        rows.append(f"{T0 + s}\tclient\t12\t50000\t5.0\t40\t9")
    (d / "samples.tsv").write_text("\n".join(rows) + "\n")
    snap = "## client routes\n10.99.0.0/24 dev rpath0\n## client resolv.conf\nnameserver 192.0.2.53\n"
    (d / "state-before.txt").write_text(snap)
    (d / "state-after.txt").write_text(snap if restore_ok else snap.replace("192.0.2.53", "10.99.0.1"))
    logs = "INFO started\n" + ("thread 'main' panicked at src/x.rs:1\n" if panic else "") + "\x1b[31mERROR\x1b[0m boom 3\n" * errors
    cfg = "" if hint is None and cfg_hint is None else (
        f"INFO raptorpath: resolved configuration peer_config=PeerConfig {{ tun_name: \"rpath0\", protocol_hint: {cfg_hint or hint.capitalize()}, "
        f"is_server: false{cfg_extra} }}\n")
    (d / "client.log").write_text(cfg + logs)
    (d / "server.log").write_text(cfg + "INFO started\n[DIAG] t=1\n")


def run(**kw):
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t)
        make_run(d, **kw)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = score.score(d, json_out=True)
        out = buf.getvalue()
        return rc, out, (d / "score.json").read_text()


rc, out, _ = run()
check("baseline passes", rc == 0 and "RESULT: PASS" in out)
check("ERROR lines are info, not failures", run(errors=3)[0] == 0 and "3 lines, 1 distinct" in run(errors=3)[1])

rc, out, _ = run(ping_hole=[(T0 + 110, T0 + 115)])
check("single-path gap over 3 s fails", rc == 1 and "FAIL  single-path outage: ping gap" in out)
rc, out, _ = run(ping_hole=[(T0 + 110, T0 + 112)])  # a 3 s gap (replies at +109 and +112)
check("a gap of exactly 3 s passes", rc == 0)
rc, out, _ = run(ping_hole=[(T0 + 200, T0 + 215)])  # a hole outside every outage window
check("a hole outside the outage windows is not scored by the outage rule", rc == 0)
rc, out, _ = run(both_delay=6.0)
check("both-paths recovery over 5 s fails", rc == 1 and "both-paths outage: carries again" in out and "FAIL  both" in out)
rc, out, _ = run(both_delay=4.0)
check("both-paths recovery under 5 s passes", rc == 0)
rc, out, _ = run(restart_delay=11.0)
check("restart recovery over 10 s fails", rc == 1 and "FAIL  client restart" in out)
rc, out, _ = run(restart_delay=9.0)
check("restart recovery under 10 s passes", rc == 0)
rc, out, _ = run(flow_fail=3)  # 3 of 200
check("98.5 % flows fail", rc == 1 and "FAIL  short flows" in out)
rc, out, _ = run(flow_fail=1)  # 1 of ~197 scored (the kill window's flows are excluded)
check("99 % flows pass", rc == 0)
rc, out, _ = run(rss_growth=2.0)
check("rss growth over 20 % fails", rc == 1 and "FAIL  RSS" in out)
rc, out, _ = run(rss_growth=1.1)
check("rss growth of 10 % passes", rc == 0)
# the baseline is the first complete fault cycle (both outage ends +5, kill/restart +10 => +511): a step before it is
# the fault high-water mark, not growth; a step after it is. The old rule is printed, not gated.
rc, out, _ = run(rss_growth=1.5, rss_step_at=200)
check("a step before the first complete fault cycle passes", rc == 0 and "old rule (baseline +100 s) +50.0 %, not gated" in out)
rc, out, _ = run(rss_growth=1.5, rss_step_at=700)
check("a step after the first complete fault cycle fails", rc == 1 and "FAIL  RSS" in out)
rc, out, _ = run(rss_growth=1.5, rss_step_at=200, fds_end=40)
check("client#1 (dead before the cycle completes) is not measurable, client#2 is scored", "client#1 not measurable" in out and "client#2 rss" in out)
# a leg with no fault start after the cycle (or under 2 * AVG_N samples) is "not measurable", not PASS
ev = [(0.0, "outage_start", ""), (30.0, "outage_end", ""), (500.0, "both_start", ""), (520.0, "both_end", "")]
smp = {"server": [(float(t), "1", 50000, 1.0, 9) for t in range(0, 600, 10)]}
st, txt = score.check_growth(smp, 100.0, ev)
check("no fault after the first cycle is not measurable", st == "N/M" and "not measurable" in txt)
smp = {r: [(float(t), "1", 50000, 1.0, 9) for t in range(0, 2000, 10)] for r in ("server", "client")}
st, txt = score.check_growth(smp, 100.0, ev)
check("a long tail with no fault after the first cycle is still not measurable", st == "N/M")
st, txt = score.check_growth(smp, 100.0, ev + [(1000.0, "outage_start", ""), (1030.0, "outage_end", "")])
check("a fault after the first cycle makes it measurable", st == "PASS")
smp = {r: [(float(t), "1", 50000, 1.0, 9) for t in range(520, 600, 10)] for r in ("server", "client")}
st, txt = score.check_growth(smp, 100.0, ev + [(560.0, "outage_start", ""), (590.0, "outage_end", "")])
check("under 2 * AVG_N samples after the baseline is not measurable", st == "N/M")
rc, out, _ = run(fds_end=80)
check("fd growth fails", rc == 1 and "FAIL  RSS growth and fd" in out)
rc, out, _ = run(panic=True)
check("a panic fails", rc == 1 and "FAIL  no crash" in out)
rc, out, _ = run(comm="bash")
check("a sampled pid that is not raptorpath fails", rc == 1 and "FAIL  sampled pids are the engine process" in out and "is 'bash'" in out)
rc, out, _ = run(checks=False)
check("a run with no pid_check events fails", rc == 1 and "no pid_check for the server" in out)
rc, out, _ = run(server_alive=0)
check("a dead server at the end fails", rc == 1 and "server not alive" in out)
rc, out, _ = run(restore_ok=False)
check("resolv.conf not restored fails", rc == 1 and "FAIL  routes and resolv.conf" in out)
check("p99 is reported", "p99" in run()[1])

# ---- legs: the hint witness, the Realtime TCP cost, the content row ----
rc, out, _ = run(hint="realtime")
check("a realtime leg passes", rc == 0 and "PASS  protocol hint reached the engine: leg realtime" in out)
rc, out, _ = run(hint="auto", cfg_hint="Realtime")
check("a leg whose engine resolved another hint fails", rc == 1 and "FAIL  protocol hint reached" in out and "the leg is auto" in out)
rc, out, _ = run(hint="realtime")
with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    make_run(d, hint="realtime")
    (d / "server.log").write_text("INFO started\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score(d)
    check("no resolved-configuration line fails the witness", rc == 1 and "no 'resolved configuration' line" in buf.getvalue())
rc, out, _ = run()
check("a run that predates legs: hint witness is INFO, scored as Auto", rc == 0 and "INFO  protocol hint reached the engine: not recorded" in out and "hint auto" in out)
rc, out, _ = run(hint="realtime", flow_fail=3)
check("realtime: short-flow completion is the reported TCP cost, not a clause",
      rc == 0 and "INFO  short flows: the TCP cost in this leg (not a clause)" in out and "FAIL" not in out and "TCP cost: short flows" in out)
rc, out, _ = run(hint="auto", flow_fail=3)
check("auto: the same flows still fail", rc == 1 and "FAIL  short flows" in out)
rc, out, _ = run(hint="realtime", ping_hole=[(T0 + 110, T0 + 115)])
check("realtime: the outage gap is still a clause", rc == 1 and "FAIL  single-path outage: ping gap" in out)
rc, out, _ = run(hint="realtime", restart_delay=11.0, both_delay=6.0, rss_growth=2.0, panic=True)
check("realtime: restart, both-paths, growth and crash clauses all gate",
      rc == 1 and all(x in out for x in ("FAIL  client restart", "FAIL  both-paths", "FAIL  RSS growth", "FAIL  no crash")))
# version-aware witnesses: printed as found, absence said so
out = run(hint="auto", cfg_extra=", window_reliable: true")[1]
check("window_reliable present is reported with its value", "window_reliable = true" in out)
out = run(hint="auto")[1]
check("window_reliable absent is said to be absent, not mapped", "window_reliable absent from the resolved config" in out and "no line (this binary does not print it)" in out)
with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    make_run(d, hint="auto")
    (d / "client.log").write_text((d / "client.log").read_text() + "INFO [DPRICE] lambda=inf mu=1.5\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        score.score(d)
    check("[DPRICE] present is reported with its values", "client: window_reliable absent from the resolved config; [DPRICE] lambda=inf mu=1.5" in buf.getvalue())

# content row: 100 pps for 10 s; seq 5 lost, seq 7 arrives after 8 (reorder), seq 9 twice; delays 10 ms except one at 500 ms
def write_seg(d, k, start_ns, n=1000, pps=100, lost=(5,), reorder=(7, 8), slow=(50,), refused=0):
    sent = f"n={n} sent_ok={n - refused} start_ns={start_ns} first_ns={start_ns} last_ns={start_ns + n * 10_000_000} pps={pps} size=200\n"
    (d / f"content-{k}-sent.txt").write_text(sent)
    lines, order = [], [i for i in range(n) if i not in lost]
    if reorder:
        ia, ib = order.index(reorder[0]), order.index(reorder[1])
        order[ia], order[ib] = order[ib], order[ia]
    for i in order:
        t = start_ns + i * 10_000_000
        lines.append(f"{i} {t + (500_000_000 if i in slow else 10_000_000)} {t}")
    lines.append(lines[3])  # a duplicate
    (d / f"content-{k}-recv.txt").write_text("\n".join(lines) + "\n")


with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    make_run(d, hint="auto", content_pps=100)
    write_seg(d, 0, 10 * 10**9)            # epoch T0+10 .. +20: outside every fault window
    write_seg(d, 1, 100 * 10**9, lost=(), reorder=None, slow=())   # epoch T0+100 .. +110: inside the path-0 outage window
    ev = score.read_events(d / "events.tsv") + [(T0 + 12, "content_seg_failed", "k=9")]
    c = score.content_stats(d, ev, score.read_meta(d / "meta.txt"))
    check("content: two segments read", c["segs"] == 2 and c["sent"] == 2000)
    check("content: share counts distinct packets (the duplicate does not)", c["got"] == 1999 and c["dups"] == 2)
    check("content: reorder counts the packet that arrived after a higher seq", c["reorder"] == 1)
    check("content: one-way delay p50 is the 10 ms of most packets", abs(cs_pct(c["delay"], 0.5) - 10.0) < 1e-6 and max(c["delay"]) == 500.0)
    check("content: outside-fault-window share uses the packets scheduled there", c["q_sched"] == 1000 and c["q_got"] == 999 and len(c["qdelay"]) == 999)
    check("content: failed segments are counted", c["failed_segs"] == 1)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score(d)
    o = buf.getvalue()
    check("content row is reported in the score", rc == 0 and "delivered share 99.95 %" in o and "reorder 1" in o and "p95" in o)
with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    make_run(d, hint="auto", content_pps=100)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score(d)
    check("a content row asked for that produced nothing fails", rc == 1 and "FAIL  content row produced data" in buf.getvalue())
check("no content row requested says so", "no content row requested" in run(hint="auto")[1])

# a --legs run: each leg scored, the side-by-side rows, OVERALL
with tempfile.TemporaryDirectory() as t:
    root = pathlib.Path(t)
    for leg in ("realtime", "auto"):
        (root / leg).mkdir()
        make_run(root / leg, hint=leg, flow_fail=3 if leg == "realtime" else 0)
    (root / "legs.log").write_text("=== leg auto 1\n=== leg auto rc=0 2\n=== leg realtime 3\n=== leg realtime rc=0 4\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score_legs(root)
    o = buf.getvalue()
    check("legs: both pass, auto printed first", rc == 0 and "OVERALL: PASS" in o and o.index("[auto] soak score") < o.index("[realtime] soak score"))
    check("legs: realtime against auto row", "realtime against auto: flow time p50" in o and "completion 100.0 % -> 98.5 %" in o)
    (root / "legs.log").write_text((root / "legs.log").read_text() + "=== leg bulk 5\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score_legs(root)
    check("legs: a leg that never produced events fails the run", rc == 1 and "bulk: leg did not run" in buf.getvalue())
    (root / "auto" / "client.log").write_text("thread 'main' panicked at x\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = score.score_legs(root)
    check("legs: one failing leg fails the run", rc == 1 and "OVERALL: FAIL (auto" in buf.getvalue())

# short-run flow rule: fewer than 100 flows is INFO, not a failure
check("p99 nearest rank", score.p99([float(i) for i in range(1, 101)]) == 99.0)
rows = [(T0 + i, 0, 0, 0, 60.0) for i in range(50)]
check("fewer than 100 flows is not rate-scored",
      score.check_flows(rows, [(T0 - 1, "run_start", ""), (T0 + 99, "run_end", "")])[0] == "INFO")

# flows started in the planned client-kill window (kill - 2 s .. restart + 5 s) are reported apart
ev = [(T0 - 1, "run_start", ""), (T0 + 999, "run_end", ""), (T0 + 500, "client_kill", ""), (T0 + 510, "client_restart", "")]
good = [(T0 + i, 0, 200, 1048576, 0.9) for i in range(0, 1000, 5) if not 498 <= i <= 515]
dead = [(T0 + i, 28, 0, 0, 60.0) for i in range(498, 516, 5)]
st, txt = score.check_flows(good + dead, ev)
check("kill-window flows are excluded from the rate", st == "PASS" and "complete (100.0 %)" in txt)
check("kill-window flows are reported apart", "excluded, started in the client-kill window: 0/4 complete" in txt)
check("flows just outside the window still count",
      score.check_flows(good + [(T0 + 496, 28, 0, 0, 60.0)] * 20, ev)[0] == "FAIL")

# INFO rows of the load and the ping (reported, never gating)
with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    (d / "i.log").write_text(
        "1000049 [  5]   0.00-1.00   sec  3.90 MBytes  32.0 Mbits/sec\n"
        "1000050 [  5]   2.00-3.00   sec  2.10 MBytes  17.6 Mbits/sec\n"
        "1000051 [  5]   3.00-4.00   sec  3.00 MBytes  25.2 Mbits/sec\n"
        "1000052 [  5]   4.00-5.00   sec   512 KBytes  4.19 Mbits/sec\n"
        "1000053 [  5]   0.00-3.00   sec  5.6 MBytes  15.6 Mbits/sec  receiver\n")
    iv = score.read_iperf(d / "i.log")
    check("iperf intervals parse; summary lines and the first 2 s skipped", iv == [(1000050.0, 17.6), (1000051.0, 25.2), (1000052.0, 4.19)])
ev = [(T0, "run_start", ""), (T0 + 100, "outage_start", "path=0 dur=30"), (T0 + 130, "outage_end", "path=0"),
      (T0 + 400, "run_end", ""), (T0 + 415, "sat_start", "dur=120"), (T0 + 535, "sat_end", "")]
rtt = [(T0 + i, 50.0 if not (95 <= i <= 160) else 900.0) for i in range(61, 400)] + \
      [(T0 + 400 + i, 300.0) for i in range(416, 535 - 400)]
check("held-load ping leaves the fault window out", "p95 50 ms" in score.info_held_ping(ev, rtt) and "max 50 ms" in score.info_held_ping(ev, rtt))
check("saturation ping uses its own window", "p50 300 ms" in score.info_sat_ping(ev, [(T0 + 430 + i, 300.0) for i in range(100)]))
check("no saturating row says so", "no saturating row" in score.info_sat_ping(ev[:4], rtt))
bad = [(T0 + 131 + i, 28.0) for i in range(40)]
alt = [(T0 + 131 + i, 21.0 if i % 2 else 14.0) for i in range(40)]
check("catch-up after an outage is flagged", "windows over the limit" in score.info_held_rate(ev, bad, 18.0) and "none over" not in score.info_held_rate(ev, bad, 18.0))
check("a lumpy 21/14 sender averaging 17.5 is not catch-up", "none over the limit" in score.info_held_rate(ev, alt, 18.0))
check("path-0 outage goodput averages the carried intervals",
      "9.0 mean" in score.info_p0_outage_goodput(ev, [(T0 + 110 + i, 9.0) for i in range(15)] + [(T0 + 101, 0.0)]))
check("path-1 outage is not read as path-0 goodput", "no path-0 outage" in score.info_p0_outage_goodput(
    [(T0 + 100, "outage_start", "path=1 dur=30"), (T0 + 130, "outage_end", "path=1")], []))

# schedule
ev, dropped = schedule.build(14400, 1200, 30, 3600, 1800, 20, 0.45)
kinds = [k for _, k, _, _ in ev]
check("4 h: both-paths once an hour", kinds.count("both") == 4)
check("4 h: one kill", kinds.count("kill") == 1)
check("4 h: single paths alternate", [a for _, k, a, _ in ev if k == "single"][:4] == ["0", "1", "0", "1"])
ts = [t for t, *_ in ev]
check("events never overlap", all(b - a >= 30 for a, b in zip(ts, ts[1:])))
ev, _ = schedule.build(600, 100, 30, 600, 400, 20, 0.45)
check("smoke: has kill, both and singles on both paths",
      {k for _, k, _, _ in ev} == {"kill", "both", "single"} and {a for _, k, a, _ in ev if k == "single"} == {"0", "1"})
check("nothing ends in the last 30 s", all(t + d <= 600 - 30 for t, _, _, d in ev))

# --both-only: soak.sh prints a schedule of both-path outages only, one per period, none dropped
import subprocess
_o = subprocess.run(["bash", str(pathlib.Path(__file__).parent / "soak.sh"), "--print-schedule", "--duration", "7200", "--both-only", "600"],
                    capture_output=True, text=True)
_l = [x.split() for x in _o.stdout.splitlines()]
check("both-only: 11 both outages of 20 s, 600 s apart, nothing else",
      len(_l) == 11 and all(x[1] == "both" and x[3] == "20" for x in _l) and [int(x[0]) for x in _l] == list(range(600, 7200, 600)) and "dropped" not in _o.stderr)

print(f"{len(fails)} failed" if fails else "all ok")
sys.exit(len(fails))
