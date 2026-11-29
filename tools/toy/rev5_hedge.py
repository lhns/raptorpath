"""Three-knobs 15.10: what R5's reserve buys when the overload ends.  Fluid model only (15.1's inputs and calibration); reads nothing, runs nothing.

    python rev5_hedge.py            # the tables of 15.10 (a few minutes)

Cell family OV-end(E): the OV-long link, hand-over at LAM over [0, E] s, then LAM2 until RUN (15.7.5's OVEND is E = 20).  Arms, each on the registered reader
(12.2, 12.3): units handed over in [H1, RUN - TAU]; share and on time over them; p50 over every one of them with the undelivered at +inf, on the reader's 1 % bins;
bars max(0.05 (1 - ref), NF) and 0.05 p50_ref.

  B''  (R5, 14.3).  Before E a unit is dequeued at tau with h = tau - w(tau), delay O + w(tau); per unit of tau the link serves MU and the head passes LAM (1 - w')
       units, so the rest are shed.  From the dequeue that reaches E on, a fluid queue is stepped: lambda_hat is the 8 srtt boxcar (toy2.lam_hat), so x_hat falls
       linearly over WIN and t_ov resets when x_hat <= 1 (toy2.ov_inputs); until then the cap w(t) = R5 at the decaying x_hat, and heads older than it expire (the
       lag shed).  After the reset the cap is c.  Wait = t_serve - h; delay = wait + O while the sender queue is non-empty, then D_H + the link excess draining.
  Z    the same sender with the cap at 0 below the free band (shed at once, the law's own alternative): delay O, served fraction MU / LAM, no reserve.
  rt   today's no-queue Realtime (stored arm): delay P50_RT, served fraction MU / LAM (drop-tail); after E D_H + its link buffer draining.
"""
import math

import numpy as np

R, XB, O = 0.104, 1.238, 0.095            # 13.5 / 14: R, x_bar, o_hat in the OV-long link (rev6_fluid)
LAM, LAM2 = 12000.0, 8000.0               # hand-over before / after the end (OV-long; OVEND's second rate)
MU = LAM / XB                             # first-send capacity
P50_RT = 0.172                            # stored arm under overload (its link buffer), 14.1
D_H = 0.028                               # headroom delay from hand-over (OV-end, 9.1: Revision 4 at delta = 50, whole-run p50 0.028 s); premise: equal in every arm
T0, RT_FILL, RUN, TAU = 1.25, 1.7, 40.0, 0.4   # overload clock start (onset_t - s_b, results-rev6 CTRL); rt's first link-queue drop (so H1 = 2.7 at T = 0.4, 14.1)
WIN = 0.8                                 # lambda_hat's window 8 srtt (srtt ~ 0.1 s: R = srtt + 4 rttvar + tick = 0.104)
RESEND = 22.0                             # 14.1 term (2): S (p_c - p0) = 315 * 0.07 units per second of overload, the reserve-holding sender only
NF = 1e-4                                 # OV-long-q's A/A share floor (results-confirm13q.md), the floor 14.8 used for OV-long-c
DH = 0.002
LOGB = math.log(1.01)


def h1_of(T):
    """12.2's window start: the later fill + 1 s.  B'''s first dequeue expiry is when the head age (1 - 1/x) t reaches c / x (not before the clock starts)."""
    c = T - R
    return max(RT_FILL, T0, (c / XB) / (1.0 - 1.0 / XB)) + 1.0


def w5(T, d, x, t_ov):
    c = T - R
    xb = max(x, 1.0)
    return (c / xb) / np.maximum(1.0, d * np.maximum(t_ov, 0.0) / (c + xb * O))


def bins(x):
    x = np.asarray(x, dtype=float)
    out = np.full(x.shape, math.inf)
    f = np.isfinite(x)
    b = np.floor(np.log(np.maximum(x[f], 1e-3) / 1e-3) / LOGB)
    out[f] = 1e-3 * np.exp((b + 0.5) * LOGB)
    return out


def flat_arm(T, E, d_over, credit=False):
    """rt (d_over = P50_RT) or Z (d_over = O): before E a fraction MU / LAM delivered at d_over; after E all, behind the link excess MU (d_over - D_H).
    credit: also count the link excess filled before the window (its whole-run worth), as b_arm counts its own."""
    h1, end = h1_of(T), RUN - TAU
    Ec = min(E, end)
    ho = np.arange(h1, Ec, DH) + DH / 2
    hp = np.arange(max(E, h1), end, DH) + DH / 2
    U = [MU * DH * np.ones(ho.size), (LAM - MU) * DH * np.ones(ho.size), LAM2 * DH * np.ones(hp.size)]
    X = [np.full(ho.size, d_over), np.full(ho.size, math.inf), D_H + np.maximum(MU * (d_over - D_H) - (MU - LAM2) * (hp - E), 0.0) / MU]
    U.append(np.array([MU * (d_over - D_H) if credit else 0.0]))
    X.append(np.array([d_over]))
    return np.concatenate(U), np.concatenate(X), 0.0


