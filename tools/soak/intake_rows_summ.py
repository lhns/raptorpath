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
]))
