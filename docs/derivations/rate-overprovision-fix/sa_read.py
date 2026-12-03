"""Read VM batch 1 Stage A per-row logs (docs/l1-raw/vmb1/sa-diag-ld.tgz, extracted).
usage: python -I sa_read.py <diag-ld dir>
Per cell and arm: joint (anchor winner, bound) tick shares from [SPAN] rlaw=,
rr vs rsat, final [DIAG] cum src/cod, retx, and receiver [RFA]/[SUCC] counts."""
import sys, os, re, glob, statistics as st
from collections import Counter, defaultdict
d = sys.argv[1]
def kv(line, k):
    m = re.search(r'(?:^|\s)' + re.escape(k) + r'=([^\s\]]+)', line)
    return m.group(1) if m else None
rows = defaultdict(list)
for c in sorted(glob.glob(os.path.join(d, '*-c.log'))):
    base = os.path.basename(c)[:-6]
    cell, arm = re.match(r'(c\d-100)@def-(\w+)-s', base).groups()
    s = c[:-6] + '-s.log'
    joint = Counter(); rr = []; rs = []; debt = []
    last = None
    for line in open(c, errors='replace'):
        if line.startswith('[SPAN]') and 'rlaw=' in line:
            t = float(kv(line, 't').rstrip('s'))
            if t < 2.0: continue
            a = kv(line, 'rlaw').split(',')[0][2:]
            joint[a] += 1
            rr.append(float(kv(line, 'rr'))); rs.append(float(kv(line, 'rsat')))
            debt.append(float(kv(line, 'debt')))
        elif line.startswith('[DIAG]') and ' cum=' in line:
            last = line
    cum = kv(last, 'cum').split('/'); src, cod = int(cum[0]), int(cum[1])
    retx = int(kv(last, 'retx'))
    rfa = succ = None
    for line in open(s, errors='replace'):
        if line.startswith('[RFA]'): rfa = line
        if line.startswith('[SUCC]'): succ = line
    g = lambda L, k: int(kv(L, k)) if L and kv(L, k) not in (None, '-') else 0
    rows[(cell, arm)].append(dict(joint=joint, rr=rr, rs=rs, debt=debt, src=src, cod=cod, retx=retx,
        fill=g(rfa, 'fill_coded'), fsrc=g(rfa, 'fill_src'), pre=g(rfa, 'preempt_src'),
        repn=g(rfa, 'rep_n'), red=g(rfa, 'rep_redundant'), det=g(succ, 'det'),
        orig=g(succ, 'orig_n'), rep=g(succ, 'rep_n')))
for (cell, arm), R in sorted(rows.items()):
    J = Counter()
    for r in R: J.update(r['joint'])
    n = sum(J.values())
    med = lambda f: st.median([f(r) for r in R])
    print(f'{cell} {arm} rows={len(R)} ticks={n}')
    print('  joint winner/bound shares: ' + ' '.join(f'{k}={v/n:.3f}' for k, v in sorted(J.items())))
    if not n: print("  (no rlaw ticks: B0 binary)")
    allrr = [x for r in R for x in r['rr']]; allrs = [x for r in R for x in r['rs']]
    q = lambda v, p: sorted(v)[int(p * (len(v) - 1))] if v else float("nan")
    print(f'  rr p10/50/90 {q(allrr,.1):.3f}/{q(allrr,.5):.3f}/{q(allrr,.9):.3f}  rsat p50 {q(allrs,.5):.3f}')
    print(f'  med per src: cod {med(lambda r: r["cod"]/r["src"]):.4f} retx {med(lambda r: r["retx"]/r["src"]):.4f} '
          f'holes {med(lambda r: r["det"]/r["src"]):.4f} fill_coded {med(lambda r: r["fill"]/r["src"]):.4f} '
          f'preempt {med(lambda r: r["pre"]/r["src"]):.4f}')
    print(f'  med shares: holes closed by repair {med(lambda r: r["rep"]/max(r["det"],1)):.3f} '
          f'retx per hole {med(lambda r: r["retx"]/max(r["det"],1)):.3f} '
          f'redundant repairs {med(lambda r: r["red"]/max(r["repn"],1)):.3f} '
          f'fill per coded sent {med(lambda r: r["fill"]/max(r["cod"],1)):.3f}')
