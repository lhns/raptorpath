# Review check (Fable, second pass on 8314a2e8), committed as run.
"""Reviewer's variants of loop5.run (place-load-law 8314a2e8 §8.3). Same plant and closure; added:
  - form 'shipped' (I/Wor)*s  -> the FW arm, an out-of-sample check (FW W304 s201 is a traced row)
  - count_lag: the law reads the outstanding count as it stood count_lag ms ago (same form, lagged input)
  - q_inst: lin/toll read the true present wait (pacer + link backlog / link rate) instead of (w - floor)+
  - est_every: echo/wire EWMA takes one sample per est_every ACKs (engine: one per ack batch, control_msg.rs)
  - outputs: placement-weighted slow share, per-leg carried rate, 10 ms-bin sd of the realised (released) share
"""
import math, random, statistics as st, sys
from collections import deque
sys.path.insert(0, sys.argv[1]); import loop5 as L
CAP, DJ, EPS, WOR, W0, MINRTT, R_HOLD, CTRL = L.CAP, L.DJ, L.EPS, L.WOR, L.W0, L.MINRTT, L.R_HOLD, L.CTRL

def share(form, s, w, I, T, k, floor, qtrue):
    ref = min(s); c = []
    for i in (0, 1):
        q = qtrue[i] if qtrue is not None else max(w[i] - floor[i], 0.0)
        if form == "excess": load = max(I[i] - WOR[i], 0.0) / WOR[i] * s[i]
        elif form == "excessx": load = k * max(I[i] - WOR[i], 0.0) / WOR[i] * s[i]
        elif form == "shipped": load = I[i] / WOR[i] * s[i]
        elif form == "lin": load = k * q
        elif form == "toll": load = q + (I[i] / (s[i] * 1e-3)) * q * q * 1e-3
        c.append((load + (0.5 + EPS[i]) * w[i]) / ref + EPS[i] / (1 - EPS[i]))
    m = min(c); e = [math.exp(-(x - m) / T) for x in c]
    return e[1] / (e[0] + e[1])

def run(form, W, pace=1.25, T=0.15, dur=20.0, warm=5.0, seed=1, k=10.0, probe=20, floor=W0,
        count_lag=0, q_inst=False, est_every=1):
    rng = random.Random(seed)
    pacerq = [deque(), deque()]; link = [deque(), deque()]; ackq = [deque(), deque()]
    last_ho = [0.0, 0.0]; last_arr = [0.0, 0.0]; last_ack = [0.0, 0.0]; pac_acc = [0.0, 0.0]; link_acc = [0.0, 0.0]
    s = list(MINRTT); w = list(MINRTT); I = [0, 0]; free = W - R_HOLD; pend = 0
    Ihist = deque([(0, 0)] * (count_lag + 1), maxlen=count_lag + 1)
    nack = [0, 0]; placed = [0, 0]; carried = [0, 0]; rel = [0, 0]; relbins = []; rec = []
    for step in range(int(dur * 1000)):
        t = step * 1.0; late = t >= warm * 1000
        for i in (0, 1):
            q = ackq[i]
            while q and q[0][0] <= t:
                ta, th, tr = q.popleft(); is_probe = th < 0; th = -th - 1 if is_probe else th
                nack[i] += 1
                if nack[i] % est_every == 0:
                    s[i] += ((ta - th) - s[i]) / 8.0; w[i] += ((ta - tr) - w[i]) / 8.0
                if is_probe: continue
                I[i] -= 1; free += 1
                if late: carried[i] += 1
        pend += free; free = 0
        Ihist.append((I[0], I[1])); Iread = Ihist[0] if count_lag else I
        qtrue = [(len(pacerq[i]) + len(link[i])) / CAP[i] * 1e3 for i in (0, 1)] if q_inst else None
        S = share(form, s, w, Iread, T, k, floor, qtrue)
        while pend >= 1:
            leg = 1 if rng.random() < S else 0
            pacerq[leg].append(t); I[leg] += 1; pend -= 1; last_ho[leg] = t
            if late: placed[leg] += 1
        for i in (0, 1):
            if probe and t - last_ho[i] >= probe:
                pacerq[i].append(-t - 1); last_ho[i] = t
        for i in (0, 1):
            pac_acc[i] = min(pac_acc[i] + pace * CAP[i] * 1e-3, max(2.0 * pace * CAP[i] * 1e-3, 10.0))
            while pacerq[i] and pac_acc[i] >= 1.0:
                link[i].append((pacerq[i].popleft(), t)); pac_acc[i] -= 1.0
                if late: rel[i] += 1
            link_acc[i] += CAP[i] * 1e-3
            while link[i] and link_acc[i] >= 1.0:
                th, tr = link[i].popleft(); link_acc[i] -= 1.0; D, J = DJ[i]
                arr = max(last_arr[i], t + D + rng.random() * J); last_arr[i] = arr
                ack = max(last_ack[i], arr + D + rng.random() * J); last_ack[i] = ack
                ackq[i].append((ack, th, tr))
            if not link[i]: link_acc[i] = min(link_acc[i], 1.0)
        if late:
            rec.append((S, len(link[0]), len(link[1]) + len(pacerq[1])))
            if step % 10 == 9:
                relbins.append(rel[1] / max(rel[0] + rel[1], 1)); rel = [0, 0]
    span = dur - warm
    return dict(gp=(carried[0] + carried[1]) / span / CTRL, Sp=placed[1] / max(sum(placed), 1), St=st.mean(r[0] for r in rec),
                Ssd=st.pstdev([st.mean(r[0] for r in rec[j:j + 10]) for j in range(0, len(rec) - 9, 10)]),
                relsd=st.pstdev(relbins), u0=carried[0] / span / CAP[0], u1=carried[1] / span / CAP[1],
                lq0=st.mean(r[1] for r in rec), q1=st.mean(r[2] for r in rec), s0=s[0])

