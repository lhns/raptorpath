# quinn-stamp-main review script (Fable's an*.py, kept as run). usage: python -I wplbound.py <args in quinn-stamp-main.md §4>
import sys, re, tarfile, json
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
ANSI = re.compile(r"\x1b\[[0-9;]*m"); TICK = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
LEG = re.compile(r" p(\d+):infl=(\d+)/.*? qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+) .*? wpl_us=(\S+) ")
INIT=240000
def floor4(D): return D % 4 == 0 and 1200 <= D // 4 <= 1500
def case(D): return "init" if D == INIT else "floor" if floor4(D) else "product"
tf = tarfile.open(sys.argv[1], "r:gz"); mem = {m.name.split("/")[-1]: m for m in tf if m.isfile()}
R = [r for r in json.load(open(sys.argv[2])) if "69c2" in r["src"] and "-B-" in r["name"]]
bl = {"c1d": [], "c1s": []}; blf = {"c1d": [], "c1s": []}; strict = Counter(); initb = []
for r in R:
    wpl = defaultdict(list)
    for x in tf.extractfile(mem[r["name"]]).read().decode("utf-8", "replace").splitlines():
        x = ANSI.sub("", x); mt = TICK.match(x)
        if not mt: continue
        for p in LEG.finditer(x):
            if p.group(7) != "-": wpl[p.group(1)].append((float(mt.group(1)), int(p.group(7))))
    for i, l in r["legs"].items():
        def mup(t): return min(w for tt, w in wpl[i] if tt <= t - 0.2)
        ms = [m for m in l["marks"] if "D" in m]
        for m in ms:
            if any(m["a"] - 0.35 <= t <= m["a"] + 0.95 for t in l["init_t"]): m["D"] = INIT
        Ds = Counter(m["D"] for m in ms)
        prev = None; dips = []
        for m in ms:
            c = m["caught"] or m["D"] == INIT or (prev is not None and m["D"] == prev)
            if c: prev = m["D"]; dips.append(m)
        for m in dips:
            if case(m["D"]) == "product":
                b = (m["D"] / 0.75) / (mup(m["t"]) * 1e-6) / l["C"]
                bl[r["cell"]].append(b)
                if Ds[m["D"]] >= 2: blf[r["cell"]].append(b)
        # init path-rows: earliest product dip bound
        if any(m["D"] == INIT for m in dips):
            pr = [m for m in dips if case(m["D"]) == "product" and m["t"] < min(mm["t"] for mm in dips if mm["D"] == INIT)]
            initb.append((r["name"][:28], i, [round((m["D"]/0.75)/(mup(m["t"])*1e-6)/1e6, 1) for m in pr], [Ds[m["D"]] >= 2 for m in pr]))
        # strict ratchet with in-row M_UP
        fp = [m for m in ms if m["D"] == INIT or Ds[m["D"]] >= 2]
        best = None
        for a in range(len(fp)):
            if case(fp[a]["D"]) != "product": continue
            Pi = fp[a]["D"] / 0.75
            for b in range(a + 1, len(fp)):
                Dj = fp[b]["D"]; ratio = (1.333 if Dj == INIT else (Dj + 1) / 0.75) / Pi
                mj = mup(fp[a]["t"]) * ratio
                if best is None or mj < best[0]: best = (mj, ratio, fp[a]["D"], Dj, mup(fp[a]["t"]))
        if best is None: strict[r["cell"] + " no pair"] += 1
        else:
            strict[r["cell"] + (" m=0" if best[3] == INIT else " <1ms" if best[0] < 1000 else " 1-2ms" if best[0] < 2000 else " not shown")] += 1
            if best[0] < 2000: print("  strict in-row:", r["name"][:28], i, f"ratio {best[1]:.4g} M_UP(in-row) {best[4]} us -> m <= {best[0]:.4g} us")
print("strict ratchet with in-row M_UP = min wpl_us before the earlier mark:", dict(strict))
for c in bl:
    a = sorted(bl[c]); f = sorted(blf[c])
    print(c, f"in-row b-hat lower bound / C over product dips (n={len(a)}): min {a[0]:.2f} med {a[len(a)//2]:.2f} max {a[-1]:.2f}; >1: {sum(v>1 for v in a)}",
          f"| fingerprinted (n={len(f)}): min {f[0]:.2f} med {f[len(f)//2]:.2f} max {f[-1]:.2f}; >1: {sum(v>1 for v in f)}")
print("init path-rows: in-row b-hat lower bounds (MB/s) from product dips before the first init mark, fingerprinted?")
for x in initb: print("  ", x)
print("init path-rows with >=1 earlier product dip:", sum(1 for x in initb if x[2]), "of", len(initb))
