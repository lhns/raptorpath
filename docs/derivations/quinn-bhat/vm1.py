import glob, os, re, sys
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
P1 = re.compile(r" p1:infl=(\d+)/.*? sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*?qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+) ")
P0 = re.compile(r" p0:infl=(\d+)/.*? sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*?qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+) ")
DG1 = re.compile(r"dgq1\[hand=(\d+) tx=(\d+)")
QB = "congestion controller: BBR (shipped default"
n=0; w0=[]; w1=[]
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "c8-*-c.log"))):
        txt = open(f, encoding="utf-8", errors="replace").read()
        if QB not in txt: continue
        ts=[]
        for x in txt.splitlines():
            m = DIAG.match(x); p = P1.search(x) if m else None; g = DG1.search(x) if m else None; p0 = P0.search(x) if m else None
            if p and g: ts.append((float(m.group(1)), int(p.group(1)), int(p.group(5)), int(p.group(6)), int(g.group(2)), int(p.group(4))))
            if p0 and float(m.group(1))>=6: w0.append(int(p0.group(4)))
            if p and float(m.group(1))>=6: w1.append(int(p.group(4)))
        name = os.path.basename(f).replace("-a1-c.log","")+"/"+f.replace("\\","/").split("/")[-3][-3:]
        last = ts[-1][0]
        for k in range(1,len(ts)):
            t,infl,q,ce,tx,wr = ts[k]
            if t>=6 and q<9000:
                n+=1
                print(name, "t", t, "of", last, "qcwnd", q, "infl", infl, "tx/tick prev", ts[k-1][4]-ts[k-2][4] if k>1 else None, "this", tx-ts[k-1][4], "next", (ts[k+1][4]-tx) if k+1<len(ts) else None, "prev qcwnd", ts[k-1][2], "wrtt", wr)
print("leg-1 low ticks", n)
w0.sort(); w1.sort()
print("wrtt leg0 p10/p50/p90", w0[len(w0)//10], w0[len(w0)//2], w0[9*len(w0)//10], " leg1", w1[len(w1)//10], w1[len(w1)//2], w1[9*len(w1)//10])
