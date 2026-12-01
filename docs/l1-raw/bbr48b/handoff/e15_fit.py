import re,sys,glob
def rows(f):
    R=[]
    for ln in open(f,encoding='utf8',errors='replace'):
        if not ln.startswith('[DIAG]'): continue
        g=lambda p: re.search(p,ln)
        R.append(dict(t=float(g(r't=([\d.]+)s').group(1)),fl=int(g(r' infl=(\d+) ').group(1)),
          rx=int(g(r'retx=(\d+)').group(1)),cod=int(g(r'cum=\d+/(\d+)/').group(1)),
          so=sum(int(x) for x in re.findall(r' sout=(\d+)',ln))))
    return R
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    R=rows(f); dI=dU=dC=n=0
    for a,b in zip(R,R[1:]):
        if a['t']<1 or a['fl']<100 or b['fl']<100: continue
        if abs(b['so']-a['so'])>20: continue
        dI+=b['fl']-a['fl']; dU+=b['rx']-a['rx']; dC+=b['cod']-a['cod']; n+=1
    fl=sorted(r['fl'] for r in R if r['t']>=1); so=sorted(r['so'] for r in R if r['t']>=1)
    print(f.split('/')[-1][:-6], 'n',n,'sum dI',dI,'sum dretx',dU,'sum dcod',dC, 'ratio -dI/retx %.2f'%(-dI/dU if dU else 0), 'med infl',fl[len(fl)//2],'med sout',so[len(so)//2])
