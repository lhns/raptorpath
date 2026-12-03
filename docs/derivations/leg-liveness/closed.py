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
# the chain is Bad when the leg dies, and a datagram is lost when the state BEFORE its step is Bad: the first attempt
# is always lost, so P(still dead after k attempts of s steps each) = (1-q)^(k*s - 1)
for st in (1, 2):
    k = next(k for k in range(1, 99) if (1 - q) ** (k * st - 1) <= 0.5)
    print(f"re-dial every 2 s, {st} chain step(s) per attempt: P(dead after k) = {1-q:.3f}^({st}k - 1); median {k} attempts = {2 * k} s")
# a horizon that bounds the false-death probability at eps for a blocked sender: (1-q)^(w + 2m - 1) <= eps
print("eps-bounded horizon H = t1*(2^m - 1), m = ceil((ln eps/ln(1-q) + 1 - w)/2):")
for qq, lab in ((q, "sim chain, run 6.3"), (0.5, "netem-like, run 2")):
    for eps in (1e-3, 1e-6):
        mm = math.ceil((math.log(eps) / math.log(1 - qq) + 1 - w) / 2)
        print(f"  {lab:<20} eps={eps:.0e}: m = {mm:>2}, H = {t1 * (2 ** mm - 1):.3g} s")
# outage3's check: among silences that do NOT end in a death (outage3 drops halved rows), S(6 s)/S(2 s)
for nd, lab in ((18, "12 s class"), (20, "14 s class")):
    print(f"conditional on no death ({lab}): (S(6)-S_d)/(S(2)-S_d) = {max(S(n(6)) - S(nd), 0) / (S(n(2)) - S(nd)):.2f}")
# --- second pass (review of f139aaaf) ---
# sensitivity to the floor window w: round-1 floor entries are 5 701 B (4.5 dgrams) 24 %, ~6 650 B (5.3) ~40 %,
# ~7 600 B (6.1) ~14 % (legfloor2.out), so w = 4 is the low end.
print("w sensitivity (round 2, 4 612 marks; trace a = 0.16-0.28; fit a from 148 silences >= 1 s):")
for ww in (4, 5, 6):
    nn = lambda tau: ww + 2 * m(tau)
    a_fit = 148 / 4612 / S(nn(1))
    print(f"  w={ww}: trace band {0.16 * S(nn(14)) * 4612:.0f}-{0.28 * S(nn(11.7)) * 4612:.0f}, "
          f"fit a={a_fit:.3f} band {a_fit * S(nn(14)) * 4612:.0f}-{a_fit * S(nn(11.7)) * 4612:.0f}")
# outage3's >= 6 s / >= 2 s with a threshold alias: a stall that recovers at the 5.98 s pair reads >= 6 s on 0.25 s
# ticks, so its '>= 6 s' survival is S at the 2.98 s pair (n = 16), not n = 18
for nd in (18, 20):
    for n6 in (16, 18):
        print(f"outage3 alias check: deaths at n={nd}, '>=6 s' read at n={n6}: {max(S(n6) - S(nd), 0) / (S(n(2)) - S(nd)):.2f}")
# like-for-like start-rate gap (near-mark >= 1 s silences): round 2 120/4612 vs round 1 18/1027
print(f"near-mark >= 1 s rate: round 2 {120/4612:.4f}, round 1 {18/1027:.4f}, ratio {120/4612/(18/1027):.2f}")
# Poisson P(X <= 3) at the round-1 band ends
for lam in (6, 15):
    print(f"Poisson P(X<=3 | {lam}) = {sum(math.exp(-lam) * lam**k / math.factorial(k) for k in range(4)):.4f}")
# at the true BDP the ProbeRtt window would be ~37 datagrams (0.75 x ~98 Mbit/s x 6 ms / 1 253 B)
print(f"S(n) at w = 37, client death (n = 37 + 14 = 51): {S(51):.2e}")
