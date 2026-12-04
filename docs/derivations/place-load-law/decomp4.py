"""The placement cost gap, term by term, on the round-2 rows (place-load-law.md §2).

Usage: python -I decomp4.py <scoring tree> > decomp4.out
Per arm and W (valid rows as score3.load), over each row's LATE client ticks, the law each arm ran
(path.rs:441-445 and the round-2 seams), in ms:
  L0, L1   the load terms: (I_i/W_i)*s_i (shipped) or ((I_i - W_i)+/W_i)*s_i (excess arms); W_i the oracle
           152.6/95.4 on the window arms, the tick's scw= otherwise; I_i the tick's infl=
  G        the propagation gap (1/2 + eps_1)*w_1 - (1/2 + eps_0)*w_0, w_i the wire RTT placement read (wpl_us)
  D        the cost gap E_1 - E_0 = L1 - L0 + G (+ the burden gap (eps_1/(1-eps_1) - eps_0/(1-eps_0))*ref)
  Tref     T*ref, ref = min(s_0, s_1): the softmax's width in ms
  P1       the per-tick softmax share of leg 1, exp(-D/Tref)/(1 + exp(-D/Tref)), averaged over ticks
  logit    Tref*ln((1-S)/S) at the measured share S: the gap the measured split implies
Medians over ticks, then over rows; P1 is the mean over ticks, median over rows. 'meas S' is the row's
first-source share (hi.py). x0/x1: share of ticks whose excess (I_i - W_i)+ is non-zero (the clamp's
bind gauge: 1 - x is the share where (.)+ binds at 0), oracle window, on every arm.
"""
import contextlib
import io
import math
import os
import re
import statistics as st
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim-c8-honest-inputs"))
import score3  # noqa: E402

ORACLE = (152.6, 95.4)
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?cum=(\d+)/")
LEG = re.compile(r" p(\d):infl=(\d+)/.*? sout=(\d+) .*?pl=([\d.]+) .*?rtt=(\d+)/wrtt=(\d+)/rtp\d+ms.*?wpl_us=(\d+|-) scw=(\d+)")
WS = (256, 272, 288, 304, 320, 336)


def ticks(path):
    out = []
    for line in open(path, errors="replace"):
        m = DIAG.match(line)
        if not m or int(m.group(4)) <= 100 or float(m.group(1)) < 15.0:
            continue
        legs = {}
        for i, infl, sout, pl, r, wr, wpl, scw in LEG.findall(line):
            legs[int(i)] = (int(infl), float(pl), float(r), float(wpl) / 1e3 if wpl != "-" else float(wr), int(scw))
        if len(legs) == 2:
            out.append(legs)
    return out


def tick_terms(L, arm):
    win = arm in score3.WIN_ON
    exc = arm in score3.X_ON
    T = score3.TEMP[arm]
    E, x = [], []
    s = [L[i][2] for i in (0, 1)]
    ref = max(min(s), 1.0)
    for i in (0, 1):
        I, eps, si, wi, scw = L[i]
        W = ORACLE[i] if win else max(scw, 1)
        load = (max(I - W, 0.0) if exc else I) / W * si
        E.append((load, (0.5 + eps) * wi, eps / (1 - eps) * ref))
        x.append(I > ORACLE[i])
    D = (E[1][0] - E[0][0]) + (E[1][1] - E[0][1]) + (E[1][2] - E[0][2])
    z = max(min(D / (T * ref), 700.0), -700.0)
    return E[0][0], E[1][0], E[1][1] - E[0][1], D, T * ref, 1.0 / (1.0 + math.exp(z)), x


def main():
    d = sys.argv[1]
    with contextlib.redirect_stdout(io.StringIO()):
        raw, kinds, nodata, cells, cell_void = score3.load([d])
    print("arm W | n | L0 L1 | G | D | Tref | logit(meas) | P1 per-tick | meas S | P1/S | x0 x1 (oracle excess > 0)")
    for a in score3.ARMS:
        for w in WS:
            v = cells[(a, w)]["sh"]
            if not v:
                continue
            per = []
            for r in v:
                f = os.path.join(d, f"c8-100@def-{a}W{w}-s{r['seed']}-r1-a1-all.log")
                tt = [tick_terms(L, a) for L in ticks(f)]
                if not tt:
                    continue
                md = lambda k: st.median(t[k] for t in tt)
                per.append(dict(L0=md(0), L1=md(1), G=md(2), D=md(3), Tref=md(4), P1=st.mean(t[5] for t in tt),
                                x0=st.mean(t[6][0] for t in tt), x1=st.mean(t[6][1] for t in tt), S=r["share"]))
            m = lambda k: st.median(p[k] for p in per)
            S = m("S")
            lg = m("Tref") * math.log((1 - S) / S)
            print(f"{a} {w} | {len(per)} | {m('L0'):.1f} {m('L1'):.1f} | {m('G'):.1f} | {m('D'):.1f} | {m('Tref'):.2f} | "
                  f"{lg:.1f} | {m('P1'):.3f} | {S:.3f} | {m('P1') / S:.2f} | {m('x0'):.2f} {m('x1'):.2f}")


if __name__ == "__main__":
    main()