def row(name, r, ctl): 
    print(f"{name:38s} | gp/ctl {r['gp']/ctl:.3f} | share placed {r['Sp']:.3f} (time-mean P {r['St']:.3f}) | P sd {r['Ssd']:.3f} released-share sd {r['relsd']:.3f} | util {r['u0']:.3f} {r['u1']:.3f} | fast q {r['lq0']:.1f} slow q {r['q1']:.1f}", flush=True)

ctl = run("excess", 2048)["gp"]; print("model control", round(ctl, 3))
print("\n(1) out-of-sample: FW (shipped form, oracle window). Measured cells (cells4.out) gp/ctl 0.890 0.929 0.941 0.951, S 0.063 0.077 0.085 0.092 at W 256 288 304 320; traced FW W304 s201: fast link queue 72, util 0.992, S 0.105")
for W in (256, 288, 304, 320): row(f"shipped W{W}", run("shipped", W), ctl)
print("\n(2) FWX baseline and excess xk: placement-weighted share")
for k in (1, 2, 4, 8):
    for W in (288, 304): row(f"excess x{k} W{W}", run("excessx", W, k=k), ctl)
print("\n(3) same form, lagged input: excess xk reading the count count_lag ms late")
for k in (1, 4, 8):
    for lag in (17, 34):
        row(f"excess x{k} count {lag} ms late W304", run("excessx", 304, k=k, count_lag=lag), ctl)
print("\n(4) same form, un-lagged input: linear k*q and toll reading the present wait")
for form, k in (("lin", 1.0), ("lin", 2.5), ("lin", 10.0), ("toll", 0)):
    row(f"{form} k={k:g} present wait W304", run(form, 304, k=k, q_inst=True, floor=(0.0, 0.0)), ctl)
    row(f"{form} k={k:g} lagged w (doc) W304", run(form, 304, k=k), ctl)
print("\n(5) estimates one sample per 26 ACKs (engine: per ack batch)")
for form, k in (("excessx", 1), ("excessx", 4), ("lin", 1.0), ("toll", 0)):
    row(f"{form} k={k:g} est_every 26 W304", run(form, 304, k=k, est_every=26), ctl)
