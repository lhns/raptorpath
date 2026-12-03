# Review check script (review of ff3bcc2e), copied unchanged below this line. Run from docs/l1-raw: python -I <this> hoff69/69b/rt ...
"""Cumulative source/repair per 0.25 s tick per arm; time-to-N-source ratio (size curve from rows, not a model).
usage: python -I cumcurve.py <stage-dir> <ref> <arm,arm> [W]"""
import sys, tarfile, re, os, statistics, math
ANSI = re.compile(r"\x1b\[[0-9;]*m")
CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
def med(v): return statistics.median(v) if v else float("nan")
d, ref, arms = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
wonly = len(sys.argv) > 4
per = {}
def logs(d):
    tgz=os.path.join(d,"diag-ld.tgz")
    if os.path.exists(tgz):
        with tarfile.open(tgz) as tf:
            for m in sorted(tf.getmembers(), key=lambda m:m.name):
                if m.name.endswith("-c.log"): yield os.path.basename(m.name), tf.extractfile(m).read().decode("utf-8","replace")
    else:
        dd=os.path.join(d,"diag-ld")
        for b in sorted(os.listdir(dd)):
            if b.endswith("-c.log"):
                yield b, open(os.path.join(dd,b),encoding="utf-8",errors="replace").read()
for b, txt in logs(d):
    lab = b.split("@def-")[1].split("-s")[0]
    if wonly and lab[1:2] != "W": continue
    arm = lab if lab in arms else lab[0]
    if arm not in arms: continue
    cum=[(0.0,0,0)]; hb={}; plu=[]; 
    for ln in txt.splitlines():
        ln=ANSI.sub("",ln)
        m=re.match(r"^\[(DIAG|HOFF)\] t=([0-9.]+)s",ln)
        if not m: continue
        t=float(m.group(2))
        if m.group(1)=="DIAG":
            c=CUM.search(ln)
            if c: cum.append((t,int(c.group(1)),int(c.group(2))))
        else:
            h=re.search(r"hand_bind=([0-9.]+)",ln)
            if h: hb[t]=float(h.group(1))
    per.setdefault(arm,[]).append((cum,hb))
ticks=[0.3,0.5,0.8,1.0,1.3,1.5,1.8,2.0,2.5,3.0,4.0,5.0] + ([] if wonly else [7.0,9.0,11.0])
def at(cum,t):
    v=[c for c in cum if c[0]<=t+1e-9]; return v[-1]
print("CUM",d,"medians over rows; G hand_bind = median tick value")
print(f"{'t':>5} " + " ".join(f"{a+' src':>9} {a+' cod':>8}" for a in arms) + "   " + " ".join(f"{a}/{ref} src (d)      " for a in arms if a!=ref) + " hb")
for t in ticks:
    s={a:med([at(c,t)[1] for c,_ in per[a]]) for a in arms}
    k={a:med([at(c,t)[2] for c,_ in per[a]]) for a in arms}
    hbs=[med([h.get(t,float('nan')) for _,h in per[a] if t in h]) for a in arms if any(h for _,h in per[a])]
    print(f"{t:>5.1f} " + " ".join(f"{s[a]:>9.0f} {k[a]:>8.0f}" for a in arms) + "   " + " ".join(f"{s[a]/s[ref]:.3f} ({s[a]-s[ref]:+6.0f}) total {(s[a]+k[a])/(s[ref]+k[ref]):.3f}" for a in arms if a!=ref) + "  " + " ".join(f"{x:.3f}" for x in hbs))
def t_to(cum,N):
    for i in range(1,len(cum)):
        if cum[i][1]>=N:
            (t0,a0,_),(t1,a1,_)=cum[i-1],cum[i]
            return t0+(t1-t0)*(N-a0)/(a1-a0) if a1>a0 else t1
    return float("nan")
print("\nTime to send the first N source symbols (median over rows), and ref/arm time ratio (the goodput ratio a transfer of that size would read, source-sent proxy)")
for mb in (1,2,5,10,20,40,60,80,100):
    N=mb*1e6/512*1.0
    if wonly and mb>40: continue
    tt={a:med([t_to(c,N) for c,_ in per[a]]) for a in arms}
    print(f"  {mb:>4} MB (N={N:>7.0f}): " + "  ".join(f"{a} {tt[a]:.3f}s" for a in arms) + "   " + "  ".join(f"{a}/{ref} {tt[ref]/tt[a]:.3f}" for a in arms if a!=ref))
