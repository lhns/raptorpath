"""Burst-end bind fractions: median over client logs of the LAST [DIAG] eb_end line per row.
Usage (from the repo root): python3 -I docs/derivations/burst-bound/eb_end.py <diag dir> ...  (output: eb_end.out)
"""
import sys,re,glob,os,collections,statistics as st
pat=re.compile(rb"eb_bursts=(\d+) eb_syms=(\d+) eb_depth=([\d.]+) eb_end=cap:(\d+)/store:(\d+)/tokens:(\d+)/drained:(\d+)")
groups=collections.defaultdict(list)
for d in sys.argv[1:]:
    for f in glob.glob(os.path.join(d,"*-c.log")):
        last=None
        with open(f,'rb') as fh:
            for line in fh:
                m=pat.search(line)
                if m: last=m
        if not last: continue
        b,s,dep,c,so,t,dr=[float(x) for x in last.groups()]
        if b==0: continue
        key=re.sub(r"-s\d+-r\d+.*","",os.path.basename(f))
        groups[(d.replace(chr(92),'/').split('l1-raw/')[-1],key)].append((dep,c/b,so/b,t/b,dr/b))
for k,v in sorted(groups.items()):
    med=lambda i: st.median(x[i] for x in v)
    print(f"{k[0][:28]:28s} {k[1]:28s} n={len(v):3d} depth={med(0):6.2f} cap={med(1):.3f} store={med(2):.3f} tok={med(3):.3f} drained={med(4):.3f}")
