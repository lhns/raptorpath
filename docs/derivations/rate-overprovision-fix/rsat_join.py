"""Per-tick join of [SPAN] rsat= with the nearest earlier [DIAG] rtt= and plu= (Stage A S2 rows).
Bins ticks by rtt and by plu; prints the median rsat per bin. usage: python -I rsat_join.py <dir> <glob>"""
import sys, os, re, glob, statistics as st
from collections import defaultdict
def kv(line, k):
    m = re.search(r'(?:^|\s)' + re.escape(k) + r'=([^\s\]]+)', line); return m.group(1) if m else None
byrtt = defaultdict(list); byplu = defaultdict(list); pairs = []
for c in sorted(glob.glob(os.path.join(sys.argv[1], sys.argv[2]))):
    rtt = plu = None
    for line in open(c, errors='replace'):
        if line.startswith('[DIAG]') and ' rtt=' in line:
            rtt = float(kv(line, 'rtt').rstrip('ms')); p = kv(line, 'plu'); plu = float(p) if p else None
        elif line.startswith('[SPAN]') and 'rsat=' in line and rtt is not None and plu is not None:
            t = float(kv(line, 't').rstrip('s'))
            if t < 2: continue
            rs = float(kv(line, 'rsat'))
            if rs >= 1.0: continue
            byrtt[min(int(rtt // 100) * 100, 900)].append(rs)
            byplu[round(min(plu, 0.2), 2)].append(rs)
            pairs.append((rtt, plu, rs))
print('rsat median by rtt bin (ms):', ' '.join(f'{k}:{st.median(v):.3f}(n{len(v)})' for k, v in sorted(byrtt.items())))
print('rsat median by plu (2 dp):', ' '.join(f'{k}:{st.median(v):.3f}(n{len(v)})' for k, v in sorted(byplu.items()) if len(v) >= 10))
