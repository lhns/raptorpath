import re,sys,glob
for f in sorted(glob.glob(sys.argv[1])):
    ts=[];
    for l in open(f,encoding='utf-8',errors='replace'):
        if not l.startswith('[DIAG]'): continue
        t=float(re.search(r't=([\d.]+)s',l)[1]); pz=int(re.search(r'paused=(\d+)%',l)[1])
        c=int(re.search(r'cum=(\d+)/',l)[1]); ts.append((t,pz,c))
    cmax=max(c for _,_,c in ts); tsrc=min(t for t,_,c in ts if c==cmax); T=ts[-1][0]
    src=[x for x in ts if x[0]<=tsrc]
    full=sum(1 for x in src if x[1]>=99)/len(src)
    print(f.split('/')[-1][:24], f"T={T:.1f} tsrc={tsrc:.1f} tail={T-tsrc:.1f} tailfrac={(T-tsrc)/T:.3f} full_paused={full:.3f}")
