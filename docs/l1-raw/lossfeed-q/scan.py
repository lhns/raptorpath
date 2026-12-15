# Fed/truth per leg on the stored c8 rows of sessions fate, mw3, rs2 (stages A and Q): docs/derivations/loss-feed-local-drops.md section 12.1.
# usage: python scan.py <dir holding fate/ mw3/ rs2/ session dirs>  (the VM run dirs, not in the repository)
import re,sys,glob,os,statistics as st
root=sys.argv[1]
DG=re.compile(r"dgq(\d)\[hand=(\d+) tx=(\d+) full=(\d+) err=\d+ sp=(\d+)\]")
PLC=re.compile(r"p(\d):infl=.*?plc=([0-9.]+)")
TR=re.compile(r"\[TRUTH\] leg=(\d) .*? lost=(\d+) loss=([0-9.]+)")
rows=[]
for s in ["fate","mw3","rs2"]:
  for stg in ["a","q"]:
    for f in sorted(glob.glob(f"{root}/{s}/{stg}/diag-ld/c8*-c.log")):
      last=None
      for ln in open(f,errors="replace"):
        if "[DIAG]" in ln and "dgq" in ln: last=ln
      plc={}
      idx=[(m.start(),int(m.group(1))) for m in re.finditer(r" p(\d):infl=",last)]+[(len(last),-1)]
      for (a,i),(b,_) in zip(idx,idx[1:]):
        mm=re.search(r" plc=([0-9.]+)",last[a:b]); plc[i]=float(mm.group(1))
      dg={int(m[0]):tuple(map(int,m[1:])) for m in DG.findall(last)}
      tr={}
      for g in [f, f.replace("-c.log","-drv.out")]:
        if os.path.exists(g):
          for ln in open(g,errors="replace"):
            m=TR.search(ln)
            if m: tr[int(m.group(1))]=float(m.group(3))
      arm="B" if "def-B" in f else "C"
      for leg in (0,1):
        h,tx,full,sp=dg.get(leg,(0,0,0,0))
        t=tr.get(leg); p=plc.get(leg)
        rows.append((s,stg,arm,os.path.basename(f)[13:22],leg,p,t,(p/t if p and t else None),full,h-tx))
for r in rows: print(*[(f"{x:.4f}" if isinstance(x,float) else x) for x in r])
print("SUMMARY stage leg arm: fed/truth min/med/max, full>0 rows")
import itertools
for (stg,leg,arm),g in itertools.groupby(sorted(rows,key=lambda r:(r[1],r[4],r[2])),key=lambda r:(r[1],r[4],r[2])):
  g=list(g); rs=[r[7] for r in g if r[7]]; pl=[r[5] for r in g]; tt=[r[6] for r in g if r[6]]
  print(stg,leg,arm,len(g),"ratio %.3f/%.3f/%.3f"%(min(rs),st.median(rs),max(rs)),"plc %.3f-%.3f"%(min(pl),max(pl)),"truth %.3f-%.3f"%(min(tt),max(tt)),"full>0",sum(1 for r in g if r[8]>0))
