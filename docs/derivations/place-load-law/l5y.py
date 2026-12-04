# Review check (Fable, second pass on 8314a2e8), committed as run.
"""Reviewer: loop5.run unchanged; excess xk under hand-off batches and under an error in the oracle window."""
import sys
sys.path.insert(0, sys.argv[1]); import loop5 as L
ctl = L.run("excess", 2048)["gp"]
def row(name, r): print(f"{name:44s} | gp/ctl {r['gp']/ctl:.3f} | P sd {r['Ssd']:.3f} | fast link q {r['lq0']:.1f} pacer q {r['pq0']:.1f} | slow q {r['q1']:.1f}", flush=True)
print("(a) hand-off batches (loop5's own batch option; the doc ran excess xk at batch 1 only)")
for batch in (1, 26, 64):
    for k in (1.0, 4.0, 8.0):
        for W in (288, 304):
            row(f"excess x{k:g} batch {batch} W{W}", L.run("excessx", W, k=k, batch=batch))
print("(b) error in the fast leg's oracle window (152.6), batch 1, W 288 / 304")
for scale in (0.9, 1.0, 1.1, 1.2):
    L.WOR = (152.6 * scale, 95.4)
    for k in (1.0, 4.0, 8.0):
        for W in (288, 304):
            row(f"excess x{k:g} window0 x{scale} W{W}", L.run("excessx", W, k=k))
