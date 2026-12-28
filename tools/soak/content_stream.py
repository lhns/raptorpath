#!/usr/bin/env python3
"""Paced one-way UDP content stream for the soak rows (the loss-tolerant content row of docs/derivations/delivery-price.md 2.5).

  content_stream.py send ADDR PORT PPS SIZE SECS SENT_OUT   paced sender; SENT_OUT gets one line: n= sent_ok= start_ns= first_ns= last_ns= pps= size=
                                                            (n scheduled, sent_ok accepted by the socket); after the last packet it sends END_N end markers
  content_stream.py recv PORT HARD_SECS RECV_OUT [DRAIN]    receiver; RECV_OUT gets one line per packet: "seq arrival_ns send_ns".
                                                            Stops DRAIN s (default 5) after the first end marker, or HARD_SECS after its start if none
                                                            arrives (sender dead); prints one line start_ns= stop_ns= reason=marker|timeout last_data_ns=
  content_stream.py summ RECV_OUT SENT_OUT [RECV_LOG]       one key=value line (see summarize); with RECV_LOG also recv_reason and recv_margin_s
  content_stream.py bands ROOT [--delta D] [--lam L]        null bands over ROOT/pass<N>/<cell>/<row>/{content.txt,iperf.json,ping.txt};
                                                            the arm of a pass is the first word of ROOT/pass<N>/ARM (A or B)

Packet: magic "RPC1", u32 seq, u64 send stamp (CLOCK_MONOTONIC ns), zero padding to SIZE. Sender and receiver run on one host
(two namespaces), where CLOCK_MONOTONIC is shared, so arrival - send is the exact one-way delay.
Score reads (delivery-price 2.5): sigma = distinct received / sent, g = delivered bytes/s, D = ln of the ARITHMETIC mean delay d_mean
over delivered packets (u = ln g - delta*D + lambda*ln sigma). The mean of ln d_i (d_lnmean, u_ln) is reported as an extra only.
"""
import json
import math
import os
import re
import socket
import struct
import sys
import time

MAGIC = b"RPC1"
HDR = struct.Struct("!4sIQ")  # 16 bytes
END_MAGIC = b"RPE1"  # end-of-stream marker, sent END_N times after the last data packet (UDP may drop some)
END_N = 20
END_GAP = 0.05
DRAIN = 5.0  # s the receiver keeps reading after the first marker: 2.6 x the largest one-way delay seen (d_max 1.9 s, content-null-vm2)
LATE_K = (2, 3, 5, 10)  # late counts at k x the stream's own p50
NS = 1_000_000_000


def end_packet():
    return END_MAGIC


def is_end(b):
    return b[:4] == END_MAGIC


def build_packet(seq, t_ns, size):
    return HDR.pack(MAGIC, seq, t_ns).ljust(max(size, HDR.size), b"\0")


def parse_packet(b):
    """(seq, send_ns) or None for a datagram that is not ours."""
    if len(b) < HDR.size:
        return None
    m, seq, t = HDR.unpack_from(b)
    return (seq, t) if m == MAGIC else None


def pct(v, p):
    """Nearest rank on the sorted list, as intake_rows_summ.py."""
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else None


def parse_recv(lines):
    out = []
    for l in lines:
        f = l.split()
        if len(f) == 3:
            out.append((int(f[0]), int(f[1]), int(f[2])))
    return out


def parse_sent(line):
    return {k: int(v) for k, v in (kv.split("=") for kv in line.split())}


def first_arrivals(recs):
    """recs: [(seq, arrival_ns, send_ns)] in arrival order -> (first arrival of each seq, duplicate count)."""
    seen, first = set(), []
    dups = 0
    for r in recs:
        if r[0] in seen:
            dups += 1
        else:
            seen.add(r[0])
            first.append(r)
    return first, dups


def reorder_count(first):
    """Packets arriving after a higher seq."""
    top, reorder = -1, 0
    for seq, _, _ in first:
        if seq < top:
            reorder += 1
        else:
            top = seq
    return reorder


def summarize(recs, sent):
    """recs: [(seq, arrival_ns, send_ns)] in arrival order; sent: parse_sent dict. First arrival of a seq counts."""
    n, size, pps = sent["n"], sent["size"], sent["pps"]
    ok = sent.get("sent_ok", n)  # sends the socket accepted; a refused send (the socket raised) never left the host; cause not attributed here
    first, dups = first_arrivals(recs)
    reorder = reorder_count(first)
    d = [(a - s) / 1e6 for _, a, s in first]
    neg = sum(1 for x in d if x < 0)  # a negative delay is a clock fault; it is counted and left out
    dd = [max(x, 1e-3) for x in d if x >= 0]  # 1 us floor keeps ln defined on a coarse clock
    got = len(first)
    secs = n / pps
    s = {"n_sched": n, "n_sent": ok, "refused": n - ok, "n_got": got, "sigma": got / ok if ok else float("nan"), "lost": ok - got,
         "dups": dups,
         "reorder": reorder, "neg_delay": neg, "g_kBps": got * size / secs / 1000 if n else float("nan")}
    if dd:
        p50 = pct(dd, 0.5)
        s.update(d_mean=sum(dd) / len(dd), d_lnmean=sum(math.log(x) for x in dd) / len(dd), d_p50=p50,
                 d_p95=pct(dd, 0.95), d_p99=pct(dd, 0.99), d_max=max(dd))
        for k in LATE_K:
            s[f"late{k}"] = sum(1 for x in dd if x > k * p50)
    return s


