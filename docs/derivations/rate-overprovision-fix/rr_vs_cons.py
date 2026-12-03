"""Per row: source-weighted mean of the granted rr (weights = sources sent between [SPAN] ticks,
from the ack= field deltas as a proxy) and the debt readings, against consumed proactive slots/src.
usage: python -I rr_vs_cons.py <diag-ld dir> <glob>"""
import sys, os, re, glob, statistics as st
def kv(line, k):
    m = re.search(r'(?:^|\s)' + re.escape(k) + r'=([^\s\]]+)', line); return m.group(1) if m else None
for c in sorted(glob.glob(os.path.join(sys.argv[1], sys.argv[2]))):
    pts = []; last = None
    for line in open(c, errors='replace'):
        if line.startswith('[SPAN]'):
            pts.append((int(kv(line, 'win').strip('[]').split(',')[1]), float(kv(line, 'rr')), float(kv(line, 'debt'))))
        elif line.startswith('[DIAG]') and ' cum=' in line: last = line
    w = [(pts[i][0] - pts[i-1][0], pts[i][1]) for i in range(1, len(pts)) if pts[i][0] > pts[i-1][0]]
    tot = sum(a for a, _ in w); wr = sum(a * r for a, r in w) / tot
    src = int(kv(last, 'cum').split('/')[0]); ps = kv(last, 'pslot'); cod = int(kv(last, 'cum').split('/')[1])
    print(f"{os.path.basename(c)[:-6]}: src-weighted rr {wr:.4f}  pslot/src {int(ps)/src if ps else float('nan'):.4f}  cod/src {cod/src:.4f}  debt p50 {st.median([p[2] for p in pts]):.2f}")
