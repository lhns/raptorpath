"""Per-cell medians of the round-2 rows (the §7 scoring tree), as fluid-model inputs (place-load-law.md §3).

Usage: python -I cells4.py <scoring tree> > cells4.out
The tree is r2-extract.txz's rows/ with FW's W 256 rows of seeds 201-210 and 221-224 removed and
r7-extract.txz's rows/ added (sim-c8-honest-inputs.md §7). Voids exactly as score3.load (NO_DATA, late STALL,
the static-store witness); goodput fields also drop pre-LATE stalls.
Per arm and W (medians over valid rows): lam_i (first-source placements/s), S, s_i (echo SRTT, ms), w_i (the
wire RTT placement reads, ms), I_i (the count the load term reads), eps_i, gp/ctl against the pooled control
(score3's: M, MW, F, FW at W 2048), and the Little residual R = W - (lam_0*s_0 + lam_1*s_1).
"""
import os
import statistics as st
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim-c8-honest-inputs"))
import contextlib, io  # noqa: E401,E402
import score3  # noqa: E402


def main():
    d = sys.argv[1]
    with contextlib.redirect_stdout(io.StringIO()):
        raw, kinds, nodata, cells, cell_void = score3.load([d])
    pool = [r["gp"] for a in score3.POOL_ARMS for r in cells[(a, score3.CTL)]["gp"]]
    ctl = st.median(pool)
    print(f"pooled control {ctl:.2f} Mbit/s (n = {len(pool)})")
    print("arm W | n | lam0 lam1 | S | s0 s1 | w0 w1 | I0 I1 | eps0 eps1 | gp/ctl | R")
    for a in score3.ARMS:
        for w in score3.WS + (score3.CTL,):
            v = cells[(a, w)]["sh"]
            g = cells[(a, w)]["gp"]
            if not v:
                continue
            m = lambda k, i=None: st.median([(r[k][i] if i is not None else r[k]) for r in v])
            lam0, lam1, s0, s1 = m("lam", 0), m("lam", 1), m("s", 0), m("s", 1)
            R = st.median([w - (r["lam"][0] * r["s"][0] + r["lam"][1] * r["s"][1]) / 1e3 for r in v])
            gpc = st.median([r["gp"] for r in g]) / ctl if g else float("nan")
            print(f"{a} {w} | {len(v)} | {lam0:.0f} {lam1:.0f} | {m('share'):.4f} | {s0:.1f} {s1:.1f} | {m('w', 0):.1f} {m('w', 1):.1f} | "
                  f"{m('I', 0):.0f} {m('I', 1):.0f} | {m('eps', 0):.4f} {m('eps', 1):.4f} | {gpc:.3f} | {R:.1f}")


if __name__ == "__main__":
    main()
