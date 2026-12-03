import sys, tarfile, re, os, glob, hashlib
QB = b"congestion controller: BBR (shipped default"
T = re.compile(rb"^\[DIAG\] t=([\d.]+)s .*? np=(\d+) np_act=(\d+) ", re.M)
seen = set(); rows = marks = marks_c = dead = 0; lowact = 0; warn_rows = 0; dup = 0
for a in sorted(glob.glob(os.path.join(sys.argv[1], "**", "*.tgz"), recursive=True)):
    with tarfile.open(a, "r:gz") as tf:
        for m in tf:
            b = os.path.basename(m.name)
            if not (b.startswith("c8-") and b.endswith("-c.log")) or not m.isfile(): continue
            d = tf.extractfile(m).read()
            if QB not in d: continue
            ts = T.findall(d)
            if len(ts) < 10: continue
            h = hashlib.sha256(d).hexdigest()
            if h in seen: dup += 1; continue
            seen.add(h)
            rows += 1
            last = float(ts[-1][0])
            marks += int(last // 10); marks_c += int(max(last - 12, 0) // 10)
            dead += d.count(b"marking inactive")
            warn_rows += (b" WARN" in d)
            # ticks where fewer paths are active than exist, before the last 2 s
            lowact += any(int(x[2]) < int(x[1]) and 2 < float(x[0]) < last - 2 for x in ts)
print("unique stock-quinn c8 rows", rows, "duplicates skipped", dup, "marks", marks, "marks with >=12 s of row left", marks_c,
      "'marking inactive'", dead, "rows with np_act<np mid-row", lowact, "rows with any WARN line", warn_rows)
