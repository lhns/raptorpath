# quinn-stamp-main review script (Fable's an*.py, kept as run). usage: python -I ruleaudit.py <args in quinn-stamp-main.md §4>
import sys, json
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
INIT=240000
def floor4(D): return D % 4 == 0 and 1200 <= D // 4 <= 1500
def case(D): return "init" if D == INIT else "floor" if floor4(D) else "product"
R = [r for r in json.load(open(sys.argv[1]))]
def strat(r): return ("69c2B" if "69c2" in r["src"] and "-B-" in r["name"] else "other") + " " + r["cell"]
# null: cases of caught null windows, overlap of null windows with mark windows / with init/floor grid
for S_ in ("69c2B c1d", "69c2B c1s", "other c1d", "other c1s"):
    nc = Counter(); nwin = 0; overlap = 0; ncaught_overlap = 0; how = Counter(); mcase = Counter(); mhow = Counter(); mwin = 0
    for r in R:
        if strat(r) != S_: continue
        for i, l in r["legs"].items():
            marks = [m for m in l["marks"] if "D" in m]
            # real ProbeRtt evidence times: mark-caught dip ticks
            mt = [m["t"] for m in marks if m["caught"]]
            prev = None
            for m in l["null"]:
                if "D" not in m: continue
                nwin += 1
                ov = any(abs(m["a"] - x) < 1.3 for x in [mm["a"] for mm in marks])
                overlap += ov
                c = m["caught"] or m["D"] == INIT or (prev is not None and m["D"] == prev)
                if c:
                    nc[case(m["D"])] += 1; ncaught_overlap += ov
                    how["0.6ref" if m["D"] <= 0.6 * m["ref"] else "eqprev/init"] += 1
                    prev = m["D"]
            prev = None
            for m in marks:
                mwin += 1
                c = m["caught"] or m["D"] == INIT or (prev is not None and m["D"] == prev)
                if c:
                    mcase[case(m["D"])] += 1
                    mhow["0.6ref" if m["D"] <= 0.6 * m["ref"] else ("init-only" if m["D"] == INIT else "eqprev-only")] += 1
                    prev = m["D"]
    print(S_, "null windows", nwin, "caught by case", dict(nc), "by branch", dict(how), "| null windows overlapping a mark window:", overlap, "caught among those:", ncaught_overlap)
    print("    mark windows", mwin, "caught by case", dict(mcase), "by branch", dict(mhow))
# floor ticks on/off grid per 69c2 B path-row having floor ticks
print("\nfloor (4*MTU) ticks at t>=9.6 per 69c2 B path-row: in window / outside, with times")
for r in R:
    if not strat(r).startswith("69c2B"): continue
    for i, l in r["legs"].items():
        ft = [t for t in l["floor_t"] if t >= 9.6]
        if not ft: continue
        win = [m["a"] for m in l["marks"]]
        on = [t for t in ft if any(a - 0.35 <= t <= a + 0.95 for a in win)]
        off = [t for t in ft if t not in on]
        print("  ", r["name"][:30], i, "on", len(on), "off", off, "last", r["last"], "dnf", r.get("dnf"), "mbps", r.get("mbps"))
        print("      anchors:", [m["a"] for m in l["marks"]])
        print("      floor_t:", ft)
# uncaught marks on the 69c2 B rows: D/ref
print("\nuncaught mark windows 69c2 B: D/ref distribution")
u = []
for r in R:
    if not strat(r).startswith("69c2B"): continue
    for i, l in r["legs"].items():
        prev=None
        for m in l["marks"]:
            if "D" not in m: continue
            c = m["caught"] or m["D"] == INIT or (prev is not None and m["D"] == prev)
            if c: prev = m["D"]
            else: u.append(round(m["D"]/m["ref"],2))
u.sort(); print("  n", len(u), "min/med/max", u[0], u[len(u)//2], u[-1], " <0.7:", sum(x<0.7 for x in u), " <0.8:", sum(x<0.8 for x in u))
# goodput by init / non-init rows
print("\nrow mean_mbps by whether any leg is init (69c2 B)")
for cell in ("c1d","c1s"):
    a=[];b=[]
    for r in R:
        if strat(r) != "69c2B "+cell: continue
        has = any(any(t>=9.6 for t in l["init_t"]) for l in r["legs"].values())
        fl = any(any(t>=9.6 for t in l["floor_t"]) for l in r["legs"].values())
        (a if has else b).append((r.get("mbps"), r["name"][9:22], "floor" if fl else "", r.get("dnf"), r["last"]))
    print(cell, "init rows:", sorted(a, key=str)); print(cell, "non-init rows:", sorted(b, key=str))
