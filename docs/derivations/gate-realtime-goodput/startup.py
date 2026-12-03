#!/usr/bin/env python3
"""gate-realtime-goodput: the goodput deficit as time, the repair clamp, and what holds the sender (post hoc).

    python -I startup.py <stage-dir> <ref-arm> <arm,arm,...> [leadin] > <out>

Per row, from the client log ([DIAG] 0.25 s ticks, [SPAN] 0.5 s ticks):
- src2, src5: cumulative source symbols sent at t = 2 s and 5 s (last tick at or before);
- ss: source symbols per second from 5 s to min(11 s, last tick) (steady state; not read with `leadin`);
- copa<0.25 by phase: share of [DIAG] ticks where main's repair clamp, the scheduler's Copa spare
  (cwnd - infl) / infl (`scheduler/path.rs` spare_capacity, the DIAG `cwnd=` and `infl=` fields), is below 0.25,
  about the law's steady r at this cell; on gate rows the clamp is NOT applied (emit_source.rs reads
  hg.spare_all() instead), so there it is the counterfactual;
- cap-tick cod/src: emitted cod/src over the [DIAG] interval that contains each [SPAN] tick whose anchor
  term reads `/cap` (the law at its max-overhead cap, the same r on every arm), t < 5 s;
- wait shares: the [DIAG] wait[] shares (ack, flush, tun, paused), medians over t >= 2 s (t < 5 s with `leadin`).
Arms are grouped by their first letter when the row label carries a cell suffix (68t/68u: BW1 -> B); with
`leadin` only the W cells are read.
Two-sided rank-sum p by permutation (20 000 draws, seed 1), each arm against <ref-arm>.
"""
import math
import os
import random
import re
import statistics
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TT = re.compile(r"^\[(DIAG|SPAN)\] t=([0-9.]+)s")
CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
CW = re.compile(r"\bcwnd=(\d+) infl=(\d+)")
WAIT = re.compile(r"wait\[tun=(\d+)% paused=(\d+)% .*?flush=(\d+)% ack=(\d+)%")
RLAW = re.compile(r"rlaw=a:([a-z]+)/([a-z]+)")


def med(v):
    return statistics.median(v) if v else float("nan")


def logs(d):
    tgz = os.path.join(d, "diag-ld.tgz")
    if os.path.exists(tgz):
        with tarfile.open(tgz) as tf:
            for m in sorted(tf.getmembers(), key=lambda m: m.name):
                if m.name.endswith("-c.log"):
                    yield os.path.basename(m.name), tf.extractfile(m).read().decode("utf-8", "replace")
    else:
        dd = os.path.join(d, "diag-ld")
        for b in sorted(os.listdir(dd)):
            if b.endswith("-c.log"):
                with open(os.path.join(dd, b), encoding="utf-8", errors="replace") as f:
                    yield b, f.read()


def at(cum, t):
    v = [c for c in cum if c[0] <= t + 1e-9]
    return v[-1] if v else (0.0, 0, 0)


def row(text, leadin):
    cum, copa, cap_ticks, waits = [(0.0, 0, 0)], {0: [], 1: [], 2: []}, [], []
    for ln in text.splitlines():
        ln = ANSI.sub("", ln)
        m = TT.match(ln)
        if not m:
            continue
        k, t = m.group(1), float(m.group(2))
        if k == "DIAG":
            c = CUM.search(ln)
            if c:
                cum.append((t, int(c.group(1)), int(c.group(2))))
            w = CW.search(ln)
            if w and int(w.group(2)) > 0:
                ph = 0 if t < 2 else (1 if t < 5 else 2)
                copa[ph].append((int(w.group(1)) - int(w.group(2))) / int(w.group(2)) < 0.25)
            x = WAIT.search(ln)
            if x and t >= 2 and (not leadin or t < 5):
                waits.append(tuple(int(g) for g in x.groups()))
        else:
            r = RLAW.search(ln)
            if r and r.group(2) == "cap" and t < 5:
                cap_ticks.append(t)
    out = {"src2": at(cum, 2.0)[1], "src5": at(cum, 5.0)[1]}
    s, c = 0, 0
    for t in cap_ticks:
        nxt = next((i for i, x in enumerate(cum) if x[0] >= t), None)
        if nxt:
            s += cum[nxt][1] - cum[nxt - 1][1]
            c += cum[nxt][2] - cum[nxt - 1][2]
    out["cap_n"], out["cap_src"], out["cap_cod"] = len(cap_ticks), s, c
    for ph in range(3):
        out[f"copa{ph}"] = (sum(copa[ph]) / len(copa[ph])) if copa[ph] else float("nan")
    if not leadin:
        a, b = at(cum, 5.0), at(cum, min(11.0, cum[-1][0]))
        out["ss"] = (b[1] - a[1]) / (b[0] - a[0]) if b[0] > a[0] else float("nan")
    for i, name in enumerate(("w_tun", "w_paused", "w_flush", "w_ack")):
        out[name] = med([w[i] for w in waits])
    return out


