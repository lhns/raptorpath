"""Score the loop upper-bound candidates.

Round 3 (bbrrs-upper-loop-registration.md):  python -I score5.py <CO log> <full.log>
    oracle and old default from full.log; item 4 = W <= 1.5 W_or.
Round 4 (bbrrs-upper-loop-r4-registration.md): python -I score5.py <CO log>
    oracle from the same log (const_w lines); item 4 = W <= W_or (1 + a~) (ub_noa: a~ = 0);
    item 6 = j = 0 rows: mean goodput >= default's and owd <= default's.
"""
import sys, statistics as st, collections

NO_A = {'ub_noa'}  # laws without A in the window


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
        g = lambda k: float(kv.get(k, 'nan'))
        runs.append(dict(d=float(kv['d']), j=float(kv['j']), rate=int(kv['rate']), loss=int(kv['loss']), v=kv['v'],
                         k=float(kv['k']), seed=int(kv['seed']), gp=float(kv['gp']), owd=float(kv['owd']),
                         w=float(kv['w']), W0=int(kv['W0']), bind=g('bind'), ar=g('ar'), aob=g('aob'), bl=g('bl'),
                         ub=ub, epw=epw, eps=eps, raw=(kv['gp'], kv['owd'], kv['w'], ep.strip())))
    return runs


def med(x):
    x = [a for a in x if a == a]
    return st.median(x) if x else float('nan')


new = parse(sys.argv[1])
r4 = len(sys.argv) < 3
old = new if r4 else parse(sys.argv[2])
G = collections.defaultdict(list)
for r in new:
    if r['v'] != 'const_w':
        G[(r['d'], r['j'], r['rate'], r['loss'], r['v'])].append(r)
O = collections.defaultdict(list)
for r in old:
    O[(r['d'], r['j'], r['rate'], r['loss'], r['v'], r['k'])].append(r)
rows = sorted({k[:4] for k in G})
variants = sorted({k[4] for k in G if k[4] != 'default'})

if not r4:
    mism = n = 0
    for r in new:
        if r['v'] != 'default':
            continue
        o = [x for x in O[(r['d'], r['j'], r['rate'], r['loss'], 'default', 0.0)] if x['seed'] == r['seed']]
        n += 1
        mism += (not o or o[0]['raw'] != r['raw'])
    print(f"default reproduction: {n - mism}/{n} runs identical to full.log (gp, owd, w, epochs)")


def oracle(row):
    d, j, rate, l = row
    for k in sorted({k for (dd, jj, rr, ll, v, k) in O if v == 'const_w' and (dd, jj, rr, ll) == row}):
        rs = [x for x in O[(d, j, rate, l, 'const_w', k)] if r4 or x['seed'] <= 32]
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
                ar=med([r['ar'] for r in rs]), aob=med([r['aob'] for r in rs]), bl=med([r['bl'] for r in rs]),
                rhat=med([x[0] for x in ub if x[0] > 0]) / 1e3 if ub else float('nan'),
                nmed=med([x[1] for x in ub]) if ub else float('nan'), nmin=min([x[1] for x in ub]) if ub else -1,
                rmin=min([x[0] for x in ub if x[0] > 0], default=0) / 1e3)


acc = {v: dict(owd=[], wb=[], w15=[], fill98=0, j0=[], unread=[]) for v in variants}
print("\nrow: d j rate loss | oracle k W owd | variant minfill(all/full) gp mean/min owd W W/Wor lastW/Wor bound ratW ratR bind A/b(ms) a~ bhat/L Rhat/Rref n(med/min)")
for row in rows:
    d, j, rate, l = row
    orc = oracle(row); rref = 2 * (d + j)
    de = stats(G[row + ('default',)])
    tag = f"{d:g} {j:g} {rate} {'on' if l else 'off'}"
    print(f"\n{tag} | " + (f"oracle k={orc['k']:g} W={orc['W']} owd={orc['owd']:.2f} gp={orc['gp']:.2f}/{orc['gpmin']:.2f}" if orc else "oracle: no k fills (item 4 UNREAD)"))
    for v in ['default'] + variants:
        rs = G.get(row + (v,))
        if not rs:
            continue
        s = de if v == 'default' else stats(rs)
        wr = s['w'] / orc['W'] if orc else float('nan'); lr = s['lastw'] / orc['W'] if orc else float('nan')
        a = 0.0 if v in NO_A else s['ar']
        bound = 1.5 if not r4 else 1 + a
        extra = ''
        if v != 'default':
            A = acc[v]
            if s['owd'] > de['owd']:
                A['owd'].append(tag)
            if orc is None:
                A['unread'].append(tag)
            else:
                if not (wr <= bound and lr <= bound):
                    A['wb'].append(f"{tag} ({max(wr, lr):.3f}>{bound:.3f})")
                if not (wr <= 1.5 and lr <= 1.5):
                    A['w15'].append(tag)
            A['fill98'] += s['minfull'] >= 0.98
            if r4 and j == 0 and (s['gp'] < de['gp'] or s['owd'] > de['owd']):
                A['j0'].append(f"{tag} (gp {s['gp']:.3f} vs {de['gp']:.3f}, owd {s['owd']:.2f} vs {de['owd']:.2f})")
            extra = f" bound={bound:.3f}{'' if (orc and wr <= bound and lr <= bound) else ' FAIL'}"
        print(f"  {v:12s} n={s['n']} min={s['minall']:.4f}/{s['minfull']:.4f} gp={s['gp']:.3f}/{s['gpmin']:.2f} owd={s['owd']:.2f}"
              f"{'' if v == 'default' or s['owd'] <= de['owd'] else ' (>def)'} W={s['w']:.0f} W/Wor={wr:.3f} lastW/Wor={lr:.3f}{extra}"
              f" ratW={s['ratW']:.2f} ratR={s['ratR']:.2f} bind={s['bind']:.3f} A/b={s['aob']:.2f} a~={s['ar']:.3f} bl={s['bl']:.3f}"
              f" Rhat/Rref={s['rhat'] / rref:.2f} (min {s['rmin'] / rref:.2f}) n={s['nmed']:g}/{s['nmin']}")

print(f"\n== items over the {len(rows)} rows ==")
for v in variants:
    a = acc[v]
    print(f"{v}:")
    print(f"  item 2 owd <= default: {'PASS' if not a['owd'] else 'FAIL ' + str(len(a['owd'])) + ' rows: ' + '; '.join(a['owd'])}")
    print(f"  item 4 window bound ({'W <= W_or (1 + a~)' if r4 else 'W <= 1.5 W_or'}): {'PASS' if not a['wb'] and not a['unread'] else 'FAIL ' + str(len(a['wb'])) + ' rows: ' + '; '.join(a['wb'])}"
          + (f"; UNREAD {a['unread']}" if a['unread'] else ''))
    if r4:
        print(f"  item 6 j=0 goodput >= default and owd <= default: {'PASS' if not a['j0'] else 'FAIL ' + str(len(a['j0'])) + ' rows: ' + '; '.join(a['j0'])}")
        print(f"  (beside) round-3 1.5 x W_or line: {'holds' if not a['w15'] else 'exceeded in ' + '; '.join(a['w15'])}")
    print(f"  (beside) rows with min fill/f >= 0.98 on epochs >= 5 s: {a['fill98']}/{len(rows)}")
