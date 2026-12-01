"""Share of [SPAN] ticks (t >= 2 s) with rsat=1.0000 (r_sat's no-cap fallback), and the
anchor bound on those ticks. usage: python -I rsat1.py <dir> <glob>"""
import sys, os, re, glob
from collections import Counter
def kv(line, k):
    m = re.search(r'(?:^|\s)' + re.escape(k) + r'=([^\s\]]+)', line); return m.group(1) if m else None
n = 0; one = Counter(); rest = Counter()
for c in glob.glob(os.path.join(sys.argv[1], sys.argv[2])):
    for line in open(c, errors='replace'):
        if line.startswith('[SPAN]') and 'rsat=' in line and float(kv(line, 't').rstrip('s')) >= 2:
            n += 1; b = kv(line, 'rlaw').split(',')[0].split('/')[1]
            (one if float(kv(line, 'rsat')) >= 1.0 else rest)[b] += 1
print(f"ticks {n}: rsat=1 share {sum(one.values())/n:.3f} bounds there {dict(one)}; rsat<1 bounds {dict(rest)}")
