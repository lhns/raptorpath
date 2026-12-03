#!/usr/bin/env python3
"""gate-realtime-goodput: where in the row the repair symbols are sent (post hoc, stored rows).

    python -I phases.py <stage-dir> [noseries] > <out>

<stage-dir> holds diag-ld.tgz (read in memory) or an unpacked diag-ld/ directory (68t). `noseries` skips the
per-bin series (the 68t/68u bursty W cells, whose first 5 s are a saturating Realtime lead-in).

From the client [DIAG] cumulative counters cum=src/cod/acked (0.25 s ticks), per row: source and repair symbols
sent in the phases [0, 2 s), [2 s, 5 s), [5 s, end], and the per-tick series (pooled per arm, per 0.5 s bin) of
cod/src, the sender window `win`, wrtt, quinn's queue dgq hand - tx and, on gate rows, the [HOFF] beta,
hand_bind. The scorer's coded share (s69: cod_src over t >= 5 s) reads only the last phase.
"""
import math
import os
import re
import statistics
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TT = re.compile(r"^\[(DIAG|HOFF|SPAN)\] t=([0-9.]+)s")
CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
WIN = re.compile(r"\bwin=(\d+)/")
WR = re.compile(r"rtt=(\d+)/wrtt=(\d+)")
DGQ = re.compile(r"dgq0\[hand=(\d+) tx=(\d+)")
HB = re.compile(r"\bB=(\d+)/(\d+)/(\d+) .*?beta=([0-9.]+) hand_bind=([0-9.]+)")
SP = re.compile(r"\brr=([0-9.]+) .*?rsat=([0-9.]+) rlaw=(\S+)")
PH = [(0.0, 2.0), (2.0, 5.0), (5.0, 1e9)]


def med(v):
    return statistics.median(v) if v else float("nan")


def row(cli):
    cum, ticks, hoff, span = [(0.0, 0, 0)], [], {}, []
    for ln in cli.splitlines():
        ln = ANSI.sub("", ln)
        m = TT.match(ln)
        if not m:
            continue
        k, t = m.group(1), float(m.group(2))
        if k == "DIAG":
            c = CUM.search(ln)
            if c:
                cum.append((t, int(c.group(1)), int(c.group(2))))
            w, wr, q = WIN.search(ln), WR.search(ln), DGQ.search(ln)
            ticks.append((t, int(w.group(1)) if w else None, int(wr.group(2)) if wr else None,
                          (int(q.group(1)) - int(q.group(2))) if q else None))
        elif k == "HOFF":
            h = HB.search(ln)
            if h:
                hoff[round(t * 4) / 4] = (float(h.group(4)), float(h.group(5)), int(h.group(2)))
        else:
            s = SP.search(ln)
            if s:
                span.append((t, float(s.group(1)), float(s.group(2)), s.group(3)))
    ph = []
    for a, b in PH:
        inside = [x for x in cum if a <= x[0] < b] or [cum[-1]]
        before = [x for x in cum if x[0] < a] or [cum[0]]
        s0, c0 = before[-1][1], before[-1][2]
        s1, c1 = inside[-1][1], inside[-1][2]
        ph.append((s1 - s0, c1 - c0))
    rates = []
    for (t0, s0, c0), (t1, s1, c1) in zip(cum, cum[1:]):
        rates.append((t1, s1 - s0, c1 - c0))
    return ph, rates, ticks, hoff, span


