import sys, os, statistics as st
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "c8-delay-law"))
import reread, law, waits
rows = reread.load(os.path.join(TREE, "docs/l1-raw/s70/run70a.tgz"), "rep70a/diag-ld/")
bins = [(10,15),(15,20),(20,25),(25,30),(30,35),(35,40),(40,45),(45,50)]
agg = {}
for (arm, seed, rep), v in sorted(rows.items()):
    if arm not in ("P2048","RP2048","P1536","P1024") or "c" not in v: continue
    tk = waits.ticks(v["c"]); D = waits.inorder(tk); last = tk[-1]["sent"]
    for lo, hi in bins:
        idx = [k for k,x in enumerate(tk) if k>0 and D[k] is not None and x["sent"]<last and lo<=x["t"]<hi and x["cap"]]
        if len(idx) < 12: continue
        T = tk[idx[-1]]["t"] - tk[idx[0]-1]["t"]
        F = sum((tk[k]["leg"][i]["tx"]-tk[k-1]["leg"][i]["tx"])*tk[k]["leg"][i]["E"]/1e3 for k in idx for i in (0,1) if "tx" in tk[k]["leg"].get(i,{}) and "tx" in tk[k-1]["leg"].get(i,{}) and "E" in tk[k]["leg"][i]) / T
        O = st.fmean(tk[k]["store"] for k in idx); Dm = st.fmean(D[k] for k in idx)/1e3
        B0 = st.fmean(tk[k]["leg"][0].get("B",0) for k in idx)
        agg.setdefault((arm,lo),[]).append((Dm,O,F,B0))
for arm in ("P1024","P1536","P2048","RP2048"):
    print(arm, " | ".join(f"t{lo}: n={len(agg[(arm,lo)])} D={st.median(x[0] for x in agg[(arm,lo)]):.2f} O={st.median(x[1] for x in agg[(arm,lo)]):.0f} F={st.median(x[2] for x in agg[(arm,lo)]):.0f} room={st.median(x[1]-x[2] for x in agg[(arm,lo)]):.0f} B0={st.median(x[3] for x in agg[(arm,lo)]):.0f}" for lo,_ in bins if (arm,lo) in agg))
