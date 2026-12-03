import sys, json, statistics as S
T, LD = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw
rows = rw.load_rows(LD)
for cell in ("c2-100", "c8-100"):
    for arm in "BPC":
        rs = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
        ifd = [r["law"].get("ifd") for r in rs]; ldm = [r["law"].get("ldm[2]") for r in rs]
        print(f"{cell} {arm} n={len(rs)} ifd>0: {sum(1 for x in ifd if x and x > 0)}/{len(rs)} (max {max(ifd)})  ldm[2]>0: {sum(1 for x in ldm if x and x > 0)}/{len(rs)} (min {min(ldm)}, median {S.median(ldm)}, max {max(ldm)})")
sh = [r["twin_share"] for r in rows if r["cell"] == "c8-100"]
sw = [r["twin_share_wrtt"] for r in rows if r["cell"] == "c8-100"]
drop = [i for i, r in enumerate([r for r in rows if r["cell"] == "c8-100"]) if r["arm"] == "C" and str(r["seed"]) == "42" and str(r["rep"]) == "3"]
def stats(v): return "mean %.4f sd %.4f min %.4f" % (S.mean(v), S.stdev(v), min(v))
print("all 36: rtt", stats(sh), "| wrtt", stats(sw))
sh2 = [x for i, x in enumerate(sh) if i not in drop]; sw2 = [x for i, x in enumerate(sw) if i not in drop]
print("without C s42 r3: rtt", stats(sh2), "| wrtt", stats(sw2))
