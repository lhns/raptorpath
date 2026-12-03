# Reviewer's (Fable) scratch script, copied 2026-12-03 from the review of f1e6a170; run: python -I -X utf8 prec.py <this folder> <docs/l1-raw>
import sys, statistics as st
sys.path.insert(0, sys.argv[1])
from rows import load_rows
rows = load_rows(sys.argv[2])
def qq(s, p):
    s = sorted(s); return s[min(len(s)-1, int(p*(len(s)-1)+0.5))]
agg = {}
for r in rows:
    if r["cell"] not in ("c2", "c8"): continue
    off = r["drv"]["offered"]
    for k, t in r["paths"].items():
        last = t[-1]["t"]
        late = [x["mhat"]/1e3 for x in t if 10.5 <= x["t"] <= last-2]
        if len(late) < 8: continue
        med = st.median(late)
        key = (r["cell"], k, "src="+off)
        a = agg.setdefault(key, [])
        a.append((qq(late, .05)/med, qq(late, .95)/med, sum(1 for m in late if abs(m/med-1) > 0.10)/len(late), med))
print("stratum | path-rows | row p05/med (median over rows) | row p95/med | share of LATE ticks more than 10 % from the row median: median over rows, max | spread of row medians (min-max ms)")
for key, a in sorted(agg.items()):
    print(key, len(a), f"{st.median(x[0] for x in a):.3f}", f"{st.median(x[1] for x in a):.3f}", f"{st.median(x[2] for x in a):.2f} {max(x[2] for x in a):.2f}", f"{min(x[3] for x in a):.2f}-{max(x[3] for x in a):.2f}")
