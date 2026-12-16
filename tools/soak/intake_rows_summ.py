#!/usr/bin/env python3
"""One summary line for an intake row: intake_rows_summ.py ROWDIR side(client|server).

Reads the sending side's [INTAKE] lines (intake-<side>.log), ping.txt, ss.txt and iperf.json.
smin p50: median over the 100 ms windows of the window's minimum sojourn.
soj p95: the gauge's cumulative p95 (last line, 1/8-octave buckets) and the median of window p95s is not used.
srtt p50: median of the data flow's srtt from `ss -ti` (the socket with the most bytes_sent).
"""
import json, os, re, statistics, sys

d, side = sys.argv[1], sys.argv[2]
row = os.path.basename(d.rstrip("/"))


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else None


def ms(x, nd=1):
    return "na" if x is None else f"{x:.{nd}f}"


def field(line, k):
    m = re.search(rf" {k}=(\S+)", line)
    return m.group(1) if m else None


lines = []
p = os.path.join(d, f"intake-{side}.log")
if os.path.exists(p):
    lines = open(p, errors="replace").read().splitlines()
# warm-up (first 10 s of the row's flow) is kept: windows carry their own time; rows are scored whole.
smin = [int(x) / 1000 for x in (field(l, "smin_us") for l in lines) if x and x != "na"]
cum95 = field(lines[-1], "cum_p95_us") if lines else None
cum50 = field(lines[-1], "cum_p50_us") if lines else None
ivl = [int(x) / 1000 for x in (field(l, "ivl_us") for l in lines) if x and x != "na"]
ep = field(lines[-1], "ep") if lines else None
iva = field(lines[-1], "ivl_above") if lines else None
full = sum(int(field(l, "chan_full").split("/")[0]) for l in lines if field(l, "chan_full"))
ring = sum(int(x) for x in (field(l, "ring_drop") for l in lines) if x and x.isdigit())
depth = max([int(field(l, "depth_max")) for l in lines if field(l, "depth_max")] or [0])
rmin = [int(x) for x in (field(l, "rtp_min_us") for l in lines) if x and x != "na"]
rmax = [int(x) for x in (field(l, "rtp_max_us") for l in lines) if x and x != "na"]
lh = [int(x) / 1000 for x in (field(l, "lhat_us") for l in lines) if x and x != "na"]

# ping
rtts, tx, rx = [], 0, 0
pp = os.path.join(d, "ping.txt")
if os.path.exists(pp):
    txt = open(pp, errors="replace").read()
    rtts = [float(x) for x in re.findall(r"time=([\d.]+) ms", txt)]
    m = re.search(r"(\d+) packets transmitted, (\d+) received", txt)
    if m:
        tx, rx = int(m.group(1)), int(m.group(2))

# ss: per sample, the established socket with the most bytes_sent (the data connection, not the control one)
srtt = []
sp = os.path.join(d, "ss.txt")
if os.path.exists(sp):
    best = None
    for block in open(sp, errors="replace").read().split("## ")[1:]:
        cand = []
        for m in re.finditer(r"rtt:([\d.]+)/[\d.]+.*?bytes_sent:(\d+)", block, re.S):
            cand.append((int(m.group(2)), float(m.group(1))))
        if cand:
            srtt.append(max(cand)[1])

k = None
if srtt and cum50 and ivl:
    k = (q(srtt, 0.95) - int(cum50) / 1000) / statistics.median(ivl)
rate = None
jp = os.path.join(d, "iperf.json")
try:
    j = json.load(open(jp))
    rate = j["end"]["sum_received"]["bits_per_second"] / 1e6
except Exception:
    pass

def cake(fn):
    """(drops, marks) of the CAKE qdisc after the row: the `after` block of tc -s qdisc."""
    try:
        t = open(os.path.join(d, fn), errors="replace").read()
    except OSError:
        return "na", "na"
    t = t.split("=== after")[-1]
    m = re.search(r"dropped (\d+)", t)
    mk = re.search(r"^\s*marks\s+(.*)$", t, re.M)
    marks = sum(int(x) for x in mk.group(1).split() if x.isdigit()) if mk else "na"
    return (m.group(1) if m else "na"), marks


def netem():
    """Max netem backlog over the samples: (packets, ms at the device's rate) of the fullest device (rows with the
    default rates: client rpc0/rpc1 then server rps0/rps1 = 20, 10, 20, 10 Mbit/s)."""
    try:
        t = open(os.path.join(d, "netem.txt"), errors="replace").read()
    except OSError:
        return "na", "na"
    rates = [20e6, 10e6, 20e6, 10e6]
    bp, bm = 0, 0.0
    for blk in t.split("## ")[1:]:
        for i, m in enumerate(re.finditer(r"qdisc netem.*?backlog (\d+)b (\d+)p", blk, re.S)):
            bp = max(bp, int(m.group(2)))
            bm = max(bm, int(m.group(1)) * 8 / rates[i % 4] * 1000)
    return str(bp), f"{bm:.0f}"


def probe(fn):
    try:
        ls = open(os.path.join(d, fn)).read().split("\n")
    except OSError:
        return "na", "na", "na"
    v = [float(l.split()[1]) for l in ls if len(l.split()) == 2 and l.split()[1] != "lost"]
    n = len([l for l in ls if len(l.split()) == 2])
    return ms(statistics.median(v) if v else None), ms(q(v, 0.95)), f"{n - len(v)}/{n}"


cc, cs = cake("cake-client.txt"), cake("cake-server.txt")
nm = netem()
pu, pt = probe("probe-udp.txt"), probe("probe-tcp.txt")

print("\t".join([
    row, side,
    ms(statistics.median(smin) if smin else None, 2),
    ms(int(cum50) / 1000 if cum50 else None, 1),
    ms(int(cum95) / 1000 if cum95 else None, 1),
    ms(statistics.median(srtt) if srtt else None, 1),
    ms(q(srtt, 0.95), 1),
    ms(statistics.median(rtts) if rtts else None, 1),
    ms(q(rtts, 0.95), 1),
    f"{tx - rx}/{tx}",
    ms(rate, 2),
    str(len(lines)), str(full), str(ring), str(depth),
    f"{ms(min(rmin) / 1000 if rmin else None)}/{ms(max(rmax) / 1000 if rmax else None)}",
    ms(statistics.median(lh) if lh else None, 1),
    ms(statistics.median(ivl) if ivl else None, 1),
    ms(k, 2),
    ep or "na", iva or "na",
    str(cc[0]), str(cc[1]), str(cs[0]), str(cs[1]), nm[0], nm[1],
    pu[0], pu[1], pu[2], pt[0], pt[1], pt[2],
]))
