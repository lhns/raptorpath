"""Candidate coupling terms for the store cap, against the stored static maps (host, post hoc).

Usage: python -I coupling.py legs.out > coupling.out

Every candidate is cap = (1 + q(δ)) · X, with X in source seqs, fed the same oracle inputs as
store-holding-time.md §3 (F1): λ_i = honest link source rate (link datagrams/s ÷ 1.032), R̂_i = netem 2(D+J).
The goodput a cap buys is read off the cell's static map (legs.out: per-arm gp / own-session control,
median over sessions at equal W, linear interpolation). Forms (store-coupling.md §1):

  F0  base               X = Σ λ_i R̂_i
  (a) in-order hold      X = Σ λ_i · max_j R̂_j
  (b) repair holes       X = Σ λ_i (R̂_i + p_i·T_rep,i),  T_rep,i = 2 R̂_i (lo) or 2 max_j R̂_j (hi)
  (c) split jitter       X = S + 2·sqrt(S · Σ π_i(1−π_i)),  S = Σ λ_i R̂_i, π_i = λ_i/Σλ
  (d1) forward equalisation (store-law.md R3.3)
                         X = Σ λ_i (R̂_i + ½·max(0, max_j R̂_j − R̂_i))
  (d2) placement softmax (place.rs place_costs, this doc §1.4)
                         h_i = ( max_k(½+ε_k + T ln λ_k + w_bw r_k) − T ln λ_i − w_bw r_i ) / (½+ε_i)
                         τ   = max_j R̂_j / h_j ;   X = τ · Σ λ_i h_i
                         (ε = r = 0:  h_i = 1 + 2T·ln(λ_max/λ_i))
"""
import sys, math, re, statistics as st
sys.stdout.reconfigure(encoding="utf-8")

DELTA_AUTO, DELTA_BULK, DELTA_RT = 0.5, 0.005, 50.0
T0 = 0.15                       # place.rs PLACE_TEMPERATURE (K06, UNDERIVED)


def b_of(d):                    # raptorpath-math span_horizon_b
    return min(2.0, max(0.5, 2.0 ** (-math.log10(max(d, 1e-12) / DELTA_AUTO) / 2)))


def q_of(d):                    # store_cap.rs codel_setpoint_q (RFC 8289 §3.2 band 0.05–0.10)
    return 0.05 + 0.05 * (b_of(d) - 0.5) / 1.5


def wbw_of(d):                  # scheduler/mod.rs SchedulingWeights::from_delta
    return min(1.0, max(0.0, 0.5 - 0.25 * math.log10(max(d, 1e-12) / DELTA_AUTO)))


L1G, L100, L20 = 98425 / 1.032, 9843 / 1.032, 1969 / 1.032
CELLS = {   # λ_i (source /s), R̂_i (s), p_i per-datagram loss (tools/l1/lib.sh calibration)
    "c2-100":  dict(lam=[L100], R=[0.016], p=[0.026]),
    "c3-25":   dict(lam=[L20], R=[0.050], p=[0.0486]),
    "c8-100":  dict(lam=[L100, L20], R=[0.016, 0.050], p=[0.027, 0.0407]),
    "c1d-400": dict(lam=[L1G, L1G], R=[0.002, 0.002], p=[0.001, 0.001]),
}


def F0(c, **k):
    return sum(l * r for l, r in zip(c["lam"], c["R"]))


def Fa(c, **k):
    return sum(c["lam"]) * max(c["R"])


def Fb(c, hi=False, **k):
    m = max(c["R"])
    return sum(l * (r + p * 2 * (m if hi else r)) for l, r, p in zip(c["lam"], c["R"], c["p"]))


def Fc(c, **k):
    S, L = F0(c), sum(c["lam"])
    return S + 2 * math.sqrt(S * sum((l / L) * (1 - l / L) for l in c["lam"]))


def Fd1(c, **k):
    m = max(c["R"])
    return sum(l * (r + 0.5 * max(0.0, m - r)) for l, r in zip(c["lam"], c["R"]))


