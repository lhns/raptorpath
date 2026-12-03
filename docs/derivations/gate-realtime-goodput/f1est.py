# Review check script (review of ff3bcc2e), copied unchanged below this line. Run from docs/l1-raw: python -I <this> hoff69/69b/rt ...
"""F1 estimate from stored [HOFF] ticks: closure episodes per second against L.
usage: python -I f1est.py <stage-dir> [cellprefix]"""
import sys, tarfile, re, os, statistics, math
ANSI = re.compile(r"\x1b\[[0-9;]*m")
def med(v):
    v=[x for x in v if x is not None and x==x]
    return statistics.median(v) if v else float("nan")
def f(p,s,c=float):
    m=re.search(p,s); return c(m.group(1)) if m else None
d=sys.argv[1]; cell=sys.argv[2] if len(sys.argv)>2 else "c2-100"
per={}
with tarfile.open(os.path.join(d,"diag-ld.tgz")) as tf:
    for m in sorted(tf.getmembers(), key=lambda m:m.name):
        b=os.path.basename(m.name)
        if not b.endswith("-c.log") or not b.startswith(cell+"@"): continue
        arm=b.split("@def-")[1].split("-s")[0]
        rows={"ep":[], "closed":[], "n":[], "L":[], "sb":[], "hb":[], "fs":[], "byp":[], "busy":[], "wack":[], "wpaused":[], "wtun":[], "tick_n":[], "cut":[], "exrep":[], "first_hb":None}
        for ln in tf.extractfile(m).read().decode("utf-8","replace").splitlines():
            ln=ANSI.sub("",ln)
            mt=re.match(r"^\[(DIAG|HOFF)\] t=([0-9.]+)s",ln)
            if not mt: continue
            k,t=mt.group(1),float(mt.group(2))
            if k=="HOFF":
                hb=f(r"hand_bind=([0-9.]+)",ln)
                if hb is not None and hb>0 and rows["first_hb"] is None: rows["first_hb"]=t
                if t<2: continue
                n=f(r" n=(\d+) dgq",ln,int); L=f(r"\bL=([0-9.]+)ms",ln); sb=f(r"spare_bind=([0-9.]+)",ln)
                rp=re.search(r"reopen=[0-9.na-]+/[0-9.na-]+ms/(\d+)",ln); fs=f(r"fs_n=(\d+)",ln,int)
                bp=re.search(r"fs_bypass=(\d+)/(\d+)/(\d+)/(\d+)",ln)
                if None in (n,L,sb,hb,fs) or rp is None: continue
                rows["ep"].append(int(rp.group(1))*4); rows["closed"].append(hb*n*4); rows["n"].append(n); rows["L"].append(L)
                rows["sb"].append(sb); rows["hb"].append(hb); rows["fs"].append(fs); rows["cut"].append(sb*fs*4)
                if bp: rows["byp"].append((int(bp.group(1))+int(bp.group(2)))/max(fs,1))
            else:
                if t<2: continue
                w=re.search(r"wait\[tun=(\d+)% paused=(\d+)% .*?ack=(\d+)% .*?busy=(\d+)%",ln)
                if w:
                    rows["wtun"].append(int(w.group(1))); rows["wpaused"].append(int(w.group(2))); rows["wack"].append(int(w.group(3))); rows["busy"].append(int(w.group(4)))
        per.setdefault(arm,[]).append(rows)
print("F1EST",d,cell)
for arm,rs in sorted(per.items()):
    g=lambda k: med([med(r[k]) for r in rs])
    ep,cut,L=g("ep"),g("cut"),g("L")
    if ep!=ep: 
        print(f"  {arm}: no HOFF; busy {g('busy'):.0f}% wait ack {g('wack'):.0f}% paused {g('wpaused'):.0f}% tun {g('wtun'):.0f}%"); continue
    lam=cut*L/1e3
    print(f"  {arm} n={len(rs)} turns/s {g('n')*4:.0f} closed turns/s {g('closed'):.0f} reopen episodes/s {ep:.0f} cut sends/s {cut:.0f} L {L:.2f} ms  hand_bind {g('hb'):.3f} spare_bind {g('sb'):.3f}"
          f"\n      episodes per L: {ep*L/1e3:.2f} (cut-based {lam:.2f}); F1 bind if Poisson: {1-math.exp(-ep*L/1e3):.3f} (cut-based {1-math.exp(-lam):.3f}); upper bound min(1, ep*L) {min(1,ep*L/1e3):.3f}"
          f"\n      fs_bypass(defer+timer)/fs {g('byp'):.4f}  busy {g('busy'):.0f}% wait: ack {g('wack'):.0f}% paused {g('wpaused'):.0f}% tun {g('wtun'):.0f}%  first tick with hand_bind>0: {med([r['first_hb'] for r in rs])}")
