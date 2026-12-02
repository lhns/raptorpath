#!/usr/bin/env python3
"""Sim screen for part B of reg-c8-store-place.md (the placement-temperature sweep), section 7.

usage (repo root): python3 -I docs/derivations/reg-c8-store-place/screen.py <rows dir>
Reads the rows `raptorpath/tests/sim_full_store.rs` writes, arms named T<ttt>W<W> (T = ttt / 1000, W the total
store, RWM_STORE_PATH_POOL = W / 2) and T<ttt>CTL (the static control, RWM_STORE=2048). Per row:
  gp      600 MB / the client's virtual completion time, Mbit/s (fs_read.py's goodput)
  share   the slow leg's LATE share of first-source placements (t >= 15 s): delta [C8CONV-S] p1:sp over p0 + p1,
          on the client sender's lines (those following a [DIAG] tick with cum > 100)
  pin     waits.row_readout pin_src (share of source ticks at the cap), C its source-phase mean cap
Per arm the median over seeds; per T the map gp/ctl against W, W98 = the first upward 0.98 crossing
(store-coupling/coupling.py `point`), and the clauses S1-S3 of section 7.
"""
import os
import re
import statistics as stx
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bbrrs-c8-delay"))
import waits  # noqa: E402

VIRT = re.compile(r"\[FS\] outcome=(\S+) virt_s=([\d.]+)")
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*?\bcum=(\d+)/")
CONV = re.compile(r"p(\d):sp=(\d+)")
ARM = re.compile(r"T(\d{3})(?:W(\d+)|(CTL))$")
BYTES, LATE = 600_000_000, 15.0
TS = (75, 150, 300)


def late_share(allog):
    """The client sender's lines: its cumulative placements run to 10^5-10^6 (the server's reply sender places a
    handful), so a [C8CONV-S] line counts when p0 + p1 > 10 000 and the client's last [DIAG] tick is LATE."""
    t_cli, late = None, []
    for line in allog.splitlines():
        m = DIAG.match(line)
        if m and int(m[2]) > 100:
            t_cli = float(m[1])
            continue
        if t_cli is not None and t_cli >= LATE and line.startswith("[C8CONV-S]"):
            sp = {int(k): int(v) for k, v in CONV.findall(line)}
            if 0 in sp and 1 in sp and sp[0] + sp[1] > 10_000:
                late.append(sp)
    if len(late) < 2:
        return None
    first, last = min(late, key=lambda s: s[0] + s[1]), max(late, key=lambda s: s[0] + s[1])
    d0, d1 = last[0] - first[0], last[1] - first[1]
    return d1 / (d0 + d1) if d0 + d1 > 0 else None


def row(d, arm, seed):
    base = os.path.join(d, f"c8-100@def-{arm}-s{seed}-r1-a1")
    v = VIRT.search(open(base + "-drv.out").read())
    gp = BYTES * 8 / float(v[2]) / 1e6 if v and v[1] == "client_ok" else None
    o = waits.row_readout(waits.load(d, "c8-100")[(arm, seed, 1)])
    allog = open(base + "-all.log", encoding="utf-8", errors="replace").read()
    return {"gp": gp, "share": late_share(allog), "pin": o.get("pin_src"), "C": o.get("Csrc")}


def point(p, lvl):
    for (w0, g0), (w1, g1) in zip(p, p[1:]):
        if g0 < lvl <= g1:
            return w0 + (lvl - g0) * (w1 - w0) / (g1 - g0)
    return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return stx.median(xs) if xs else None


def f(x, p=3):
    return "-" if x is None else f"{x:.{p}f}"


def main():
    d = sys.argv[1]
    names = sorted({(m[1], m[2]) for fn in os.listdir(d) for m in [re.match(r"c8-100@def-(\w+)-s(\d+)-r1-a1-c\.log$", fn)] if m})
    arms = {}
    for a, s in names:
        m = ARM.match(a)
        if not m:
            continue
        key = (int(m[1]), None if m[3] else int(m[2]))
        r = row(d, a, s)
        arms.setdefault(key, []).append(r)
        print(f"ROW {a:<10} s{s:<3} gp {f(r['gp'], 1):>6}  share {f(r['share'], 4):>7}  pin {f(r['pin'])}  C {f(r['C'], 0)}")
    print()
    am = {k: {c: med([r[c] for r in v]) for c in ("gp", "share", "pin", "C")} for k, v in arms.items()}
    w98 = {}
    for t in TS:
        ctl = am.get((t, None), {}).get("gp")
        ws = sorted(w for (tt, w) in am if tt == t and w is not None)
        mp = [(w, am[(t, w)]["gp"] / ctl) for w in ws if ctl and am[(t, w)]["gp"]]
        w98[t] = point(mp, 0.98)
        print(f"MAP T={t / 1000:.3f} ctl gp {f(ctl, 1)}: " + "  ".join(f"W{w}:{g:.3f}/sh{f(am[(t, w)]['share'], 3)}" for w, g in mp))
        print(f"  W98(T={t / 1000:.3f}) = {f(w98[t], 1)}")
    print()
    # S1: T acts on the split (the premise; rule 14)
    ordered = [w for w in (256, 320, 384)
               if all(am.get((t, w), {}).get("share") is not None for t in TS)
               and am[(75, w)]["share"] < am[(150, w)]["share"] < am[(300, w)]["share"]]
    s1 = len(ordered) >= 2
    print(f"S1 T-ACTS: share ordered 0.075 < 0.15 < 0.30 at W {ordered} of (256, 320, 384): {'HOLDS' if s1 else 'FAILS (NO-GO)'}")
    # S2: the pool ceiling binds on every grid arm (the static-map premise)
    bad = [(t, w, am[(t, w)]["pin"]) for (t, w) in sorted(am) if w is not None and w <= 768 and (am[(t, w)]["pin"] or 0) < 0.9]
    print(f"S2 STATIC: grid arms (W <= 768) with arm-median pin_src < 0.9: {bad if bad else 'none'} -> {'HOLDS' if not bad else 'FAILS (knee UNREAD)'}")
    # S3: knee direction and ratio bands
    b = w98.get(150)
    if b is None or bad:
        print("S3 KNEE: UNREAD (no 0.98 crossing at T = 0.15 in the grid, or S2 failed)")
    else:
        r075 = w98[75] / b if w98.get(75) else None
        r300 = w98[300] / b if w98.get(300) else None
        d2 = r075 is not None and r300 is not None and 1.15 <= r075 <= 1.76 and 0.60 <= r300 <= 0.81
        d1 = r075 is not None and r300 is not None and 0.85 <= r075 <= 1.15 and 0.85 <= r300 <= 1.15
        order = r075 is not None and r300 is not None and r300 < 1 < r075
        print(f"S3 KNEE: W98 ratios to T = 0.15: 0.075 -> {f(r075)} (d2 band 1.15-1.76), 0.30 -> {f(r300)} (d2 band 0.60-0.81); "
              f"ordered {order}; inside (d2) bands {d2}; inside (d1) +-15 % {d1}")
    print(f"SCREEN GO-B: {'GO' if s1 else 'NO-GO'} (S1 decides; S2 and S3 are reported)")


if __name__ == "__main__":
    main()
