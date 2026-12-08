"""The displacement ratio D from the sim_full_price dumps (full-term-research.md section 5).
usage: python -I d_read.py <dump dir> <realtime-goodput-098 dir (read.py)>
Prints per (cell family, seed) the per-floor rates and D = -slope(source rate vs repair rate), least squares."""
import glob, os, re, sys
sys.path.insert(0, sys.argv[2])
import read as R
def rates(p):
    diag, hoff, eb = R.parse(p)
    r = R.row(diag, hoff, eb, 0)
    end = r['end']
    a, b = R.at(diag, 2.0), R.at(diag, end)
    dt = end - 2.0
    if dt <= 0.5: return None
    fs = []
    data, prev = True, 0
    for ln in open(p, encoding='utf-8', errors='replace'):
        if ln.startswith('[DIAG]'):
            m = re.search(r' cum=(\d+)/', ln)
            if m:
                s = int(m.group(1)); data = s >= prev
                if data: prev = s
        elif ln.startswith('[HOFF]') and data and ' p0[' in ln:
            t = float(R.T_RE.search(ln).group(1)); m = re.search(r' full_share=([0-9.]+)', ln)
            if m and 2.0 <= t <= end: fs.append(float(m.group(1)))
    return dict(src=(b[1] - a[1]) / dt, cod=(b[2] - a[2]) / dt, io=R.inorder_ms(diag, 2.0, end), sb=r['spare_bind'], fs=R.med(fs))
def slope(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx if sxx > 0 else float('nan')
res = {}
for p in glob.glob(os.path.join(sys.argv[1], '*.log')):
    cell, seed = os.path.basename(p)[:-4].rsplit('-', 1)
    fam, fl = cell.rsplit('_f', 1)
    r = rates(p)
    if r: res.setdefault((fam, seed), []).append((float(fl), r))
for (fam, seed), rows in sorted(res.items()):
    rows.sort()
    for lim, lab in ((0.31, 'r_f<=0.3'), (1.0, 'all')):
        sel = [r for f, r in rows if f <= lim]
        if len(sel) >= 3:
            d = -slope([r['cod'] for r in sel], [r['src'] for r in sel])
            print(f"D {fam:<10} seed={seed} {lab:<8} D={d:.3f} n={len(sel)}")
    for f, r in rows:
        print(f"  {fam:<10} seed={seed} r_f={f:<4} src={r['src']:.0f}/s cod={r['cod']:.0f}/s cod/src={r['cod']/r['src']:.3f} sum={r['src']+r['cod']:.0f}/s inorder={r['io']:.1f}ms spare_bind={r['sb']:.3f} full_share={r['fs']:.3f}")
