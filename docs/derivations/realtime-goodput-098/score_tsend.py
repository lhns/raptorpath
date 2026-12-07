"""Score a T-send screen (realtime-goodput-098 sections 7.4 and 7.6) from read.py ROW output.
usage: python -I score.py <rows file> <seeds>"""
import sys, statistics as st
R = {}
for l in open(sys.argv[1]):
    if l.startswith('ROW'):
        d = dict(kv.split('=', 1) for kv in l.split()[1:]); R[(d['dir'], d['cell'], d['seed'])] = d
S = sys.argv[2].split(',')
print('outcomes', set(d['outcome'] for d in R.values()), len(R))
g = lambda a, c, s, k: float(R[(a, c, s)][k])
print('E1 cand', [g('cand', 'r_s', s, 'first_cap') for s in S], 'base', [g('base', 'r_s', s, 'first_cap') for s in S])
gS = [g('base', 'r_s', s, 'virt') / g('cand', 'r_s', s, 'virt') for s in S]
gL = [g('base', 'r_leg', s, 'virt') / g('cand', 'r_leg', s, 'virt') for s in S]
G1 = [0.9664 * x for x in gS]; G2 = [0.9664 * a / b for a, b in zip(gS, gL)]
f = lambda v: [round(x, 3) for x in v]
print('gS', f(gS), 'G1', f(G1), round(st.median(G1), 3)); print('gL', f(gL), 'G2', f(G2), round(st.median(G2), 3))
print('G3', [g('cand', 'r_s', s, 'cps02') for s in S], 'base', [g('base', 'r_s', s, 'cps02') for s in S])
D1 = [g('cand', 'r_s', s, 'inorder_ms') / g('base', 'r_s', s, 'inorder_ms') for s in S]
print('D1', f(D1), round(st.median(D1), 3), [g(a, 'r_s', s, 'inorder_ms') for a in ('base', 'cand') for s in S])
for c, ref in [('r_s_d49', 'r_s'), ('r_s_d51', 'r_s'), ('a_s_d049', 'a_s'), ('a_s_d051', 'a_s')]:
    for s in S:
        gp = g('cand', ref, s, 'virt') / g('cand', c, s, 'virt') - 1
        cs, cr = g('cand', c, s, 'cs_whole'), g('cand', ref, s, 'cs_whole')
        sb = g('cand', c, s, 'spare_bind') - g('cand', ref, s, 'spare_bind')
        print('C1x', c, s, f'{gp:+.4f} dcs={cs-cr:+.5f} dsb={sb:+.4f}', abs(gp) <= .02 and abs(cs-cr) <= max(.02*cr, .002) and abs(sb) <= .05)
print('C2x', [g('cand', 'x_auto_d50', s, 'spare_bind') for s in S], [g('cand', 'r_s', s, 'spare_bind') for s in S])
for c in ['a_s', 'a_s_d049', 'a_s_d051', 'k_s', 'rho_nl_s']:
    for s in S:
        b, n = R[('base', c, s)], R[('cand', c, s)]
        diff = [k for k in b if k not in ('dir', 'first_cap') and b[k] != n[k]]
        gp = float(b['virt']) / float(n['virt']) - 1; dcs = float(n['cs_whole']) - float(b['cs_whole'])
        print('I1/R1', c, s, 'identical-but-first_cap' if not diff else f'{gp:+.4f} dcs={dcs:+.5f}', abs(gp) <= .005 and abs(dcs) <= .002)
for s in S:
    gp = g('base', 'p70_s', s, 'virt') / g('cand', 'p70_s', s, 'virt') - 1
    print('H1', s, f'goodput {gp:+.4f} cs {g("base","p70_s",s,"cs_whole"):.4f}->{g("cand","p70_s",s,"cs_whole"):.4f}')
