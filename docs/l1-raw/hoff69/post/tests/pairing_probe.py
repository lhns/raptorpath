"""Which [QCC] line describes a [DIAG] tick? At ProbeRtt ticks qcwnd = 0.75*qbw*qrt_us (f*b^*m^); test QCC(k-1), QCC(k), QCC(k+1), leg 0.
usage: python -I pairing_probe.py <c.log>..."""
import re, sys
for f in sys.argv[1:]:
    seq = []   # ('D', t, W) / ('Q', t, mode, qbw, qrt)
    for l in open(f, errors='replace'):
        m = re.match(r'\[DIAG\] t=([0-9.]+)s', l)
        if m:
            w = re.search(r'qcwnd=(\d+)', l); seq.append(('D', float(m.group(1)), int(w.group(1)) if w else None)); continue
        m = re.match(r'\[QCC\] t=([0-9.]+)s p0:qm=(\w) qrt_us=(\d+) .*?qbw=(\d+)', l)
        if m: seq.append(('Q', float(m.group(1)), m.group(2), int(m.group(4)), int(m.group(3))))
    D = [i for i, x in enumerate(seq) if x[0] == 'D']
    hits = {'k-1': 0, 'k': 0, 'k+1': 0}; n = 0; modes = {'k-1': [], 'k': [], 'k+1': []}
    for j, i in enumerate(D):
        W = seq[i][2]
        if W is None: continue
        prevq = next((seq[x] for x in range(i - 1, -1, -1) if seq[x][0] == 'Q'), None)
        nexts = [seq[x] for x in range(i + 1, len(seq)) if seq[x][0] == 'Q'][:2]
        cand = {'k-1': prevq, 'k': nexts[0] if nexts else None, 'k+1': nexts[1] if len(nexts) > 1 else None}
        pr = {k: (abs(0.75 * q[3] * q[4] / 1e6 - W) <= 2) if q else False for k, q in cand.items()}
        if any(pr.values()):
            n += 1
            for k in pr:
                hits[k] += pr[k]; modes[k].append(cand[k][2] if cand[k] else '-')
    print(f.split('@def-')[1][:14], 'ProbeRtt-shaped ticks', n, hits, {k: ''.join(v) for k, v in modes.items()})
