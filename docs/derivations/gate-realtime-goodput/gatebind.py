#!/usr/bin/env python3
"""gate-realtime-goodput: the gate's predicate across the dial, and the rate law's clamps by phase (post hoc).

    python -I gatebind.py <stage-dir> <label> [cell] > <out>

Per row (client log, from diag-ld.tgz in memory), on every arm:
- emission: the engine's start-up line, `emission batching ACTIVE ... burst=N` or `out of scope` (per-symbol);
  `sender_policy.rs`: emit_batch_on = ... && !use_packing, use_packing = (hint == Realtime) (ledger S09);
- turns per 0.25 s tick: median of the [HOFF] `n=` field (producer turns), t >= 2 s;
- hand_bind (closed turns / turns) and spare_bind (first sends staged while spare = 0): per-tick values (the
  counters reset at each [HOFF] report, hoff_gate.rs), median over ticks t >= 2 s; spare_bind also for t < 2 s;
- B/beta: median of the [HOFF] `B=` first field (p50 of the tick's B samples) over `beta=`, t >= 2 s;
- L: median of the [HOFF] `L=` field (the gate's hand-off latency), t >= 2 s;
  (on arms-off rows the counters run without the gate: hand_bind, spare_bind and B/beta there are counterfactual);
- win: median of the [DIAG] sender window `win=` (cap 2048), t >= 2 s; full: the last [DIAG] dgq0 `full=`;
- plu: min and max of the [DIAG] `plu=` (the BOCD upper loss quantile, ledger E07) over t < 3 s;
- the rate law's clamps by phase ([SPAN] ticks): share with the anchor term at the 0.5 cap (`rlaw=a:<t>/cap`),
  share with rsat = 1.0 (R04's "no cap" sentinel while t_sym is unknown, fec_rate.rs r_sat), t < 2, 2-5, >= 5 s,
  and the time of the last [SPAN] tick with rsat = 1.0 before t = 6 s;
- from ld.log: rows whose driver output reads `F2 undeliv=0 unframable=0`.
"""
import os
import re
import statistics
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TT = re.compile(r"^\[(DIAG|HOFF|SPAN)\] t=([0-9.]+)s")


def med(v):
    v = [x for x in v if x is not None and x == x]
    return statistics.median(v) if v else float("nan")


def f(pat, s, cast=float):
    m = re.search(pat, s)
    return cast(m.group(1)) if m else None


def row(text):
    r = {"emission": "?", "n": [], "Bb": [], "L": [], "hb": [], "sb": [], "sb0": [], "win": [], "plu": [],
         "full": None, "rsat1_last": None,
         "cap": {0: [0, 0], 1: [0, 0], 2: [0, 0]}, "sat1": {0: [0, 0], 1: [0, 0], 2: [0, 0]}}
    for ln in text.splitlines():
        ln = ANSI.sub("", ln)
        if "emission batching" in ln:
            r["emission"] = ("burst=" + ln.rsplit("burst=", 1)[1].strip()) if "ACTIVE" in ln else "per-symbol"
            continue
        m = TT.match(ln)
        if not m:
            continue
        k, t = m.group(1), float(m.group(2))
        ph = 0 if t < 2 else (1 if t < 5 else 2)
        if k == "SPAN":
            law = re.search(r"rlaw=a:[a-z]+/([a-z]+)", ln)
            rs = f(r"rsat=([0-9.]+)", ln)
            if law:
                r["cap"][ph][0] += law.group(1) == "cap"
                r["cap"][ph][1] += 1
            if rs is not None:
                r["sat1"][ph][0] += rs >= 0.9999
                r["sat1"][ph][1] += 1
                if rs >= 0.9999 and t < 6:
                    r["rsat1_last"] = t
        elif k == "HOFF":
            hb, sb = f(r"hand_bind=([0-9.]+)", ln), f(r"spare_bind=([0-9.]+)", ln)
            if t < 2:
                r["sb0"].append(sb)
                continue
            r["hb"].append(hb)
            r["sb"].append(sb)
            n = f(r" n=(\d+) dgq", ln, int)
            if n is not None:
                r["n"].append(n)
            b, be = f(r"\bB=(\d+)/", ln, int), f(r"beta=([0-9.]+)", ln)
            if b is not None and be:
                r["Bb"].append(b / be)
            r["L"].append(f(r"\bL=([0-9.]+)ms", ln))
        elif k == "DIAG":
            full = f(r"dgq0\[hand=\d+ tx=\d+ full=(\d+)", ln, int)
            if full is not None:
                r["full"] = full
            if t < 3:
                p = f(r"\bplu=([0-9.]+)", ln)
                if p is not None:
                    r["plu"].append(p)
            if t >= 2:
                r["win"].append(f(r"\bwin=(\d+)/", ln, int))
    return r


