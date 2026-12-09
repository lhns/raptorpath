"""Research 20: the priced-rate sim screen, scored as registered.

usage: python -I price_screen.py <dump dir> <docs/derivations/realtime-goodput-098 dir>
<dump dir> holds one log per (cell, arm, seed): names carry the hint tag (rt | au | d5 | bu), the run (b2 | b8),
the arm (M | P) and the seed, e.g. rt_b2_M-42.log or rt_b2-P-42.log.

Per log, over the sending phase (t >= 2 s to the last tick the source total grew):
  r      coded share = d(cod) / d(src) from [DIAG] cum=
  x_src  source symbols per second (the goodput ratio P / M is x_src(P) / x_src(M): same symbol size)
  io     in-order delay (read.inorder_ms over the window)
  W, srtt, r_law   medians of [SPAN] a_star, [DIAG] rtt=, [SPAN] rr= (the law's rate, read before the latch)
Prediction per (cell, seed), from M only: r_pred = min(r_law, r_U(delta)), r_U the Gibbs mean at tau = 0.005 (amendment 3), with F exact GE (eps 0.0253, mean run =
the cell's), d_inf = M's in-order delay (the model's floor; the prediction is r, which d_inf moves only through the
log scale), s = 0, D = 1.05 (Realtime, 512 B) or 1.02 (Auto, Bulk, 1200 B); G ratio = (1 + D r_M) / (1 + D r_P).
Lines S1-S5 as registered (section 20); S6 is the unit tests (read from the build log, not here)."""
import glob, math, os, re, statistics as st, sys
import numpy as np
sys.path.insert(0, sys.argv[2])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read as R
from price_hull import ge_tail_table, F_ge, hole_delay

EPS = 0.0253
TAU = 0.005
DELTA = {"rt": 50.0, "au": 0.5, "d5": 5.0, "bu": float(os.environ.get("BULK_DELTA", "0.005"))}
D_OF = {"rt": 1.05, "au": 1.02, "d5": 1.02, "bu": 1.02}
NAME = re.compile(r"(rt|au|d5|bu)_b(\d+)\D*?([MP])\D*?(\d+)\.log$")


def read_log(p):
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    ast, rr, rtt = [], [], []
    for ln in open(p, encoding="utf-8", errors="replace"):
        m = R.T_RE.search(ln)
        if not m:
            continue
        t = float(m.group(1))
        if not 2.0 <= t <= end:
            continue
        if ln.startswith("[SPAN]"):
            x = re.search(r" a_star=Some\((\d+)\)", ln); y = re.search(r" rr=([0-9.]+)", ln)
            if x: ast.append(int(x.group(1)))
            if y: rr.append(float(y.group(1)))
        elif ln.startswith("[DIAG]"):
            x = re.search(r" rtt=([0-9.]+)ms", ln)
            if x: rtt.append(float(x.group(1)))
    dsrc = b[1] - a[1]
    return {"r": (b[2] - a[2]) / dsrc if dsrc > 0 else float("nan"), "x_src": dsrc / max(1e-9, end - 2.0),
            "io": R.inorder_ms(diag, 2.0, end), "W": R.med(ast), "srtt": R.med(rtt), "r_law": R.med(rr), "end": end}


def predict(m, tag, run):
    W = int(round(m["W"])); D = D_OF[tag]; delta = DELTA[tag]
    inp = {"d_inf": m["io"], "W": W, "srtt": m["srtt"], "x_src": m["x_src"]}
    t = ge_tail_table(W, EPS, run, 0.6)
    rs = np.arange(0, 0.6 + 1e-12, 0.0005)
    h = np.array([-math.log(hole_delay(F_ge(r, W, t), inp, EPS)) for r in rs])
    U = -np.log1p(D * rs) + delta * h      # research 21: the Gibbs mean, tau = 0.005 (paper 4.4), not the majorant argmax
    w = np.exp((U - U.max()) / TAU)
    r_u = float((w * rs).sum() / w.sum())
    return min(m["r_law"], r_u), r_u


def main():
    logs = {}
    for p in glob.glob(os.path.join(sys.argv[1], "**", "*.log"), recursive=True):
        n = NAME.search(os.path.basename(p))
        if n:
            logs[(n.group(1), int(n.group(2)), n.group(4), n.group(3))] = read_log(p)
    verdict = {}
    for (tag, run, seed, arm) in sorted(logs):
        if arm != "M" or (tag, run, seed, "P") not in logs:
            continue
        m, pp = logs[(tag, run, seed, "M")], logs[(tag, run, seed, "P")]
        r_pred, r_u = predict(m, tag, run)
        D = D_OF[tag]
        g_ratio = pp["x_src"] / m["x_src"]; g_pred = (1 + D * m["r"]) / (1 + D * pp["r"])
        if tag == "rt" and run >= 8:
            line, ok = "S1", abs(pp["r"] - m["r"]) <= 0.02 and abs(g_ratio - 1) <= 0.02
        elif tag == "rt":
            line, ok = "S2", abs(pp["r"] - r_pred) <= 0.02 and abs(g_ratio / g_pred - 1) <= 0.03
        elif tag in ("au", "d5"):
            line, ok = ("S3" if tag == "au" else "S4"), abs(pp["r"] - r_pred) <= 0.02 and abs(g_ratio / g_pred - 1) <= 0.03
        else:
            line, ok = "S5", abs(pp["r"] - m["r"]) <= 1e-4
        verdict.setdefault((line, tag, run), []).append(ok)
        print(f"PRROW {line} {tag}_b{run} seed={seed} M: r={m['r']:.4f} r_law={m['r_law']:.4f} x_src={m['x_src']:.0f} io={m['io']:.1f}ms W={m['W']} srtt={m['srtt']}"
              f" | pred r={r_pred:.4f} (r_U {r_u:.4f}) G P/M={g_pred:.4f} | P: r={pp['r']:.4f} G P/M={g_ratio:.4f} io={pp['io']:.1f}ms ({pp['io'] - m['io']:+.1f}) | {'ok' if ok else 'MISS'}")
    for (line, tag, run), oks in sorted(verdict.items()):
        print(f"PRLINE {line} {tag}_b{run} {sum(oks)}/{len(oks)} {'HOLDS' if sum(oks) >= 2 else 'FAILS'}")


if __name__ == "__main__":
    main()
