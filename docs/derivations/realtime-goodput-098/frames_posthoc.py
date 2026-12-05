"""Post hoc frame-phase reading (realtime-goodput-098.md section 6): the registered frame-only window
(simframes.py's idle-gap rule) finds no gap on the candidate, whose lead-in drains faster. Here the frame
phase is every data-sender tick after the cumulative source passes the lead-in (70 000 chunks + 2 000),
to the last growth tick. usage: python -I frames_posthoc.py <out dir>..."""
import glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read as R
for d in sys.argv[1:]:
    for p in sorted(glob.glob(os.path.join(d, "dump", "f*.log"))):
        diag, hoff, _ = R.parse(p)
        k = int(os.path.basename(p)[1:4])
        end = max(b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1])
        a = next(x for x in diag if x[1] >= 72_000)
        last = R.at(diag, end)
        h = [x for x in hoff if a[0] < x[0] <= end]
        rate = (last[1] - a[1]) / ((end - a[0]) / 0.25) / (7.58 * k)
        print(f"FRAMES {os.path.basename(d)} {os.path.basename(p)[:-4]} from={a[0]:.2f}s to={end:.2f}s src/tick/7.58k={rate:.2f} "
              f"cod/src={(last[2]-a[2])/(last[1]-a[1]):.4f} spare_bind={R.med([x[2] for x in h]):.3f} inorder_ms={R.inorder_ms(diag, a[0], end):.1f}")
