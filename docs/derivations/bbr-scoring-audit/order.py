# Copied from the reviewer's (Fable) check of bbr-scoring-audit 73c59c95; run from the repo root: python -I docs/derivations/bbr-scoring-audit/order.py .
import json, sys, os, statistics
root = os.path.join(sys.argv[1], "docs", "l1-raw")
def rows(p):
    out=[]
    for ln in open(os.path.join(root,p),encoding='utf-8',errors='replace'):
        for t in ("P38ROW ","P69ROW "):
            if ln.startswith(t): out.append(json.loads(ln[len(t):]))
    return out
SPEC={"c1s-400":400e6,"c1d-400":400e6,"c2-100":600e6,"c8-100":600e6}
for name,p in (("G1","hoff69/69a/g1/ld.log"),("G2","hoff69/69a/g2/ld.log"),("G3","bbrrs69c/69c1/g3/ld.log")):
    rs=rows(p)
    print(name, "rows", len(rs), "keys-with-time", [k for k in rs[0] if 't' == k or 'time' in k or 'ts' in k or 'start' in k][:10])
    # order of arms and cells in file
    seq=[(r['cell'],r['arm']) for r in rs]
    blocks=[]
    for c,a in seq:
        if not blocks or blocks[-1][0]!=c: blocks.append([c,''])
        blocks[-1][1]+=a[0]
    for b in blocks: print("   ",b[0],len(b[1]),b[1])
    for cell in SPEC:
        for arm in sorted({r['arm'] for r in rs}):
            v=[(i,r) for i,r in enumerate(rs) if r['cell']==cell and r['arm']==arm and r.get('status')=='LIVE']
            if not v: continue
            cpu=[r['cpu_cli']/((r.get('bytes') or SPEC[cell])/1e9) for _,r in v]
            srv=[r['cpu_srv']/((r.get('bytes') or SPEC[cell])/1e9) for _,r in v]
            h=len(cpu)//2
            print(f"  {name} {cell} {arm:5} n={len(cpu)} cli med {statistics.median(cpu):.2f} first-half {statistics.median(cpu[:h]):.2f} second-half {statistics.median(cpu[h:]):.2f} ratio {statistics.median(cpu[h:])/statistics.median(cpu[:h]):.3f} | srv med {statistics.median(srv):.2f} ratio {statistics.median(srv[h:])/statistics.median(srv[:h]):.3f}")
