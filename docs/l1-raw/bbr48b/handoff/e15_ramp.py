import re,sys,glob,os
print('row | lines t>=1s | share sout>=cwnd (honest count would close the gate) | share infl>=cwnd (today) | last t with sout>=cwnd | cwnd range while sout>=cwnd')
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    n=a=b=0; last=0; cw=[]
    for ln in open(f,encoding='utf8',errors='replace'):
        if not ln.startswith('[DIAG]'): continue
        t=float(re.search(r't=([\d.]+)s',ln).group(1))
        if t<1: continue
        c,fl=map(int,re.search(r' cwnd=(\d+) infl=(\d+) ',ln).groups())
        so=sum(int(x) for x in re.findall(r' sout=(\d+)',ln))
        n+=1
        if so>=c: a+=1; last=t; cw.append(c)
        if fl>=c: b+=1
    print(f"{os.path.basename(f)[:-6]} | {n} | {a/n:.3f} | {b/n:.3f} | {last:.1f} | {min(cw) if cw else '-'}-{max(cw) if cw else '-'}")
