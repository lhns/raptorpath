import sys,re,glob,os,statistics as st
# Source arm of below_floor from the [RFA] identity: src_n = (N - fill_coded) + dup_src + preempt_src + bf_src
L=sys.argv[1]
def gi(p,s): m=re.search(p,s); return int(m.group(1)) if m else None
for cell in ("c2","c8"):
  for seat in ("B0","S1","S2"):
    out=[]
    for f in sorted(glob.glob(os.path.join(L,f"{cell}-100@def-{seat}-*-c.log"))):
        cl=open(f,errors="replace").read().splitlines(); sl=open(f[:-6]+"-s.log",errors="replace").read().splitlines()
        dg=[l for l in cl if l.startswith("[DIAG] t=")][-1]
        N,cod,_=map(int,re.search(r"cum=(\d+)/(\d+)/(\d+)",dg).groups()); ps=gi(r" pslot=(\d+)",dg) or 0
        rf=max((l for l in sl if l.startswith("[RFA]")),key=lambda l:gi(r"src_n=(\d+)",l))
        fc,ds,pre,srcn=(gi(k+r"=(\d+)",rf) for k in ("fill_coded","dup_src","preempt_src","src_n"))
        succ=[l for l in sl if l.startswith("[SUCC]") and "final=1" in l]
        srep=gi(r" rep_n=(\d+)",succ[-1]) if succ else None
        bf=max(gi(r"below_floor=(\d+)",l) for l in sl if l.startswith("[RDIAG]"))
        bsrc=srcn-(N-fc)-ds-pre; bcod=bf-bsrc
        out.append((bf,bsrc,bcod,cod,ps))
        print(f"{cell} {seat} {os.path.basename(f)[11:22]} bf={bf} src_n={srcn} fc={fc} succ_rep={srep} bf_src={bsrc} bf_coded={bcod} coded/cod={bcod/max(1,cod):.3f} react_cod={cod-ps}")
    if out:
        m=lambda i: st.median(x[i] for x in out)
        print(f"  MED {cell} {seat}: bf={m(0)} bf_src={m(1)} bf_coded={m(2)} coded_share_of_cod={st.median(x[2]/max(1,x[3]) for x in out):.3f} range {min(x[2]/max(1,x[3]) for x in out):.3f}-{max(x[2]/max(1,x[3]) for x in out):.3f}")
