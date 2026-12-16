# Loop margin mu(5/4) = (1.25*qrt + W_min/qbw)/qsr per path from [QCC] on stored perf rows (sender side).
# usage: python -I margin.py <stage dir with diag-ld/>...
import sys,re,glob,os,statistics as st,collections
WMIN=4800
def rd(f):
    Q=collections.defaultdict(list)
    for ln in open(f,errors='replace'):
        if not ln.startswith('[QCC]'): continue
        t=float(re.search(r't=([\d.]+)s',ln).group(1))
        if t<5: continue
        for p,qm,rt,sr,bw in re.findall(r'(p\d):qm=(\w) qrt_us=(\d+) qsr_us=(\d+) qbw=(\d+)',ln):
            rt,sr,bw=int(rt),int(sr),int(bw)
            if rt and sr and bw: Q[p].append((qm,rt,sr,bw))
    return Q
agg=collections.defaultdict(list)
for D in sys.argv[1:]:
    rows=collections.defaultdict(dict)
    for f in glob.glob(os.path.join(D,'diag-ld','*.log')):
        m=re.match(r'(.*)-([cs])\.log$',os.path.basename(f))
        if m: rows[m.group(1)][m.group(2)]=rd(f)
    for row,sides in rows.items():
        Q=max(sides.values(),key=lambda q: max((st.median(x[3] for x in v) for v in q.values() if v),default=0))
        cell=row.split('@')[0]; arm=re.search(r'@\w+-(\w+)-',row).group(1)
        for p,v in Q.items():
            if len(v)<5: continue
            r=st.median(x[2]/x[1] for x in v); mu=st.median((1.25*x[1]+WMIN/x[3]*1e6)/x[2] for x in v)
            agg[(D.split('/')[-2]+'/'+D.split('/')[-1],cell,arm,p)].append((r,mu,st.median(x[1] for x in v)/1e3))
print('session/stage\tcell\tarm\tpath\tn\tR0/m p50 [min-max]\tmu(5/4) p50 [min-max]\tm-hat ms')
for k,v in sorted(agg.items()):
    rs=sorted(x[0] for x in v); ms=sorted(x[1] for x in v)
    print('%s\t%s\t%s\t%s\t%d\t%.3f [%.3f-%.3f]\t%.3f [%.3f-%.3f]\t%.1f'%(*k,len(v),st.median(rs),rs[0],rs[-1],st.median(ms),ms[0],ms[-1],st.median(x[2] for x in v)))
