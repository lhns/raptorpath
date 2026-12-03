"""VM gate latency terms per plan-69 row (place-target-machine inputs): medians over [HOFF] ticks t >= 5 s of tau_o, tau_p, l_o, l_p, L, beta per leg.
usage: python -I vmterms.py <extracted 69b/k diag-ld dir> G R4"""
import re,sys,glob,statistics as st
pat=re.compile(r"p(\d)\[[^]]*?tau_o=([\d.]+)ms\((\w+)\) tau_p=([\d.]+)ms l_o=([\d.]+)ms l_p=([\d.]+)ms L=([\d.]+)ms beta=([\d.na]+)")
for arm in sys.argv[2:]:
  rows=[]
  for f in sorted(glob.glob(f"{sys.argv[1]}/c8-100@def-{arm}-s*-c.log")):
    acc={0:[],1:[]}
    lines=[l for l in open(f,errors='replace') if l.startswith('[HOFF] t=')]
    for l in lines:
      t=float(re.search(r"t=([\d.]+)s",l).group(1))
      if t<5: continue
      for m in pat.finditer(l):
        acc[int(m.group(1))].append(tuple(float(x) if x!='nan' else float('nan') for x in (m.group(2),m.group(4),m.group(5),m.group(6),m.group(7),m.group(8))))
    r=[]
    for p in (0,1):
      if not acc[p]: continue
      cols=list(zip(*acc[p])); r.append([st.median(c) for c in cols])
    rows.append((f.split('/')[-1],r))
  print(arm)
  for n,r in rows: print(" ",n[:30]," | ".join("tau_o %.2f tau_p %.2f l_o %.2f l_p %.2f L %.2f beta %.1f"%tuple(x) for x in r))
