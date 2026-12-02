"""Round-2 STALL void class and stall readout (sim-c8-honest-inputs.md §4.3, §4.6).

Usage: python -I stall2.py <rows dir> [...] > stall2.out
A completed row is STALL when its client sender's [DIAG] ticks (cum= above 100) report src=0 on consecutive
ticks spanning >= 2.0 s, at t >= 1 s, within the first 90 % of its client ticks. Only these fields are read.
Prints the void list (one 'STALL <file>' line per row), then per arm the stall share over the static cells and
over the dynamic cell, and S1/S2 (§4.6) with a one-sided Fisher exact test of M > MW.
"""
import glob
import math
import os
import re
import sys

D = re.compile(r"^\[DIAG\] t=([\d.]+)s .*? src=(\d+)sym/s .*?cum=(\d+)/")
N = re.compile(r"c8-100@def-(.+)W(\d+|dyn)-s(\d+)-r1-a1-all\.log$")


def is_stall(path):
    ts = []
    for line in open(path, errors="replace"):
        m = D.match(line)
        if m and int(m.group(3)) > 100:
            ts.append((float(m.group(1)), int(m.group(2))))
    ts = ts[: int(len(ts) * 0.9)]
    start = None
    for t, src in ts:
        if t >= 1.0 and src == 0:
            start = t if start is None else start
            if t - start >= 2.0:
                return True
        else:
            start = None
    return False


def completed(path):
    drv = path[: -len("-all.log")] + "-drv.out"
    return os.path.exists(drv) and "outcome=client_ok" in open(drv, errors="replace").read()


def scan(dirs):
    """{file basename: (arm, W, seed, stalled)} for completed rows."""
    out = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "**", "*-all.log"), recursive=True)):
            m = N.search(os.path.basename(f))
            if not m or not completed(f):
                continue
            out[os.path.basename(f)] = (m.group(1), m.group(2), int(m.group(3)), is_stall(f))
    return out


def fisher_greater(a, n1, b, n2):
    """One-sided p that group 1's rate exceeds group 2's (hypergeometric tail), a/n1 vs b/n2."""
    k, N_ = a + b, n1 + n2
    c = lambda n, r: math.comb(n, r)
    return sum(c(n1, x) * c(n2, k - x) for x in range(a, min(n1, k) + 1)) / c(N_, k)


def main():
    rows = scan(sys.argv[1:])
    for f, (a, w, s, st) in sorted(rows.items()):
        if st:
            print(f"STALL {f}")
    cnt = {}
    for a, w, s, st in rows.values():
        k = "dyn" if w == "dyn" else "static"
        c = cnt.setdefault(a, {"static": [0, 0], "dyn": [0, 0]})
        c[k][0] += st
        c[k][1] += 1
    print("arm | stall rows static | dynamic | all")
    for a in sorted(cnt):
        c = cnt[a]
        al = (c["static"][0] + c["dyn"][0], c["static"][1] + c["dyn"][1])
        print(f"{a} | {c['static'][0]}/{c['static'][1]} | {c['dyn'][0]}/{c['dyn'][1]} | {al[0]}/{al[1]} = {al[0] / max(1, al[1]):.3f}")
    tot = {a: (c["static"][0] + c["dyn"][0], c["static"][1] + c["dyn"][1]) for a, c in cnt.items()}
    if "M" in tot and "MW" in tot:
        (am, nm), (aw, nw) = tot["M"], tot["MW"]
        p = fisher_greater(am, nm, aw, nw)
        rm, rw = am / max(1, nm), aw / max(1, nw)
        if rm < 0.08 and rw <= 0.03:
            s1 = "NEEDS-MORE-stall-power (M below 8 %)"
        elif rw > 0.03 or rm <= rw:
            s1 = "REFUTED"
        else:
            s1 = "HOLDS" if (rm >= 0.08 and p < 0.05) else "NOT SHOWN (p >= 0.05)"
        print(f"S1: M {rm:.3f} vs MW {rw:.3f}, one-sided Fisher p = {p:.4f} -> {s1}")
    s2 = {a: tot[a][0] / max(1, tot[a][1]) for a in ("F", "FW", "FWX") if a in tot}
    print("S2: " + ", ".join(f"{a} {v:.3f}" for a, v in s2.items()) + (" -> HOLDS" if all(v <= 0.08 for v in s2.values()) else " -> REFUTED"))


if __name__ == "__main__":
    main()
