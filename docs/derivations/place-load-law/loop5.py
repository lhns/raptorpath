"""Time-domain screen of placement laws on a closed-loop c8 model (place-load-law.md §8.3). Host only, 1 ms steps.

Closed loop at a static store: W - R datagrams are outstanding at all times (R = 38 stands for holes and ACK runway,
held out of the pipe). An ACK frees a slot; freed slots are handed out by the placement law, either one datagram
at a time or in hand-off batches (a batch goes to one leg). Per leg: a sender pacer (quinn's pacer, a token bucket at
1.25 x the link rate, two ms deep: quinn's window is far above the BDP on these rows, trace8.out, so BBR's gain
cycle does not bind; 1.25 reproduces the traced fast-leg queue), a drop-free FIFO link at the leg's
largest carried rate, one-way delay D + U[0, J) with no reordering (the harness's delay law), and the same on the
return path. Estimates as the engine reads them: s_i the echo SRTT (hand-off to ACK) and w_i the wire SRTT (pacer
release to ACK), EWMA 1/8 per ACK; I_i the leg's outstanding count. The law sees them as they stand (their own lag).
An idle leg gets one probe datagram per 20 ms of idleness, outside the store (the transport's own traffic, rate
assumed): without it the high-gain laws lock a leg out on a frozen estimate, a different defect (paper §5.7).

Laws (load term; base (1/2 + eps_i) w_i; c_i = E_i/ref + eps_i/(1-eps_i), ref = min s; P ~ exp(-c/T)):
  excess  ((I - Wor)+/Wor) s, Wor = 152.6 / 95.4 (FWX)
  wait    q = (w - w0)+, w0 = 16 / 50 ms
  lin     k q (k = 1: the honest wait; 2.5: about the linearised stability limit; 10: the static model's best)
  toll    q + (I/s) q^2
  excessx the excess term x k (gain on the count-driven input)
Usage: python -I loop5.py > loop5.out
"""
import math
import random
import statistics as st
import sys
from collections import deque

sys.stdout.reconfigure(encoding="utf-8")
CAP = (9889.0, 1890.0)            # datagrams/s, the largest carried rates (fluid4 envelopes)
DJ = ((2.0, 6.0), (15.0, 10.0))   # one-way D, J in ms (sim_full_store.rs defaults)
EPS = (0.0029, 0.0116)            # FWX's medians at W 288 (cells4.out)
WOR = (152.6, 95.4)
W0 = (16.0, 50.0)
MINRTT = (16.0, 46.0)
R_HOLD = 38
CTRL = 11319.0                    # the pooled control's rate (fluid4 C), datagrams/s


def law_costs(form, s, w, I, T, k=10.0, floor=W0):
    ref = min(s)
    c = []
    for i in (0, 1):
        q = max(w[i] - floor[i], 0.0)
        if form == "excess":
            load = max(I[i] - WOR[i], 0.0) / WOR[i] * s[i]
        elif form == "excessx":  # the excess term scaled by k: more gain on the same, count-driven input
            load = k * max(I[i] - WOR[i], 0.0) / WOR[i] * s[i]
        elif form == "wait":
            load = q
        elif form == "lin":
            load = k * q
        elif form == "toll":
            load = q + (I[i] / (s[i] * 1e-3)) * q * q * 1e-3
        else:
            raise ValueError(form)
        c.append((load + (0.5 + EPS[i]) * w[i]) / ref + EPS[i] / (1 - EPS[i]))
    m = min(c)
    e = [math.exp(-(x - m) / T) for x in c]
    return e[1] / (e[0] + e[1])


