import sys, os, re, glob, statistics as S, json
T, RUN = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw
rows = rw.load_rows(os.path.join(RUN, "ld.log"))
raw = [json.loads(l[7:]) for l in open(os.path.join(RUN, "ld.log"), encoding="utf-8", errors="replace") if l.startswith("P69ROW ")]
D = os.path.join(RUN, "diag-ld")
out = []
for r, j in zip(rows, raw):
    if r["cell"] != "c8-100": continue
    pre = f"c8-100@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a1"
    w = open(os.path.join(D, pre + "-wire.txt")).read().splitlines()
    leg0 = [l for l in w if " leg=0 " in l]
    m = re.search(r"egress=(\d+) lost=(\d+)", leg0[-1])
    eg, lo = int(m.group(1)), int(m.group(2))
    c = open(os.path.join(D, pre + "-c.log"), encoding="utf-8", errors="replace").read()
    lfe = re.findall(r"lfe0=(\d+)", c); lfl = re.findall(r"lfl0=(\d+)", c)
    ticks = sum(1 for l in w if l.startswith("TICK"))
    out.append((r["arm"], r["seed"], r["rep"], len(leg0), ticks, lo, j.get("truth_lost_p0"), eg, j.get("truth_egress_p0"), len(lfe), lfl[-1] if lfl else None, j.get("bin_sha")[:8]))
for o in out: print(*o)
print("n", len(out), "all have WIRE leg0>=50:", all(o[3] >= 50 for o in out), "ticks>=50:", all(o[4] >= 50 for o in out), "fed lines>=100:", all(o[9] >= 100 for o in out))
sh = [r.get("twin_share") for r in rows if r["cell"] == "c8-100"]
sw = [r.get("twin_share_wrtt") for r in rows if r["cell"] == "c8-100"]
for nm, v in (("rtt", sh), ("wrtt", sw)):
    print(nm, "mean %.4f sd %.4f min %.4f below0.90 %d severe %d q10 %.4f" % (S.mean(v), S.stdev(v), min(v), sum(x < 0.9 for x in v), sum(x < 0.75 for x in v), sorted(v)[3]))
pr = [r.get("twin_period") for r in rows if r["cell"] == "c8-100"]
print("period min %.4f max %.4f median %.4f" % (min(pr), max(pr), S.median(pr)))
cov = [r["twin_nq"]/r["twin_nw"] for r in rows if r["cell"] == "c8-100"]
print("coverage min %.3f" % min(cov), "nq min", min(r["twin_nq"] for r in rows if r["cell"]=="c8-100"), "dil total", sum(r["twin_ndil"] for r in rows if r["cell"]=="c8-100"), "windows total", sum(r["twin_nw"] for r in rows if r["cell"]=="c8-100"))
