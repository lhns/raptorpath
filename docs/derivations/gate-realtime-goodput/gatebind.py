#!/usr/bin/env python3
"""gate-realtime-goodput: the gate's predicate across the dial, and the rate law's clamps by phase (post hoc).

    python -I gatebind.py <stage-dir> <label> [cell] > <out>

Per row (client log, from diag-ld.tgz in memory), on every arm:
- emission: the engine's start-up line, `emission batching ACTIVE ... burst=N` or `out of scope` (per-symbol);
  `sender_policy.rs`: emit_batch_on = ... && !use_packing, use_packing = (hint == Realtime);
- turns per 0.25 s tick: median of the [HOFF] `n=` field (producer turns; gate rows and arms-off rows with DIAG);
- hand_bind (closed turns / turns), spare_bind (first sends staged while spare = 0), from the last [HOFF] line;
- B/beta at turn end: median of the [HOFF] `B=` first field (p50 of B sampled after each turn's staging) over `beta=`, t >= 2 s
  (on arms-off rows the counters run without the gate, so hand_bind and B/beta there are counterfactual);
- producer wait shares: medians of [DIAG] wait[paused, ack, flush], t >= 2 s;
- the rate law's clamps by phase ([SPAN] ticks): share with the anchor term at the 0.5 cap (`rlaw=a:<t>/cap`),
  share with rsat = 1.0 (R04's "no cap" sentinel while t_sym is unknown, fec_rate.rs r_sat), t < 2, 2-5, >= 5 s.
"""
import os
import re
import statistics
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TT = re.compile(r"^\[(DIAG|HOFF|SPAN)\] t=([0-9.]+)s")


def med(v):
    return statistics.median(v) if v else float("nan")


def f(pat, s, cast=float):
    m = re.search(pat, s)
    return cast(m.group(1)) if m else None


def row(text):
    r = {"emission": "?", "n": [], "Bb": [], "paused": [], "ack": [], "flush": [], "hb": None, "sb": None,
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
        elif k == "HOFF":
            hb, sb = f(r"hand_bind=([0-9.]+)", ln), f(r"spare_bind=([0-9.]+)", ln)
            if hb is not None:
                r["hb"], r["sb"] = hb, sb
            if t >= 2:
                n = f(r" n=(\d+) dgq", ln, int)
                if n is not None:
                    r["n"].append(n)
                b, be = f(r"\bB=(\d+)/", ln, int), f(r"beta=([0-9.]+)", ln)
                if b is not None and be:
                    r["Bb"].append(b / be)
        elif k == "DIAG" and t >= 2:
            for key in ("paused", "ack", "flush"):
                v = f(r"\b" + key + r"=(\d+)%", ln, int)  # \b: not the `nack=` share
                if v is not None:
                    r[key].append(v)
    return r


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
    print(f"GATEBIND {label} {cell}")
    for arm, rs in sorted(per.items()):
        em = sorted({r["emission"] for r in rs})
        hb = [r["hb"] for r in rs if r["hb"] is not None]
        sb = [r["sb"] for r in rs if r["sb"] is not None]
        line = (f"  {arm:<3} n={len(rs):>2} emission={','.join(em)} turns/tick {med([med(r['n']) for r in rs if r['n']]):7.0f}"
                f"  hand_bind {med(hb):.3f} [{min(hb, default=float('nan')):.3f}-{max(hb, default=float('nan')):.3f}]"
                f"  spare_bind {med(sb):.3f} [{min(sb, default=float('nan')):.3f}-{max(sb, default=float('nan')):.3f}]"
                f"  B/beta {med([med(r['Bb']) for r in rs if r['Bb']]):.3f}"
                f"  wait paused {med([med(r['paused']) for r in rs]):.0f}% ack {med([med(r['ack']) for r in rs]):.0f}% flush {med([med(r['flush']) for r in rs]):.0f}%")
        print(line)
        caps = []
        for ph, name in ((0, "<2s"), (1, "2-5s"), (2, ">=5s")):
            c = sum(r["cap"][ph][0] for r in rs), sum(r["cap"][ph][1] for r in rs)
            s = sum(r["sat1"][ph][0] for r in rs), sum(r["sat1"][ph][1] for r in rs)
            caps.append(f"{name}: at 0.5 cap {c[0]}/{c[1]}, rsat=1.0 {s[0]}/{s[1]}")
        print("      law clamps " + "; ".join(caps))


if __name__ == "__main__":
    main()
