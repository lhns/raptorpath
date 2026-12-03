"""Readout of the sim-c8-honest-inputs rows (docs/derivations/sim-c8-honest-inputs.md).

Usage: python -I hi.py <rows dir> [<rows dir> ...] > out
Reads the rows raptorpath/tests/sim_full_store.rs writes (c8-100@def-<ARM>W<W>-s<seed>-r1-a1-{all.log,drv.out}).
Arm names: <arm>W<W> with W a number (static store, RWM_STORE_PATH_POOL = W/2) or "dyn" (shipped law).

Per row, LATE = t >= 15 s, the client sender only ([DIAG] ticks whose cum= exceeds 100, and the
[C8CONV-S] line that follows each such tick; the reply sender's lines are dropped):
  lam_i   first-source placements /s on leg i ([C8CONV-S] sp= deltas over LATE, as store-coupling/legs.py)
  share   lam_1 / (lam_0 + lam_1)
  s_i     echo SRTT (rtt=, ms), w_i the wire RTT placement reads (wpl_us, else wrtt)
  io_i    infl= / sout= (the engine's in-flight count over the per-leg store gauge), median of ticks with sout > 0
  scw_i   placement's window (scw=), median; bind_i = share of ticks with scw >= 10000 (MAX_CWND)
  capw    share of ticks whose [DIAG] win=O/C has C == W (static arms)
  gp      goodput, 600 MB / the client's virtual completion time, Mbit/s
  pw      [PWSEAM] p0/p1 = overridden/calls (the window seam's execution witness)
  slow_s  share of LATE seconds in which leg 1 got at least one placement
  k_i     I_i/(lam_i·s_i), the count each leg's load term reads over its own outstanding (round 2); a1 = I_1 - lam_1·s_1
  pt      [PTSEAM] t=, the placement temperature behaviour read; hoff = [GATES] RWM_HOFF_GATE (round 2)
Per arm and W: medians over seeds; gp/ctl with ctl = the arm's W 2048 median; W95/W98 by linear
interpolation of the per-W medians (as store-coupling/coupling.py); a seeded bootstrap over seeds
(rows resampled within each W) gives 90 % intervals for W95 and for the scored ratios.
"""
import glob
import os
import random
import re
import statistics as st
import sys

sys.stdout.reconfigure(encoding="utf-8")
LATE = 15.0
BYTES = 600_000_000
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?cum=(\d+)/")
LEG = re.compile(r" p(\d):infl=(\d+)/.*? sout=(\d+) .*?pl=([\d.]+) .*?rtt=(\d+)/wrtt=(\d+)/rtp\d+ms.*?wpl_us=(\d+|-) scw=(\d+)")
CONV = re.compile(r"p(\d):sp=(\d+)")
VIRT = re.compile(r"\[FS\] outcome=(\S+) virt_s=([\d.]+)")
PW = re.compile(r"\[PWSEAM\] win=(\S+) p0=(\d+)/(\d+) p1=(\d+)/(\d+)")
PX = re.compile(r"\[PXSEAM\] on=(\d) p0=(\d+)/(\d+) p1=(\d+)/(\d+)")   # round 2 (excess seam); absent in round 1
PT = re.compile(r"^\[PTSEAM\] t=([\d.eE+-]+)")                     # round 2 redesign (resolved placement T)
HOFF = re.compile(r"^\[GATES\] .*?RWM_HOFF_GATE=(\S+)")            # round 2 redesign (gate-off scope)
NAME = re.compile(r"c8-100@def-(.+)W(\d+|dyn)-s(\d+)-r1-a1-all\.log$")


