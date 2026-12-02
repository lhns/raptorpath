#!/usr/bin/env python3
"""Plan 69c1 G3, c8: the bbrrs-c8-delay.md section 6 prediction scored, and the c8 goodput loss split.

usage (from the repo root): python3 -I docs/derivations/bbrrs-c8-delay/g3_69c1.py [<diag-ld.tgz | dir>]
Default source: docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz. Arms in G3: BASE = B (main), CAND = R4 (bbr_rs alone),
Z = the candidate with both arms off.

Part 1 reads waits.py's per-row readout (unchanged) and checks each clause of section 6 as written.
Part 2 splits each row's transfer time T (the driver's mean_s; goodput = bytes / T) at the client tick where the
source stops emitting new symbols (cum sent reaches its final value):
  T = T_src + T_tail,   T_src = t_src_end,   T_tail = T - t_src_end
T_src is set by the source rate (store / pause / wire); T_tail is the drain: the in-order frontier catching up
with the last emission, i.e. about the in-order delay D at the end of the source phase. Per row it also prints
the source-phase paused share, the per-leg quinn tx rate (datagrams/s, dgq_x tx counter), the resend count, the
wire overhead (datagrams on the wire per source symbol, from [TRUTH] egress) and the client's wait[] shares.
"""
import json
import os
import re
import statistics as stx
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waits  # noqa: E402

SRC = "docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz"
NAMES = {"BASE": "B", "CAND": "R4", "Z": "Z"}
RETX = re.compile(r"\bretx=(\d+)")
WAIT = re.compile(r"wait\[([^\]]*)\]")
EBEND = re.compile(r"eb_end=cap:(\d+)/store:(\d+)/tokens:(\d+)/drained:(\d+)")
DGQFULL = re.compile(r"dgq\d\[hand=\d+ tx=\d+ full=(\d+)")
EGR = re.compile(r"\[TRUTH\] leg=(\d) .*?egress_dgrams=(\d+)")


def med(v):
    v = [x for x in v if x is not None]
    return stx.median(v) if v else None


def f3(v):
    return "-" if v is None else (f"{v:.3f}" if abs(v) < 100 else f"{v:.0f}")


