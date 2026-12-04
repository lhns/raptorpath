"""Per-arm static store maps from stored VM rows (s56, s60a, s60b, s54b).

Usage: python -I maps.py <extracted-root> > maps.out
<extracted-root> holds s56/ s60a/ s60b/ s54/ as unpacked from docs/l1-raw/*/*diag-ld.tgz.

Per row, sender (client) log, LATE window (t >= 15 s; c1s t >= 5 s):
  lam_i  = per-path first-source placements per second ([C8CONV-S] sp= deltas), source units;
  wrtt_i = median quinn smoothed wire RTT ([DIAG] p<i> wrtt=, ms);
  artt_i = median app-echo RTT ([DIAG] p<i> rtt=, ms);
  rtp_i  = median Copa min_rtt (the shipped law's time input, ms);
  goodput = driver mean_mbps.
Arm value = median over rows. Output is one line per arm, parsed by holdtime.py.
c1 rows with quinn's window below the BDP (1 Gbit/s x 2 ms = 250 kB) on > 10 % of [DIAG] ticks at t >= 1 s
are QUINN-COLLAPSE (status 41b erratum; rep56-score's rule) and are left out of every arm, as the s56 score does.
"""
import sys, os, re, glob, statistics as st

ROOT = sys.argv[1]
SETS = [("s56", "s56/run/rep56/diag-ld"), ("s60a", "s60a/diag-ld"), ("s60b", "s60b/diag-ld"),
        ("s54b", "s54/diag-ld")]
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s")
PATH = re.compile(r"(p\d):infl=.*?rtt=(\d+)/wrtt=(\d+)/rtp(\d+)ms")
CONV = re.compile(r"(p\d):sp=(\d+)")


def row(path):
    cell = os.path.basename(path).split("@")[0]
    late = 5.0 if cell.startswith("c1") else 15.0
    t = None
    conv = []          # (t, {p: sp})
    per = {}           # p -> lists
    qt = qlow = 0      # c1 quinn-collapse flag
    for line in open(path, errors="replace"):
        m = DIAG.search(line)
        if m:
            t = float(m.group(1))
            if cell.startswith("c1") and t >= 1.0:
                for q in re.findall(r"qcwnd=(\d+)", line):
                    qt += 1
                    qlow += int(q) < 250_000
            if t >= late:
                for p, r, w, rp in PATH.findall(line):
                    d = per.setdefault(p, {"artt": [], "wrtt": [], "rtp": []})
                    d["artt"].append(int(r)); d["wrtt"].append(int(w)); d["rtp"].append(int(rp))
            continue
        if "[C8CONV-S]" in line and t is not None and t >= late:
            conv.append((t, {p: int(v) for p, v in CONV.findall(line)}))
    if len(conv) < 8 or (qt and qlow / qt > 0.10):
        return None
    # rate over the LATE span, stopping at the last tick whose total still grows (source end)
    tot = [sum(c.values()) for _, c in conv]
    end = max(i for i in range(len(tot)) if tot[i] > tot[0]) if tot[-1] > tot[0] else 0
    end = max(1, end - 2)
    t0, c0 = conv[0]
    t1, c1 = conv[end]
    if t1 - t0 < 2.0:
        return None
    lam = {p: (c1.get(p, 0) - c0.get(p, 0)) / (t1 - t0) for p in c1}
    drv = path[:-len("-c.log")] + "-drv.out"
    gp = None
    if os.path.exists(drv):
        m = re.search(r'"mean_mbps":([\d.]+)', open(drv, errors="replace").read())
        gp = float(m.group(1)) if m else None
    med = {p: {k: st.median(v) for k, v in d.items() if v} for p, d in per.items()}
    return cell, lam, med, gp


arms = {}
for tag, sub in SETS:
    for f in sorted(glob.glob(os.path.join(ROOT, sub, "*-c.log"))):
        name = os.path.basename(f)
        arm = name.split("@def-")[1].split("-s")[0]
        r = row(f)
        if r is None:
            continue
        cell, lam, med, gp = r
        arms.setdefault((tag, cell, arm), []).append((lam, med, gp))

for (tag, cell, arm), rows in sorted(arms.items()):
    ps = sorted({p for lam, _, _ in rows for p in lam})
    out = [f"{tag} {cell} {arm} n={len(rows)}"]
    gps = [g for _, _, g in rows if g]
    out.append(f"gp={st.median(gps):.1f}" if gps else "gp=-")
    for p in ps:
        lam = st.median([l.get(p, 0.0) for l, _, _ in rows])
        def m(k):
            v = [md[p][k] for _, md, _ in rows if p in md and k in md[p]]
            return st.median(v) if v else float("nan")
        out.append(f"{p}:lam={lam:.0f},wrtt={m('wrtt'):.1f},artt={m('artt'):.1f},rtp={m('rtp'):.1f}")
    print(" ".join(out))
