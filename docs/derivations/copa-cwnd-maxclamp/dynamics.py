"""Tick-level dynamics of Copa's window on main rows (host, post hoc; written after the review of 865adbb9).

  python -I dynamics.py <repo>/docs/l1-raw rows.tsv > dynamics.out

Reads the client logs that rows.tsv lists (scw= era), in memory, keeps the main rows (aggregate.py's rule) and
prints per cell, hint and leg:
  A onset: run length; first tick at MAX_CWND (median [min, max]); rows with a MAX tick before 10.3 s; Copa
    min_rtt (rtp_us) median over t < 10 s and over t > 21 s.
  B after the first entry: rows that leave the ceiling; rows with an exit more than 3 s before their end;
    share of ticks at MAX after the first entry; where exits land (9 200 = one x0.92 step; the floor =
    |W - round(0.85*bdp)| <= 1) and the window they land on; the lowest window after the first exit (all, and
    without each row's last 3 s); the share of ticks after the first entry with W < 7 000.
  C share at MAX for t >= 30 s.
  D who sets the window (t >= 2 s, anchor established est=Y): ceiling (W = 10 000), floor (W < 10 000 and
    |W - round(0.85*bdp)| <= 1, a lower bound: the update law can land on the floor's value), neither (Copa's
    update law above the floor); and W = min(round(0.85*bdp), 10 000) within 1.
  E per LATE tick: the floor with min_rtt nominal (0.85*max_bw*2D) and with max_bw nominal (0.85*link*min_rtt):
    the largest value and the ticks reaching 10 000.
  G in-flight / window I/W over ticks t >= 2 s: pooled median, 0.99 quantile and max; per-row share of ticks with
    I >= W (the saturation filter's `available() == 0`), median [min, max], and rows with any.
  F short rows: rows ending before 15 s and how many reach MAX in their last second.
"""
import gzip
import io
import os
import re
import statistics as st
import sys
import tarfile
from collections import defaultdict

MAX = 10000
LINK = {("c2", 0): 10417, ("c8", 0): 10417, ("c8", 1): 2083, ("c1s", 0): 104167, ("c1d", 0): 104167, ("c1d", 1): 104167}
D2 = {("c1s", 0): 0.002, ("c1d", 0): 0.002, ("c1d", 1): 0.002, ("c2", 0): 0.010, ("c8", 0): 0.010, ("c8", 1): 0.040}
T_RX = re.compile(r"\[DIAG\] t=([0-9.]+)s")
SEG = re.compile(r" p(\d+):infl=")


def leg(seg):
    o = {"infl": float(seg.split("/", 1)[0])}
    m = re.search(r"/bdp([0-9.]+)\(", seg)
    o["bdp"] = float(m.group(1)) if m else None
    for k in ("btlbw", "scw", "rtp_us"):
        m = re.search(r" " + k + r"=([0-9.]+)", seg)
        o[k] = float(m.group(1)) if m else None
    m = re.search(r" est=(\w)", seg)
    o["est"] = m.group(1) if m else None
    return o


def ticks_of(text):
    out = []
    for line in text.splitlines():
        if "[DIAG] t=" not in line or "scw=" not in line:
            continue
        m = T_RX.search(line)
        if not m:
            continue
        p = SEG.split(line)
        L = {int(p[j]): leg(p[j + 1]) for j in range(1, len(p) - 1, 2)}
        out.append((float(m.group(1)), {i: v for i, v in L.items() if v["scw"] is not None}))
    return out


def is_main(r):
    return r["arm_env"] == "''" and (r["sha"].startswith("dd0655d1") or (r["container"].startswith("s70/") and r["arm"] == "P2048"))


def logs(root, want):
    def tar(label, data):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
            for mem in tf:
                if not mem.isfile():
                    continue
                if mem.name.endswith(".tgz"):
                    yield from tar(label + "!" + mem.name, tf.extractfile(mem).read())
                elif (label, mem.name) in want:
                    yield label, mem.name, tf.extractfile(mem).read()
    conts = {c.split("!")[0] for c, _ in want}
    for c in sorted(conts):
        yield from tar(c, open(os.path.join(root, c), "rb").read())


q = lambda xs: ("%.2f [%.2f, %.2f]" % (st.median(xs), min(xs), max(xs))) if xs else "-"
q1 = lambda xs: ("%.1f [%.1f, %.1f]" % (st.median(xs), min(xs), max(xs))) if xs else "-"


