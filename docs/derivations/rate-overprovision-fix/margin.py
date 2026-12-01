"""C10 margin gauge from final [DIAG] lines: margin = cod - pslot (S2 rows, no copies);
per firing gap report (mpr rep), and against retx. usage: python -I margin.py <dir> <glob>"""
import sys, os, re, glob, statistics as st
def kv(line, k):
    m = re.search(r'(?:^|\s|\[)' + re.escape(k) + r'=([^\s\]]+)', line); return m.group(1) if m else None
out = []
for c in sorted(glob.glob(os.path.join(sys.argv[1], sys.argv[2]))):
    last = None
    for line in open(c, errors='replace'):
        if line.startswith('[DIAG]') and ' cum=' in line: last = line
    src, cod = map(int, kv(last, 'cum').split('/')[:2]); ps = kv(last, 'pslot'); ps = int(ps) if ps else 0
    rep = int(re.search(r'mpr\[rep=(\d+)', last).group(1)); retx = int(kv(last, 'retx'))
    out.append(((cod - ps) / rep, (cod - ps) / src, retx / rep))
print(f"rows {len(out)}: margin per gap report p50 {st.median(o[0] for o in out):.3f} [{min(o[0] for o in out):.3f}-{max(o[0] for o in out):.3f}]"
      f"  margin per source p50 {st.median(o[1] for o in out):.4f}  resends per report p50 {st.median(o[2] for o in out):.3f}")
