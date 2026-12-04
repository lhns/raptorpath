"""Where the fast leg's store sits, from the sim's per-datagram wire trace (place-load-law.md §8.1-8.2).

Usage: python -I trace8.py <rows dir with -trace.txt and -all.log> > trace8.out
Rows were re-run with FS_TRACE=1 on round 2's f binary source (b2193de6) at round 2's ports; their extracted [DIAG]
equals round 2's (identity, §8.1), so the trace is the trace of the scored row.

The sim link (raptorpath/src/sim.rs): a datagram handed to the link at t waits backlog = next_free - t, is serialised
at len*8/rate, then delayed one way by D + U[0, J), clamped so it cannot overtake the previous one (no reordering).
The script rebuilds next_free exactly from the TX lines (lost datagrams take no link time), so per datagram
  queue  = backlog at hand-off (link queue wait)          ser = serialisation
  hold   = RX - TX - queue - ser - D  (jitter plus the no-reordering hold)
for the data direction (c>s) and for the return direction (s>c, ACK-carrying datagrams) of each leg.
LATE window: 15 s to 1 s before the client's last [DIAG] tick. Per leg, in ms and in symbols (x the leg's carried rate):
  dwell  = rtt - wpl (the [DIAG] echo SRTT minus the wire SRTT; the sender-side time before the wire)
  qf     = forward link queue; ser; holdf; rev = return one-way (queue + ser + D + hold); ackd = wpl - (fwd + rev),
           the receiver's ACK delay and quinn's RTT-sample offset (a residual)
Fast-leg queue structure (leg 0, 1 ms series):
  within  mean queue a datagram meets from datagrams handed over in the same 1 ms step (the sim's time-step batch)
  carry   mean queue left over from earlier steps (the part that persists across steps)
  probe   share of 16 ms windows whose hand-off rate exceeds the link by > 10 % (BBR's 1.25 probe phases), and the
          mean carried queue in the 16 ms after such a window against the rest
  acf     the lag (ms, 30-400) of the largest autocorrelation of the carried queue, and its value
  split   leg-1 share of hand-offs in 10 ms bins: sd, and the correlation of the leg-0 carried queue with the leg-1
          share 20 ms later (does the law answer the queue within a loop)
"""
import glob
import math
import os
import re
import statistics as st
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
RATE = (100e6, 20e6)
DMS = ((2.0, 6.0), (15.0, 10.0))
LINE = re.compile(r"^(\d+) (TX|RX) (c>s|s>c) (\d+)>(\d+) ord=(\d+) len=(\d+)(?: (\S+))?")
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*? cum=(\d+)/")
LEG = re.compile(r"p(\d):infl=.*? rtt=(\d+)/wrtt=.*? wpl_us=(\d+)")


def diag(path):
    ts, rtt, wpl = [], [[], []], [[], []]
    for l in open(path, errors="replace"):
        m = DIAG.match(l)
        if not m or int(m.group(2)) <= 100:
            continue
        t = float(m.group(1))
        ts.append(t)
        if t < 15.0:
            continue
        for g in LEG.finditer(l):
            i = int(g.group(1))
            rtt[i].append(float(g.group(2)))
            wpl[i].append(int(g.group(3)) / 1e3)
    return max(ts), [st.median(x) for x in rtt], [st.median(x) for x in wpl]


def acf_peak(x, lo, hi):
    m = st.mean(x)
    v = [a - m for a in x]
    var = sum(a * a for a in v)
    best = (0, -1.0)
    for lag in range(lo, hi):
        c = sum(v[j] * v[j + lag] for j in range(0, len(v) - lag, 2)) * 2 / var
        if c > best[1]:
            best = (lag, c)
    return best


def smoothed_wait(n, cap, m):
    """Mean link wait (ms, byte-weighted) if each m-ms block's hand-offs (bytes per 1 ms step, n) were spread evenly
    over the block (m = 0: as handed over, all at the start of their step). Fluid service at cap bytes/ms."""
    tot, cnt, B = 0.0, 0.0, 0.0
    for b in range(0, len(n), max(m, 1)):
        blk = n[b:b + max(m, 1)]
        per = sum(blk) / len(blk)
        for a in (blk if m == 0 else [per] * len(blk)):
            if m == 0:
                tot += (B + a / 2) / cap * a
            else:
                for j in range(8):
                    f = (j + 0.5) / 8
                    tot += max(B + (a - cap) * f, 0.0) / cap * (a / 8)
            cnt += a
            B = max(B + a - cap, 0.0)
    return tot / cnt