def logs(d):
    tgz = os.path.join(d, "diag-ld.tgz")
    if os.path.exists(tgz):
        with tarfile.open(tgz) as tf:
            for m in sorted(tf.getmembers(), key=lambda m: m.name):
                if m.name.endswith("-c.log"):
                    yield os.path.basename(m.name), tf.extractfile(m).read().decode("utf-8", "replace")
    else:
        dd = os.path.join(d, "diag-ld")
        for b in sorted(os.listdir(dd)):
            if b.endswith("-c.log"):
                with open(os.path.join(dd, b), encoding="utf-8", errors="replace") as f:
                    yield b, f.read()


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    d = sys.argv[1]
    series = "noseries" not in sys.argv[2:]
    per = {}
    for b, text in logs(d):
        arm = b.split("@def-")[1].split("-s")[0]
        per.setdefault(arm, []).append((b, row(text)))
    print("PHASES: repair symbols per source symbol (cod/src) by phase; symbols sent per phase")
    tot = {}
    for arm, rs in sorted(per.items()):
        print(f"\nARM {arm} n={len(rs)}")
        acc = [[0, 0] for _ in PH]
        for b, (ph, *_rest) in rs:
            cells = []
            for i, (s, c) in enumerate(ph):
                acc[i][0] += s
                acc[i][1] += c
                cells.append(f"{c / s if s else float('nan'):.3f} ({s:>6} src, {c:>5} cod)")
            print(f"  {b.split('@def-')[1][:-6]:<14} " + " | ".join(cells))
        print("  pooled          " + " | ".join(f"{c / s if s else float('nan'):.3f} ({s / len(rs):>8.0f} src, {c / len(rs):>7.0f} cod per row)" for s, c in acc))
        tot[arm] = acc
    if "B" in tot:
        print("\nEXCESS repair symbols per row against B, by phase (pooled means)")
        nB = len(per["B"])
        for arm in sorted(tot):
            if arm == "B":
                continue
            n = len(per[arm])
            parts = [f"{tot[arm][i][1] / n - tot['B'][i][1] / nB:+8.0f}" for i in range(len(PH))]
            print(f"  {arm}: [0,2) {parts[0]}  [2,5) {parts[1]}  [5,end] {parts[2]}  total {sum(tot[arm][i][1] / n - tot['B'][i][1] / nB for i in range(len(PH))):+8.0f}")
    if not series:
        return
    print("\nSERIES pooled per 0.5 s bin: cod/src | median win | median wrtt ms | median dgq B | (gate rows) median beta, hand_bind | SPAN rr, rsat")
    for arm, rs in sorted(per.items()):
        bins = {}
        for _, (_, rates, ticks, hoff, span) in rs:
            for t, s, c in rates:
                k = math.floor(t * 2 - 1e-9) / 2
                e = bins.setdefault(k, {"s": 0, "c": 0, "win": [], "wr": [], "q": [], "beta": [], "hb": [], "rr": [], "rsat": []})
                e["s"] += s
                e["c"] += c
            for t, w, wr, q in ticks:
                e = bins.setdefault(math.floor(t * 2 - 1e-9) / 2, {"s": 0, "c": 0, "win": [], "wr": [], "q": [], "beta": [], "hb": [], "rr": [], "rsat": []})
                for key, v in (("win", w), ("wr", wr), ("q", q)):
                    if v is not None:
                        e[key].append(v)
            for t, (beta, hb, _) in hoff.items():
                e = bins.get(math.floor(t * 2 - 1e-9) / 2)
                if e is not None:
                    e["beta"].append(beta)
                    e["hb"].append(hb)
            for t, rr, rsat, _ in span:
                e = bins.get(math.floor(t * 2 - 1e-9) / 2)
                if e is not None:
                    e["rr"].append(rr)
                    e["rsat"].append(rsat)
        print(f"  ARM {arm}")
        for k in sorted(bins):
            if k > 12.5:
                continue
            e = bins[k]
            r = e["c"] / e["s"] if e["s"] else float("nan")
            extra = f" beta {med(e['beta']):7.1f} hb {med(e['hb']):.3f}" if e["beta"] else ""
            print(f"    [{k:4.1f},{k + 0.5:4.1f}) cod/src {r:6.3f} src {e['s'] / len(rs):7.0f}  win {med(e['win']):6.0f}  wrtt {med(e['wr']):5.0f}  dgq {med(e['q']):6.0f}{extra}  rr {med(e['rr']):.3f} rsat {med(e['rsat']):.3f}")


if __name__ == "__main__":
    main()
