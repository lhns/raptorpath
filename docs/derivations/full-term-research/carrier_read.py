"""Step 1b (full-term-research.md section 7): per run, the source / repair / resend symbol rates and the wire
(client-to-server UDP packets and bytes per second, the packet-size modes) over the sending phase.
usage: python -I carrier_read.py <dump dir> <realtime-goodput-098 dir (read.py)> [prefix]"""
import collections, glob, os, re, sys
sys.path.insert(0, sys.argv[2])
import read as R
pref = sys.argv[3] if len(sys.argv) > 3 else 'car_'
def slope(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx if sxx > 0 else float('nan')
def retx_at(path, t):
    last = 0
    for ln in open(path, encoding='utf-8', errors='replace'):
        if ln.startswith('[DIAG]'):
            m = re.search(r' cum=(\d+)/', ln); tt = float(R.T_RE.search(ln).group(1))
            r = re.search(r' retx=(\d+)', ln)
            if tt <= t + 1e-9 and r: last = max(last, int(r.group(1)))
    return last
rows = collections.defaultdict(list)
for p in sorted(glob.glob(os.path.join(sys.argv[1], pref + '*.log'))):
    cell, seed = os.path.basename(p)[:-4].rsplit('-', 1)
    fam, fl = cell.rsplit('_f', 1)
    diag, hoff, eb = R.parse(p); r = R.row(diag, hoff, eb, 0); end = r['end']
    a, b = R.at(diag, 2.0), R.at(diag, end); dt = end - 2.0
    if dt <= 0.5: continue
    x = dict(f=float(fl), src=(b[1] - a[1]) / dt, cod=(b[2] - a[2]) / dt, retx=(retx_at(p, end) - retx_at(p, 2.0)) / dt, io=R.inorder_ms(diag, 2.0, end))
    tp = p[:-4] + '.trace'
    if os.path.exists(tp):
        n = byt = 0; modes = collections.Counter()
        for ln in open(tp, encoding='utf-8', errors='replace'):
            f = ln.split()
            if len(f) > 5 and f[1] == 'TX' and f[2] == 'c>s':
                t = int(f[0]) / 1e6
                if 2.0 <= t <= end:
                    L = int(f[5][4:]); n += 1; byt += L; modes[L // 100 * 100] += 1
        x.update(pk=n / dt, by=byt / dt, modes=' '.join(f'{k}:{v}' for k, v in modes.most_common(3)))
    rows[(fam, seed)].append(x)
for (fam, seed), xs in sorted(rows.items()):
    xs.sort(key=lambda x: x['f'])
    sel = [x for x in xs if x['f'] >= 0.1]
    if len(sel) >= 2:
        dsym = -(sel[-1]['src'] - sel[0]['src']) / (sel[-1]['cod'] - sel[0]['cod'])
        line = f"CAR {fam:<11} seed={seed} D(0.1->0.4)={dsym:.3f}"
        if 'by' in sel[0]:
            line += f" wire_bytes {sel[0]['by']/1e6*8:.2f}->{sel[-1]['by']/1e6*8:.2f} Mbit/s packets {sel[0]['pk']:.0f}->{sel[-1]['pk']:.0f}/s"
        line += f" retx/s {sel[0]['retx']:.0f}->{sel[-1]['retx']:.0f}"
        print(line)
    for x in xs:
        extra = f" pk/s={x['pk']:.0f} Mbit/s={x['by']*8/1e6:.2f} modes={x['modes']}" if 'by' in x else ''
        print(f"   {fam:<11} seed={seed} r_f={x['f']:<4} src={x['src']:.0f} cod={x['cod']:.0f} retx={x['retx']:.0f} inorder={x['io']:.1f}ms{extra}")
