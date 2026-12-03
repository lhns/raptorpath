#!/usr/bin/env python3
"""bbr-scoring-audit, task 3: the draft absolute criteria of reg-bbr-stack-promotion.md read on STORED rows
(post hoc; a prediction aid for the registration, never its provenance).

    python -I docs/derivations/bbr-scoring-audit/absolute.py > docs/derivations/bbr-scoring-audit/absolute.out

Per c2 / c8 Bulk row of 69a G1 (B, G = bbr_rs + gate) and 69c1 G3 (B, R4 = bbr_rs, Z = arms off), read from the
committed diag-ld.tgz (tarfile, nothing extracted) and the stage's ld.log:
- E_x, W_x: per leg the median of the client [DIAG] `rtt=` (echo, includes quinn's send queue) and `wrtt=` (quinn's
  wire RTT), ms, over ticks t >= 2 s; Bq_x: median of dgq<x> hand - tx (quinn's send queue, datagrams);
- bhat_x: median of [QCC] `qbw` (bbr_rs's bandwidth estimate, bytes/s) over t >= 2 s, over the leg's shaped rate
  C_x / 8 (QDISC line); absent on quinn-BBR rows (main and Z print no [QCC]);
- busy_x as busy.py; D = the row's inorder_mean (ms, ld.log);
- the A5 bound (1 + b(delta)) * (1 + q(delta)) * max_x Rtop_x, with b = 2 and q = (b + 1)/30 = 0.1 at Bulk (paper sections
  5.3, 5.4, 6.1) and Rtop_x = the leg's queue-free loop top, the sum over both directions of netem delay + jitter (QDISC
  lines: c2 16 ms; c8 legs 16 and 50 ms). E_x is NOT used for the bound: it includes the sender's own queue.
"""
import json
import os
import re
import statistics
import sys
import tarfile

RAW = os.path.join("docs", "l1-raw")
SETS = [("69a G1", os.path.join(RAW, "hoff69", "69a", "g1"), {"BASE": "B", "CAND": "G"}),
        ("69c1 G3", os.path.join(RAW, "bbrrs69c", "69c1", "g3"), {"BASE": "B", "CAND": "R4", "Z": "Z"})]
ANSI = re.compile(r"\x1b\[[0-9;]*m")
T = re.compile(r"\[(DIAG|QCC)\] t=([0-9.]+)s")
LEG = re.compile(r"p(\d):infl=")
RW = re.compile(r"\brtt=([0-9.]+)/wrtt=([0-9.]+)")
DGQ = re.compile(r"dgq(\d)\[hand=(\d+) tx=(\d+)")
QBW = re.compile(r"p(\d):qm=\S+ .*?qbw=(\d+)")
QD = re.compile(r"QDISC cli(\d+):.*?rate (\d+)([MK])bit.*?Sent (\d+) bytes")
DJ = re.compile(r"QDISC (cli|srv)(\d+):.*?delay (\d+)ms\s+(\d+)ms")
B_BULK = 2.0          # b(delta) at the Bulk preset, paper section 5.4
Q_BULK = (B_BULK + 1) / 30          # q(delta) = (b + 1)/30, paper section 6.1 (RFC 8289 section 3.2 band)


def med(v):
    return statistics.median(v) if v else None