def rng(v):
    v = [x for x in v if x is not None and x == x]
    return f"[{min(v):.3f}-{max(v):.3f}]" if v else "[-]"


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    d, label = sys.argv[1], sys.argv[2]
    cell = sys.argv[3] if len(sys.argv) > 3 else "c2-100"
    per = {}
    with tarfile.open(os.path.join(d, "diag-ld.tgz")) as tf:
        for m in sorted(tf.getmembers(), key=lambda m: m.name):
            b = os.path.basename(m.name)
            if not b.endswith("-c.log") or not b.startswith(cell + "@"):
                continue
            arm = b.split("@def-")[1].split("-s")[0]
            per.setdefault(arm, []).append(row(tf.extractfile(m).read().decode("utf-8", "replace")))
    with open(os.path.join(d, "ld.log"), encoding="utf-8", errors="replace") as fh:
        f2 = sum(1 for ln in fh if "F2 undeliv=0 unframable=0" in ln)
    print(f"GATEBIND {label} {cell}  (ld.log: {f2} driver lines read F2 undeliv=0 unframable=0)")
    for arm, rs in sorted(per.items()):
        em = sorted({r["emission"] for r in rs})
        hb = [med(r["hb"]) for r in rs]
        sb = [med(r["sb"]) for r in rs]
        sb0 = [med(r["sb0"]) for r in rs]
        print(f"  {arm:<3} n={len(rs):>2} emission={','.join(em)} turns/tick {med([med(r['n']) for r in rs]):7.0f}"
              f"  hand_bind {med(hb):.3f} {rng(hb)}  spare_bind {med(sb):.3f} {rng(sb)} (t<2s {med(sb0):.3f} {rng(sb0)})"
              f"  B/beta {med([med(r['Bb']) for r in rs]):.3f}  L {med([med(r['L']) for r in rs]):.2f} ms {rng([med(r['L']) for r in rs])}")
        print(f"      win {med([med(r['win']) for r in rs]):.0f}  dgq full (last) max {max((r['full'] or 0) for r in rs)}"
              f"  plu t<3s min {med([min(r['plu']) for r in rs if r['plu']]):.4f} max {med([max(r['plu']) for r in rs if r['plu']]):.4f}"
              f" (row maxima {rng([max(r['plu']) for r in rs if r['plu']])})"
              f"  last rsat=1.0 tick {med([r['rsat1_last'] for r in rs]):.1f} s {rng([r['rsat1_last'] for r in rs])}")
        caps = []
        for ph, name in ((0, "<2s"), (1, "2-5s"), (2, ">=5s")):
            c = sum(r["cap"][ph][0] for r in rs), sum(r["cap"][ph][1] for r in rs)
            s = sum(r["sat1"][ph][0] for r in rs), sum(r["sat1"][ph][1] for r in rs)
            caps.append(f"{name}: at 0.5 cap {c[0]}/{c[1]}, rsat=1.0 {s[0]}/{s[1]}")
        print("      law clamps " + "; ".join(caps))


if __name__ == "__main__":
    main()
