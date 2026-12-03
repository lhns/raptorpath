#!/usr/bin/env python3
"""Per-arm readout of the full-store-holes sim rows (docs/derivations/full-store-holes.md).

usage (repo root): python3 -I docs/derivations/full-store-holes/fs_read.py <rows dir> [arm ...]
The committed rows: `mkdir <dir> && tar -xzf docs/derivations/full-store-holes/sim-rows.tgz -C <dir>`, then
pass <dir> (each row's whole child log is not committed; its [FSEAM] line is, as -fseam.txt).
Reads the rows `tests/sim_full_store.rs` writes (named as the VM battery's, cell c8-100) with
`bbrrs-c8-delay/waits.py`'s own row readout, and adds per row, from the child's whole log:
  gap_capped  share of SACK reports whose gap list was cut at the gap cap ([FSEAM])
  gaps/rep    gaps handed to the repair loop per report ([FSEAM])
  cap         the effective store cap C (source-phase mean of [DIAG] win=.../C)
  goodput     600 MB / the client's virtual completion time ([FS] virt_s), Mbit/s
Per arm: the median of each column, and the arm/B ratio of the medians for D, sp_p50 and goodput.
"""
import os
import re
import statistics as stx
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bbrrs-c8-delay"))
import waits  # noqa: E402

FSEAM = re.compile(r"\[FSEAM\] sack_cap=(\d+) gap_cap=(\d+) reports=(\d+) ranges=(\d+) gaps=(\d+) gap_capped=(\d+)")
VIRT = re.compile(r"\[FS\] outcome=(\S+) virt_s=([\d.]+)")
BYTES = 600_000_000
COLS = [("D", "D"), ("H", "H"), ("sp_p50", "sp_p50"), ("xp_p90", "xp_p90"), ("orig_mean", "hole_mean"),
        ("pin_src", "store_pin"), ("Csrc", "C"), ("F_rt", "F_rt"), ("room_rt", "room"), ("succ_open", "succ_open"),
        ("kappa", "kappa"), ("sack_atcap", "sack_atcap"), ("gap_capped", "gap_capped"), ("gaps_rep", "gaps/rep"),
        ("paused", "paused%"), ("p_loss", "p"), ("goodput", "goodput")]


def readout(d, arm, seed):
    base = os.path.join(d, f"c8-100@def-{arm}-s{seed}-r1-a1")
    rows = waits.load(d, "c8-100")
    o = waits.row_readout(rows[(arm, seed, 1)])
    seam = base + "-fseam.txt" if os.path.exists(base + "-fseam.txt") else base + "-all.log"
    allog = open(seam, encoding="utf-8", errors="replace").read()
    m = FSEAM.search(allog)
    if m:
        rep = int(m[3])
        o["gap_capped"] = int(m[6]) / rep if rep else None
        o["gaps_rep"] = int(m[5]) / rep if rep else None
    v = VIRT.search(open(base + "-drv.out").read())
    o["goodput"] = BYTES * 8 / float(v[2]) / 1e6 if v and v[1] == "client_ok" else None
    return o


def main():
    d = sys.argv[1]
    names = sorted({(m[1], m[2]) for f in os.listdir(d) for m in [re.match(r"c8-100@def-(\w+)-s(\d+)-r1-a1-c\.log$", f)] if m})
    arms = sys.argv[2:] or sorted({a for a, _ in names}, key=lambda a: (a != "B", a))
    w = 11
    print(f"{'row':<16}" + "".join(f"{h:>{w}}" for _, h in COLS))
    med = {}
    for a in arms:
        res = [readout(d, a, s) for aa, s in names if aa == a]
        for (aa, s), o in zip([n for n in names if n[0] == a], res):
            print(f"{a + '/s' + s:<16}" + "".join(f"{waits.fmt(o.get(c)):>{w}}" for c, _ in COLS))
        med[a] = {c: (stx.median([o[c] for o in res if o.get(c) is not None]) if any(o.get(c) is not None for o in res) else None) for c, _ in COLS}
        print(f"{'med_' + a:<16}" + "".join(f"{waits.fmt(med[a][c]):>{w}}" for c, _ in COLS))
    if "B" in med:
        print()
        for a in arms:
            r = lambda c: (med[a][c] / med["B"][c]) if med[a][c] is not None and med["B"][c] else None
            print(f"{a:<16} D/B {waits.fmt(r('D'))}  sp_p50/B {waits.fmt(r('sp_p50'))}  goodput/B {waits.fmt(r('goodput'))}  store_pin {waits.fmt(med[a]['pin_src'])}  C {waits.fmt(med[a]['Csrc'])}")


if __name__ == "__main__":
    main()
