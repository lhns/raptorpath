"""Frame-only window: from the first [DIAG] tick after the post-lead-in idle gap to the end of sending.
usage: python -I simframes.py <dump dir> <cell-seed>..."""
import re, sys, statistics as st
for n in sys.argv[2:]:
    L = open(f"{sys.argv[1]}/{n}.log", encoding="utf-8").read().splitlines()
    prev, data, diag, hoff = 0, True, [], []
    for l in L:
        if l.startswith("[DIAG]"):
            m = re.search(r"t=([0-9.]+)s.* cum=(\d+)/(\d+)", l); s = int(m.group(2))
            data = s >= prev
            if data:
                prev = s; diag.append((float(m.group(1)), s, int(m.group(3))))
        elif l.startswith("[HOFF]") and data:
            p = l[l.find(" p0["):]
            g = lambda k: float(re.search(" " + k + r"=([-0-9.]+)", p).group(1))
            hoff.append((float(re.match(r"\[HOFF\] t=([0-9.]+)", l).group(1)), g("hand_bind"), g("spare_bind"), g("beta")))
    gap = [i for i in range(1, len(diag)) if diag[i][0] > 3 and diag[i][1] == diag[i - 1][1]]
    i0 = gap[-1] if gap else 0  # last idle tick before frames
    # first idle tick that ends the frame phase (none expected before the end)
    end = max(d[0] for a, d in zip(diag, diag[1:]) if d[1] > a[1])
    f0 = diag[i0]; f1 = [d for d in diag if d[0] == end][0]
    h = [x for x in hoff if f0[0] < x[0] <= end]
    md = lambda v: st.median(v)
    k = int(re.search(r"frames(\d+)", n).group(1))
    rate = (f1[1] - f0[1]) / ((end - f0[0]) / 0.25)
    print(f"{n}: frames {f0[0]:.2f}-{end:.2f}s ticks {len(h)} src/tick {rate:.0f} = {rate / (7.58 * k):.2f} x 7.58k cod/src {(f1[2]-f0[2])/(f1[1]-f0[1]):.3f} beta p50 {md([x[3] for x in h]):.1f} "
          f"hand_bind>0 {sum(x[1] > 0 for x in h)/len(h):.2f} spare_bind {md([x[2] for x in h]):.3f}")
