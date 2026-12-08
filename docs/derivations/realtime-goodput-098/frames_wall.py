"""F2's own reading (sender ticks, t - t_src(ack)) on three windows per seed: registered (from cum src >= 72 000),
common wall-clock (the intersection of both arms' frame phases, same t0/t1 for both), and per-tick SE.
usage: python -I wall.py <read.py dir> <out dir>@<seeds> ..."""
import sys, os, bisect, statistics as st
sys.path.insert(0, sys.argv[1]); import read as R
def ticks(diag, t0, t1):
    T = [d[0] for d in diag]; S = [d[1] for d in diag]; out = []
    for t, s, c, a in diag:
        if a <= 0 or not (t0 <= t <= t1): continue
        i = bisect.bisect_left(S, a)
        if i == 0 or i >= len(S): continue
        s0, s1 = S[i-1], S[i]
        out.append(1e3 * (t - (T[i-1] + (T[i]-T[i-1]) * ((a-s0)/(s1-s0) if s1 > s0 else 0))))
    return out
def win(diag):
    f0 = next(x for x in diag if x[1] >= 72000)[0]
    end = max(b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1])
    return f0, end
for spec in sys.argv[2:]:
    d, seeds = spec.rsplit('@', 1)
    for cell in ('f400_s', 'f200_s'):
        for sd in seeds.split(','):
            D = {a: R.parse(os.path.join(d, a, 'dump', f'{cell}-{sd}.log'))[0] for a in ('base', 'cand')}
            W = {a: win(D[a]) for a in D}
            c0, c1 = max(W['base'][0], W['cand'][0]), min(W['base'][1], W['cand'][1])
            reg = {a: ticks(D[a], *W[a]) for a in D}; com = {a: ticks(D[a], c0, c1) for a in D}
            se = lambda v: st.stdev(v) / len(v) ** .5
            m = lambda v: sum(v) / len(v)
            print(f'WALL {os.path.basename(d)} {cell}-{sd} registered: base {m(reg["base"]):.1f}±{se(reg["base"]):.1f} (n{len(reg["base"])}) '
                  f'cand {m(reg["cand"]):.1f}±{se(reg["cand"]):.1f} ratio {m(reg["cand"])/m(reg["base"]):.3f} | '
                  f'common wall {c0:.2f}-{c1:.2f}s: base {m(com["base"]):.1f} cand {m(com["cand"]):.1f} ratio {m(com["cand"])/m(com["base"]):.3f} | '
                  f'tick sd base {st.stdev(reg["base"]):.1f} cand {st.stdev(reg["cand"]):.1f} ms')
