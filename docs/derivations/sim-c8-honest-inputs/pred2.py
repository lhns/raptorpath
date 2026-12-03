"""Round-2 predictions from the round-1 rows (sim-c8-honest-inputs.md §4.5): placement's law evaluated per tick.

Usage: python -I pred2.py <round-1 rows dir> > pred2.out
For every LATE client tick of every round-1 row (hi.py's selection), placement's price (place.rs place_costs,
Bulk w_bw = 1, T = 0.15, ref = min_j s_j) is evaluated three ways on the logged inputs I_i, s_i, ŵ_i, ε_i:
  shipped  E_i = (I_i/W_i)·s_i + (½+ε_i)·ŵ_i   with W_i what the arm's term read (Copa's scw= on M/F, the oracle on MW/FW)
  excess   E_i = ((I_i − W_i)⁺/W_i)·s_i + (½+ε_i)·ŵ_i   with W_i the oracle 152.6 / 95.4
  noload   E_i = (½+ε_i)·ŵ_i   (the term dropped)
P(slow) = 1/(1 + exp((c_1 − c_0)/T)) per tick, averaged over LATE ticks; median over seeds per W.
'shipped' against the measured share is the calibration (the open-loop law's ratio pred/meas on its own arm).
'excess' on FW's ticks is the excess law's open-loop share at FW's state: the round-2 FWX prediction's anchor.
"""
import glob
import math
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hi  # noqa: E402

T, WBW = 0.15, 1.0
ORACLE = (152.6, 95.4)


def p_slow(L, W, form):
    ref = max(min(L[0]["s"], L[1]["s"]), 1.0)
    c = []
    for i in (0, 1):
        x = L[i]
        if form == "shipped":
            load = x["I"] / max(W[i], 1.0) * x["s"]
        elif form == "excess":
            load = max(x["I"] - W[i], 0.0) / W[i] * x["s"]
        else:
            load = 0.0
        c.append((load + (0.5 + x["eps"]) * x["w"]) / ref + WBW * x["eps"] / max(1e-9, 1 - x["eps"]))
    d = (c[1] - c[0]) / T
    return 1.0 / (1.0 + math.exp(min(d, 700.0)))


def ticks(path):
    client, out = False, []
    for line in open(path, errors="replace"):
        m = hi.DIAG.match(line)
        if not m:
            continue
        client = int(m.group(4)) > 100
        if not client or float(m.group(1)) < hi.LATE:
            continue
        legs = {}
        for i, infl, sout, pl, r, wr, wpl, scw in hi.LEG.findall(line):
            legs[int(i)] = dict(I=int(infl), eps=float(pl), s=float(r), w=(float(wpl) / 1e3 if wpl != "-" else float(wr)), scw=int(scw))
        if len(legs) == 2:
            out.append(legs)
    return out


def main():
    res = {}
    for f in sorted(glob.glob(os.path.join(sys.argv[1], "*-all.log"))):
        m = hi.NAME.search(os.path.basename(f))
        if not m or m.group(2) == "dyn":
            continue
        arm, w = m.group(1), int(m.group(2))
        if w == 2048:
            continue
        r = hi.row(f)
        if r is None:
            continue
        tk = ticks(f)
        oracle_arm = arm in ("MW", "FW")
        out = {"meas": r["share"]}
        for form in ("shipped", "excess", "noload"):
            vals = [p_slow(L, ORACLE if (oracle_arm or form == "excess") else (L[0]["scw"], L[1]["scw"]), form) for L in tk]
            out[form] = st.mean(vals)
        res.setdefault(arm, {}).setdefault(w, []).append(out)
    print("arm W | measured share | shipped law, open loop (ratio) | excess law on these ticks | term dropped")
    for arm in sorted(res):
        for w in sorted(res[arm]):
            v = res[arm][w]
            md = lambda k: st.median(x[k] for x in v)
            print(f"{arm} {w} | {md('meas'):.4f} | {md('shipped'):.4f} ({md('shipped') / md('meas'):.2f}) | {md('excess'):.4f} | {md('noload'):.4f}")


if __name__ == "__main__":
    main()
