"""Post-data (68v section 16): sender-loop busy time per GB, the F3 witness named in section 12.3.
Sums busy_us over every client [DIAG] line of each row; 600 MB per row (ld.log bytes=600000000).
Run: python -I busy.py <extracted diag-ld dir>"""
import collections, glob, os, re, statistics, sys

rows = collections.defaultdict(list)
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*-c.log"))):
    m = re.search(r"def-([GTY])([KA]\d)-s42-r(\d)", f)
    if not m:
        continue
    arm, cell, _ = m.groups()
    s = 0
    with open(f, errors="replace") as fh:
        for ln in fh:
            if ln.startswith("[DIAG]"):
                x = re.search(r"busy_us=(\d+)", ln)
                if x:
                    s += int(x.group(1))
    rows[(cell, arm)].append(s / 1e6 / 0.6)
name = {"G": "GATE(CAND)", "T": "T-twin(CAND)", "Y": "BASE"}
for (cell, arm), v in sorted(rows.items()):
    print(f"{cell} {name[arm]:<13} busy s/GB rows={[round(x, 3) for x in v]} median={statistics.median(v):.3f}")
