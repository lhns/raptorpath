# quinn-stamp-main review script (Fable's an*.py, kept as run). usage: python -I inrow.py <args in quinn-stamp-main.md §4>
import sys, re, tarfile, json, statistics as st
from collections import defaultdict, Counter
sys.stdout.reconfigure(encoding="utf-8")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TICK = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
LEG = re.compile(r" p(\d+):infl=(\d+)/.*? qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+) .*? wpl_us=(\S+) ")
INIT=240000
def is_floor(D): return D % 4 == 0 and 1200 <= D // 4 <= 1500
tf = tarfile.open(sys.argv[1], "r:gz")
mem = {m.name: m for m in tf if m.isfile()}
mj = {}
for r in json.load(open(sys.argv[2])):
    if "69c2" in r["src"] and "-B-" in r["name"]: mj[r["name"]] = r
rows = {}
for n in sorted(mem):
    b = n.split("/")[-1]
    if not (b.endswith("-c.log") and "-B-" in b and "c1" in b): continue
    data = tf.extractfile(mem[n]).read()
    assert b"congestion controller: BBR (shipped default" in data, b
    legs = defaultdict(list)
    for x in data.decode("utf-8","replace").splitlines():
        x = ANSI.sub("", x); mt = TICK.match(x)
        if not mt: continue
        t = float(mt.group(1))
        for p in LEG.finditer(x):
            w = p.group(7)
            legs[int(p.group(1))].append(dict(t=t, infl=int(p.group(2)), q=int(p.group(3)), qce=int(p.group(4)), lost=int(p.group(5)), sent=int(p.group(6)), wpl=None if w=="-" else int(w)))
    rows[b] = legs
print("rows", len(rows))
# tick period
dts = []
for b, legs in rows.items():
    L = legs[0]; dts += [round(L[i+1]["t"]-L[i]["t"],2) for i in range(len(L)-1)]
print("tick dt:", Counter(dts).most_common(4))
# A. rule-free recount
print("\n=== A: rule-free: path-rows with any qcwnd==240000 tick at t>=9.6 s; phase of those ticks")
cnt = Counter(); tot = Counter(); phases = []
initrows = []
for b, legs in rows.items():
    cell = "c1d" if "c1d" in b else "c1s"
    for i, L in sorted(legs.items()):
        tot[cell] += 1
        it = [z["t"] for z in L if z["q"] == INIT and z["t"] >= 9.6]
        ft = [z["t"] for z in L if is_floor(z["q"]) and z["t"] >= 9.6]
        if it:
            cnt[cell] += 1; initrows.append((b, i, it))
        mono = all(L[k+1]["sent"] >= L[k]["sent"] for k in range(len(L)-1))
        if not mono: print("  NON-MONOTONE sent counter", b, i)
print(dict(cnt), "of", dict(tot))
for b, i, it in initrows:
    print("  ", b[:30], "leg", i, "init ticks at", it)
# B. off-mark qcwnd on init path-rows after first init tick; delivery
print("\n=== B: init path-rows: off-ProbeRtt qcwnd after first 240000 tick (excluding ticks within 0.6 s of an init tick); leg send rate; wpl")
for b, i, it in initrows:
    L = rows[b][i]; t0 = it[0]
    off = [z for z in L if z["t"] > t0 and all(abs(z["t"]-x) > 0.6 for x in it)]
    q = sorted(z["q"] for z in off)
    if not q: print("  ", b[:30], i, "no off ticks"); continue
    below = sum(1 for v in q if v < INIT)
    # packets sent rate
    a, z = L[0], L[-1]
    pk = (z["sent"]-a["sent"])/(z["t"]-a["t"])
    # pre-latch off-mark median
    pre = sorted(zz["q"] for zz in L if 1.5 <= zz["t"] < t0 - 0.6)
    w = [zz["wpl"] for zz in L if zz["wpl"] is not None and zz["t"] <= t0]
    print(f"   {b[:30]} leg {i}: first init {t0}; n_off {len(q)}; q min {q[0]} p10 {q[len(q)//10]} med {q[len(q)//2]} p90 {q[9*len(q)//10]} max {q[-1]}; <240000: {below}; pre-latch med {pre[len(pre)//2] if pre else None} (n {len(pre)}); sent {pk:.0f} pkt/s (~{pk*1273/1e6:.0f} MB/s); min wpl_us<=t0 {min(w) if w else None}; qce {L[-1]['qce']}")
# C. wpl min per path-row (all 36)
print("\n=== C: min wpl_us (quinn srtt, >= rtt.min) per path-row, over the first 10 s and whole row")
allw = []
for b, legs in rows.items():
    for i, L in sorted(legs.items()):
        w10 = [z["wpl"] for z in L if z["wpl"] is not None and z["t"] <= 10.0]
        wall = [z["wpl"] for z in L if z["wpl"] is not None]
        allw.append((b[:30], i, min(w10) if w10 else None, min(wall) if wall else None))
m10 = sorted(x[2] for x in allw if x[2] is not None); ma = sorted(x[3] for x in allw if x[3] is not None)
print("  min wpl_us by t<=10s: min/med/max", m10[0], m10[len(m10)//2], m10[-1], "; n<=2240:", sum(v<=2240 for v in m10), "of", len(m10), "; n<2000:", sum(v<2000 for v in m10))
print("  min wpl_us whole row: min/med/max", ma[0], ma[len(ma)//2], ma[-1], "; n<2000:", sum(v<2000 for v in ma), "; n==0:", sum(v==0 for v in ma))
for x in allw: print("   ", x)
