# M2 under the cap: same-second inner srtt minus intake sojourn, against the interval.
# usage: python -I m2cap.py <wd/run> ; loaded window = ss/intake epoch seconds from load start+10 to end-5
import sys,os,re,glob,statistics as st
def q(v,p):
    v=sorted(v); return v[min(len(v)-1,int(p*len(v)))] if v else float('nan')
def ss_srtt(f):
    out={}; t=None
    for ln in open(f,errors='replace'):
        if ln.startswith('##'): t=int(float(ln.split()[1])); continue
        m=re.search(r' rtt:([\d.]+)/',ln); a=re.search(r'bytes_acked:(\d+)',ln)
        if m and a and t is not None:
            ba=int(a.group(1))
            if ba>out.get(t,(0,0))[0]: out[t]=(ba,float(m.group(1)))
    return {t:v[1] for t,v in out.items() if v[0]>5e6}
def intake(f):
    o={}
    for ln in open(f,errors='replace'):
        if not ln.startswith('[INTAKE]'): continue
        t=int(float(re.search(r't=([\d.]+)s',ln).group(1)))
        p=re.search(r' p50_us=(\d+)',ln); iv=re.search(r' ivl_us=(\d+)',ln)
        if p and iv: o[t]=(int(p.group(1))/1e3,int(iv.group(1))/1e3)
    return o
def diagq(f):
    d={0:[],1:[]}
    for ln in open(f,errors='replace'):
        if not ln.startswith('[DIAG]'): continue
        tt=float(re.search(r't=([\d.]+)s',ln).group(1))
        if not 45<=tt<=155: continue
        for i,(w,r) in enumerate(re.findall(r'wrtt=(\d+)/rtp(\d+)ms',ln)[:2]):
            d[i].append(int(w)-int(r))
    return d
root=sys.argv[1]
print('arm\trow\tside\tn\tRin_p50\tRin_p95\tivl\tk50\tk95\twq0_p95\twq1_p95')
for arm in sorted(os.listdir(root)):
    for rd in sorted(glob.glob(os.path.join(root,arm,'*'))):
        if not os.path.isdir(rd): continue
        row=os.path.basename(rd); meta=open(os.path.join(rd,'meta.txt')).read()
        side='server' if re.search(r'reverse=(yes|1|-R)',meta) else 'client'
        S=ss_srtt(os.path.join(rd,'ss.txt')); I=intake(os.path.join(rd,'intake-%s.log'%side))
        ts=sorted(set(S)&set(I))
        if len(ts)<20: continue
        ts=ts[10:-5]
        rin=[S[t]-I[t][0] for t in ts]; ivl=st.median(I[t][1] for t in ts)
        dq=diagq(os.path.join(rd,side+'.log'))
        print('%s\t%s\t%s\t%d\t%.0f\t%.0f\t%.0f\t%.2f\t%.2f\t%s\t%s'%(arm,row,side,len(ts),q(rin,.5),q(rin,.95),ivl,q(rin,.5)/ivl,q(rin,.95)/ivl,
              q(dq[0],.95) if dq[0] else '-',q(dq[1],.95) if dq[1] else '-'))
