# Review check script (review of ff3bcc2e), copied unchanged below this line. Run from docs/l1-raw: python -I <this> hoff69/69b/rt ...
"""Time for the sender's cumulative ack (third cum field, [DIAG]) to reach N source symbols: ref/arm ratio per size, with rank-sum p."""
import sys, tarfile, re, os, statistics, random
ANSI = re.compile(r"\x1b\[[0-9;]*m")
CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
def med(v): return statistics.median(v) if v else float("nan")
d, ref, arms = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
per={}
with tarfile.open(os.path.join(d,"diag-ld.tgz")) as tf:
    for m in sorted(tf.getmembers(), key=lambda m:m.name):
        b=os.path.basename(m.name)
        if not b.endswith("-c.log"): continue
        arm=b.split("@def-")[1].split("-s")[0]
        if arm not in arms: continue
        cum=[(0.0,0,0)]
        for ln in tf.extractfile(m).read().decode("utf-8","replace").splitlines():
            ln=ANSI.sub("",ln)
            mm=re.match(r"^\[DIAG\] t=([0-9.]+)s",ln)
            if not mm: continue
            c=CUM.search(ln)
            if c: cum.append((float(mm.group(1)),int(c.group(1)),int(c.group(3))))
        per.setdefault(arm,[]).append(cum)
def t_to(cum,N,k):
    for i in range(1,len(cum)):
        if cum[i][k]>=N:
            (t0,*a),(t1,*b)=cum[i-1],cum[i]
            a0,a1=a[k-1],b[k-1]
            return t0+(t1-t0)*(N-a0)/(a1-a0) if a1>a0 else t1
    return float("nan")
def rs_p(a,b,n=20000):
    pool=a+b; srt=sorted(pool); rk={}
    for i,v in enumerate(srt): rk.setdefault(v,[]).append(i+1)
    ra=[sum(rk[v])/len(rk[v]) for v in pool]; mu=len(a)*(len(pool)+1)/2; obs=sum(ra[:len(a)])
    rng=random.Random(1); hit=0
    for _ in range(n):
        rng.shuffle(ra)
        if abs(sum(ra[:len(a)])-mu)>=abs(obs-mu)-1e-9: hit+=1
    return (hit+1)/(n+1)
print("ACKCURVE",d,"time for the sender's cumulative ack / cumulative source sent to reach N; ratio = ref time / arm time (goodput a transfer of that size would read)")
for mb in (5,10,20,40,60,80,95):
    N=mb*1e6/512
    out=[]
    for k,name in ((2,"acked"),(1,"sent")):
        tt={a:[t_to(c,N,k) for c in per[a]] for a in arms}
        s=f"{name}: "+" ".join(f"{a} {med(tt[a]):.3f}s" for a in arms)+"  "+" ".join(f"{a}/{ref} {med(tt[ref])/med(tt[a]):.3f} (p {rs_p(tt[a],tt[ref]):.4f})" for a in arms if a!=ref)
        out.append(s)
    print(f"  {mb:>3} MB | "+" || ".join(out))
