# quinn-stamp-main review script (Fable's an*.py, kept as run). usage: python -I c8lpoll.py <args in quinn-stamp-main.md §4>
import os, re, sys, glob
from collections import defaultdict, Counter
root = sys.argv[1]
TASK = re.compile(r"^\[TASK\] phase=(\w+) side=client run=1 task=(qep-client-p\d+) polls=(\d+) cpu_us=(\d+) wall_us=(\d+) .*?asl_vol_us=(\d+) asl_inv_us=(\d+) asl_none_us=(\d+) vcsw=(\d+) ivcsw=(\d+) .*?wall_s=([\d.]+)(?: long_polls=(\d+) max_poll_us=(\d+))?")
LP = re.compile(r"^\[LPOLL\] side=client task=(qep-client-p\d+) end_unix_us=(\d+) wall_us=(\d+) cpu_us=(\d+) vcsw=(\d+) ivcsw=(\d+)")
phases = Counter(); rows = []
for d in ["lag-diag/diag", "lag-diag2/diag", "sk-step0/diag"]:
    for f in sorted(glob.glob(os.path.join(root, d, "*-c.log"))):
        T = defaultdict(dict); L = defaultdict(list)
        for x in open(f, encoding="utf-8", errors="replace"):
            m = TASK.match(x)
            if m:
                ph = m.group(1); phases[ph] += 1
                T[m.group(2)][ph] = dict(polls=int(m.group(3)), ai=int(m.group(7)), an=int(m.group(8)), ws=float(m.group(11)), lp=int(m.group(12) or 0), mx=int(m.group(13) or 0))
            m = LP.match(x)
            if m: L[m.group(1)].append((int(m.group(2)), int(m.group(3)), int(m.group(4))))
        for t in T: rows.append((f, t, T[t], L[t]))
print("phases seen:", dict(phases))
n = len(rows); print("path-rows", n)
x = [r for r in rows if "xfer" in r[2]]
print("xfer long_polls>0:", sum(1 for r in x if r[2]["xfer"]["lp"] > 0), " max_poll>=1000:", sum(1 for r in x if r[2]["xfer"]["mx"] >= 1000), " max_poll>=2000:", sum(1 for r in x if r[2]["xfer"]["mx"] >= 2000))
print("sum xfer long_polls:", sum(r[2]["xfer"]["lp"] for r in x), " LPOLL entries:", sum(len(r[3]) for r in rows))
print("path-rows with an LPOLL entry >=2000:", sum(1 for r in rows if any(w >= 2000 for _, w, _ in r[3])), " max>=2000 but no LPOLL>=2000:", sum(1 for r in x if r[2]["xfer"]["mx"] >= 2000 and not any(w >= 2000 for _, w, _ in r[3])))
print("max>=1000 but xfer long_polls==0:", sum(1 for r in x if r[2]["xfer"]["mx"] >= 1000 and r[2]["xfer"]["lp"] == 0))
tot_off = sum(r[2]["xfer"]["ai"] + r[2]["xfer"]["an"] for r in x); lp_off = sum(w - c for r in rows for _, w, c in r[3])
print(f"c8 total in-poll off-CPU (xfer) {tot_off/1e3:.0f} ms; of which in LPOLL polls (>=1 ms) {lp_off/1e3:.0f} ms = {lp_off/tot_off:.2f}")
pp = sorted((r[2]["xfer"]["ai"] + r[2]["xfer"]["an"]) / r[2]["xfer"]["polls"] for r in x)
print(f"c8 off-CPU per poll us: p10/p50/p90 {pp[len(pp)//10]:.2f}/{pp[len(pp)//2]:.2f}/{pp[9*len(pp)//10]:.2f}")
# same without long polls
pp2 = sorted((r[2]["xfer"]["ai"] + r[2]["xfer"]["an"] - sum(w - c for _, w, c in r[3])) / r[2]["xfer"]["polls"] for r in x)
print(f"c8 off-CPU per poll us excluding LPOLL polls: p50 {pp2[len(pp2)//2]:.2f}")
