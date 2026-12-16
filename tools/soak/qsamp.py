#!/usr/bin/env python3
"""Queue sampler for intake_rows.sh (gauge only): run inside one rp- namespace via `ip netns exec`.

Every --period s, one line: `t=<epoch> <dev>:bl=<netem backlog pkts>,dr=<qdisc drops>,rx=<rx_packets>,tx=<tx_packets> ...`
for the netem egress devices and the tunnel device. Reads `tc -s qdisc show` (one call per tick) and the
namespace's own /sys/class/net counters. Writes nothing but its output file; stops after --duration s.
"""
import argparse, re, subprocess, time

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--period", type=float, default=0.1)
ap.add_argument("--duration", type=float, default=200)
ap.add_argument("devs", nargs="+")
a = ap.parse_args()

QD = re.compile(r"qdisc (\S+) \S+: dev (\S+) .*?Sent \d+ bytes \d+ pkt \(dropped (\d+),.*?backlog \S+ (\d+)p", re.S)


def cnt(dev, k):
    try:
        with open(f"/sys/class/net/{dev}/statistics/{k}") as f:
            return f.read().strip()
    except OSError:
        return "-"


end = time.time() + a.duration
nxt = time.time()
with open(a.out, "w", buffering=1) as out:
    while time.time() < end:
        t = time.time()
        q = {}
        try:
            txt = subprocess.run(["tc", "-s", "qdisc", "show"], capture_output=True, text=True, timeout=2).stdout
            for blk in re.split(r"\n(?=qdisc )", txt):
                m = QD.search(blk)
                if m and m.group(1) == "netem":
                    q[m.group(2)] = (m.group(4), m.group(3))
        except Exception:
            pass
        parts = []
        for d in a.devs:
            bl, dr = q.get(d, ("-", "-"))
            parts.append(f"{d}:bl={bl},dr={dr},rx={cnt(d, 'rx_packets')},tx={cnt(d, 'tx_packets')}")
        out.write(f"t={t:.3f} " + " ".join(parts) + "\n")
        nxt += a.period
        time.sleep(max(0.0, nxt - time.time()))
