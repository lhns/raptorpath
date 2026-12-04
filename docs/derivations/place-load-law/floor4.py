"""The toll's clamp on round-2 ticks: how often (w_i - w0_i)+ binds at 0, and the toll it would charge (place-load-law.md §4.3).

Usage: python -I floor4.py <scoring tree> > floor4.out
Per arm in {M, MW, FW, FWX, FWXT30} and W in {192, 256, 288, 320}, over LATE client ticks of the valid rows (score3.load):
  bind_i   share of ticks with w_i <= w0_i: the clamp binds, the term is 0. Two floor sets: the proposed loop
           tops 16.0 / 50.0 ms (fluid4.W0FLOOR) and the measured unloaded 15.4 / 43.8 ms
  q_i      median (w_i - w0_i)+ in ms;  toll_i  median q_i*lam_hat_i*q_i in ms, lam_hat_i = I_i/s_i from the tick
           (the count the arm ran: main's under-read on M/MW, the fixed one on FW/FWX)
w_i is the wire RTT placement read (wpl_us, 1 us resolution); s_i the echo SRTT (rtt=, 1 ms resolution).
"""
import contextlib
import io
import os
import statistics as st
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "sim-c8-honest-inputs"))
import decomp4  # noqa: E402
import fluid4  # noqa: E402
import score3  # noqa: E402


def main():
    d = sys.argv[1]
    with contextlib.redirect_stdout(io.StringIO()):
        raw, kinds, nodata, cells, cell_void = score3.load([d])
    for FL in (fluid4.W0FLOOR, (15.4, 43.8)):
        print(f"floors {FL[0]} / {FL[1]} ms")
        print("arm W | n | bind0 bind1 | q0 q1 ms | toll0 toll1 ms")
        for a in ("M", "MW", "FW", "FWX", "FWXT30"):
            for w in (192, 256, 288, 320):
                per = []
                for r in cells[(a, w)]["sh"]:
                    tt = decomp4.ticks(os.path.join(d, f"c8-100@def-{a}W{w}-s{r['seed']}-r1-a1-all.log"))
                    b, q, tl = [[], []], [[], []], [[], []]
                    for L in tt:
                        for i in (0, 1):
                            I, eps, s, wi, scw = L[i]
                            qq = max(wi - FL[i], 0.0)
                            b[i].append(wi <= FL[i])
                            q[i].append(qq)
                            tl[i].append(qq * (I / (max(s, 1.0) * 1e-3)) * qq * 1e-3)
                    if tt:
                        per.append([st.mean(b[0]), st.mean(b[1]), st.median(q[0]), st.median(q[1]),
                                    st.median(tl[0]), st.median(tl[1])])
                if per:
                    m = [st.median(p[k] for p in per) for k in range(6)]
                    print(f"{a} {w} | {len(per)} | {m[0]:.2f} {m[1]:.2f} | {m[2]:.2f} {m[3]:.2f} | {m[4]:.1f} {m[5]:.1f}")


if __name__ == "__main__":
    main()
