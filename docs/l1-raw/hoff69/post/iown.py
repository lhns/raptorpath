import re,os,sys,glob,statistics as st
d=sys.argv[1]; arms=sys.argv[2].split(',')
keys_c=["polls","drains","tx_batches","tx_dg","ack_batches","ack_dg","qcalls","drv_on","drv_off","rx_capped"]
keys_s=["polls","drains","ctrl_batches","ctrl_dg","rx_batches","rx_dg","qcalls","drv_on","drv_off"]
for cell in sorted({os.path.basename(f).split('@')[0] for f in glob.glob(d+'/diag-ld/*-c.log')}):
    print("CELL",cell)
    for side,keys in (("c",keys_c),("s",keys_s)):
        res={}
        for a in arms:
            for f in glob.glob(f"{d}/diag-ld/{cell}@def-{a}-s*-r*-a1-{side}.log"):
                ls=[x for x in open(f,encoding='utf-8',errors='replace') if x.startswith('[IOWN] phase=run') and 'path=0' in x]
                if not ls: continue
                for k in keys:
                    m=re.search(r"\b"+k+r"=(\d+)",ls[-1])
                    if m: res.setdefault((a,k),[]).append(int(m[1]))
        for k in keys:
            line=f"  {side} {k:12s}"
            for a in arms:
                v=res.get((a,k),[])
                line+=f"  {a}: med={st.median(v):.0f} [{min(v)}..{max(v)}] n={len(v)}" if v else f"  {a}: -"
            b,z=res.get((arms[0],k)),res.get((arms[1],k))
            if b and z: line+=f"   {arms[1]}/{arms[0]}={st.median(z)/st.median(b):.3f}" if st.median(b) else ""
            print(line)