def fmt(s):
    return " ".join(f"{k}={v:.4f}" if isinstance(v, float) else f"{k}={v}" for k, v in s.items())


def send(addr, port, pps, size, secs, out):
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sk.connect((addr, port))
    n = int(secs * pps)
    t0 = time.monotonic_ns()
    first = last = 0
    sent = 0
    start = t0
    for i in range(n):
        due = t0 + i * NS // pps
        while True:
            now = time.monotonic_ns()
            if now >= due:
                break
            time.sleep(min(0.002, (due - now) / 1e9))
        try:
            sk.send(build_packet(i, time.monotonic_ns(), size))
        except OSError:
            continue  # counted as sent below only if it left; a refused send is a lost packet in n, not in the schedule
        sent += 1
        last = time.monotonic_ns()
        first = first or last
    for _ in range(END_N):  # after the last data packet, so the receiver reads until the sender is done
        try:
            sk.send(end_packet())
        except OSError:
            pass
        time.sleep(END_GAP)
    with open(out, "w") as f:
        f.write(f"n={n} sent_ok={sent} start_ns={start} first_ns={first} last_ns={last} pps={pps} size={size}\n")


def recv(port, hard_secs, out, drain=DRAIN):
    """Read until `drain` s after the first end marker; HARD_SECS after the start is only the dead-sender guard.
    Prints start/stop on stdout (the row's content-recv.log) so every row proves where the window closed."""
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sk.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    sk.bind(("0.0.0.0", port))
    start = time.monotonic_ns()
    hard = time.monotonic() + hard_secs
    stop_at, reason, last_data = None, "timeout", 0
    recs = []
    while True:
        now = time.monotonic()
        end = hard if stop_at is None else min(hard, stop_at)
        if now >= end:
            break
        sk.settimeout(min(0.5, end - now))
        try:
            b = sk.recv(2048)
        except socket.timeout:
            continue
        a = time.monotonic_ns()
        if is_end(b):
            if stop_at is None:
                stop_at, reason = time.monotonic() + drain, "marker"
            continue
        p = parse_packet(b)
        if p:
            recs.append((p[0], a, p[1]))
            last_data = a
    stop = time.monotonic_ns()
    with open(out, "w") as f:
        f.writelines(f"{q} {a} {t}\n" for q, a, t in recs)
    print(f"start_ns={start} stop_ns={stop} reason={reason} last_data_ns={last_data}", flush=True)


# ---- null bands over a driver tree ----
T975 = {1: 12.706, 2: 4.303, 4: 2.776, 6: 2.447, 8: 2.306, 10: 2.228, 12: 2.179, 14: 2.145, 16: 2.120, 18: 2.101, 20: 2.086,
        22: 2.074, 24: 2.064, 26: 2.056, 28: 2.048, 30: 2.042, 34: 2.032, 38: 2.024, 40: 2.021, 44: 2.015, 50: 2.009, 60: 2.000}
# two-sided 97.5 % t; a df between rows takes the next lower row (larger t, conservative); above 60 it is 2.000
METRICS = ["gp_mbit", "ln_gp", "ping_p50", "ln_ping_p50", "ping_p95", "sigma", "lost", "refused", "reorder", "d_mean", "ln_d_mean", "d_lnmean", "d_p50", "d_p95", "d_p99",
           "late2", "late3", "late5", "late10"]


def iperf_mbit(path):
    try:
        j = json.load(open(path))
        return j["end"]["sum_received"]["bits_per_second"] / 1e6
    except (OSError, ValueError, KeyError):
        return None


PING_REPLY = re.compile(r"^\[(\d+\.\d+)\].*time=([\d.]+) ms")


def ping_ms(rowdir):
    """Replies (ms) of the row's ping.txt (`ping -D`) inside the iperf window [start, start + sum_received.seconds];
    every reply when iperf.json has no window. The load is on only inside that window, so the ping is read there."""
    try:
        j = json.load(open(os.path.join(rowdir, "iperf.json")))
        t0 = j["start"]["timestamp"]["timesecs"]
        t1 = t0 + j["end"]["sum_received"]["seconds"]
    except (OSError, ValueError, KeyError):
        t0, t1 = -math.inf, math.inf
    try:
        text = open(os.path.join(rowdir, "ping.txt"), errors="replace").read()
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        m = PING_REPLY.match(line)
        if m and t0 <= float(m.group(1)) <= t1:
            out.append(float(m.group(2)))
    return out


