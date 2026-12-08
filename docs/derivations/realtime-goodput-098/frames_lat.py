"""Receiver [LAT] per-symbol wait over the frame phase: cumulative lines differenced from the first
line with n >= 70 000 (end of lead-in, symbol-indexed, same for both arms) to the last full line.
usage: python -I lat.py <out dir>@<seeds> ..."""
import sys, re, os, statistics as st
def lat(path):
    L = []
    for ln in open(path, encoding='utf-8', errors='replace'):
        if ln.startswith('[LAT] site=receiver'):
            g = lambda k: int((re.search(' ' + k + r'=(\d+)', ln) or [0, '0'])[1])
            L.append({k: g(k) for k in ('n', 'ax_n', 'ax_sum', 'rwxp_sum', 'rwsp_sum', 'rwrep_sum')})
    L = [x for x in L if x['n'] > 10]
    a = next(x for x in L if x['n'] >= 70000); b = L[-1]
    n = b['ax_n'] - a['ax_n']; nd = b['n'] - a['n']
    ax = (b['ax_sum'] - a['ax_sum']) / n / 1e3
    rw = sum(b[k] - a[k] for k in ('rwxp_sum', 'rwsp_sum', 'rwrep_sum')) / nd / 1e3
    return ax, rw, a['n'], b['n']
for spec in sys.argv[1:]:
    d, seeds = spec.rsplit('@', 1)
    for cell in ('f200_s', 'f400_s', 'f200_r4', 'f400_r4'):
        rat = []
        for sd in seeds.split(','):
            r = {arm: lat(os.path.join(d, arm, 'dump', f'{cell}-{sd}.log')) for arm in ('base', 'cand')}
            (ab, rb, n0, n1), (ac, rc, m0, m1) = r['base'], r['cand']
            wit = 70000 <= n0 <= 72000 and 70000 <= m0 <= 72000 and abs((m1 - m0) / (n1 - n0) - 1) <= 0.01
            rat.append((ac + rc) / (ab + rb))
            print(f'LAT {os.path.basename(d)} {cell}-{sd} syms {n0}..{n1}  base A_x={ab:.2f} R={rb:.2f} ms  cand A_x={ac:.2f} R={rc:.2f} ms  (A_x+R) cand/base={rat[-1]:.3f} witness={"ok" if wit else "INVALID"}')
        print(f'LAT {os.path.basename(d)} {cell} median cand/base={st.median(rat):.3f} seeds<=1.10: {sum(x <= 1.10 for x in rat)}/{len(rat)}')
