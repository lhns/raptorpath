# Review check script (review of ff3bcc2e), copied unchanged below this line. Run from docs/l1-raw: python -I <this> hoff69/69b/rt ...
import sys, tarfile, re, os, statistics, collections
ANSI = re.compile(r"\x1b\[[0-9;]*m")
d=sys.argv[1]
bins=[(3.4,6),(6,10),(10,14),(14,20),(20,30),(30,45),(45,70)]
rs=collections.defaultdict(lambda: collections.defaultdict(list)); cs=collections.defaultdict(lambda: collections.defaultdict(list)); ws=collections.defaultdict(lambda: collections.defaultdict(list)); tg=collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
with tarfile.open(os.path.join(d,"diag-ld.tgz")) as tf:
    for m in tf.getmembers():
        b=os.path.basename(m.name)
        if not b.endswith("-c.log") or not b.startswith("c2-100@"): continue
        arm=b.split("@def-")[1].split("-s")[0]
        for ln in tf.extractfile(m).read().decode("utf-8","replace").splitlines():
            ln=ANSI.sub("",ln)
            mt=re.match(r"^\[SPAN\] t=([0-9.]+)s",ln)
            if not mt: continue
            t=float(mt.group(1))
            x=re.search(r"wsize=(\d+) .*rsat=([0-9.]+) rlaw=a:([a-z]+)/([a-z]+)",ln)
            if not x: continue
            for lo,hi in bins:
                if lo<=t<hi:
                    rs[arm][(lo,hi)].append(float(x.group(2))); ws[arm][(lo,hi)].append(int(x.group(1))); tg[arm][(lo,hi)][x.group(4)]+=1
for arm in sorted(rs):
    print(arm, " ".join(f"[{lo:g},{hi:g}) rsat {statistics.median(rs[arm][(lo,hi)]):.3f} W {statistics.median(ws[arm][(lo,hi)]):.0f} sat {tg[arm][(lo,hi)]['sat']/max(1,sum(tg[arm][(lo,hi)].values())):.2f} |" for lo,hi in bins if rs[arm][(lo,hi)]))