def ranksum_p(a, b, n=20000, seed=1):
    a = [x for x in a if not math.isnan(x)]
    b = [x for x in b if not math.isnan(x)]
    if not a or not b:
        return float("nan")
    pool = a + b
    ranks = {}
    srt = sorted(pool)
    for i, v in enumerate(srt):
        ranks.setdefault(v, []).append(i + 1)
    rk = {v: sum(r) / len(r) for v, r in ranks.items()}
    ra = [rk[v] for v in pool]
    obs = sum(ra[:len(a)])
    mu = len(a) * (len(pool) + 1) / 2
    rng = random.Random(seed)
    hit = 0
    for _ in range(n):
        rng.shuffle(ra)
        if abs(sum(ra[:len(a)]) - mu) >= abs(obs - mu) - 1e-9:
            hit += 1
    return (hit + 1) / (n + 1)


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    d, ref, arms = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    leadin = "leadin" in sys.argv[4:]
    per = {}
    for b, text in logs(d):
        lab = b.split("@def-")[1].split("-s")[0]
        if leadin and lab[1:2] != "W":
            continue  # 68t/68u: only the bursty W cells carry the saturating Realtime lead-in
        arm = lab if lab in arms else lab[0]
        if arm not in arms:
            continue
        per.setdefault(arm, []).append((b.split("@def-")[1][:-6], row(text, leadin)))
    keys = ["src2", "src5"] + ([] if leadin else ["ss"]) + ["copa0", "copa1"] + ([] if leadin else ["copa2"]) + \
        ["w_ack", "w_flush", "w_tun", "w_paused"]
    print(f"STARTUP {d} ref={ref} arms={','.join(arms)}{' (lead-in: t < 5 s only)' if leadin else ''}")
    for a in arms:
        rs = per.get(a, [])
        print(f"\nARM {a} n={len(rs)}")
        print("  " + f"{'row':<14}" + "".join(f"{k:>10}" for k in keys) + f"{'cap_n':>7}{'cap cod/src':>12}")
        for lab, r in rs:
            cs = r["cap_cod"] / r["cap_src"] if r["cap_src"] else float("nan")
            print("  " + f"{lab:<14}" + "".join(f"{r[k]:>10.3f}" if isinstance(r[k], float) else f"{r[k]:>10}" for k in keys) +
                  f"{r['cap_n']:>7}{cs:>12.3f}")
        tot_s = sum(r["cap_src"] for _, r in rs)
        tot_c = sum(r["cap_cod"] for _, r in rs)
        print(f"  medians: " + "  ".join(f"{k} {med([r[k] for _, r in rs]):.3f}" for k in keys) +
              f"  cap-tick cod/src pooled {tot_c / tot_s if tot_s else float('nan'):.3f} over {sum(r['cap_n'] for _, r in rs)} ticks")
    print(f"\nAGAINST {ref} (median ratio; two-sided rank-sum p, permutation)")
    for a in arms:
        if a == ref or a not in per or ref not in per:
            continue
        line = []
        for k in ("src2", "src5") + (() if leadin else ("ss",)):
            va, vr = [r[k] for _, r in per[a]], [r[k] for _, r in per[ref]]
            line.append(f"{k} {med(va) / med(vr):.4f} (diff {med(va) - med(vr):+.0f}, p {ranksum_p(va, vr):.4f})")
        print(f"  {a}/{ref}: " + "; ".join(line))


if __name__ == "__main__":
    main()