def run(form, W, batch=1, pace=1.25, T=0.15, dur=20.0, warm=5.0, seed=1, k=10.0, probe=20, floor=W0):
    rng = random.Random(seed)
    pacerq = [deque(), deque()]        # (t_handoff)
    link = [deque(), deque()]          # (t_handoff, t_release)
    last_ho = [0.0, 0.0]
    ackq = [deque(), deque()]          # (t_ack, t_handoff, t_release)
    last_arr = [0.0, 0.0]
    last_ack = [0.0, 0.0]
    pac_acc = [0.0, 0.0]
    link_acc = [0.0, 0.0]
    s = list(MINRTT)
    w = list(MINRTT)
    I = [0, 0]
    free = W - R_HOLD
    pend = 0
    acks = 0
    rec = []
    t = 0.0
    steps = int(dur * 1000)
    for step in range(steps):
        t = step * 1.0
        # ACKs arriving now free slots and update estimates
        for i in (0, 1):
            q = ackq[i]
            while q and q[0][0] <= t:
                ta, th, tr = q.popleft()
                is_probe = th < 0
                th = -th - 1 if is_probe else th
                s[i] += ((ta - th) - s[i]) / 8.0
                w[i] += ((ta - tr) - w[i]) / 8.0
                if is_probe:
                    continue
                I[i] -= 1
                free += 1
                if t >= warm * 1000:
                    acks += 1
        # placement of freed slots
        pend += free
        free = 0
        S = law_costs(form, s, w, I, T, k, floor)
        while pend >= batch:
            leg = 1 if rng.random() < S else 0
            for _ in range(batch):
                pacerq[leg].append(t)
            I[leg] += batch
            pend -= batch
            last_ho[leg] = t
        # an idle leg still carries the transport's own ack-eliciting traffic, outside the store: one datagram
        # per `probe` ms of idleness keeps its estimates live (probe = 0: none, the estimates freeze)
        for i in (0, 1):
            if probe and t - last_ho[i] >= probe:
                pacerq[i].append(-t - 1)
                last_ho[i] = t
        # pacer release into the link queue
        for i in (0, 1):
            # quinn's pacer: a token bucket at pace x the link rate, two ms deep (its burst allowance)
            pac_acc[i] = min(pac_acc[i] + pace * CAP[i] * 1e-3, max(2.0 * pace * CAP[i] * 1e-3, 10.0))
            while pacerq[i] and pac_acc[i] >= 1.0:
                link[i].append((pacerq[i].popleft(), t))
                pac_acc[i] -= 1.0
            # link service, then one-way delay without reordering, then the return path likewise
            link_acc[i] += CAP[i] * 1e-3
            while link[i] and link_acc[i] >= 1.0:
                th, tr = link[i].popleft()
                link_acc[i] -= 1.0
                D, J = DJ[i]
                arr = max(last_arr[i], t + D + rng.random() * J)
                last_arr[i] = arr
                ack = max(last_ack[i], arr + D + rng.random() * J)
                last_ack[i] = ack
                ackq[i].append((ack, th, tr))
            if not link[i]:
                link_acc[i] = min(link_acc[i], 1.0)
        if t >= warm * 1000:
            rec.append((S, s[0], w[0], len(link[0]), len(pacerq[0]), len(link[1]) + len(pacerq[1])))
    span = (dur - warm)
    gp = acks / span / CTRL
    Ss = [r[0] for r in rec]
    # share over 10 ms bins: its spread and the dominant cycle (mean-crossings)
    bins = [st.mean(Ss[j:j + 10]) for j in range(0, len(Ss) - 9, 10)]
    m = st.mean(bins)
    ups = [j for j in range(1, len(bins)) if bins[j - 1] < m <= bins[j]]
    per = (ups[-1] - ups[0]) * 10.0 / (len(ups) - 1) if len(ups) > 2 else float("nan")
    return dict(gp=gp, S=st.mean(Ss), Ssd=st.pstdev(bins), Sp5=sorted(bins)[len(bins) // 20],
                Sp95=sorted(bins)[len(bins) * 19 // 20], per=per, s0=st.mean(r[1] for r in rec),
                w0=st.mean(r[2] for r in rec), lq0=st.mean(r[3] for r in rec), pq0=st.mean(r[4] for r in rec),
                q1=st.mean(r[5] for r in rec))


MEAS = {  # gp/ctl, round 2 cell medians (cells4.out)
    0.15: (0.810, 0.897, 0.935, 0.957, 0.972),
    0.30: (0.763, 0.885, 0.933, 0.956, 0.977),
    0.60: (0.703, 0.847, 0.922, 0.950, 0.972),
}


def main():
    ctl = run("excess", 2048)["gp"]
    print(f"Model control: FWX at W 2048 carries {ctl:.3f} x the measured control's rate; every gp/ctl below is "
          "divided by it.")
    print("Calibration (FWX, W 304; trace8.out: fast link wait 6.2-6.5 ms = 60-62 datagrams, S 0.13, wpl 19.7 ms):")
    for pace in (1.0, 1.25):
        r = run("excess", 304, pace=pace)
        print(f"  pace {pace}: gp/ctl {r['gp'] / ctl:.3f}, S {r['S']:.3f}, s0 {r['s0']:.1f}, w0 {r['w0']:.1f} ms, "
              f"fast link queue {r['lq0']:.1f}, pacer queue {r['pq0']:.1f}")
    print("Check against round 2 (FWX at T 0.15 / 0.30 / 0.60; model - measured gp/ctl at W 192 256 288 304 320):")
    for T, meas in MEAS.items():
        mod = [run("excess", W, T=T)["gp"] / ctl for W in (192, 256, 288, 304, 320)]
        print(f"  T {T}: model " + " ".join(f"{m:.3f}" for m in mod) + " | residual "
              + " ".join(f"{m - x:+.3f}" for m, x in zip(mod, meas)))
    print()
    print("form batch W | gp/ctl (seeds 1, 2) | S mean [p5, p95 of 10 ms bins] sd | cycle ms | s0 w0 ms | fast link q, pacer q | slow q")
    forms = (("excess", 0), ("lin", 1.0), ("lin", 2.5), ("lin", 10.0), ("toll", 0))
    for batch in (1, 26):
        for form, k in forms:
            for W in (256, 288, 304, 320):
                r = run(form, W, batch=batch, k=k)
                r2 = run(form, W, batch=batch, k=k, seed=2)
                name = form if form != "lin" else f"lin{k:g}"
                print(f"{name} {batch} {W} | {r['gp'] / ctl:.3f} {r2['gp'] / ctl:.3f} | {r['S']:.3f} "
                      f"[{r['Sp5']:.3f}, {r['Sp95']:.3f}] {r['Ssd']:.3f} | {r['per']:.0f} | {r['s0']:.1f} {r['w0']:.1f} | "
                      f"{r['lq0']:.1f} {r['pq0']:.1f} | {r['q1']:.1f}", flush=True)
    print()
    print("Gain against input lag (batch 1): the excess term scaled x2 / x4 / x8 reads the outstanding count, which")
    print("moves at hand-off; the linear laws and the toll read the wire SRTT, a loop late.")
    for k in (2.0, 4.0, 8.0):
        for W in (288, 304, 320):
            r = run("excessx", W, k=k)
            print(f"excess x{k:g} {W} | {r['gp'] / ctl:.3f} | S {r['S']:.3f} [{r['Sp5']:.3f}, {r['Sp95']:.3f}] sd {r['Ssd']:.3f} | "
                  f"fast link q {r['lq0']:.1f} | slow q {r['q1']:.1f}", flush=True)
    print()
    print("Floors: the traced queue-free loops (trace8.out: leg 0 about 14.5 ms, leg 1 about 44 ms) against 16 / 50")
    for form, k in (("toll", 0), ("lin", 1.0), ("lin", 2.5)):
        name = form if form != "lin" else f"lin{k:g}"
        for fl in ((14.5, 44.0), (14.5, 50.0), (16.0, 44.0)):
            for W in (288, 304, 320):
                r = run(form, W, k=k, floor=fl)
                print(f"{name} floors {fl[0]}/{fl[1]} W {W} | {r['gp'] / ctl:.3f} | S {r['S']:.3f} [{r['Sp5']:.3f}, "
                      f"{r['Sp95']:.3f}] sd {r['Ssd']:.3f} | fast link q {r['lq0']:.1f} | slow q {r['q1']:.1f}", flush=True)
    print()
    print("Sensitivity at W 304, batch 1: idle-leg probe interval (ms; 0 = none) and the law's temperature")
    for form, k in (("toll", 0), ("lin", 10.0), ("lin", 2.5), ("excess", 0)):
        name = form if form != "lin" else f"lin{k:g}"
        for probe, T in ((0, 0.15), (5, 0.15), (20, 0.30), (20, 0.60)):
            r = run(form, 304, k=k, probe=probe, T=T)
            print(f"{name} probe {probe} T {T} | gp/ctl {r['gp'] / ctl:.3f} | S {r['S']:.3f} sd {r['Ssd']:.3f} | "
                  f"fast link q {r['lq0']:.1f} | slow q {r['q1']:.1f}", flush=True)


if __name__ == "__main__":
    main()