def ack_coincidence(tx0, acks):
    """Share of leg-0 hand-offs made in a 1 ms step in which an ACK arrived (either leg), against the share of
    steps with an ACK arrival: ack clocking through the static store shows as the first well above the second."""
    ks = list(tx0)
    tot = sum(tx0.values())
    with_ack = sum(v for k, v in tx0.items() if acks.get(k, 0) > 0)
    span = range(min(ks), max(ks) + 1)
    steps_ack = sum(1 for k in span if acks.get(k, 0) > 0) / len(span)
    return with_ack / tot, steps_ack


def row(trace, all_log):
    tend, rtt, wpl = diag(all_log)
    t0, t1 = 15e6, (tend - 1.0) * 1e6
    ports = []
    nf = defaultdict(float)
    sent = {}
    acc = {k: defaultdict(list) for k in ("q", "ser", "hold")}
    rev = [[], []]
    within, carry = [], []
    ms_tx = [defaultdict(int), defaultdict(int)]
    acks = defaultdict(int)
    ms_b0 = defaultdict(int)
    carried_ms = {}
    last_ms, pos = None, 0
    for l in open(trace, errors="replace"):
        if l.startswith("0 BIND"):
            ports.append(int(l.rsplit(":", 1)[1]))
            continue
        m = LINE.match(l)
        if not m:
            continue
        t, kind, d, sp, dp, ordn, ln, fate = m.groups()
        t, ordn, ln = int(t), int(ordn), int(ln)
        srv = int(dp) if d == "c>s" else int(sp)
        leg = srv - ports[0]
        if leg not in (0, 1):
            continue
        key = (d, leg)
        if kind == "TX":
            if fate != "ok":
                continue
            q = max(nf[key] - t, 0.0)
            ser = ln * 8 / RATE[leg] * 1e6
            nf[key] = max(nf[key], t) + ser
            sent[(key, ordn)] = (t, q, ser)
            if d == "c>s" and t0 <= t < t1:
                ms_tx[leg][t // 1000] += 1
                if leg == 0:
                    ms_b0[t // 1000] += ln
                if leg == 0:
                    if t != last_ms:
                        last_ms, pos = t, 0
                        carried_ms[t // 1000] = q
                    within.append(pos * ser)
                    carry.append(carried_ms[t // 1000])
                    pos += 1
        else:
            s = sent.pop((key, ordn), None)
            if s is None or not (t0 <= s[0] < t1):
                continue
            ts, q, ser = s
            hold = (t - ts) / 1e3 - q / 1e3 - ser / 1e3 - DMS[leg][0]
            if d == "c>s":
                acc["q"][leg].append(q / 1e3)
                acc["ser"][leg].append(ser / 1e3)
                acc["hold"][leg].append(hold)
            else:
                rev[leg].append((t - ts) / 1e3)
                acks[t // 1000] += 1
    span = (t1 - t0) / 1e6
    lam = [sum(ms_tx[i].values()) / span for i in (0, 1)]
    out = {"lam": lam, "rtt": rtt, "wpl": wpl}
    for i in (0, 1):
        qf, se, ho, rv = st.mean(acc["q"][i]), st.mean(acc["ser"][i]), st.mean(acc["hold"][i]), st.mean(rev[i])
        fwd = qf + se + DMS[i][0] + ho
        out[i] = dict(dwell=rtt[i] - wpl[i], qf=qf, ser=se, holdf=ho, D=DMS[i][0], rev=rv, ackd=wpl[i] - fwd - rv,
                      qf90=sorted(acc["q"][i])[len(acc["q"][i]) * 9 // 10])
    # leg-0 queue structure
    k0, k1 = int(t0 // 1000), int(t1 // 1000)
    series = [carried_ms.get(k, 0.0) / 1e3 for k in range(k0, k1)]
    cap_ms = RATE[0] / (1254 * 8) / 1e3
    win = [sum(ms_tx[0].get(k, 0) for k in range(a, a + 16)) / 16 for a in range(k0, k1 - 16, 16)]
    probe = [r > 1.1 * cap_ms for r in win]
    after_p, after_n = [], []
    for j, p in enumerate(probe[:-1]):
        nxt = series[(j + 1) * 16:(j + 2) * 16]
        (after_p if p else after_n).extend(nxt)
    share = []
    for a in range(k0, k1 - 10, 10):
        n0 = sum(ms_tx[0].get(k, 0) for k in range(a, a + 10))
        n1 = sum(ms_tx[1].get(k, 0) for k in range(a, a + 10))
        share.append(n1 / max(n0 + n1, 1))
    q10 = [st.mean(series[j:j + 10]) for j in range(0, len(series) - 9, 10)]
    n = min(len(q10) - 2, len(share) - 2)
    corr = st.correlation(q10[:n], share[2:n + 2])
    n0 = [ms_tx[0].get(k, 0) for k in range(k0, k1)]
    b0 = [ms_b0.get(k, 0) for k in range(k0, k1)]
    sw = {m: smoothed_wait(b0, RATE[0] / 8 / 1e3, m) for m in (0, 1, 4, 16, 64, 128, 1000)}
    # carried queue by second of the 10 s ProbeRtt cycle (entries at 10.2, 20.2, ... s)
    prof = defaultdict(list)
    for j, v in enumerate(series):
        prof[int(((k0 + j) / 1000 - 0.2) % 10)].append(v)
    cyc = [st.mean(prof[x]) for x in range(10)]
    ratesec = [sum(b0[a:a + 1000]) * 8 / 1e3 / 1e3 for a in range(0, len(b0) - 999, 1000)]
    srt = sorted(n0)
    burst = dict(zero=srt.count(0) / len(srt), p90=srt[len(srt) * 9 // 10], p99=srt[len(srt) * 99 // 100], mx=srt[-1],
                 dw=sum(x * x for x in n0) / sum(n0))
    out["struct"] = dict(cyc=cyc, ratesec=ratesec, sw=sw, burst=burst, ackc=ack_coincidence(ms_tx[0], acks), within=st.mean(within), carry=st.mean(carry), probe=sum(probe) / len(probe),
                         q_after_probe=st.mean(after_p) if after_p else float("nan"), q_else=st.mean(after_n),
                         acf=acf_peak(series, 30, 400), share_mean=st.mean(share), share_sd=st.pstdev(share),
                         corr=corr, share_acf=acf_peak(share, 3, 40))
    return out


def main():
    d = sys.argv[1]
    for tr in sorted(glob.glob(os.path.join(d, "*-trace.txt"))):
        name = os.path.basename(tr).replace("-r1-a1-trace.txt", "").replace("c8-100@def-", "")
        r = row(tr, tr.replace("-trace.txt", "-all.log"))
        print(f"== {name}: carried {r['lam'][0]:.0f} / {r['lam'][1]:.0f} /s, S {r['lam'][1] / sum(r['lam']):.3f}; "
              f"[DIAG] rtt {r['rtt'][0]:.0f} / {r['rtt'][1]:.0f} ms, wpl {r['wpl'][0]:.2f} / {r['wpl'][1]:.2f} ms")
        print("   leg | dwell | qf (p90) | ser | D | holdf | rev | ackd | (ms); same x rate in symbols")
        for i in (0, 1):
            x = r[i]
            parts = (x["dwell"], x["qf"], x["ser"], x["D"], x["holdf"], x["rev"], x["ackd"])
            sym = " ".join(f"{p * r['lam'][i] / 1e3:.1f}" for p in parts)
            print(f"   {i} | {x['dwell']:.2f} | {x['qf']:.2f} ({x['qf90']:.2f}) | {x['ser']:.2f} | {x['D']:.0f} | "
                  f"{x['holdf']:.2f} | {x['rev']:.2f} | {x['ackd']:.2f} || {sym}")
        s = r["struct"]
        print(f"   leg-0 queue: within-step {s['within'] / 1e3:.2f} ms, carried {s['carry'] / 1e3:.2f} ms; probe windows {s['probe']:.2f}, "
              f"carried queue after a probe {s['q_after_probe']:.2f} ms vs {s['q_else']:.2f}; acf peak lag {s['acf'][0]} ms "
              f"r {s['acf'][1]:.2f}")
        print(f"   split (10 ms bins): S {s['share_mean']:.3f} sd {s['share_sd']:.3f}, acf peak {s['share_acf'][0] * 10} ms "
              f"r {s['share_acf'][1]:.2f}; corr(leg-0 queue, S 20 ms later) {s['corr']:+.2f}")
        b = s["burst"]
        print(f"   leg-0 hand-offs per 1 ms step: empty {b['zero']:.2f}, p90 {b['p90']}, p99 {b['p99']}, max {b['mx']}, "
              f"datagram-weighted step size {b['dw']:.1f}; in a step with an ACK arrival {s['ackc'][0]:.2f} "
              f"(steps with one: {s['ackc'][1]:.2f})")
        print("   leg-0 link wait if hand-offs were spread over blocks of m ms (ms): "
              + ", ".join(f"m={m}: {v:.2f}" for m, v in s["sw"].items()))
        print("   leg-0 carried queue (ms) by second after each ProbeRtt entry: " + " ".join(f"{v:.1f}" for v in s["cyc"]))
        print("   leg-0 hand-off rate per second (Mbit/s, link 100): " + " ".join(f"{v:.1f}" for v in s["ratesec"]), flush=True)


if __name__ == "__main__":
    main()
