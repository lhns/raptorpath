#!/usr/bin/env python3
"""Tests for tools/soak/content_stream.py (the paced UDP content row): packet parsing, per-packet aggregation
(share, reorder, duplicates, delay distribution, late counts), a loopback send/recv, and the null-band walker.
Exit code = number of failures. Run: python -I test_content_stream.py"""
import json
import math
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I does not put the script dir on the path
import hermetic  # noqa: E402,F401  (Amendment 1: no launch env leaks into a test)
sys.path.insert(0, os.path.join(HERE, "..", "soak"))
import content_stream as cs  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)) if not ok else ""))
    if not ok:
        fails += 1


MS = 1_000_000

# packet round trip, padding, foreign datagrams
p = cs.build_packet(7, 123456789, 200)
check("packet is SIZE bytes", len(p) == 200)
check("packet parses", cs.parse_packet(p) == (7, 123456789))
check("short datagram is not ours", cs.parse_packet(b"RPC1\0\0") is None)
check("wrong magic is not ours", cs.parse_packet(b"XXXX" + p[4:]) is None)
check("SIZE below header still holds the header", len(cs.build_packet(1, 1, 4)) == cs.HDR.size)

# aggregation: 10 sent (pps 10, size 100), seq 5 and 9 never arrive, 3 arrives after 4 (reorder), 4 arrives twice
# delays (ms): seq -> d ; arrival order 0 1 2 4 3 4(dup) 6 7 8
d = {0: 10, 1: 10, 2: 10, 4: 10, 3: 40, 6: 10, 7: 10, 8: 100}
order = [0, 1, 2, 4, 3, 4, 6, 7, 8]
recs, t = [], 0
for q in order:
    t += 5 * MS
    dl = d[q]
    recs.append((q, 1000 * MS + t, 1000 * MS + t - dl * MS))
sent = cs.parse_sent("n=10 sent_ok=10 first_ns=1 last_ns=2 pps=10 size=100")
s = cs.summarize(recs, sent)
check("share counts distinct seqs", s["n_got"] == 8 and abs(s["sigma"] - 0.8) < 1e-12 and s["lost"] == 2, s)
check("duplicate counted, not delivered twice", s["dups"] == 1, s)
check("reorder = arrivals after a higher seq", s["reorder"] == 1, s)
check("delay mean", abs(s["d_mean"] - (10 * 6 + 40 + 100) / 8) < 1e-9, s)
check("delay ln-mean", abs(s["d_lnmean"] - (6 * math.log(10) + math.log(40) + math.log(100)) / 8) < 1e-9, s)
check("p50 is nearest rank", s["d_p50"] == 10 and s["d_p95"] == 100 and s["d_p99"] == 100, s)
check("late counts at k x own p50", (s["late2"], s["late3"], s["late5"], s["late10"]) == (2, 2, 1, 0), s)
check("goodput = delivered bytes / nominal span", abs(s["g_kBps"] - 8 * 100 / 1.0 / 1000) < 1e-9, s)
check("summary line round-trips as key=value", all("=" in kv for kv in cs.fmt(s).split()))

# a stream that delivers nothing, and one in perfect order
e = cs.summarize([], sent)
check("nothing delivered: sigma 0, no delay keys", e["sigma"] == 0 and "d_mean" not in e and e["reorder"] == 0, e)
ok = cs.summarize([(i, 10 * MS + i, i) for i in range(10)], sent)
check("clean stream: no reorder, no loss", ok["reorder"] == 0 and ok["lost"] == 0 and ok["sigma"] == 1.0, ok)
check("a late arrival after the last seq is still reorder only if below the top",
      cs.summarize([(0, 5, 1), (2, 6, 1), (1, 7, 1)], sent)["reorder"] == 1)

# refused sends are counted apart from loss: 10 scheduled, 8 accepted, 6 arrived -> refused 2, lost 2, sigma 6/8
r8 = cs.summarize([(i, 10 * MS + i, i) for i in range(6)], cs.parse_sent("n=10 sent_ok=8 start_ns=1 first_ns=1 last_ns=2 pps=10 size=100"))
check("refused sends are not lost", r8["refused"] == 2 and r8["lost"] == 2 and r8["n_sent"] == 8 and abs(r8["sigma"] - 0.75) < 1e-12, r8)
check("end marker is not a data packet", cs.parse_packet(cs.end_packet()) is None and cs.is_end(cs.end_packet()) and not cs.is_end(p))


def loopback(port, secs, pps, hard, drain, lead=0.3, size=200):
    """Receiver first (as in the row), sender `lead` s later; returns summary dict, the receiver's log line, elapsed s."""
    with tempfile.TemporaryDirectory() as td:
        ro, so, lo = os.path.join(td, "r.txt"), os.path.join(td, "s.txt"), os.path.join(td, "r.log")

        def rx():
            import contextlib
            with open(lo, "w") as lf, contextlib.redirect_stdout(lf):
                cs.recv(port, hard, ro, drain)

        th = threading.Thread(target=rx)
        t0 = time.monotonic()
        th.start()
        time.sleep(lead)
        cs.send("127.0.0.1", port, pps, size, secs, so)
        th.join()
        el = time.monotonic() - t0
        sent = cs.parse_sent(open(so).readline())
        s = cs.summarize(cs.parse_recv(open(ro).read().splitlines()), sent)
        log = dict(kv.split("=") for kv in open(lo).read().split())
        return s, log, sent, el