def h_of(lam, eps=None, r=None, T=T0, wbw=1.0):
    n = len(lam)
    eps = eps or [0.0] * n
    r = r or [0.0] * n
    g = [T * math.log(l) + wbw * x for l, x in zip(lam, r)]
    C = max(gi + 0.5 + e for gi, e in zip(g, eps))
    return [(C - gi) / (0.5 + e) for gi, e in zip(g, eps)]


def Fd2(c, T=T0, eps=None, r=None, wbw=1.0, lam=None, R=None, **k):
    lam, R = lam or c["lam"], R or c["R"]
    h = h_of(lam, eps, r, T, wbw)
    tau = max(Ri / hi for Ri, hi in zip(R, h))
    return tau * sum(l * hi for l, hi in zip(lam, h))


# ---- the maps (legs.out)
pts = {}
for line in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r"(\S+) (\S+) (\S+) n=\d+ \| W=(\d+) \| ([\d.]+|nan) \|", line)
    if not m or m.group(5) == "nan":
        continue
    pts.setdefault(m.group(2), {}).setdefault(int(m.group(4)), []).append(float(m.group(5)))
maps = {c: sorted((W, st.median(v)) for W, v in d.items()) for c, d in pts.items()}


def gp_at(cell, W):
    p = maps[cell]
    if W <= p[0][0]:
        return p[0][1] * W / p[0][0]
    for (w0, g0), (w1, g1) in zip(p, p[1:]):
        if w0 <= W <= w1:
            return g0 + (g1 - g0) * (W - w0) / (w1 - w0)
    return p[-1][1]


def point(cell, lvl):
    p = maps[cell]
    for (w0, g0), (w1, g1) in zip(p, p[1:]):
        if g0 < lvl <= g1:
            return w0 + (lvl - g0) * (w1 - w0) / (g1 - g0)
    return float("nan")


print("BANDS read off the maps: the W at the 0.95 and 0.98 goodput points (interpolated)")
for cell in CELLS:
    print(f"  {cell:8s} W95 = {point(cell, 0.95):6.1f}   W98 = {point(cell, 0.98):6.1f}")
print("  (c1d: s57b medians of all rows, collapse rows included; reported-only session, receiver-bound cell)")
print()

q = q_of(DELTA_BULK)
FORMS = [("F0 base", F0, {}), ("(a) in-order hold", Fa, {}), ("(b) holes lo", Fb, {}), ("(b) holes hi", Fb, {"hi": True}),
         ("(c) split jitter", Fc, {}), ("(d1) fwd equalisation", Fd1, {}), ("(d2) placement softmax", Fd2, {})]
print(f"CANDIDATES at Bulk (q = {q:.3f}), oracle tops, link rates: cap = (1+q)·X ; [gp/ctl at cap ; cap / W98]")
print(f"  {'form':26s}" + "".join(f"{c:>30s}" for c in CELLS))
for name, f, kw in FORMS:
    row = f"  {name:26s}"
    for cell, c in CELLS.items():
        cap = (1 + q) * f(c, **kw)
        row += f"{cap:10.1f} [{gp_at(cell, cap):.3f} ; {cap / point(cell, 0.98):4.2f}]".rjust(30)
    print(row)
print()

