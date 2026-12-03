"""Loop time per symbol and the round-trip floors, read from committed [DIAG] client lines.
Usage (repo root): python3 -I docs/derivations/burst-bound/loop_cost.py <diag dir> ...  (output: loop_cost.out)
Per row, over DIAG ticks with t >= 5 s and src > 0:
  c_hat = busy_frac / src  (sender loop busy share over the source symbol rate: loop seconds per emitted symbol),
  rtp   = min over paths and ticks of rtp_us (Copa windowed-min RTprop, app-echo clock: ledger E03),
  wrtt  = min over paths and ticks of wrtt (quinn smoothed path RTT, whole ms).
Reported: medians over rows per cell/arm.
"""
import sys, re, glob, os, collections, statistics as st
T = re.compile(rb"\[DIAG\] t=([\d.]+)s")
SRC = re.compile(rb" src=(\d+)sym/s")
BUSY = re.compile(rb" busy=(\d+)%")
RTP = re.compile(rb"rtp_us=(\d+)")
WR = re.compile(rb"/wrtt=(\d+)/")
groups = collections.defaultdict(list)
for d in sys.argv[1:]:
    for f in glob.glob(os.path.join(d, "*-c.log")):
        cs, rtp, wr = [], [], []
        with open(f, "rb") as fh:
            for line in fh:
                m = T.search(line)
                if not m or float(m.group(1)) < 5.0:
                    continue
                s, b = SRC.search(line), BUSY.search(line)
                if s and b and int(s.group(1)) > 0:
                    cs.append(int(b.group(1)) / 100 / int(s.group(1)))
                rtp += [int(x) for x in RTP.findall(line)]
                wr += [int(x) for x in WR.findall(line) if int(x) > 0]
        if not cs:
            continue
        key = re.sub(r"-s\d+-r\d+.*", "", os.path.basename(f))
        groups[(d.replace(chr(92), "/").split("l1-raw/")[-1], key)].append(
            (st.median(cs), min(rtp) if rtp else float("nan"), min(wr) if wr else float("nan")))
for (d, k), v in sorted(groups.items()):
    med = lambda i: st.median(x[i] for x in v)
    print(f"{d[:30]:30s} {k:24s} n={len(v):3d} c_hat={med(0) * 1e6:6.2f} us  rtp_min={med(1) / 1000:6.2f} ms  wrtt_min={med(2):4.0f} ms")