def row(path):
    t, client = None, False
    ticks, conv = [], []
    pw = None
    px = None
    pt = None
    hoff = None
    for line in open(path, errors="replace"):
        m = DIAG.match(line)
        if m:
            client = int(m.group(4)) > 100
            if not client:
                continue
            t = float(m.group(1))
            if t >= LATE:
                legs = {}
                for i, infl, sout, pl, r, wr, wpl, scw in LEG.findall(line):
                    legs[int(i)] = dict(I=int(infl), sout=int(sout), eps=float(pl), s=float(r),
                                        w=(float(wpl) / 1e3 if wpl != "-" else float(wr)), scw=int(scw))
                if len(legs) == 2:
                    ticks.append((t, int(m.group(2)), int(m.group(3)), legs))
            continue
        if line.startswith("[C8CONV-S]"):
            if client and t is not None and t >= LATE:
                conv.append((t, {int(p): int(v) for p, v in CONV.findall(line)}))
            continue
        m = PW.search(line)
        if m:
            pw = tuple(int(x) for x in m.groups()[1:])
            continue
        m = PT.match(line)
        if m:
            pt = float(m.group(1))
            continue
        m = HOFF.match(line)
        if m:
            hoff = m.group(1)
            continue
        m = PX.search(line)
        if m and int(m.group(3)) + int(m.group(5)) > 0 or (m and px is None):
            px = tuple(int(x) for x in m.groups())
    drv = path[: -len("-all.log")] + "-drv.out"
    mv = VIRT.search(open(drv, errors="replace").read()) if os.path.exists(drv) else None
    if not mv or mv.group(1) != "client_ok" or len(conv) < 8 or len(ticks) < 8:
        return None
    gp = BYTES * 8 / float(mv.group(2)) / 1e6
    # LATE window ends where placements stop growing (the drain), as legs.py
    tot = [sum(c.values()) for _, c in conv]
    end = max(i for i in range(len(tot)) if tot[i] > tot[0]) if tot[-1] > tot[0] else 0
    end = max(1, end - 2)
    (t0, c0), (t1, c1) = conv[0], conv[end]
    lam = [(c1.get(i, 0) - c0.get(i, 0)) / (t1 - t0) for i in (0, 1)]
    # slow-leg liveness: per whole second in [t0, t1], did leg 1's count grow?
    sec = {}
    for tt, c in conv[: end + 1]:
        sec.setdefault(int(tt), []).append(c.get(1, 0))
    keys = sorted(sec)
    grew = [max(sec[b]) > max(sec[a]) for a, b in zip(keys, keys[1:])]
    tk = [x for x in ticks if x[0] <= t1]
    med = lambda f, i: st.median([f(L[i]) for _, _, _, L in tk])
    io = [st.median([L[i]["I"] / L[i]["sout"] for _, _, _, L in tk if L[i]["sout"] > 0] or [float("nan")]) for i in (0, 1)]
    s_med = [med(lambda x: x["s"], i) for i in (0, 1)]
    I_med = [med(lambda x: x["I"], i) for i in (0, 1)]
    return dict(
        k=[I_med[i] / max(1e-9, lam[i] * s_med[i] / 1e3) for i in (0, 1)],    # count witness I/(lam·s) per leg
        a1=I_med[1] - lam[1] * s_med[1] / 1e3,                               # the slow leg's additive count offset
        x1=sum(L[1]["I"] > 95.4 for _, _, _, L in tk) / len(tk),               # share of LATE ticks with I_1 above the oracle W_1 (§5.11)
        pt=pt, hoff=hoff,
        lam=lam, share=lam[1] / max(1e-9, sum(lam)), gp=gp,
        s=[med(lambda x: x["s"], i) for i in (0, 1)], w=[med(lambda x: x["w"], i) for i in (0, 1)],
        I=[med(lambda x: x["I"], i) for i in (0, 1)], sout=[med(lambda x: x["sout"], i) for i in (0, 1)],
        io=io, scw=[med(lambda x: x["scw"], i) for i in (0, 1)],
        bind=[sum(L[i]["scw"] >= 10000 for _, _, _, L in tk) / len(tk) for i in (0, 1)],
        eps=[st.mean([L[i]["eps"] for _, _, _, L in tk]) for i in (0, 1)],
        C=st.median([c for _, _, c, _ in tk]), capw=None, caps=[c for _, _, c, _ in tk],
        slow_s=(sum(grew) / len(grew)) if grew else float("nan"), pw=pw, px=px)


def interp_point(pts, lvl):
    for (w0, g0), (w1, g1) in zip(pts, pts[1:]):
        if g0 < lvl <= g1:
            return w0 + (lvl - g0) * (w1 - w0) / (g1 - g0)
    if pts and pts[0][1] >= lvl:
        return float("-inf")      # below the grid
    return float("inf")           # above the grid