c8 = CELLS["c8-100"]
base = F0(c8)
print("(d2) AT c8: SENSITIVITY to the choices fixed in §1.4 (each column one change from the main row)")
var = [
    ("main: T 0.15, eps=r=0, link λ, top R̂, coupling inside (1+q)", (1 + q) * Fd2(c8)),
    ("coupling outside (1+q): (1+q)·S + (X − S)", (1 + q) * base + (Fd2(c8) - base)),
    ("ε, r = loss_rate() EWMA, LATE mean at G320 (0.0015 / 0.0080, queueterm.out)", (1 + q) * Fd2(c8, eps=[0.0015, 0.0080], r=[0.0015 / 0.9985, 0.0080 / 0.9920])),
    ("ε, r = plc, LATE mean at G320 (0.0249 / 0.0491), w_bw(Bulk) = 1", (1 + q) * Fd2(c8, eps=[0.0249, 0.0491], r=[0.0249 / 0.9751, 0.0491 / 0.9509])),
    ("λ = the map's delivered capacity (9 760, 1 600 /s)", (1 + q) * Fd2(c8, lam=[9760.0, 1600.0])),
    ("R̂_1 = leg 1's loaded wire loop at the flat (58.5 ms)", (1 + q) * Fd2(c8, R=[0.016, 0.0585])),
    ("R̂ = the floor-arm wire RTT (12.7 / 42.5 ms)", (1 + q) * Fd2(c8, R=[0.0127, 0.0425])),
]
for name, cap in var:
    print(f"  {name:62s} cap = {cap:6.1f}  gp/ctl = {gp_at('c8-100', cap):.3f}  cap/W98 = {cap / point('c8-100', 0.98):.2f}")
print()

print("(d2) THE IMPLIED LEG-0 LOOP τ (ms) and the map's leg-0 echo loop in the band (legs.out: 26.5 at W95, ≈ 32 at W98)")
print(f"  main τ = {1e3 * max(R / h for R, h in zip(c8['R'], h_of(c8['lam']))):.1f} ms ; h = {[round(x, 3) for x in h_of(c8['lam'])]}")
print()

print("REGISTRABLE: c8 cap by placement temperature T (RWM_PLACE_T, read in the release binary, gates.rs place_t)")
for T in (0.0, 0.075, 0.15, 0.30):
    capd2 = (1 + q) * Fd2(c8, T=max(T, 1e-9))
    print(f"  T = {T:5.3f}: (d2) cap = {capd2:6.1f}  τ = {1e3 * max(R / h for R, h in zip(c8['R'], h_of(c8['lam'], T=max(T, 1e-9)))):.1f} ms"
          f"   (d1) cap = {(1 + q) * Fd1(c8):6.1f} (T-free)   (a) cap = {(1 + q) * Fa(c8):6.1f} (T-free)")
print()

print("ABSOLUTE PINS (pure function, ε = r = 0, q = 0.10, T = 0.15)")
one = dict(lam=[L100], R=[0.016])
two = dict(lam=[L100, L100], R=[0.016, 0.016])
print(f"  N = 1, λ = {L100:.4f}, R̂ = 16 ms:               X = {Fd2(one):.4f}  cap = {1.1 * Fd2(one):.4f}  (= F0 {1.1 * F0(one):.4f})")
print(f"  N = 2, two equal legs:                         X = {Fd2(two):.4f}  = 2 × N = 1: {abs(Fd2(two) - 2 * Fd2(one)) < 1e-9}")
print(f"  N = 2, c8 (λ {L100:.4f} / {L20:.4f}, R̂ 16 / 50 ms): X = {Fd2(c8):.4f}  cap = {1.1 * Fd2(c8):.4f}")
lo = dict(lam=[L100, L20], R=[0.050, 0.016])
print(f"  N = 2, the fat leg is the long one (λ {L100:.0f} / {L20:.0f}, R̂ 50 / 16 ms): X = {Fd2(lo):.4f}  "
      f"h = {[round(x, 4) for x in h_of(lo['lam'])]}  (the thin short leg queues to {1e3 * max(R / h for R, h in zip(lo['R'], h_of(lo['lam']))) * h_of(lo['lam'])[1]:.1f} ms)")
print()

print("CONTINUITY where the legs' rates cross (λ_1 = λ_0 · (1 ± x), R̂ 16 / 50 ms): X is continuous, no argmax step")
for x in (-0.02, -0.001, 0.0, 0.001, 0.02):
    c = dict(lam=[L100, L100 * (1 + x)], R=[0.016, 0.050])
    print(f"  x = {x:+.3f}: X = {Fd2(c):9.4f}")
print()

