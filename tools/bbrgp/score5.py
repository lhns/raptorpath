"""Score the loop upper-bound candidates (bbrrs-upper-loop-registration.md §5-6).
usage: python -I score5.py <new CO log> <full.log (oracle+old default)>"""
import sys, statistics as st, collections

def parse(path):
    runs = []
    for ln in open(path, encoding='utf-8', errors='replace'):
        if not ln.startswith('CO d='):
            continue
        h, _, ep = ln.strip().partition(' ep=')
        kv = dict(x.split('=', 1) for x in h.split()[1:])
        eps = []
        for e in ep.split():
            r, f = e.split(':'); a, b = r.split('-'); eps.append((float(a), float(b), float(f)))
        ub = []
        if kv.get('ub', '-') != '-':
            for x in kv['ub'].split('/'):
                r_us, n = x.split(':'); ub.append((int(r_us), int(n)))
        epw = [float(x) for x in kv['epw'].split('/')] if kv.get('epw', '-') != '-' else []
        runs.append(dict(d=float(kv['d']), j=float(kv['j']), rate=int(kv['rate']), loss=int(kv['loss']), v=kv['v'],
                         k=float(kv['k']), seed=int(kv['seed']), gp=float(kv['gp']), owd=float(kv['owd']),
                         w=float(kv['w']), W0=int(kv['W0']), bind=float(kv.get('bind', 'nan')), ub=ub, epw=epw,
                         eps=eps, raw=(kv['gp'], kv['owd'], kv['w'], ep.strip())))
    return runs

def med(x):
    x = [a for a in x if a == a]
    return st.median(x) if x else float('nan')

new = parse(sys.argv[1]); old = parse(sys.argv[2])
G = collections.defaultdict(list)
for r in new:
    G[(r['d'], r['j'], r['rate'], r['loss'], r['v'])].append(r)
O = collections.defaultdict(list)
for r in old:
    O[(r['d'], r['j'], r['rate'], r['loss'], r['v'], r['k'])].append(r)
rows = sorted({k[:4] for k in G})
variants = sorted({k[4] for k in G if k[4] != 'default'})

# default reproduction (same binary vs full.log)
mism = 0; n = 0
for r in new:
    if r['v'] != 'default':
        continue
    o = [x for x in O[(r['d'], r['j'], r['rate'], r['loss'], 'default', 0.0)] if x['seed'] == r['seed']]
    n += 1
    if not o or o[0]['raw'] != r['raw']:
        mism += 1
print(f"default reproduction: {n - mism}/{n} runs identical to full.log (gp, owd, w, epochs)")

def oracle(row):
    d, j, rate, l = row
    for k in sorted({k for (dd, jj, rr, ll, v, k) in O if v == 'const_w'}):
        rs = [x for x in O[(d, j, rate, l, 'const_w', k)] if x['seed'] <= 32]
        if not rs:
            continue
        full = [f for x in rs for (a, b, f) in x['eps'] if b - a >= 5]
        if full and min(full) >= 0.98:
            return dict(k=k, W=rs[0]['W0'], owd=med([x['owd'] for x in rs]), gp=sum(x['gp'] for x in rs) / len(rs),
                        gpmin=min(x['gp'] for x in rs))
    return None

def stats(rs):
    fills = [f for r in rs for (a, b, f) in r['eps']]
    full = [f for r in rs for (a, b, f) in r['eps'] if b - a >= 5]
    lastw = [r['epw'][-1] for r in rs if r['epw']]
    ratW = [r['epw'][-1] / r['epw'][1] for r in rs if len(r['epw']) >= 3 and r['epw'][1] > 0]
    ub = [x for r in rs for x in r['ub']]
    ratR = [r['ub'][-1][0] / r['ub'][1][0] for r in rs if len(r['ub']) >= 3 and r['ub'][1][0] > 0]
    return dict(n=len(rs), minall=min(fills), minfull=min(full) if full else float('nan'),
                gp=sum(r['gp'] for r in rs) / len(rs), gpmin=min(r['gp'] for r in rs),
                owd=med([r['owd'] for r in rs]), w=med([r['w'] for r in rs]), lastw=med(lastw),
                ratW=med(ratW), ratR=med(ratR), bind=med([r['bind'] for r in rs]),
                rhat=med([x[0] for x in ub if x[0] > 0]) / 1e3 if ub else float('nan'),
                nmed=med([x[1] for x in ub]) if ub else float('nan'), nmin=min([x[1] for x in ub]) if ub else -1,
                rmin=min([x[0] for x in ub if x[0] > 0], default=0) / 1e3)

acc = {v: dict(owd=True, wb=True, fill98=0) for v in variants}
print("\nrow: d j rate loss | oracle k W owd | variant minfill(all/full) gp mean/min owd W W/Wor lastW/Wor ratW ratR bind Rhat/Rref n(med/min)")
for row in rows:
    d, j, rate, l = row
    orc = oracle(row); rref = 2 * (d + j)
    de = stats(G[row + ('default',)])
    print(f"\n{d:g} {j:g} {rate} {'on' if l else 'off'} | oracle k={orc['k']:g} W={orc['W']} owd={orc['owd']:.2f} gp={orc['gp']:.2f}/{orc['gpmin']:.2f}")
    for v in ['default'] + variants:
        rs = G.get(row + (v,))
        if not rs:
            continue
        s = de if v == 'default' else stats(rs)
        wr = s['w'] / orc['W']; lr = s['lastw'] / orc['W']
        if v != 'default':
            if s['owd'] > de['owd']:
                acc[v]['owd'] = False
            if wr > 1.5 or lr > 1.5:
                acc[v]['wb'] = False
            acc[v]['fill98'] += s['minall'] >= 0.98
        print(f"  {v:12s} n={s['n']} min={s['minall']:.4f}/{s['minfull']:.4f} gp={s['gp']:.2f}/{s['gpmin']:.2f} owd={s['owd']:.2f}"
              f"{'' if v == 'default' or s['owd'] <= de['owd'] else ' (>def)'} W={s['w']:.0f} W/Wor={wr:.2f} lastW/Wor={lr:.2f}"
              f" ratW={s['ratW']:.2f} ratR={s['ratR']:.2f} bind={s['bind']:.3f} Rhat/Rref={s['rhat'] / rref:.2f} (min {s['rmin'] / rref:.2f}) n={s['nmed']:g}/{s['nmin']}")
print("\n== acceptance items 2 and 4 over the 20 rows; oracle parity count ==")
for v in variants:
    a = acc[v]
    print(f"{v:12s} owd<=default all rows: {a['owd']}  W and lastW <= 1.5 Wor all rows: {a['wb']}  rows with min fill/f>=0.98: {a['fill98']}/{len(rows)}")
