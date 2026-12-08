"""Post-hoc reads of the T-send screen's dumps (rate-startup-tsend.md §7.2; written after the rows).

python -I posthoc.py <dump dir>   (the screen's RTS_DUMP logs, <cell>-t<0|1>-<seed>.log)
Data sender only (the §9.1 reader of gate-realtime-goodput: a [DIAG] whose source total is below the
running maximum is the receiver's, and so are the lines after it).
"""
import os, re, statistics, sys

d = sys.argv[1]
sys.stdout.reconfigure(encoding="utf-8")


def spans(path):
    data, prev, out = True, 0.0, []
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln.startswith("[DIAG] "):
            m = re.search(r" cum=(\d+)/", ln)
            if m:
                v = float(m.group(1))
                data = v >= prev
                prev = max(prev, v) if data else prev
        elif ln.startswith("[SPAN] ") and data:
            g = lambda k: (re.search(k, ln) or [None, None])[1]
            t = float(g(r" t=([\d.]+)s"))
            ab = g(r" rlaw=a:([^,]+),")
            out.append({
                "t": t, "rr": float(g(r" rr=([\d.]+)")), "rsat": float(g(r" rsat=([\d.]+)")),
                "wsize": int(g(r" wsize=(\d+)")), "a": ab or "", "x": g(r" tsend=x(\d+)"),
            })
    return out


runs = sorted(f for f in os.listdir(d) if f.endswith(".log"))
print("# post hoc: [SPAN] ticks are 0.5 s apart; window [0.5, 3.5) holds 6 ticks")
print("| run | ticks [0.5,3.5) | a-bound sat / cap / free | median rr | median rsat | wsize median |")
print("|---|---|---|---|---|---|")
for f in runs:
    s = [x for x in spans(os.path.join(d, f)) if 0.5 - 1e-9 <= x["t"] < 3.5 - 1e-9]
    if not s:
        continue
    b = [x["a"].split("/")[1] if "/" in x["a"] else "" for x in s]
    print(f"| {f[:-4]} | {len(s)} | {b.count('sat')}/{b.count('cap')}/{b.count('free')} | "
          f"{statistics.median(x['rr'] for x in s):.3f} | {statistics.median(x['rsat'] for x in s):.3f} | "
          f"{statistics.median(x['wsize'] for x in s)} |")
print()
print("## switch on: ticks at t >= 0.5 s with the anchor term at `cap` or rsat = 1.0")
for f in runs:
    if "-t1-" not in f:
        continue
    for x in spans(os.path.join(d, f)):
        if x["t"] >= 0.5 - 1e-9 and (x["a"].endswith("/cap") or x["rsat"] >= 1.0):
            print(f"- {f[:-4]} t={x['t']:.1f} wsize={x['wsize']} rsat={x['rsat']:.4f} rr={x['rr']:.3f} rlaw a={x['a']} x={x['x']}")
print()
print("## degeneracy check: rsat at matched wsize, t in [4, 6] s, off (EWMA t_sym) against on (T-send t_sym)")
for cell in ("rt_g", "rt_ng", "au_ng", "rt_main"):
    for seed in (42, 7, 1):
        o = [x for x in spans(os.path.join(d, f"{cell}-t0-{seed}.log")) if 4 <= x["t"] <= 6]
        n = [x for x in spans(os.path.join(d, f"{cell}-t1-{seed}.log")) if 4 <= x["t"] <= 6]
        pairs = [(a["rsat"], b["rsat"], a["wsize"]) for a in o for b in n if a["t"] == b["t"] and a["wsize"] == b["wsize"]]
        diff = max((abs(a - b) for a, b, _ in pairs), default=float("nan"))
        print(f"- {cell}/{seed}: {len(pairs)} matched ticks, max |rsat_off − rsat_on| = {diff:.4f}; "
              + ", ".join(f"W{w}:{a:.3f}/{b:.3f}" for a, b, w in pairs[:5]))
