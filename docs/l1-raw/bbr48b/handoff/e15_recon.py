import re,sys,glob,os,statistics as st
def rows(f):
    R=[]
    for ln in open(f,encoding='utf8',errors='replace'):
        if not ln.startswith('[DIAG]'): continue
        g=lambda p: re.search(p,ln)
        R.append(dict(t=float(g(r't=([\d.]+)s').group(1)),fl=int(g(r' infl=(\d+) ').group(1)),
          rx=int(g(r'retx=(\d+)').group(1)),cod=int(g(r'cum=\d+/(\d+)/').group(1)),
          so=sum(int(x) for x in re.findall(r' sout=(\d+)',ln))))
    return R
print('row | n | med infl | med pred(retx) | med pred(retx+cod) | med |err|(retx+cod) | share |err|<100 | med sout')
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    R=rows(f)
    out=[]
    for key in ('lo','hi'):
        m=0.0; P=[]
        for r in R:
            U=r['rx']+(r['cod'] if key=='hi' else 0)
            X=r['so']-U
            m=min(m,X)
            P.append(X-m)
        out.append(P)
    idx=[i for i,r in enumerate(R) if r['t']>=1]
    fl=[R[i]['fl'] for i in idx]; lo=[out[0][i] for i in idx]; hi=[out[1][i] for i in idx]
    err=[abs(R[i]['fl']-out[1][i]) for i in idx]
    name=os.path.basename(f)[:-6]
    print(f"{name} | {len(idx)} | {st.median(fl):.0f} | {st.median(lo):.0f} | {st.median(hi):.0f} | {st.median(err):.0f} | {sum(e<100 for e in err)/len(err):.2f} | {st.median([R[i]['so'] for i in idx]):.0f}")