print("δ: cap at c8 through the presets with ±2 % nudges (ε, r = plc LATE mean at G320; q(δ) and w_bw(δ) both read δ)")
eps = [0.0249, 0.0491]
rr = [e / (1 - e) for e in eps]
prev = None
for name, d in (("Realtime", DELTA_RT), ("Auto", DELTA_AUTO), ("Bulk", DELTA_BULK)):
    vals = []
    for f in (0.98, 1.0, 1.02):
        dd = d * f
        vals.append((1 + q_of(dd)) * Fd2(c8, eps=eps, r=rr, wbw=wbw_of(dd)))
    print(f"  {name:8s} δ×0.98 / ×1 / ×1.02: {vals[0]:8.3f} {vals[1]:8.3f} {vals[2]:8.3f}  "
          f"max step {100 * max(abs(vals[0] - vals[1]), abs(vals[2] - vals[1])) / vals[1]:.3f} %  q={q_of(d):.4f} w_bw={wbw_of(d):.2f}")
print("  sign check, the fast leg lossier (ε 0.0491 / 0.0249): cap at Realtime / Auto / Bulk =",
      " / ".join(f"{(1 + q_of(d)) * Fd2(c8, eps=eps[::-1], r=rr[::-1], wbw=wbw_of(d)):.2f}" for d in (DELTA_RT, DELTA_AUTO, DELTA_BULK)))
print("  ε = r = 0 (as placement's EWMA reads at the knee, legs.out): cap at Realtime / Auto / Bulk =",
      " / ".join(f"{(1 + q_of(d)) * Fd2(c8):.2f}" for d in (DELTA_RT, DELTA_AUTO, DELTA_BULK)))
print()
print("REGISTERED W98 BANDS under (d2) by T, from two closures (store-coupling.md §4):")
print("  A: W98(T) = W98(0.15) · X_d2(T) / X_d2(0.15)       (the slow leg held at its top)")
print("  B: W98(T) = λ0·s0(T) + λ1·s1 + resid at G384 (gp 0.976): s0(T) = ½·(ŵ1 − ŵ0) / (T·ln(λ0/λ1)),")
print("     ŵ1 − ŵ0 = 20.4 ms, λ0 9 759, λ1 1 213, s1 50.5 ms, resid 30 (legs.out; the measured gap held fixed)")
w98 = point("c8-100", 0.98)
for T in (0.075, 0.15, 0.30):
    A = w98 * Fd2(c8, T=T) / Fd2(c8)
    s0 = 0.5 * 0.0204 / (T * math.log(9759 / 1213))
    B = 9759 * s0 + 1213 * 0.0505 + 30
    print(f"  T = {T:5.3f}: A = {A:6.1f}   B = {B:6.1f} (s0 = {1e3 * s0:.1f} ms)")
print()
print("(d2) IS NOT MONOTONE IN T (c8, ε = r = 0): X falls to the base law where h_1 = R̂_1/R̂_0, then rises")
for T in (0.0375, 0.075, 0.15, 0.30, 0.45, 0.60, 0.66, 0.75, 1.0):
    print(f"  T = {T:6.4f}: cap = {(1 + q) * Fd2(c8, T=T):6.1f}   (base {(1 + q) * F0(c8):.1f})")
print(f"  minimum at h_1 = 50/16, T = {(50 / 16 - 1) / (2 * math.log(L100 / L20)):.3f}")
print()
print("N = 3 SHAPE CHECK: one thin slow leg sets every leg's queue (ε = r = 0, T 0.15, q 0.10)")
for thin_mbit in (20.0, 5.0, 2.0, 0.5, 0.05):
    lt = thin_mbit / 20 * L20
    c3 = dict(lam=[L100, L100, lt], R=[0.016, 0.016, 0.050])
    h = h_of(c3["lam"])
    tau = max(R / x for R, x in zip(c3["R"], h))
    print(f"  legs 100 / 100 / {thin_mbit:5.2f} Mbit/s (λ_3 share {lt / sum(c3['lam']):.4f}): base cap {(1 + q) * F0(c3):6.1f}"
          f"  (d2) cap {(1 + q) * Fd2(c3):6.1f}  τ = {1e3 * tau:5.1f} ms on both fat legs")