def b_arm(T, d, E, lag=True, credit=False):
    """B'' (R5).  Returns units, delays and the lag shed (units handed in the window that expire after E).  credit: also count the MU w(H1) units the link
    serves in [H1, H1 + w(H1)] (handed before the window: the reserve as it was built), i.e. the reserve at its whole-run worth LAM w(E) instead of the steady
    window's (LAM - MU) w(E)."""
    c, h1, end = T - R, h1_of(T), RUN - TAU
    U, X = [], []
    # before E: dequeue instants tau in [h1 + w(h1), tE), tE the dequeue at which the head is the unit handed at E - w(E)
    wE = float(w5(T, d, XB, E - T0))
    tau = np.arange(h1 + float(w5(T, d, XB, h1 - T0)), E, DH) + DH / 2
    w = w5(T, d, XB, tau - T0)
    dw = (w5(T, d, XB, tau + 1e-4 - T0) - w5(T, d, XB, tau - 1e-4 - T0)) / 2e-4
    h = tau - w
    k = h < end
    U += [MU * DH * np.ones(k.sum()), (LAM * (1 - dw) - MU)[k] * DH]
    X += [O + w[k], np.full(k.sum(), math.inf)]
    # from E on: a fluid queue, head at E - w(E)
    hh, t, te, lagshed, reset = E - wE, E, None, 0.0, False
    sw, sx = [], []
    while hh < end:
        t += DH
        lam_hat = (LAM * max(WIN - (t - E), 0.0) + LAM2 * min(t - E, WIN)) / WIN if lag else LAM2
        x = lam_hat / MU
        reset = reset or x <= 1.0
        cap = c if reset else float(w5(T, d, x, t - T0))
        rho = LAM if hh < E else LAM2
        nh = min(hh + MU * DH / rho, t)
        if nh > hh:
            if te is None and nh >= t - 1e-12:
                te = t                                                     # the sender queue is empty from here on
            link = O if te is None else D_H + max(MU * (O - D_H) - (MU - LAM2) * (t - te), 0.0) / MU
            lo, hi = max(hh, h1), min(nh, end)
            if hi > lo:
                sw.append(rho * (hi - lo))
                sx.append(t - (lo + hi) / 2 + link)
            hh = nh
        if t - hh > cap + 1e-12:                                           # heads older than the cap expire (oldest first)
            nh = t - cap
            lo, hi = max(hh, h1), min(nh, end)
            if hi > lo:
                shed = (LAM if hh < E else LAM2) * (hi - lo)
                lagshed += shed
                sw.append(shed)
                sx.append(math.inf)
            hh = nh
        if te is not None and reset and t - te > 2.0:                       # empty, reset, link drained: the rest is the headroom delay
            hp = np.arange(max(hh, h1), end, DH) + DH / 2
            sw.append(LAM2 * DH * hp.size)
            sx.append(D_H)
            break
    w1 = float(w5(T, d, XB, h1 - T0))
    U += [np.asarray(sw), np.array([-RESEND * max(min(E, end) - h1, 0.0), MU * (w1 + O - D_H) if credit else 0.0])]   # 14.1 term (2); the credited fill (sender and link)
    X += [np.asarray(sx), np.array([0.0, O + w1])]
    return np.concatenate(U), np.concatenate(X), lagshed


def read(U, X, n):
    f = np.isfinite(X)
    xb = bins(X[f])
    o = np.argsort(xb, kind="stable")
    cum = np.cumsum(U[f][o])
    i = np.searchsorted(cum, n / 2)
    pos = f & (X > 0)
    return dict(share=U[f].sum() / n, ot=U[X <= TAU].sum() / n, p50=float(xb[o][i]) if i < cum.size else math.inf,
                mld=float((U[pos] * np.log(X[pos])).sum() / U[pos].sum()))


def handed(T, E):
    h1, end = h1_of(T), RUN - TAU
    return LAM * max(min(E, end) - h1, 0.0) + LAM2 * max(end - max(E, h1), 0.0)


_FLAT = {}


def flat(T, E, kind, credit=False):
    if (T, E, kind, credit) not in _FLAT:
        U, X, _ = flat_arm(T, E, P50_RT if kind == "rt" else O, credit)
        _FLAT[(T, E, kind, credit)] = read(U, X, handed(T, E))
    return _FLAT[(T, E, kind, credit)]


_B = {}


