"""Step 1c (full-term-research.md section 16): the displacement ratio from the staged datagrams per kind at the
socket ([HOFF] kc= / kb=: first, resend, repair, control), and the byte balance.
usage: python -I kinds_read.py <sweep dir> <realtime-goodput-098 dir> <pace> <cell>"""
import glob, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import read as R
def kinds(p):
    diag, hoff, eb = R.parse(p); end = R.row(diag, hoff, eb, 0)['end']
    k0 = k1 = None; t0 = t1 = None; data, prev = True, 0
    for ln in open(p, encoding='utf-8', errors='replace'):
        if ln.startswith('[DIAG]'):
            m = re.search(r' cum=(\d+)/', ln)
            if m:
                s = int(m.group(1)); data = s >= prev
                if data: prev = s
        elif ln.startswith('[HOFF]') and data and ' p0[' in ln:
            t = float(R.T_RE.search(ln).group(1))
            m = re.search(r' kc=(\d+)/(\d+)/(\d+)/(\d+) kb=(\d+)/(\d+)/(\d+)/(\d+)', ln)
            if m and t >= 2.0 and t <= end:
                v = [int(x) for x in m.groups()]
                if k0 is None: k0, t0 = v, t
                k1, t1 = v, t
    if not k0 or t1 <= t0: return None
    dt = t1 - t0
    return [(k1[i] - k0[i]) / dt for i in range(8)]
out, pace, cell = sys.argv[1], sys.argv[3], sys.argv[4]
rows = []
for d in sorted(glob.glob(os.path.join(out, f'{pace}-*'))):
    cap = d.rsplit('-', 1)[1]
    v = [kinds(p) for p in glob.glob(os.path.join(d, f'{cell}-*.log'))]
    v = [x for x in v if x]
    if v:
        m = [st.median(x[i] for x in v) for i in range(8)]
        rows.append((cap, m))
        print(f"{pace} {cell} cap={cap:<5} first={m[0]:.0f}/s resend={m[1]:.0f}/s repair={m[2]:.0f}/s ctrl={m[3]:.0f}/s  bytes: first={m[4]*8/1e6:.2f} resend={m[5]*8/1e6:.2f} repair={m[6]*8/1e6:.2f} ctrl={m[7]*8/1e6:.3f} total={sum(m[4:8])*8/1e6:.2f} Mbit/s  dgrams={sum(m[0:4]):.0f}/s")
a = next(m for c, m in rows if c == '0.04'); b = next(m for c, m in rows if c == 'none')
d_first = -(b[0] - a[0]) / (b[2] - a[2]); d_fr = -((b[0] + b[1]) - (a[0] + a[1])) / (b[2] - a[2])
db = -((b[4] + b[5]) - (a[4] + a[5])) / (b[6] - a[6])
print(f"D {pace} {cell} cap 0.04 -> none: first-sends {d_first:.3f}, first+resend {d_fr:.3f}, in bytes (first+resend per repair byte) {db:.3f}")