def row_metrics(rowdir):
    try:
        s = dict(kv.split("=") for kv in open(os.path.join(rowdir, "content.txt")).read().split())
    except OSError:
        return None
    m = {k: float(s[k]) for k in s if k in METRICS or k in ("d_mean", "d_lnmean", "g_kBps")}  # g_kBps: the content flow's delivered rate (the Realtime score reads it)
    if "d_mean" in m:
        m["ln_d_mean"] = math.log(m["d_mean"])  # the delay statistic the n sizing and the rails use
    g = iperf_mbit(os.path.join(rowdir, "iperf.json"))
    if g:
        m["gp_mbit"], m["ln_gp"] = g, math.log(g)
    pg = ping_ms(rowdir)
    if pg:
        m["ping_p50"], m["ping_p95"] = pct(pg, 0.5), pct(pg, 0.95)
        m["ln_ping_p50"] = math.log(m["ping_p50"])  # the ping clause's statistic (registration reg-triangle-proof C3)
    return m


def mean_sd(v):
    m = sum(v) / len(v)
    return m, (math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else float("nan"))


def bands(root, delta=None, lam=None):
    cells = {}
    for pd in sorted(os.listdir(root)):
        if not pd.startswith("pass"):
            continue
        try:
            arm = open(os.path.join(root, pd, "ARM")).read().split()[0]
        except (OSError, IndexError):
            continue
        for cell in sorted(os.listdir(os.path.join(root, pd))):
            cd = os.path.join(root, pd, cell)
            if not os.path.isdir(cd):
                continue
            for row in sorted(os.listdir(cd)):
                m = row_metrics(os.path.join(cd, row))
                if m:
                    if delta is not None and "ln_gp" in m and "d_lnmean" in m:
                        sg = max(m["sigma"], 1e-9)
                        m["u"] = m["ln_gp"] - delta * math.log(m["d_mean"]) + (lam or 0) * math.log(sg)  # the score
                        m["u_ln"] = m["ln_gp"] - delta * m["d_lnmean"] + (lam or 0) * math.log(sg)  # extra
                    cells.setdefault((cell, row), {}).setdefault(arm, []).append(m)
    lines = []
    for (cell, row), arms in sorted(cells.items()):
        a, b = arms.get("A", []), arms.get("B", [])
        n = min(len(a), len(b))
        lines.append(f"## {cell}/{row}  n_A={len(a)} n_B={len(b)}  (band = 95% half-width of a difference of two n-pass arm means, "
                     f"t*sd_pooled*sqrt(2/n), n={n}; sd_all = sd over all passes)")
        lines.append("metric\tmean_A\tmean_B\tdiff\tsd_pooled\tband95\tsd_all")
        keys = [k for k in METRICS + ["u", "u_ln"] if all(k in m for m in a + b) and (a or b)]
        for k in keys:
            va, vb = [m[k] for m in a], [m[k] for m in b]
            if len(va) < 2 or len(vb) < 2:
                continue
            ma, sa = mean_sd(va)
            mb, sb = mean_sd(vb)
            sp = math.sqrt((sa ** 2 + sb ** 2) / 2)
            df = len(va) + len(vb) - 2
            t = T975[max(k for k in T975 if k <= df)] if df >= 1 else float('nan')
            band = t * sp * math.sqrt(1 / len(va) + 1 / len(vb))
            lines.append(f"{k}\t{ma:.4f}\t{mb:.4f}\t{ma - mb:+.4f}\t{sp:.4f}\t{band:.4f}\t{mean_sd(va + vb)[1]:.4f}")
    return "\n".join(lines)


def main(argv):
    c = argv[1] if len(argv) > 1 else ""
    if c == "send" and len(argv) == 8:
        send(argv[2], int(argv[3]), int(argv[4]), int(argv[5]), float(argv[6]), argv[7])
    elif c == "recv" and len(argv) == 5:
        recv(int(argv[2]), float(argv[3]), argv[4])
    elif c == "recv" and len(argv) == 6:
        recv(int(argv[2]), float(argv[3]), argv[4], float(argv[5]))
    elif c == "summ" and len(argv) in (4, 5):
        sent = parse_sent(open(argv[3]).readline())
        s = summarize(parse_recv(open(argv[2]).read().splitlines()), sent)
        if len(argv) == 5:
            try:
                r = dict(kv.split("=") for kv in open(argv[4]).read().split())
                s["recv_reason"] = r["reason"]
                s["recv_margin_s"] = (int(r["stop_ns"]) - sent["last_ns"]) / 1e9  # reading time left after the last data send
            except (OSError, KeyError, ValueError):
                s["recv_reason"] = "missing"
        print(fmt(s))
    elif c == "bands" and len(argv) >= 3:
        kw, a = {}, argv[3:]
        while a:
            kw[a[0].lstrip("-")] = float(a[1])
            a = a[2:]
        print(bands(argv[2], kw.get("delta"), kw.get("lam")))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
