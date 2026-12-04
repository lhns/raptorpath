# Start-up share and qcwnd per row on stored VM rows, for bbrrs-vs-reference.md §3.4 item 5 (review of ab1a9f95). Usage: python vm.py <unpacked docs/l1-raw/hoff69/69b/{l,p}/diag-ld.tgz dir>
import sys,re,glob,os,statistics as st
from collections import Counter
d=sys.argv[1]
for f in sorted(glob.glob(os.path.join(d,'*-c.log'))):
    qm={}; cw={}
    for line in open(f,encoding='utf-8',errors='replace'):
        if line.startswith('[QCC]'):
            m=re.match(r'\[QCC\] t=([\d.]+)s p0:qm=(\w) qrt_us=(\d+) qsr_us=(\d+) qbw=(\d+)',line)
            if m: qm[m.group(1)]=(m.group(2),int(m.group(3)),int(m.group(5)))
        elif line.startswith('[DIAG]'):
            m=re.match(r'\[DIAG\] t=([\d.]+)s',line); c=re.search(r'qcwnd=(\d+)',line)
            if m and c: cw[m.group(1)]=int(c.group(1))
    name=os.path.basename(f)
    if not qm:
        v=sorted(cw.values()); print(name,'no QCC; qcwnd ticks',len(v),'med',st.median(v) if v else None); continue
    ts=sorted(set(qm)&set(cw),key=float)
    S_=[cw[t] for t in ts if qm[t][0]=='S' and float(t)>=2]; B_=[cw[t] for t in ts if qm[t][0]=='B' and float(t)>=2]
    modes=Counter(qm[t][0] for t in ts if float(t)>=2)
    lastS=max([float(t) for t in ts if qm[t][0]=='S'],default=None)
    def rng(v): return (min(v),st.median(v),max(v)) if v else None
    bwS=[qm[t][2] for t in ts if qm[t][0]=='S' and float(t)>=2]; rtS=[qm[t][1] for t in ts if qm[t][0]=='S' and float(t)>=2]
    print(name,'ticks',len(ts),'last t',ts[-1],'modes',dict(modes),'lastS',lastS,'| qcwnd in S (min,med,max)',rng(S_),'in B',rng(B_),'| S: bw med',st.median(bwS) if bwS else None,'m-hat med us',st.median(rtS) if rtS else None)