def rows_of(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            for tag in ("P38ROW ", "P69ROW "):
                if ln.startswith(tag):
                    r = json.loads(ln[len(tag):])
                    out[(r["cell"], r["arm"], str(r["seed"]), int(r["rep"]))] = r
    return out


def row_read(cli, drv):
    E, W, Bq, bh = {}, {}, {}, {}
    for ln in cli.splitlines():
        ln = ANSI.sub("", ln)
        m = T.search(ln)
        if not m or float(m.group(2)) < 2.0:
            continue
        if m.group(1) == "DIAG":
            for lm in LEG.finditer(ln):
                rw = RW.search(ln, lm.end())
                if rw:
                    x = int(lm.group(1))
                    E.setdefault(x, []).append(float(rw.group(1)))
                    W.setdefault(x, []).append(float(rw.group(2)))
            for x, h, t in DGQ.findall(ln):
                Bq.setdefault(int(x), []).append(int(h) - int(t))
        else:
            for x, q in QBW.findall(ln):
                bh.setdefault(int(x), []).append(int(q))
    summ = [json.loads(s) for s in drv.splitlines() if s.startswith("{") and '"summary":true' in s]
    secs = summ[0]["mean_s"] if summ else None
    rate = {int(i): int(v) * (1e6 if u == "M" else 1e3) for i, v, u, _ in QD.findall(drv)}
    busy = {int(i): int(s) * 8 / rate[int(i)] / secs for i, _, _, s in QD.findall(drv)} if secs else {}
    rtop = {}
    for _, x, d, j in DJ.findall(drv):
        rtop[int(x)] = rtop.get(int(x), 0) + int(d) + int(j)
    legs = sorted(E)
    return rtop, {x: {"E": med(E.get(x)), "W": med(W.get(x)), "Bq": med(Bq.get(x)), "bhat": (med(bh.get(x)) * 8 / rate[x]) if bh.get(x) and x in rate else None,
                "busy": busy.get(x)} for x in legs}


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    print("ABSOLUTE (post hoc on stored rows): per arm and cell, median [min-max] over rows; A5 = rows with D <= (1 + b)(1 + q) max_x Rtop_x, b = 2, q = 0.1")
    for name, d, arms in SETS:
        led = rows_of(os.path.join(d, "ld.log"))
        acc = {}
        with tarfile.open(os.path.join(d, "diag-ld.tgz")) as tf:
            mem = {os.path.basename(m.name): m for m in tf.getmembers()}
            for b, m in mem.items():
                if not b.endswith("-c.log"):
                    continue
                cell = b.split("@")[0]
                if cell not in ("c2-100", "c8-100"):
                    continue
                arm = b.split("@def-")[1].split("-s")[0]
                if arm not in arms:
                    continue
                sd, rp = re.search(r"-s(\d+)-r(\d+)-", b).groups()
                drv = mem.get(b.replace("-c.log", "-drv.out"))
                rtop, rd = row_read(tf.extractfile(m).read().decode("utf-8", "replace"), tf.extractfile(drv).read().decode("utf-8", "replace") if drv else "")
                r = led.get((cell, arm, sd, int(rp)))
                D = r.get("inorder_mean") if r else None
                bnd = (1 + B_BULK) * (1 + Q_BULK) * max(rtop.values()) if rtop else None
                acc.setdefault((cell, arm), []).append((rd, D, bnd))
        for (cell, arm), rs in sorted(acc.items()):
            legs = sorted({x for rd, _, _ in rs for x in rd})
            fmt = lambda v, f="%.0f": ("%s [%s-%s]" % (f % med(v), f % min(v), f % max(v))) if v else "-"  # noqa: E731
            parts = []
            for x in legs:
                g = lambda k: [rd[x][k] for rd, _, _ in rs if x in rd and rd[x][k] is not None]  # noqa: E731
                parts.append(f"leg{x}: E {fmt(g('E'))} ms, W {fmt(g('W'))} ms, Bq {fmt(g('Bq'))}, bhat/C {fmt(g('bhat'), '%.3f')}, busy {fmt(g('busy'), '%.4f')}")
            Ds = [D for _, D, _ in rs if D is not None]
            bound = [e for _, _, e in rs if e is not None]
            ok = sum(1 for _, D, e in rs if D is not None and e is not None and D <= e)
            print(f"  {name:<8} {cell} {arms[arm]:<3} n={len(rs):>2}  D {fmt(Ds)} ms; bound {fmt(bound)} ms; A5 inside on {ok}/{len(rs)} rows")
            for p in parts:
                print(f"      {p}")


if __name__ == "__main__":
    main()
