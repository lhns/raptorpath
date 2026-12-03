# quinn-vm-overread: the 69c1 G3 c8 main (BASE) rows, sorted by in-order delay, with their leg-0 dip level
# (bbrrs-69c1-c8.md clause "B rows 3.8-5.3 s", one row below). usage: python -I c2row.py rows.jsonl
import sys, json
R = [json.loads(l) for l in open(sys.argv[1])]
for r in sorted((r for r in R if r["src"].startswith("bbrrs69c/69c1/g3") and r["cell"] == "c8-100" and r["arm"] == "BASE"), key=lambda r: r["io"]):
    m = r["marks0"]
    print(f"s{r['seed']} r{r['rep']}: io {r['io']:.0f} ms, w0 {r['w0']} ms, mbps {r['mbps']}, b_hat*m_hat first mark "
          f"{m[0][1]/0.75/1254 if m else float('nan'):.0f} dgrams, mean {sum(v for _, v in m)/len(m)/0.75/1254 if m else float('nan'):.0f}")
