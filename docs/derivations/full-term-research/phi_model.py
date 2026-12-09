"""Research 29: the debt rule's dead zone. Between two ACK debt resets the sender emits M source symbols; the debt they add, r*M, fires
floor(r*M) slots, and the ACK that follows cancels the rest (the carry is forfeited: the reduction r per acked symbol takes the debt to its
floor at 0). So r_sent / r = E[floor(r M)] / E[r M]. With M exponential of mean mu (ACK arrivals memoryless against the emissions):
E[floor(r M)] = sum_k P(M >= k / r) = 1 / (exp(1 / (r mu)) - 1).  mu = x_src * t_ack (emissions per ACK interval), fitted per cell.
Reads (given, r_sent) per capped arm from the [DEBT] gauge of the section 28 (Auto) and 26/24 (Realtime) rows.
usage: python -I phi_model.py <section 28 dump> <section 26 dump>"""
import glob, math, os, re, statistics as st, sys

def debt(p):
    last = None
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            last = {k: float(m.group(1)) for k in ("added", "emissions", "fired") for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m}
    return last

def ratio(r, mu):
    x = 1.0 / (r * mu)
    return (1.0 / math.expm1(x)) / (r * mu) if x < 700 else 0.0

cells = {}
for d in sys.argv[1:]:
    for p in glob.glob(os.path.join(d, "*.log")):
        b = os.path.basename(p)
        m = re.match(r"(au|rt)_b(\d+)_(\w+)-(\d+)\.log$", b)
        if not m:
            continue
        g = debt(p)
        if g and g["emissions"] > 0 and g["added"] > 0 and m.group(3) != "N":      # N rows run without the cancellation
            cells.setdefault((m.group(1), int(m.group(2))), []).append((g["added"] / g["emissions"], g["fired"] / g["added"], m.group(3)))
for key, pts in sorted(cells.items()):
    pts = [x for x in pts if x[0] > 0.003]
    best = min(((sum((ratio(r, mu) - s) ** 2 for r, s, _ in pts), mu) for mu in range(2, 400)), key=lambda t: t[0])
    mu = best[1]
    print(f"{key[0]} run={key[1]}: n={len(pts)} fitted mu = {mu} emissions per ACK interval, rms {math.sqrt(best[0] / len(pts)):.3f}")
    for r, s, arm in sorted(pts):
        print(f"   {arm:6s} given {r:.4f} sent/given {s:.3f} model {ratio(r, mu):.3f}")