def compare(T, d, E, lag=True, base="rt", credit=False):
    if (T, d, E, lag, credit) not in _B:
        U, X, ls = b_arm(T, d, E, lag, credit)
        _B[(T, d, E, lag, credit)] = (read(U, X, handed(T, E)), ls)
    (b, ls), r = _B[(T, d, E, lag, credit)], flat(T, E, base, credit)
    bs, bp = max(0.05 * (1 - r["share"]), NF), 0.05 * r["p50"]
    ds, dot, dp = b["share"] - r["share"], b["ot"] - r["ot"], r["p50"] - b["p50"]
    worse = ds < -bs or dot < -bs or dp < -bp
    better = ds > bs or dot > bs or dp > bp
    word = "trade" if worse and better else "worse" if worse else "dominates" if better else "equivalent"
    dU = math.log(b["share"] / r["share"]) - d * (b["mld"] - r["mld"])            # U = log(throughput) - delta log(delay), per delivered unit, on the window
    return dict(ds=ds, dot=dot, dp=dp, pB=b["p50"], sB=b["share"], bs=bs, bp=bp, dU=dU, lag=ls, w=word)


def spans(vals):
    out = []
    for E, v in vals:
        if out and out[-1][0] == v:
            out[-1][2] = E
        else:
            out.append([v, E, E])
    return "; ".join("%s %g-%g" % (v, a, b) for v, a, b in out)


def main():
    print("calibration, sustained (E = RUN): B'' steady p50 and share (share against rt)")
    for T, d, p, s in ((0.4, 0.05, 0.2254, -0.0055), (0.4, 0.1, 0.160, -0.0063), (0.4, 0.118, 0.150, -0.0065),
                       (1.0, 0.1, 0.522, None), (1.0, 0.118, 0.461, None), (2.0, 0.1, 1.611, None), (2.0, 0.118, 1.383, None)):
        r = compare(T, d, RUN)
        print("  T %g delta %g: H1 %.2f s, p50 %.3f (measured %.3f), share %+.4f%s" % (T, d, h1_of(T), r["pB"], p, r["ds"], "" if s is None else " (measured %+.4f)" % s))
    deltas = (0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.078, 0.1, 0.118)
    for T in (0.4, 1.0, 2.0):
        step = 0.5 if T < 1 else 1.0
        Et = [E for E in (3.0 + step * k for k in range(int(37 / step) + 1)) if E > h1_of(T) + 0.25]
        print("\nT = %g (window from %.2f s)" % (T, h1_of(T)))
        print("| delta | s_b | word, lag modelled | word, no lag | share: better / worse beyond bar over E | p50: worse beyond bar over E | p50 loss at 40 s | worst p50 loss (E) | lag shed at E = 5 / 20 | U(B'') - U(Z) > 0 over E | U(B'') - U(rt) > 0 over E | the same two, reserve at whole-run worth | t1 = c / (delta ln(d1 / o)) |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for d in deltas:
            rs = {E: compare(T, d, E) for E in Et}
            rn = {E: compare(T, d, E, lag=False) for E in Et}
            rz = {E: compare(T, d, E, base="Z") for E in Et}
            cz = {E: compare(T, d, E, base="Z", credit=True) for E in Et}
            cr = {E: compare(T, d, E, credit=True) for E in Et}
            c_ = T - R
            t1 = c_ / (d * math.log((c_ / XB + O) / O))
            wb = c_ / XB                                                          # the pre-onset reserve
            ell = max(MU * wb * (XB - 1.0 / (1.0 - (LAM - LAM2) / (LAM * WIN) * wb)), 0.0)
            A_U = (LAM * wb - ell - MU * (P50_RT - O)) / (d * MU * math.log((O + wb) / P50_RT) + RESEND)   # leading order: no drain term
            t1 = "%.1f; leading-order U tie with rt at E = %.1f" % (t1, h1_of(T) + A_U)
            sh = spans([(E, "better" if r["ds"] > r["bs"] else "worse" if r["ds"] < -r["bs"] else "tie") for E, r in rs.items()])
            pp = spans([(E, "worse" if r["dp"] < -r["bp"] else "better" if r["dp"] > r["bp"] else "tie") for E, r in rs.items()])
            worst = min(Et, key=lambda E: rs[E]["dp"])
            e5, e20 = min(Et, key=lambda E: abs(E - 5)), min(Et, key=lambda E: abs(E - 20))
            print("| %g | %.1f | %s | %s | %s | %s | %+.3f | %+.3f (%g) | %.0f / %.0f | %s | %s | %s / %s | %s |" % (
                d, (T - R + XB * O) / d, spans([(E, r["w"]) for E, r in rs.items()]), spans([(E, r["w"]) for E, r in rn.items()]), sh, pp,
                rs[Et[-1]]["dp"], rs[worst]["dp"], worst, rs[e5]["lag"], rs[e20]["lag"],
                spans([(E, "yes" if r["dU"] > 0 else "no") for E, r in rz.items()]), spans([(E, "yes" if r["dU"] > 0 else "no") for E, r in rs.items()]),
                spans([(E, "yes" if r["dU"] > 0 else "no") for E, r in cz.items()]), spans([(E, "yes" if r["dU"] > 0 else "no") for E, r in cr.items()]), t1))


if __name__ == "__main__":
    main()
