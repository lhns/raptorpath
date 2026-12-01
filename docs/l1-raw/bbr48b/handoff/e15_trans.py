# E15: the count's decay after each store-window step, against the uncharged recovery rate.
import re,sys,glob,os
def rows(f):
    R=[]
    for ln in open(f,encoding='utf8',errors='replace'):
        if not ln.startswith('[DIAG]'): continue
        g=lambda p: re.search(p,ln)
        R.append(dict(t=float(g(r't=([\d.]+)s').group(1)),fl=int(g(r' infl=(\d+) ').group(1)),
          rx=int(g(r'retx=(\d+)').group(1)),cod=int(g(r'cum=\d+/(\d+)/').group(1)),
          so=sum(int(x) for x in re.findall(r' sout=(\d+)',ln))))
    return R
print('row | step t | sout before->after | count at peak | decay to <100 over s | decay /s | retx /s | (retx+cod) /s | decay/(retx+cod)')
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    R=rows(f)
    for i in range(1,len(R)):
        if R[i]['so']-R[i-1]['so']<500: continue
        # peak = max count in the next 4 lines
        j=max(range(i,min(i+4,len(R))),key=lambda k:R[k]['fl'])
        k=j
        while k+1<len(R) and R[k]['fl']>=100: k+=1
        if k==j: continue
        dt=R[k]['t']-R[j]['t']
        d=(R[j]['fl']-R[k]['fl'])/dt; rx=(R[k]['rx']-R[j]['rx'])/dt; rc=rx+(R[k]['cod']-R[j]['cod'])/dt
        print(f"{os.path.basename(f)[:-6]} | {R[i]['t']:.1f} | {R[i-1]['so']}->{R[i]['so']} | {R[j]['fl']} | {dt:.1f} | {d:.0f} | {rx:.0f} | {rc:.0f} | {d/rc:.2f}")