def band(rows_by_w, lvl):
    """W at goodput level lvl of the arm's own W 2048 control, from per-W medians."""
    ws = sorted(w for w in rows_by_w if w != "dyn")
    if 2048 not in rows_by_w:
        return float("nan")
    ctl = st.median(r["gp"] for r in rows_by_w[2048])
    pts = [(w, st.median(r["gp"] for r in rows_by_w[w]) / ctl) for w in ws if w != 2048] + [(2048, 1.0)]
    return interp_point(pts, lvl)


def boot(rows_by_w, fn, n=2000, seed=1):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        rs = {w: [rnd.choice(v) for _ in v] for w, v in rows_by_w.items()}
        out.append(fn(rs))
    out = sorted(out)
    return out[int(0.05 * n)], out[int(0.95 * n) - 1]


def load(dirs):
    arms = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "**", "*-all.log"), recursive=True)):
            m = NAME.search(os.path.basename(f))
            if not m:
                continue
            arm, w, seed = m.group(1), m.group(2), int(m.group(3))
            w = w if w == "dyn" else int(w)
            r = row(f)
            if r is None:
                print(f"NO_DATA {os.path.basename(f)}")
                continue
            r["seed"] = seed
            if w != "dyn":
                r["capw"] = sum(c == w for c in r["caps"]) / len(r["caps"])
            arms.setdefault(arm, {}).setdefault(w, []).append(r)
    return arms


def fmt(x, f="{:.3f}"):
    return "-" if x is None else f.format(x)


def main():
    arms = load(sys.argv[1:])
    for arm in sorted(arms):
        A = arms[arm]
        print(f"== arm {arm}")
        print("W | n | share med (per seed) | gp/ctl | s0 s1 ms | w0 w1 ms | infl/sout 0 1 | I0 I1 | sout0 sout1 | scw0 scw1 | MAX_CWND bind 0 1 | eps 0 1 | C med, capw min | slow-live min | PWSEAM p0 p1")
        ctl = st.median(r["gp"] for r in A[2048]) if 2048 in A else None
        for w in sorted(A, key=lambda x: (x == "dyn", 0 if x == "dyn" else x)):
            v = A[w]
            m = lambda k, i=None: st.median([(r[k][i] if i is not None else r[k]) for r in v])
            gpc = m("gp") / ctl if ctl else float("nan")
            capw = min(r["capw"] for r in v) if w != "dyn" else float("nan")
            seeds_share = " ".join("%.3f" % r["share"] for r in sorted(v, key=lambda r: r["seed"]))
            pws = " ".join("%d/%d,%d/%d" % r["pw"] if r["pw"] else "-" for r in v)
            print(f"{w} | {len(v)} | {m('share'):.4f} ({seeds_share}) | {gpc:.3f} | "
                  f"{m('s', 0):.1f} {m('s', 1):.1f} | {m('w', 0):.1f} {m('w', 1):.1f} | {m('io', 0):.2f} {m('io', 1):.2f} | "
                  f"{m('I', 0):.0f} {m('I', 1):.0f} | {m('sout', 0):.0f} {m('sout', 1):.0f} | {m('scw', 0):.0f} {m('scw', 1):.0f} | "
                  f"{m('bind', 0):.2f} {m('bind', 1):.2f} | {m('eps', 0):.4f} {m('eps', 1):.4f} | {m('C'):.0f}, {capw:.2f} | "
                  f"{min(r['slow_s'] for r in v):.2f} | {pws}")
        print("   gp per seed at each W (Mbit/s): " + "; ".join(
            "%s: %s" % (w, " ".join("%.1f" % r["gp"] for r in sorted(A[w], key=lambda r: r["seed"]))) for w in sorted(x for x in A if x != "dyn")))
        if 2048 in A:
            w95, w98 = band(A, 0.95), band(A, 0.98)
            lo95, hi95 = boot({w: A[w] for w in A if w != "dyn"}, lambda rs: band(rs, 0.95))
            lo98, hi98 = boot({w: A[w] for w in A if w != "dyn"}, lambda rs: band(rs, 0.98))
            print(f"   W95 = {w95:.1f} (boot 90 %: {lo95:.1f}-{hi95:.1f})   W98 = {w98:.1f} (boot 90 %: {lo98:.1f}-{hi98:.1f})")
    return arms


if __name__ == "__main__":
    main()
