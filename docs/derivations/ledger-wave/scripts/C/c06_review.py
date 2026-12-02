# After-review check of the C06 candidate at LR (post hoc + a toy model; no engine run).
import re, glob, random, statistics as st
# (1) tick-to-tick candidate T from the stored LR [DIAG] lines (p0 rtt printed in ms, rvar_us in us)
lo=[];hi=[]
for cf in sorted(glob.glob('docs/l1-raw/hoff68r/rep68r/diag-ld/*LR*-c.log')):
    T=[]
    for l in open(cf,errors='replace'):
        if not l.startswith('[DIAG]'): continue
        t=re.search(r't=([\d.]+)s',l); m=re.search(r'p0:infl=.*?rtt=(\d+)/wrtt=\d+/rtp\d+ms rtp_us=(\d+) sig_us=(\d+)/n\d+ rvar_us=(\d+)',l)
        if not (t and m) or float(t.group(1))<5: continue
        c=float(m.group(1)); v=int(m.group(4))/1000
        T.append(max(9/8*c, c+4*v, 10))
    lo.append(min(T)); hi.append(max(T))
print('stored LR rows: candidate T per tick, min over rows %.1f..%.1f ms, max over rows %.1f..%.1f ms'%(min(lo),max(lo),min(hi),max(hi)))
# (2) toy: RTT = off + U[2,8] + U[2,8] ms (netem delay 5ms 3ms each way), SRTT gain 1/8, mdev gain 1/4
def run(seed, n=2160, off=1.3, loss=0.025):
    rnd=random.Random(seed); srtt=None; mdev=0.0; sp_c=sp_25=sp_98=true=0
    for _ in range(n):
        rtt=off+rnd.uniform(2,8)+rnd.uniform(2,8)
        lost=rnd.random()<loss
        if srtt is not None:
            T=max(9/8*srtt, srtt+4*mdev, 10)
            if lost: true+=1
            else:
                sp_c += rtt>T; sp_25 += rtt>25; sp_98 += rtt>9/8*srtt
        if not lost:
            if srtt is None: srtt=rtt
            else:
                dev=rtt-srtt; mdev+= (abs(dev)-mdev)*0.25; srtt+= dev/8
    return sp_c, sp_25, sp_98, true
R=[run(s) for s in range(200)]
for i,name in enumerate(['spurious, candidate c+4v','spurious, fixed 25 ms','spurious, 9/8*c alone','true losses']):
    x=sorted(r[i] for r in R); print('%-28s per 2160-source row: p10 %d  p50 %d  p90 %d'%(name,x[20],x[100],x[180]))
