# Review check script (review of ff3bcc2e), copied unchanged below this line. Run from docs/l1-raw: python -I <this> hoff69/69b/rt ...
import sys, tarfile, re, os, statistics, collections
ANSI = re.compile(r"\x1b\[[0-9;]*m")
d=sys.argv[1]
per=collections.defaultdict(lambda: collections.defaultdict(collections.Counter)); rr=collections.defaultdict(lambda: collections.defaultdict(list)); rs=collections.defaultdict(lambda: collections.defaultdict(list))
with tarfile.open(os.path.join(d,"diag-ld.tgz")) as tf:
    for m in tf.getmembers():
        b=os.path.basename(m.name)
        if not b.endswith("-c.log") or not b.startswith("c2-100@"): continue
        arm=b.split("@def-")[1].split("-s")[0]
        for ln in tf.extractfile(m).read().decode("utf-8","replace").splitlines():
            ln=ANSI.sub("",ln)
            mt=re.match(r"^\[SPAN\] t=([0-9.]+)s",ln)
            if not mt: continue
            t=float(mt.group(1)); ph="0-2" if t<2 else ("2-3.5" if t<=3.5 else ("3.5-5" if t<5 else ">=5"))
            x=re.search(r"rr=([0-9.]+) .*rsat=([0-9.]+) rlaw=(\S+)",ln)
            if not x: continue
            per[arm][ph][x.group(3).split(",b=")[0]]+=1
            rr[arm][ph].append(float(x.group(1))); rs[arm][ph].append(float(x.group(2)))
for arm in sorted(per):
    for ph in ("0-2","2-3.5","3.5-5",">=5"):
        v=rr[arm][ph]; 
        if not v: continue
        n=len(v)
        print(f"{arm} {ph:>6} n={n:>4} rr mean {statistics.mean(v):.3f} med {statistics.median(v):.3f} share rr>=0.45 {sum(x>=0.45 for x in v)/n:.2f} rr<0.05 {sum(x<0.05 for x in v)/n:.2f} | rsat med {statistics.median(rs[arm][ph]):.3f} | " + " ".join(f"{k}:{c}" for k,c in per[arm][ph].most_common(6)))
