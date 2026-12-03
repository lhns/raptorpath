"""Closed form of leg-liveness.md §3: survival of a loss run that takes a blocked sender's window and its probes.
Per-datagram Gilbert-Elliott (sim.rs Burst::GilbertElliott; c8 leg 0: loss 2.53 %, mean run 6.3, sim_full_store.rs:54).
A sender whose window is lost sends only quinn PTO pairs at t1*(2^j - 1) after the run start (s209 trace, t1 = 47 ms),
so the datagram count by time tau is n(tau) = w + 2*m(tau), m(tau) = floor(log2(tau/t1 + 1)).
Usage: python -I closed.py"""
import math
L, run, w, t1 = 0.0253, 6.3, 4, 0.047
q = 1 / run; p = q * L / (1 - L)
m = lambda tau: math.floor(math.log2(tau / t1 + 1))
n = lambda tau: w + 2 * m(tau)
S = lambda k, qq=q: (1 - qq) ** (k - 1)
print(f"q = {q:.5f}, p = {p:.6f}, survival exponent 2 ln(1-q)/ln 2 = {2 * math.log(1 - q) / math.log(2):.4f}")
print("tau(s)   m  n   S=(1-q)^(n-1)  S/S(1s)   [VM-like q=0.5: S/S(1s)]")
for tau in (0.25, 0.5, 1, 2, 4, 6, 8, 11.7, 12, 14, 20, 24, 30):
    print(f"{tau:>6} {m(tau):>3} {n(tau):>2}   {S(n(tau)):.4f}        {S(n(tau)) / S(n(1)):.3f}     {S(n(tau), 0.5) / S(n(1), 0.5):.2e}")
# start rate a per 10 s mark, fitted from the observed >= 1 s stall rate, and the predicted deaths
for name, k1, marks, seen in (("round 2 (silence.out, all >= 1 s)", 148, 4612, 40), ("round 1 (stall_r1.out, near-mark >= 1 s)", 18, 1027, 3)):
    a = k1 / marks / S(n(1))
    lo, hi = a * S(n(14)) * marks, a * S(n(11.7)) * marks
    print(f"{name}: a = {a:.3f} starts/mark (N_f = a/(p(1-L)) = {a / (p * (1 - L)):.0f} datagrams at the floor); "
          f"predicted deaths {lo:.0f}-{hi:.0f} (14 s / 12 s class), observed {seen}")
tr = [N * p * (1 - L) for N in (40, 70)]
print(f"trace-based a (N_f 40-70 datagrams, s221/s209): {tr[0]:.2f}-{tr[1]:.2f} -> deaths per mark {tr[0] * S(n(14)):.4f}-{tr[1] * S(n(11.7)):.4f}")
print(f"P(no revival before quinn's 30 s idle close | client death at 11.7-14 s): {S(n(29.9)) / S(n(14)):.2f} (one more pair) to {S(n(29.9)) / S(n(11.7)):.2f} (two)")
print(f"doubling the death horizon (6 -> 12 s, client death ~24-26 s): deaths x {S(n(24.1)) / S(n(14)):.2f}-{S(n(24.1)) / S(n(11.7)):.2f}")
for tr_ in (1, 2):
    print(f"re-dial every 2 s with {tr_} chain step(s) per attempt: P(still dead after k attempts) = {(1-q)**tr_:.3f}^k, median {math.log(0.5) / (tr_ * math.log(1 - q)):.1f} attempts")
