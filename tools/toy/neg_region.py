"""Three-knobs 15.15.4: the region where reading, duration and cost all hold (a shed at or after the build's onset) in the CL-long drain, fluid model.
Reads nothing, runs nothing.  Drain constants (measured on CAL's unbiased rows): x_raw 0.83, head age a(t) = a_s - s t with s = 0.203 and a_s = min(1.5 s, c),
span F = a_s / s, o_hat 0.073 s, R 0.082 s.  The unbiased a(t) is used after any earlier shed, an upper bound on a, so the region can only be overstated.

    python neg_region.py
"""
import numpy as np

import toy2

XR, S, O, R = 0.83, 0.203, 0.073, 0.082
LAWS = {"B''": (toy2.wait_limit_w5, toy2.onset_y5), "R7'": (toy2.wait_limit_w7, toy2.onset_y7), "R8": (toy2.wait_limit_w8, toy2.onset_y8)}


def cost_at(law, yf, d, T, b, n=2000):
    """(shed at or after the onset, shed before the onset) somewhere in the episode."""
    c = T - R
    a_s = min(1.5, c)
    xb = XR / (1.0 - b)
    post = pre = False
    for t in np.linspace(0.0, a_s / S, n):
        a = a_s - S * t
        y, _ = yf(c, xb, O, d, t, R)
        if a >= law(T, R, O, d, xb, t):
            post, pre = post or y >= 1.0, pre or y < 1.0
    return post, pre


def main():
    bs = np.arange(0.18, 0.995, 0.005)
    for name, (law, yf) in LAWS.items():
        for d in (0.022, 0.03, 0.04, 0.05):
            row = []
            for T in (0.4, 0.7, 1.0, 1.5, 2.0, 3.0):
                post = next((round(b, 3) for b in bs if cost_at(law, yf, d, T, b)[0]), None)
                pre = next((round(b, 3) for b in bs if cost_at(law, yf, d, T, b)[1]), None)
                row.append("T %g: all three %s, cost before onset from b %s" % (T, post, pre))
            print("%s delta %g | %s" % (name, d, " | ".join(row)))


if __name__ == "__main__":
    main()
