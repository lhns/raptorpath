#!/usr/bin/env python3
"""bbrrs-overread-cause.md §5.4: default vs k2 vs k2min per arm (median over seeds), and the registered rule."""
import re, statistics as st, sys
from collections import defaultdict
R = defaultdict(lambda: defaultdict(list))
for l in open(sys.argv[1]):
    if l.startswith("OR arm=") and " o=" in l:
        d = dict(re.findall(r"(\w+)=([^\s|]+)", l))
        R[d["arm"]][d["var"]].append(d)
m = lambda v, k: st.median(float(d[k].rstrip("ms")) for d in v)
idle = lambda v: f"{sum(int(d['idle_eps'].split('/')[0]) for d in v)}/{sum(int(d['idle_eps'].split('/')[1]) for d in v)}"
print("arm | o default / k2 / k2min | k2/def k2min/def | util default / k2min | idle epochs default / k2 / k2min | W/BDP default / k2min")
for arm in sorted(R):
    v = R[arm]
    if not all(x in v for x in ("default", "k2", "k2min")):
        continue
    od, o2, om = (m(v[x], "o") for x in ("default", "k2", "k2min"))
    rat = lambda a: f"{a/od:.2f}" if od > 0.01 else "-"
    print(f"{arm} | {od:+.4f} / {o2:+.4f} / {om:+.4f} | {rat(o2)} {rat(om)} | {m(v['default'],'util'):.4f} / {m(v['k2min'],'util'):.4f} | "
          f"{idle(v['default'])} / {idle(v['k2'])} / {idle(v['k2min'])} | {m(v['default'],'wbdp'):.2f} / {m(v['k2min'],'wbdp'):.2f}")
od = lambda a, x: m(R[a][x], "o")
j0 = [a for a in R if any(a.startswith(p) for p in ("c2_none", "c2_snd", "c2_rcv", "c1_", "al_ba_none"))]
print("\nrule (§5.4):")
print(f" o(c2_both) k2min/default = {od('c2_both','k2min')/od('c2_both','default'):.3f} (<= 0.5)")
print(f" min o on J=0 arms under k2min = {min(od(a,'k2min') for a in j0):+.4f} (>= -0.010)")
print(f" util c2_both k2min - default = {m(R['c2_both']['k2min'],'util') - m(R['c2_both']['default'],'util'):+.4f} (>= -0.005)")
print(f" idle c2w_both default {idle(R['c2w_both']['default'])} k2min {idle(R['c2w_both']['k2min'])} (<= default + 3)")
