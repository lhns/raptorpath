import sys, tarfile, re, os, glob, hashlib
from collections import Counter
QB = b"congestion controller: BBR (shipped default"
T = re.compile(rb"^\[DIAG\] t=([\d.]+)s .*? np=(\d+) np_act=(\d+) ", re.M)
seen = set(); anyfile = Counter(); ex = []; when = Counter(); rows_mid = 0; n = 0
for a in sorted(glob.glob(os.path.join(sys.argv[1], "**", "*.tgz"), recursive=True)):
    with tarfile.open(a, "r:gz") as tf:
        for m in tf:
            b = os.path.basename(m.name)
            if not m.isfile() or not b.endswith(".log"): continue
            d = tf.extractfile(m).read()
            c = d.count(b"marking inactive")
            if c: anyfile[b.split("@")[0] + ("-c" if b.endswith("-c.log") else "-s")] += 1
            if not (b.startswith("c8-") and b.endswith("-c.log")) or QB not in d: continue
            h = hashlib.sha256(d).hexdigest()
            if h in seen: continue
            seen.add(h); ts = T.findall(d)
            if len(ts) < 10: continue
            n += 1; last = float(ts[-1][0])
            low = [(float(x[0]), int(x[1]), int(x[2])) for x in ts if int(x[2]) < int(x[1])]
            for t, _, _ in low: when["first 6 s" if t < 6 else ("last 6 s" if t > last - 6 else "mid")] += 1
            if any(6 <= t <= last - 6 for t, _, _ in low):
                rows_mid += 1
                if len(ex) < 4: ex.append((a[-40:], b, [x for x in low if 6 <= x[0] <= last - 6][:6], last))
print("files with 'marking inactive' by cell/side:", dict(anyfile))
print("rows", n, "np_act<np ticks by phase:", dict(when), "rows with such a tick in [6, last-6]:", rows_mid)
for e in ex: print("  ", e)