def pearson(x, y):
    mx, my = stx.fmean(x), stx.fmean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return sxy / (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5


def goodput_split(r, o):
    tk, D = o["series"]
    drv = r.get("drv", [])
    summ = [json.loads(ln) for ln in drv if ln.startswith("{") and '"summary"' in ln]
    T = summ[-1]["mean_s"]
    nbytes = summ[-1]["bytes"]
    final = tk[-1]["sent"]
    k_end = next(i for i, x in enumerate(tk) if x["sent"] >= final)
    t_end = tk[k_end]["t"]
    src = tk[: k_end + 1]
    diag = [ln for ln in r["c"] if ln.startswith("[DIAG]")]
    w_end = WAIT.search(diag[min(k_end, len(diag) - 1)])
    waitsh = {}
    if w_end:
        for k, v in re.findall(r"(\w+)=(\d+)%", w_end[1]):
            waitsh[k] = int(v)
    ws = [dict((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)%", m[1])) for m in (WAIT.search(ln) for ln in diag[: k_end + 1]) if m]
    out = {"T": T, "gp": nbytes * 8 / T / 1e6, "t_src": t_end, "T_tail": T - t_end, "sent": final,
           "r_src": final / t_end, "D_end": next((d for d in reversed(D[: k_end + 1]) if d is not None), None),
           "backlog_end": src[-1]["sent"] - src[-1]["ack"],
           "paused_src": stx.fmean(x["paused"] for x in src),
           "w_ack": stx.fmean(w.get("ack", 0) for w in ws) if ws else None,
           "w_paused": stx.fmean(w.get("paused", 0) for w in ws) if ws else None}
    for i in (0, 1):
        a = [x for x in src if "tx" in x["leg"].get(i, {})]
        out[f"r{i}"] = (a[-1]["leg"][i]["tx"] - a[0]["leg"][i]["tx"]) / (a[-1]["t"] - a[0]["t"]) if len(a) > 1 else None
    rx = [RETX.search(ln) for ln in diag[: k_end + 1]]
    rx = [int(m[1]) for m in rx if m]
    out["retx"] = rx[-1] if rx else None
    # The drain tail: resends placed per leg (fp/on: lost-on / resent-on counters), and leg 1's queue and echo RTT.
    fpon = [waits.FPON.search(ln) for ln in diag]
    def on_at(k):
        m = next((fpon[j] for j in range(min(k, len(diag) - 1), -1, -1) if fpon[j]), None)
        return {int(a): int(c) for a, b, c in re.findall(r"p(\d):(\d+)/(\d+)", m[1])} if m else {}
    o0, o1 = on_at(k_end), on_at(len(diag) - 1)
    tail_on = {i: o1.get(i, 0) - o0.get(i, 0) for i in (0, 1)}
    out["tail_rs"] = sum(tail_on.values())
    out["tail_rs1"] = tail_on[1] / out["tail_rs"] if out["tail_rs"] else None
    tl = [x for x in tk[k_end:] if "E" in x["leg"].get(1, {})]
    out["tail_E1"] = stx.fmean(x["leg"][1]["E"] for x in tl) if tl else None
    out["tail_B1"] = stx.fmean(x["leg"][1].get("B", 0) for x in tl) if tl else None
    out["tail_B0"] = stx.fmean(x["leg"].get(0, {}).get("B", 0) for x in tl) if tl else None
    out["D_src"] = o["D_src"]
    out["open"] = o["succ_open"]
    out["drain"] = out["tail_rs"] / out["T_tail"]
    # What ended each emission burst over the source phase (emit_burst.rs: cap = the burst bound, store = the
    # store cap), and quinn's datagram-queue full count (dgq_x full=): the sender-side limits, read at t_src.
    m = EBEND.search(diag[min(k_end, len(diag) - 1)])
    if m:
        c, st, tok, dr = map(int, m.groups())
        out["eb_store"] = st / max(1, c + st + tok + dr)
    out["dgq_full"] = sum(int(x) for x in DGQFULL.findall(diag[min(k_end, len(diag) - 1)]))
    eg = {int(a): int(b) for a, b in EGR.findall(" ".join(drv))}
    out["ovh"] = sum(eg.values()) / final if eg else None
    out["eg1"] = eg.get(1, 0) / sum(eg.values()) if eg else None
    return out


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else SRC
    rows = waits.load(src, "c8-100")
    res, gs = {}, {}
    for k, v in sorted(rows.items()):
        if "c" not in v:
            continue
        a = NAMES.get(k[0], k[0])
        key = (a, k[1], k[2])
        res[key] = waits.row_readout(v)
        gs[key] = goodput_split(v, res[key])
    arms = {}
    for k in res:
        arms.setdefault(k[0], []).append(k)
    print(f"=== {src} c8-100: rows " + " ".join(f"{a}={len(v)}" for a, v in arms.items()))

    # ---- Part 1: the section 6 prediction, clause by clause ----
    cols = ["D", "Q1", "W1", "E0", "E1", "B0", "B1", "pin_src", "sack_atcap", "succ_open", "room_rt", "kappa", "FW0", "FW1", "paused"]
    print("\nPART 1. per-row witnesses (waits.py readout; D, Q, W, E in ms; B, rW, room, open holes in datagrams)")
    print(f"{'row':<11}" + "".join(f"{c:>11}" for c in cols) + f"{'open-room':>11}")
    for k in sorted(res):
        o = res[k]
        print(f"{k[0] + '/s' + k[1] + 'r' + str(k[2]):<11}" + "".join(f"{waits.fmt(o.get(c)):>11}" for c in cols)
              + f"{waits.fmt(o['succ_open'] - o['room_rt']):>11}")
    for a in arms:
        print(f"{'med_' + a:<11}" + "".join(f"{waits.fmt(med([res[k].get(c) for k in arms[a]])):>11}" for c in cols)
              + f"{waits.fmt(med([res[k]['succ_open'] - res[k]['room_rt'] for k in arms[a]])):>11}")
    B = [res[k] for k in arms["B"]]
    R = [res[k] for k in arms["R4"]]
    mB, mR = med([o["D"] for o in B]), med([o["D"] for o in R])
    ratio = mR / mB
    above = sum(1 for o in R if o["D"] > max(x["D"] for x in B))
    print("\nSCORE69C1 (bbrrs-c8-delay.md section 6, as committed in 03f65602)")
    say = lambda name, ok, txt: print(f"  {'PASS' if ok else 'MISS'}  {name}: {txt}")
    say("ratio R4/B median 1.35-1.50", 1.35 <= ratio <= 1.50, f"{ratio:.3f} ({mR:.0f} / {mB:.0f} ms)")
    say("R4 rows 6.0-6.9 s", all(6000 <= o["D"] <= 6900 for o in R), f"{min(o['D'] for o in R):.0f}..{max(o['D'] for o in R):.0f} ms")
    say("B rows 3.8-5.3 s", all(3800 <= o["D"] <= 5300 for o in B), f"{min(o['D'] for o in B):.0f}..{max(o['D'] for o in B):.0f} ms")
    say(">= 11 of 12 R4 rows above all B rows", above >= 11, f"{above} of {len(R)}")
    allr = B + R
    n_ok = lambda f: sum(1 for o in allr if f(o))
    say("store pinned >= 0.7 (every B, R4 row)", n_ok(lambda o: o["pin_src"] >= 0.7) == len(allr),
        f"{n_ok(lambda o: o['pin_src'] >= 0.7)} of {len(allr)}; range {min(o['pin_src'] for o in allr):.3f}..{max(o['pin_src'] for o in allr):.3f}")
    say("SACK at cap >= 0.95", n_ok(lambda o: o["sack_atcap"] >= 0.95) == len(allr),
        f"{n_ok(lambda o: o['sack_atcap'] >= 0.95)} of {len(allr)}; range {min(o['sack_atcap'] for o in allr):.3f}..{max(o['sack_atcap'] for o in allr):.3f}")
    gap = [o["succ_open"] - o["room_rt"] for o in allr]
    say("[SUCC] open holes - room in 500-850", all(500 <= g <= 850 for g in gap),
        f"{sum(1 for g in gap if 500 <= g <= 850)} of {len(allr)}; range {min(gap):.0f}..{max(gap):.0f}")
    ks = [o["kappa"] for o in allr]
    say("kappa in 1.05-1.30", all(1.05 <= x <= 1.30 for x in ks), f"{sum(1 for x in ks if 1.05 <= x <= 1.30)} of {len(allr)}; range {min(ks):.3f}..{max(ks):.3f}")
    q1 = [o["Q1"] for o in R]
    w1 = [o["W1"] for o in R]
    say("R4 Q1 150-250 ms", all(150 <= x <= 250 for x in q1), f"range {min(q1):.0f}..{max(q1):.0f}")
    say("R4 W1 < 100 ms", all(x < 100 for x in w1), f"range {min(w1):.0f}..{max(w1):.0f}")
    mean = lambda os_, c: stx.fmean(o[c] for o in os_)
    dFW0, dB0 = mean(R, "FW0") - mean(B, "FW0"), mean(R, "B0") - mean(B, "B0")
    say("R4 leg-0 wire occupancy >= 500 below B's", dFW0 <= -500, f"dFW0 {dFW0:+.0f}")
    say("quinn leg-0 queue absorbs < 1/3 of it", dB0 < abs(dFW0) / 3, f"dB0 {dB0:+.0f} ({dB0 / abs(dFW0):+.2f} of the cut)")
    print("  falsifiers:")
    unpinned = [o for o in allr if o["pin_src"] < 0.5 and o["D"] < 1000]
    say("  no B/R4 row unpinned with D < 1 s", not unpinned, f"{len(unpinned)} rows")
    dk = med([o["kappa"] for o in R]) - med([o["kappa"] for o in B])
    say("  kappa arms within 0.1", abs(dk) <= 0.1, f"R4 - B median {dk:+.3f}")
    ds, dr = mean(R, "succ_open") - mean(B, "succ_open"), mean(R, "room_rt") - mean(B, "room_rt")
    print(f"        [SUCC] open-hole step R4 - B {ds:+.0f} against room step {dr:+.0f} (ratio {ds / dr:.2f})")
    say("  R4/B inside 1.2-1.7", 1.2 <= ratio <= 1.7, f"{ratio:.3f}")
    print(f"  accounting: D_rt ratio {mean(R, 'D_rt') / mean(B, 'D_rt'):.3f}, room ratio {mean(R, 'room_rt') / mean(B, 'room_rt'):.3f},"
          f" measured D_src ratio {mean(R, 'D_src') / mean(B, 'D_src'):.3f}")
    print(f"  per-leg (arm means, R4 - B): leg 0 wire {dFW0:+.0f} / queue {dB0:+.0f}; leg 1 wire {mean(R, 'FW1') - mean(B, 'FW1'):+.0f}"
          f" / queue {mean(R, 'B1') - mean(B, 'B1'):+.0f}; dF0 {mean(R, 'F0') - mean(B, 'F0'):+.0f}, dF1 {mean(R, 'F1') - mean(B, 'F1'):+.0f},"
          f" dC {mean(R, 'Csrc') - mean(B, 'Csrc'):+.0f}")

    # ---- Part 2: the goodput split ----
    gc = ["gp", "T", "t_src", "T_tail", "D_end", "backlog_end", "r_src", "paused_src", "w_paused", "w_ack", "r0", "r1", "retx", "ovh", "eg1", "tail_rs", "tail_rs1", "tail_B0", "tail_B1", "tail_E1", "D_src", "open", "drain", "eb_store", "dgq_full"]
    print("\nPART 2. goodput split T = T_src + T_tail (s; gp Mbit/s; r_src symbols/s; r0, r1 quinn tx datagrams/s; D_end ms)")
    print(f"{'row':<11}" + "".join(f"{c:>12}" for c in gc))
    for k in sorted(gs):
        g = gs[k]
        print(f"{k[0] + '/s' + k[1] + 'r' + str(k[2]):<11}" + "".join(f"{f3(g.get(c)):>12}" for c in gc))
    am = {a: {c: (stx.fmean(v) if (v := [gs[k][c] for k in arms[a] if gs[k][c] is not None]) else None) for c in gc} for a in arms}
    for a in arms:
        print(f"{'mean_' + a:<11}" + "".join(f"{f3(am[a][c]):>12}" for c in gc))
    # Across all rows: does the tail follow the source-phase in-order delay (the pinned-store hole backlog)?
    allk = [k for k in gs if k[0] in ("B", "R4")]
    for c in ("D_src", "backlog_end", "paused_src", "r_src"):
        print(f"CORR69C1 T_tail ~ {c} over the {len(allk)} B and R4 rows: r = {pearson([gs[k][c] for k in allk], [gs[k]['T_tail'] for k in allk]):+.3f}")
    for a in ("B", "R4"):
        ks = arms[a]
        print(f"CORR69C1 within {a}: T_tail ~ D_src r = {pearson([gs[k]['D_src'] for k in ks], [gs[k]['T_tail'] for k in ks]):+.3f}")
    for x, y in (("R4", "B"), ("Z", "B"), ("G", "B")):
        if x not in am or y not in am:
            continue
        mx, my = am[x], am[y]
        dT = mx["T"] - my["T"]
        print(f"\nGOODPUT69C1 {x}/{y}: median gp {med([gs[k]['gp'] for k in arms[x]]) / med([gs[k]['gp'] for k in arms[y]]):.4f},"
              f" mean T {mx['T']:.3f} vs {my['T']:.3f} s (dT {dT:+.3f} s, T ratio {mx['T'] / my['T']:.4f})")
        if abs(dT) > 1e-9:
            print(f"  dT = dT_src {mx['t_src'] - my['t_src']:+.3f} ({(mx['t_src'] - my['t_src']) / dT:+.0%})"
                  f" + dT_tail {mx['T_tail'] - my['T_tail']:+.3f} ({(mx['T_tail'] - my['T_tail']) / dT:+.0%})")
        print(f"  tail resends {mx['tail_rs']:.0f} vs {my['tail_rs']:.0f} (d {mx['tail_rs'] - my['tail_rs']:+.0f}); [SUCC] open holes {mx['open']:.0f} vs {my['open']:.0f}"
              f" (d {mx['open'] - my['open']:+.0f}); drain rate tail_rs/T_tail {mx['drain']:.0f} vs {my['drain']:.0f} /s;"
              f" d open / drain_B = {(mx['open'] - my['open']) / my['drain']:+.2f} s, d tail_rs / drain_B = {(mx['tail_rs'] - my['tail_rs']) / my['drain']:+.2f} s")
        print(f"  source rate {mx['r_src']:.0f} vs {my['r_src']:.0f} sym/s ({mx['r_src'] / my['r_src']:.4f}); paused {mx['paused_src']:.1f} vs {my['paused_src']:.1f} %;"
              f" D_src {mx['D_src']:.0f} vs {my['D_src']:.0f} ms; dT_tail / dD_src {(mx['T_tail'] - my['T_tail']) / (mx['D_src'] - my['D_src']) * 1e3:.2f};"
              f" D_end {mx['D_end']:.0f} vs {my['D_end']:.0f} ms; backlog/r at end {mx['backlog_end'] / mx['r_src']:.3f} vs {my['backlog_end'] / my['r_src']:.3f} s")


if __name__ == "__main__":
    main()
