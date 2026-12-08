"""Steps 2b/2c (full-term-research.md sections 12 and 14): the knee model against the cap sweep.
MODEL=fixed (section 12: T_arq = 1.5 SRTT) or MODEL=hole (section 14: the hole wait, default).
usage: python -I knee_read.py <sweep out dir> <realtime-goodput-098 dir (read.py)>
<sweep out dir>/<pace>-<cap>/<cell>-<seed>.log  (pace: sat | 70, cap: number | none), r-<seed>.txt with RT098 lines."""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import read as R
EPS, RUN = 0.0253, 2.0
Q = 1 / RUN; P = EPS * Q / (1 - EPS); SIG2 = max(1.0, 1 + 2 * (1 - P - Q) / (P + Q))
D_OF = {'kn_rt': float(os.environ.get('D_RT', '1.12')), 'kn_a1': float(os.environ.get('D_A1', '0.76'))}   # D_RT=1.05 D_A1=1.02: D read at the socket (section 16)
DELTA_OF = {'kn_rt': 50.0, 'kn_a1': 0.5}
def phi(z): return 0.5 * math.erfc(-z / math.sqrt(2))
def pfec(r, W):
    if r <= 0: return 0.0
    num = r * (1 - EPS) - EPS
    if num <= 0: return 0.0
    return phi(math.sqrt(W) * num / math.sqrt(EPS * (1 - EPS) * (r + SIG2)))
def med(v):
    v = [x for x in v if x == x]; return st.median(v) if v else float('nan')
def run(p, nbytes):
    diag, hoff, eb = R.parse(p); r = R.row(diag, hoff, eb, 0); end = r['end']
    a, b = R.at(diag, 2.0), R.at(diag, end)
    rr = (b[2] - a[2]) / max(1, (b[1] - a[1]))
    ast, rtt, kb0, kb1 = [], [], None, None
    data, prev = True, 0
    for ln in open(p, encoding='utf-8', errors='replace'):
        if ln.startswith('[DIAG]'):
            m = re.search(r' cum=(\d+)/', ln)
            if m:
                s = int(m.group(1)); data = s >= prev
                if data: prev = s
            t = float(R.T_RE.search(ln).group(1))
            m = re.search(r' rtt=([0-9.]+)ms', ln)
            if data and m and t >= 2.0: rtt.append(float(m.group(1)))
        elif ln.startswith('[SPAN]') and data:
            t = float(R.T_RE.search(ln).group(1)); m = re.search(r' a_star=Some\((\d+)\)', ln)
            if m and 2.0 <= t <= end: ast.append(int(m.group(1)))
        elif ln.startswith('[HOFF]') and data and ' p0[' in ln:
            t = float(R.T_RE.search(ln).group(1))
            mc = re.search(r' kc=(\d+)/(\d+)/(\d+)/(\d+) kb=(\d+)/(\d+)/(\d+)/(\d+)', ln)
            if mc:
                v = [int(x) for x in mc.groups()]
                if t >= 2.0 and kb0 is None: kb0 = v
                if t <= end: kb1 = v
    h2 = None
    if kb0 and kb1:
        dc = [kb1[i] - kb0[i] for i in range(4)]; db = [kb1[i + 4] - kb0[i + 4] for i in range(4)]
        if dc[0] > 0 and dc[2] > 0: h2 = (db[0] / dc[0], db[2] / dc[2])
    xsrc = (b[1] - a[1]) / max(1e-9, end - 2.0)
    return dict(rr=rr, io=R.inorder_ms(diag, 2.0, end), end=end, W=med(ast), srtt=med(rtt), h2=h2, xsrc=xsrc)
out = sys.argv[1]
cells = sorted({os.path.basename(p).rsplit('-', 1)[0] for p in glob.glob(os.path.join(out, '*', '*.log'))})
for pace in ('sat', '70'):
    for cell in cells:
        pts = {}
        for d in glob.glob(os.path.join(out, f'{pace}-*')):
            cap = d.rsplit('-', 1)[1]
            for p in glob.glob(os.path.join(d, f'{cell}-*.log')):
                pts.setdefault(cap, []).append(run(p, 0))
        if 'none' not in pts: continue
        un = pts['none']
        W, srtt, dinf, rlaw = med([x['W'] for x in un]), med([x['srtt'] for x in un]), med([x['io'] for x in un]), med([x['rr'] for x in un])
        Tarq = 1.5 * srtt / 1e3 * 1e3   # ms
        xsrc = med([x['xsrc'] for x in un])
        Th = (srtt + 2.0 / 2) / (1 - EPS)   # ms: one round, half the 2 ms gap-report interval, lost resends repeat
        def dmodel(r):
            if os.environ.get('MODEL', 'hole') == 'fixed':
                return dinf + (1 - pfec(r, W)) * Tarq
            lam = (1 - pfec(r, W)) * xsrc / W / 1e3   # holes per ms
            if lam <= 0: return dinf
            return dinf + Th - (1 - math.exp(-lam * Th)) / lam
        r50 = EPS / (1 - EPS)
        r90 = next(r / 1000 for r in range(1, 1000) if pfec(r / 1000, W) >= 0.9)
        caps = sorted((float(c), v) for c, v in pts.items() if c != 'none')
        rows = [(med([x['rr'] for x in v]), med([x['io'] for x in v])) for _, v in caps]
        d0 = rows[0][1] if rows else float('nan')
        half = dinf + 0.5 * (d0 - dinf)
        knee = next((r for r, io in rows if io <= half), float('nan'))
        ok = sum(1 for r, io in rows if abs(dmodel(r) - io) <= 0.25 * io)
        # the derived rate: -d'/d = D/(delta (1 + D r)) on the upper side of the knee
        Dk, dl = D_OF.get(cell, 1.0), DELTA_OF.get(cell, 1.0)
        dfun = dmodel
        best = None
        for i in range(int(r50 * 1000) + 1, 600):
            r = i / 1000; h = 1e-4
            lhs = -(dfun(r + h) - dfun(r - h)) / (2 * h) / dfun(r); rhs = Dk / (dl * (1 + Dk * r))
            if lhs <= rhs: best = r; break
        print(f"KNEE[{os.environ.get('MODEL', 'hole')}] {cell} {pace}: inputs eps={EPS} sig2={SIG2:.2f} W={W} srtt={srtt:.1f}ms x_src={xsrc:.0f}/s T_h={Th:.1f}ms d_inf={dinf:.1f}ms r_law={rlaw:.3f} | knee pred [{r50:.3f}, {r90:.3f}] fitted {knee:.3f} "
              f"{'IN' if r50 - 0.01 <= knee <= r90 + 0.01 else 'OUT'} | shape {ok}/{len(rows)} within 25% | r*={best}")
        for (c, v), (r, io) in zip(caps, rows):
            print(f"   cap={c:<5} r={r:.3f} inorder_med={io:.1f} model={dmodel(r):.1f} seeds={len(v)}")
        h2 = [x['h2'] for v in pts.values() for x in v if x['h2']]
        if h2:
            print(f"   H2 bytes/datagram first={med([a for a, b in h2]):.1f} repair={med([b for a, b in h2]):.1f} ratio={med([b / a for a, b in h2]):.4f}")
