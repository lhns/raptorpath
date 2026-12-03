# quinn-vm-overread (review script): leg-0 netem drop fraction by dip quartile; server netem seeds. usage: python -I truth2.py truth.json
import json, sys, collections, math
T = [t for t in json.load(open(sys.argv[1])) if t["inrows"]]
DG = 0.75*1254
def xbar(t):
    m = t.get("marks0") or []
    return sum(v for _, v in m)/len(m)/DG if m else None
for cell in ("c8-100", "c2-100"):
    rows = [t for t in T if t["cell"] == cell and xbar(t) and "t0" in t and t["last"] > 20]
    rows.sort(key=xbar)
    print(cell, len(rows))
    # srv seed uniqueness
    seeds = [t["srv0"]["cfg"].split("seed ")[-1] for t in rows]
    print(" distinct srv0 seeds", len(set(seeds)), "of", len(seeds), "; cli0 seeds", collections.Counter(t["cli0"]["cfg"].split("seed ")[-1] for t in rows))
    for t in rows:
        es, nd = t["t0"]["es"], t["t0"]["nd"]; exp = es*0.013/0.513
        t["ex"] = nd - exp; t["fr"] = nd/es
    n = len(rows)
    for a, b in ((0, n//4), (n//4, n//2), (n//2, 3*n//4), (3*n//4, n)):
        seg = rows[a:b]; med = lambda z: sorted(z)[len(z)//2]
        print(f"  X_bar {xbar(seg[0]):.0f}-{xbar(seg[-1]):.0f}: drop frac med {med([t['fr'] for t in seg]):.4f} (min {min(t['fr'] for t in seg):.4f} max {max(t['fr'] for t in seg):.4f}); excess skbs med {med([t['ex'] for t in seg]):+.0f} max {max(t['ex'] for t in seg):+.0f}; gso med {med([t['t0']['gso'] for t in seg]):.2f}; skbs med {med([t['t0']['es'] for t in seg])}")
    print("  top rows by X:")
    for t in rows[-10:]:
        print(f"    X {xbar(t):.0f} w0 {t['w0']} q0/C0 {1e3*t['q0']/t['C0']:.0f} drop {t['t0']['nd']} of {t['t0']['es']} skbs = {t['fr']:.4f} excess {t['ex']:+.0f} gso {t['t0']['gso']} seed {t['seed']} {t['src'].split('.tgz')[0]} {t['arm']} r{t['rep']}")
    # same-seed determinism: drops per skb by seed
    for s in ("42", "7"):
        fr = sorted(t["fr"] for t in rows if t["seed"] == s)
        print(f"  seed {s}: drop frac min {fr[0]:.4f} med {fr[len(fr)//2]:.4f} max {fr[-1]:.4f} n {len(fr)}")
