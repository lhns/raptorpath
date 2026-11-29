import sys,re,glob,os,statistics as st
L=sys.argv[1]
for seat in ("S1","S2","B0"):
    out=[]
    for f in sorted(glob.glob(os.path.join(L,f"c8-100@def-{seat}-*-c.log"))):
        cl=open(f,errors="replace").read().splitlines(); sl=open(f[:-6]+"-s.log",errors="replace").read().splitlines()
        dg=[l for l in cl if l.startswith("[DIAG] t=")][-1]
        src,cod,_=map(int,re.search(r"cum=(\d+)/(\d+)/(\d+)",dg).groups())
        taper=int(re.search(r" taper=(\d+)",dg).group(1)); retx=int(re.search(r" retx=(\d+)",dg).group(1)); sw=int(re.search(r"sweeps=(\d+)",dg).group(1))
        fo=re.search(r"fp/on p0:(\d+)/(\d+) p1:(\d+)/(\d+)",dg); on0,on1=int(fo.group(2)),int(fo.group(4))
        hands=[int(x) for x in re.findall(r"dgq\d\[hand=(\d+)",dg)]
        c8s=[l for l in cl if l.startswith("[C8CONV-S]")][-1]; sps=[int(x) for x in re.findall(r"p\d:sp=(\d+)",c8s)]
        bf=max(int(x) for x in re.findall(r"below_floor=(\d+)","\n".join(l for l in sl if l.startswith("[RDIAG]"))))
        corr1=hands[1]-sps[1]-on1; corr0=hands[0]-sps[0]-on0  # coded (S2) or coded+taper (S1) per path
        out.append((bf,cod,taper,retx,on0,on1,corr0,corr1))
        print(f"{seat} {os.path.basename(f)[:22]} bf={bf} cod={cod} taper={taper} retx_on p0/p1={on0}/{on1} corr(=cod+taper) p0/p1={corr0}/{corr1} p1share={corr1/(corr0+corr1):.2f} bf_lo_nonsrc=(bf-retx-sw)={bf-retx-sw} lo/corr1={(bf-retx-sw)/corr1:.2f} bf/corr1={bf/corr1:.2f}")
    m=lambda i: st.median(x[i] for x in out)
    print(f"{seat} MED bf={m(0)} corr p0/p1={m(6)}/{m(7)} retx_on p0/p1={m(4)}/{m(5)}")