def main():
    root, rows_tsv = sys.argv[1:3]
    L = open(rows_tsv, encoding="utf-8").read().splitlines()
    hdr = L[0].split("\t")
    meta = {}
    for l in L[1:]:
        r = dict(zip(hdr, l.split("\t")))
        if is_main(r):
            meta[(r["container"], r["member"])] = r
    grp = defaultdict(list)
    for label, name, b in logs(root, set(meta)):
        r = meta[(label, name)]
        grp[(r["cell"].split("-")[0], r["hint"])].append(ticks_of(b.decode("utf-8", "replace")))
    allE = [0, 0]
    for (cell, hint) in sorted(grp):
        rows = grp[(cell, hint)]
        legs = sorted({i for tk in rows for _, Lg in tk for i in Lg})
        late = 5.0 if cell.startswith("c1") else 15.0
        for i in legs:
            print("== %s %s leg %d: %d main rows" % (cell, hint, i, len(rows)))
            dur, first, early, rt_lo, rt_hi = [], [], 0, [], []
            leave, leave_mid, after, low, land = 0, 0, [], [], defaultdict(int)
            landv, low_mid, below = [], [], []
            s30, dfl, dce, dne, dmin = [], [], [], [], []
            eF, eB, short, short_hit = [], [], 0, 0
            iw, sat = [], []
            for tk in rows:
                s = [(t, Lg[i]) for t, Lg in tk if i in Lg]
                if not s:
                    continue
                end = s[-1][0]
                dur.append(end)
                at = [t for t, v in s if v["scw"] >= MAX]
                if at:
                    first.append(at[0])
                    early += at[0] < 10.3
                lo = [v["rtp_us"] / 1000 for t, v in s if t < 10 and v["rtp_us"]]
                hi = [v["rtp_us"] / 1000 for t, v in s if t > 21 and v["rtp_us"]]
                if lo:
                    rt_lo.append(st.median(lo))
                if hi:
                    rt_hi.append(st.median(hi))
                if at:
                    post = [(t, v) for t, v in s if t >= at[0]]
                    after.append(sum(1 for _, v in post if v["scw"] >= MAX) / len(post))
                    below.append(sum(1 for _, v in post if v["scw"] < 7000) / len(post))
                    ex = [(t1, b) for (t0, a), (t1, b) in zip(post, post[1:]) if a["scw"] >= MAX > b["scw"]]
                    leave += bool(ex)
                    leave_mid += any(end - t > 3 for t, _ in ex)
                    if ex:
                        low.append(min(v["scw"] for t, v in post if t >= ex[0][0]))
                        mid = [v["scw"] for t, v in post if t >= ex[0][0] and end - t > 3]
                        if mid:
                            low_mid.append(min(mid))
                    landv += [b["scw"] for _, b in ex]
                    for _, b in ex:
                        fl = round(0.85 * b["bdp"]) if b["bdp"] else None
                        land["9200" if b["scw"] == 9200 else "floor" if fl is not None and abs(b["scw"] - fl) <= 1 else "other"] += 1
                x30 = [v for t, v in s if t >= 30]
                if x30:
                    s30.append(sum(1 for v in x30 if v["scw"] >= MAX) / len(x30))
                d = [v for t, v in s if t >= 2 and v["est"] == "Y" and v["bdp"] is not None]
                if d:
                    ce = sum(1 for v in d if v["scw"] >= MAX)
                    fl = sum(1 for v in d if v["scw"] < MAX and abs(v["scw"] - round(0.85 * v["bdp"])) <= 1)
                    dce.append(ce / len(d))
                    dfl.append(fl / len(d))
                    dne.append(1 - (ce + fl) / len(d))
                    dmin.append(sum(1 for v in d if abs(v["scw"] - min(round(0.85 * v["bdp"]), MAX)) <= 1) / len(d))
                r_iw = [v["infl"] / v["scw"] for t, v in s if t >= 2 and v["scw"]]
                iw += r_iw
                if r_iw:
                    sat.append(sum(1 for x in r_iw if x >= 1) / len(r_iw))
                for t, v in s:
                    if t >= late and v["btlbw"] and v["rtp_us"]:
                        eF.append(0.85 * v["btlbw"] * D2[(cell, i)])
                        eB.append(0.85 * LINK[(cell, i)] * v["rtp_us"] / 1e6)
                if end < 15:
                    short += 1
                    short_hit += any(v["scw"] >= MAX for t, v in s if t >= end - 1)
            print("A run length s %s; first MAX tick s %s (%d rows reach MAX); rows with MAX before 10.3 s: %d"
                  % (q1(dur), q1(first), len(first), early))
            print("A min_rtt ms: t < 10 s %s ; t > 21 s %s" % (q1(rt_lo), q1(rt_hi)))
            print("B after first entry: rows that leave %d of %d; exit > 3 s before end %d; share at MAX %s; lowest W after first exit %s; exits land %s"
                  % (leave, len(first), leave_mid, q(after), ("%d" % min(low)) if low else "-", dict(land)))
            if landv:
                print("B exit landing W: median %.0f, min %.0f; lowest W after the first exit, excluding each row's last 3 s: %s; share of post-entry ticks with W < 7000 %s (%d rows > 0)"
                      % (st.median(landv), min(landv), ("%.0f" % min(low_mid)) if low_mid else "-", q(below), sum(1 for x in below if x > 0)))
            print("C share at MAX for t >= 30 s: %s (%d rows)" % (q(s30), len(s30)))
            print("D who sets W (t >= 2, est=Y), median over rows: ceiling %s ; floor %s ; neither (update law) %s ; W = min(floor, MAX) %s"
                  % (q(dce), q(dfl), q(dne), q(dmin)))
            if eF:
                allE[0] += len(eF)
                allE[1] += sum(1 for a, b in zip(eF, eB) if a >= MAX or b >= MAX)
                print("E LATE ticks %d: floor with min_rtt nominal max %.0f (median %.0f); with max_bw nominal max %.0f; ticks >= 10000: %d / %d"
                      % (len(eF), max(eF), st.median(eF), max(eB), sum(1 for x in eF if x >= MAX), sum(1 for x in eB if x >= MAX)))
            iw.sort()
            print("G I/W (t >= 2 s): median %.3f, q0.99 %.2f, max %.2f; share of ticks with I >= W per row %s (%d rows > 0)"
                  % (st.median(iw), iw[int(0.99 * (len(iw) - 1))], iw[-1], q(sat), sum(1 for x in sat if x > 0)))
            if short:
                print("F rows ending before 15 s: %d; reaching MAX in their last second: %d" % (short, short_hit))
    print("E all main LATE ticks: %d ; reaching 10000 with either input nominal: %d" % tuple(allE))


if __name__ == "__main__":
    main()