# loopback, the row's end-of-stream handling: the sender starts 1.5 s after the receiver and the stream (3 s) outlasts what
# the old receiver would have read (a fixed window of stream length - 1 s after ITS start = 2 s), yet every packet is read,
# and the receiver stops on the marker (drain 0.5 s), long before its 30 s hard stop.
port = 40000 + os.getpid() % 20000
s, log, sent, el = loopback(port, 3.0, 200, 30, 0.5, lead=1.5)
check("loopback: every packet read although the sender started late", s["n_sent"] == 600 and s["n_got"] == 600 and s["lost"] == 0 and s["reorder"] == 0, s)
check("loopback: stopped on the marker, not the hard timeout", log["reason"] == "marker" and el < 8, (log, el))
check("loopback: reads past the sender's last packet", int(log["stop_ns"]) - sent["last_ns"] >= 0.5e9 * 0.9 and int(log["last_data_ns"]) <= sent["last_ns"] + 0.5e9, (log, sent))
check("loopback: one-way delay non-negative and small", 0 <= s["d_p50"] < 50 and s["neg_delay"] == 0, s)
check("loopback: paced at the schedule (about 3 s)", 2.9 < (sent["last_ns"] - sent["first_ns"]) / 1e9 < 3.2, sent)
check("loopback: sender logs its start and no refusal on lo", sent["start_ns"] <= sent["first_ns"] and sent["sent_ok"] == sent["n"], sent)

# a dead sender: no marker ever arrives, the receiver stops at the hard timeout and says so
with tempfile.TemporaryDirectory() as td:
    lo = os.path.join(td, "r.log")
    import contextlib
    t0 = time.monotonic()
    with open(lo, "w") as lf, contextlib.redirect_stdout(lf):
        cs.recv(port + 1, 1.0, os.path.join(td, "r.txt"), 0.5)
    log = dict(kv.split("=") for kv in open(lo).read().split())
    check("no sender: stops at the hard timeout with reason=timeout", log["reason"] == "timeout" and 0.9 < time.monotonic() - t0 < 2.5, log)

# bands: two arms, 3 passes each; the arms are identical in goodput, differ in sigma
with tempfile.TemporaryDirectory() as td:
    for i in range(6):
        pd = os.path.join(td, f"pass{i + 1}")
        os.makedirs(os.path.join(pd, "c1", "D4"))
        open(os.path.join(pd, "ARM"), "w").write("A\n" if i % 2 == 0 else "B\n")
        rd = os.path.join(pd, "c1", "D4")
        sg = 0.99 + 0.001 * (i // 2) + (0.002 if i % 2 else 0)
        open(os.path.join(rd, "content.txt"), "w").write(
            f"n_sent=1000 sigma={sg} lost=10 reorder={i} d_mean=50.0 d_lnmean=3.9 d_p50=40.0 d_p95=90 d_p99=120 late2=5 late3=2 late5=1 late10=0\n")
        json.dump({"start": {"timestamp": {"timesecs": 1000.0}}, "end": {"sum_received": {"bits_per_second": 20e6, "seconds": 10.0}}},
                  open(os.path.join(rd, "iperf.json"), "w"))
        # ping: replies at 1 Hz from t=995 to 1015; only the 11 inside [1000, 1010] count. arm B is 10 ms slower.
        pg = 20.0 + (10.0 if i % 2 else 0.0)
        open(os.path.join(rd, "ping.txt"), "w").write("PING x\n" + "".join(
            f"[{995 + k}.000000] 64 bytes from 1.2.3.4: icmp_seq={k} ttl=63 time={pg if 1000 <= 995 + k <= 1010 else 999.0} ms\n" for k in range(21)))
    out = cs.bands(td, 50, 49)
    rows = {l.split("\t")[0]: l.split("\t") for l in out.splitlines() if "\t" in l}
    check("bands: header names the cell and n", "c1/D4  n_A=3 n_B=3" in out, out)
    check("bands: identical goodput gives zero diff and zero band", rows["gp_mbit"][3] == "+0.0000" and rows["gp_mbit"][5] == "0.0000", rows.get("gp_mbit"))
    # sigma: A = .99,.991,.992 ; B = .992,.993,.994 -> diff -0.0020 ; sd_pooled 0.001 ; band = 2.776*0.001*sqrt(2/3)
    check("bands: sigma diff", rows["sigma"][3] == "-0.0020", rows["sigma"])
    check("bands: sigma 95% band uses t(4)", abs(float(rows["sigma"][5]) - 2.776 * 0.001 * math.sqrt(2 / 3)) < 1e-4, rows["sigma"])
    check("bands: u columns present when delta given", "u" in rows and "u_ln" in rows)
    check("bands: ln of the mean delay is a metric", "ln_d_mean" in rows and abs(float(rows["ln_d_mean"][1]) - math.log(50)) < 1e-3, rows.get("ln_d_mean"))
check("bands: ping p50 reads only the iperf window", rows["ping_p50"][1] == "20.0000" and rows["ping_p50"][2] == "30.0000", rows.get("ping_p50"))
check("bands: ln ping p50 and p95 are metrics", "ln_ping_p50" in rows and "ping_p95" in rows and abs(float(rows["ln_ping_p50"][3]) - math.log(20 / 30)) < 1e-3, rows.get("ln_ping_p50"))
check("t table: df 44 takes the 44 row, df 45 the next lower", cs.T975[max(k for k in cs.T975 if k <= 44)] == 2.015 and cs.T975[max(k for k in cs.T975 if k <= 45)] == 2.015)

sys.exit(fails)
