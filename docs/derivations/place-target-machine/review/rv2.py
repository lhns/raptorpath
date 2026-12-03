"""whole-row shares: dgq tx vs [TRUTH] egress vs netem Sent pkts. usage: python -I rv2.py <diag-ld dir> <arm>"""
import os, re, sys, statistics as st
D, arm = sys.argv[1], sys.argv[2]
ANSI = re.compile(r"\x1b\[[0-9;]*m")
DGQ = re.compile(r" dgq(\d+)\[hand=(\d+) tx=(\d+) ")
TR = re.compile(r"\[TRUTH\] leg=(\d+) dev=cli\d+ egress_dgrams=(\d+)(.*)")
QD = re.compile(r"QDISC cli(\d+): .*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt")
res = []
for f in sorted(os.listdir(D)):
    if not (f.startswith("c8") and f"-{arm}-" in f and f.endswith("-c.log")): continue
    cli = [ANSI.sub("", x) for x in open(os.path.join(D, f), encoding="utf-8", errors="replace").read().splitlines()]
    drv = ANSI.sub("", open(os.path.join(D, f.replace("-c.log", "-drv.out")), encoding="utf-8", errors="replace").read())
    last = [l for l in cli if l.startswith("[DIAG] t=") and " dgq1[" in l][-1]
    d = {int(m[1]): (int(m[2]), int(m[3])) for m in DGQ.finditer(last)}
    tr = {int(m[1]): int(m[2]) for m in TR.finditer(drv)}
    qd = {int(m[1]): int(m[4]) for m in QD.finditer(drv)}
    res.append((d[1][1] / (d[0][1] + d[1][1]), tr[1] / (tr[0] + tr[1]), qd[1] / (qd[0] + qd[1]) if len(qd) == 2 else float("nan"),
                tr[0] / d[0][1], tr[1] / d[1][1]))
    if len(res) == 1:
        print([m.group(0)[:160] for m in TR.finditer(drv)])
for i, n in enumerate(["tx share whole", "TRUTH share", "netem pkt share", "TRUTH0/tx0", "TRUTH1/tx1"]):
    xs = [r[i] for r in res]
    print(f"{arm} {n}: {st.median(xs):.4f} [{min(xs):.4f}, {max(xs):.4f}] n={len(xs)}")
