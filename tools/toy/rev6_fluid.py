"""Revision 6 predictor (three-knobs-revision4.md 15.4): the fluid model of 14.1 / 15.1, calibrated on B''s measured rows, read for R6.  Reads nothing, runs nothing.

    python rev6_fluid.py

B''s reader p50 is the delay of the unit handed at h*: o_hat + w(t*), with t* the overload age there.  t* is calibrated per lifetime from B''s measured p50 (results-rev5.md);
at T = 0.4 the three measured deltas give the same t* = 15.2 s within 1 ms of p50.  The in-window descent costs (F/lambda) (w(start) - w(end)) / L of steady share (13.10.2).
"""
R, XB, O = 0.104, 1.238, 0.095          # 13.5 / 14: R, x_bar, o_hat in the OV-long link
STORED_P50 = 0.172                      # today's no-queue Realtime (stored arm), every delta
F_OVER_L, L, T_END, T_START = 0.79, 36.9, 38.4, 1.5
MEASURED = {0.4: {0.05: 0.2251, 0.1: 0.160, 0.118: 0.150}, 1.0: {0.1: 0.522, 0.118: 0.461}, 2.0: {0.1: 1.611, 0.118: 1.383}}    # B'' p50 (results-rev5.md)


def w5(T, d, t):
    c = T - R
    return (c / XB) / max(1.0, d * t / (c + XB * O))


def w6(T, d, t):
    c = T - R
    return (c / XB) / (1.0 + max(d * t - (c + XB * O), 0.0) / (XB * O))


def t_star(T, d, p50):
    """Invert R5's p50 = O + (c / xb) s_b / t* (past the onset) for t*."""
    c = T - R
    return (c / XB) * ((c + XB * O) / d) / (p50 - O)


def descent(f, T, d):
    return F_OVER_L * (f(T, d, T_START) - f(T, d, T_END)) / L


def main():
    ts = {T: sum(t_star(T, d, p) for d, p in m.items()) / len(m) for T, m in MEASURED.items()}
    for T, m in MEASURED.items():
        print("T = %g: t* per measured delta %s -> %.2f s" % (T, ", ".join("%.2f" % t_star(T, d, p) for d, p in m.items()), ts[T]))
    print("\nT = 0.4 (t* = %.2f s)" % ts[0.4])
    print("| delta | R5 p50 - stored (+: faster) | R6 p50 | R6 vs stored | R6 - R5 steady share |")
    for d in (0.005, 0.01, 0.02, 0.03, 0.04, 0.045, 0.05, 0.07, 0.1, 0.118, 0.5, 50.0):
        p5, p6 = O + w5(0.4, d, ts[0.4]), O + w6(0.4, d, ts[0.4])
        print("| %g | %+.3f | %.3f | %+.3f | %+.4f |" % (d, STORED_P50 - p5, p6, STORED_P50 - p6, descent(w5, 0.4, d) - descent(w6, 0.4, d)))
    print("\nlonger lifetimes (reported only)")
    for T in (1.0, 2.0):
        for d in (0.1, 0.118):
            print("T = %g delta %g: R5 p50 %.3f (measured %.3f), R6 p50 %.3f, R6 - R5 steady share %+.4f, y(t*) %.2f"
                  % (T, d, O + w5(T, d, ts[T]), MEASURED[T][d], O + w6(T, d, ts[T]), descent(w5, T, d) - descent(w6, T, d), d * ts[T] / (T - R + XB * O)))


if __name__ == "__main__":
    main()
