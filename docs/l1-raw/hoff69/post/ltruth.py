"""Low-rate fed/truth split: per row, fed loss (plc) against two truths:
 T_all  = [TRUTH] lost/egress_dgrams (every UDP datagram on the leg: data, control, QUIC ACK-only)
 T_data = (client datagrams quinn sent, IOWN phase=run tx_dg+ctrl_dg) - (server datagrams received, IOWN phase=run rx_dg), over the former
One-path rows only (a multi-path row is skipped: this reader pairs one IOWN path with leg 0).
nondata = egress - client datagrams: QUIC packets that carry no engine datagram (ACK-only and the like). This assumes at most
one DATAGRAM frame per UDP packet; a row with egress below the datagrams sent (quinn packed several) prints the share as n/a.
Written for rate-defect-loss-feed-low-rate (docs/derivations/loss-feed-local-drops.md section 8).
Run: python -I ltruth.py <diag-ld dir>"""
import glob, os, re, sys, statistics as st
d = sys.argv[1]
def last(pat, text):
    m = None
    for m in re.finditer(pat, text): pass
    return m
rows = []
for c in sorted(glob.glob(os.path.join(d, '*-c.log'))):
    b = c[:-6]
    ct = open(c, errors='replace').read(); stx = open(b + '-s.log', errors='replace').read(); dt = open(b + '-drv.out', errors='replace').read()
    if re.search(r'\[TRUTH\] leg=1 ', dt) or re.search(r'\[IOWN\] phase=run side=client .*?path=1 ', ct):
        print(f"SKIP {os.path.basename(b)}: multi-path row (this reader pairs one IOWN path with leg 0 only)"); continue
    t = re.search(r'\[TRUTH\] leg=0 .*?egress_dgrams=(\d+).*? lost=(\d+) loss=([0-9.]+)', dt)
    egress, lost, tloss = int(t.group(1)), int(t.group(2)), float(t.group(3))
    plc = float(last(r'p0:infl=.*?plc=([0-9.]+)', ct).group(1))
    dq = last(r'dgq0\[hand=(\d+) tx=(\d+) full=(\d+)', ct)
    hand, tx, full = map(int, dq.groups())
    qlp = last(r'qlp=(\d+)/(\d+)', ct); ql, qs = map(int, qlp.groups())
    ci = last(r'\[IOWN\] phase=run side=client .*?tx_dg=(\d+) ctrl_batches=\d+ ctrl_dg=(\d+) rx_batches=\d+ rx_dg=(\d+) .*?ack_dg=(\d+)', ct)
    si = last(r'\[IOWN\] phase=run side=server .*?tx_dg=(\d+) ctrl_batches=\d+ ctrl_dg=(\d+) rx_batches=\d+ rx_dg=(\d+)', stx)
    c_tx = int(ci.group(1)) + int(ci.group(2)); s_rx = int(si.group(3))
    dlost = c_tx - s_rx
    packed = egress < c_tx    # quinn packed several DATAGRAM frames into one UDP packet (egress counts packets): no non-data share
    tdata = dlost / c_tx
    nondata = None if packed else egress - c_tx
    ndl = None if packed else lost - dlost
    share = None if packed else nondata / egress
    rows.append((os.path.basename(b), plc, tloss, tdata, egress, c_tx, lost, dlost, nondata, ndl, ql, qs))
    print(f"{os.path.basename(b):34s} plc={plc:.4f} T_all={tloss:.4f} ({lost}/{egress}) T_data={tdata:.4f} ({dlost}/{c_tx}) " +
          (f"nondata share n/a (packed: egress {egress} packets < {c_tx} datagrams)" if packed else f"nondata share {share:.3f} lost {ndl}/{nondata}={ndl/max(nondata,1):.4f}") + f"  fed/T_all={plc/tloss:.3f} fed/T_data={plc/tdata:.3f}  qlp={ql}/{qs} full={full}")
if not rows:
    sys.exit("no one-path row read")
for k, i in (("fed/T_all", 2), ("fed/T_data", 3)):
    r = [x[1] / x[i] for x in rows]
    print(f"POOL {k}: min/med/max {min(r):.3f}/{st.median(r):.3f}/{max(r):.3f}")
un = [x for x in rows if x[8] is not None]
print(f"POOL data loss {sum(x[7] for x in rows)}/{sum(x[5] for x in rows)}={sum(x[7] for x in rows)/sum(x[5] for x in rows):.4f}; "
      + (f"non-data loss {sum(x[9] for x in un)}/{sum(x[8] for x in un)}={sum(x[9] for x in un)/sum(x[8] for x in un):.4f} ({len(un)} unpacked rows)" if un else "non-data loss n/a (every row packed)"))
