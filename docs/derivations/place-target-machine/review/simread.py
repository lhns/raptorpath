"""Read one sim_full_store row's all.log (reviewer's witness read). usage: python -I simread.py <all.log> <bytes>"""
import re, sys, statistics as st
ANSI = re.compile(r"\x1b\[[0-9;]*m")
L = [ANSI.sub("", x) for x in open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()]
T_RE = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*? cum=(\d+)/")
DGQ = re.compile(r" dgq(\d+)\[hand=(\d+) tx=(\d+) full=(\d+) err=\d+ sp=(\d+)\]")
LEG = re.compile(r" p(\d+):infl=(\d+)/sinfl=\d+/bdp\S+ sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*? qcwnd=(\d+) .*? wpl_us=(\d+) scw=(\d+) ")
HT = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+)")
HL = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=(\d+) dgq=(\d+) F=(\d+) win=(\d+) R=(\d+) tau_o=(\S+)ms\((\w+)\) tau_p=(\S+)ms l_o=(\S+)ms l_p=(\S+)ms L=(\S+)ms beta=([\w.-]+) hand_bind=([\w.-]+) spare_i=\S+ spare_bind=([\w.-]+) .*? starve=([\d.]+) .*? fs_over=(\d+)")
C8 = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) .*? p1:sp=(\d+) ")
for l in L:
    if l.startswith("[GATES]"):
        print("GATES:", " ".join(w for w in l.split() if "HOFF" in w or "QUIC_CC" in w or "STORE_PATH_POOL" in w or w.startswith("RWM_STORE=")))
    if "congestion controller" in l or "burst-robust" in l: print("CC:", l[:140])
ticks, hoff, cur = [], [], None
for l in L:
    m = T_RE.match(l)
    if m and int(m[4]) > 100:
        cur = {"t": float(m[1]), "win": int(m[2]), "cap": int(m[3]), "src": int(m[4]), "dgq": {}, "leg": {}, "sp": None}
        for d in DGQ.finditer(l): cur["dgq"][int(d[1])] = (int(d[2]), int(d[3]), int(d[4]))
        for g in LEG.finditer(l): cur["leg"][int(g[1])] = dict(infl=int(g[2]), rtt=int(g[4]), qcwnd=int(g[6]), wpl=int(g[7]) / 1e3)
        ticks.append(cur); continue
    m = C8.match(l)
    if m and cur is not None and cur["sp"] is None and int(m[1]) > 100: cur["sp"] = (int(m[1]), int(m[2])); continue
    m = HT.match(l)
    if m:
        h = {"t": float(m[1]), "gate": m[2], "leg": {}}
        for g in HL.finditer(l):
            h["leg"][int(g[1])] = dict(B50=int(g[2]), dgq=int(g[6]), tau_o=g[10], tag=g[11], tau_p=g[12], l_o=g[13], l_p=g[14], L=float(g[15]), beta=g[16], hb=g[17], sb=g[18], starve=float(g[19]), fs_over=int(g[20]))
        if len(h["leg"]) == 2 and h["leg"][0]["B50"] + h["leg"][1]["B50"] > 0 or h["gate"] == "on": hoff.append(h)
last = ticks[-1]["t"]
late = [t for t in ticks if 5.0 <= t["t"] <= last - 2.0 and len(t["leg"]) == 2 and len(t["dgq"]) == 2 and t["sp"]]
med = lambda xs: st.median(list(xs))
a, b = late[0], late[-1]
dt = b["t"] - a["t"]
print(f"virt last tick {last:.1f}s late ticks {len(late)}; source rate late {(b['src'] - a['src']) / dt:.0f} sym/s")
print(f"store med {med(t['win'] for t in late):.0f} / cap {med(t['cap'] for t in late):.0f}; at cap {sum(t['win'] >= t['cap'] for t in late) / len(late):.2f}")
dsp = [b["sp"][i] - a["sp"][i] for i in (0, 1)]; dtx = [b["dgq"][i][1] - a["dgq"][i][1] for i in (0, 1)]
print(f"slow share: source {dsp[1] / sum(dsp):.3f}  tx {dtx[1] / sum(dtx):.3f}; tx rate {dtx[0] / dt:.0f} / {dtx[1] / dt:.0f} dgr/s")
for i in (0, 1):
    print(f"leg {i}: wpl {med(t['leg'][i]['wpl'] for t in late):.1f} ms echo {med(t['leg'][i]['rtt'] for t in late):.0f} ms B(hand-tx) {med(t['dgq'][i][0] - t['dgq'][i][1] for t in late):.0f} qcwnd {med(t['leg'][i]['qcwnd'] for t in late):.0f} B infl {med(t['leg'][i]['infl'] for t in late):.0f} full {b['dgq'][i][2]}")
hl = [h for h in hoff if 5.0 <= h["t"] <= last - 2.0 and len(h["leg"]) == 2]
print(f"[HOFF] lines late {len(hl)}; gate= {sorted({h['gate'] for h in hoff})}")
if hl:
    f = lambda v: [float(x) for x in v if x not in ("-", "nan", "NaN", "inf")]
    for i in (0, 1):
        g = [h["leg"][i] for h in hl]
        mm = lambda k: (med(f(x[k] for x in g)) if f(x[k] for x in g) else float("nan"))
        print(f"leg {i}: B50 {med(x['B50'] for x in g):.0f} beta {mm('beta'):.1f} L {med(x['L'] for x in g):.2f} ms (tau_o {mm('tau_o'):.2f} {g[0]['tag']} tau_p {mm('tau_p'):.2f} l_o {mm('l_o'):.2f} l_p {mm('l_p'):.2f}) hand_bind {mm('hb'):.3f} spare_bind {mm('sb'):.3f} starve {med(x['starve'] for x in g):.3f} fs_over sum {sum(x['fs_over'] for x in g)}")
