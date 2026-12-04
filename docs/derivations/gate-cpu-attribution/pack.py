"""Packing and batching per arm (post hoc, reported only), and the Realtime check of
client CPU against GSO sends row by row.

Usage:  python -I pack.py rows.jsonl > pack.out

Packing, medians over an arm's rows (client side):
  dg/turn   = [IOWN] tx_dg / [DIAG] turns          data datagrams staged per producer turn
  dg/hand   = tx_dg / tx_batches                    datagrams per hand-off to the owner
  dg/drain  = tx_dg / owner drains                  datagrams per owner drain
  dg/GSO    = [TRUTH] egress_dgrams / egress_skbs   datagrams per GSO send (sendmsg)
  park/GB   = worker park cycles per GB (unpark / 2), client and server

Realtime check: every RT row of 69b `rt` and 69c1 `d`, least squares of cpu_cli/GB on
GSO sends/GB within each arm, then one line fitted on the DIAG-on rows without the gate
(B, Z, Bon, Zon) and every arm's median residual against it.
"""
import json
import statistics as st
import sys


def pg(r, k):
    v = r.get(k)
    return None if v is None else v / (r['bytes'] / 1e9)


def ratio(r, a, b):
    x, y = r.get(a), r.get(b)
    return None if not x or not y else x / y


def m(v):
    v = [x for x in v if x is not None]
    return st.median(v) if v else None


def f(x, nd=2):
    return '-' if x is None else f'{x:.{nd}f}'


def fit(pts):
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if sxx == 0:
        return None
    b = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    a = my - b * mx
    res = [p[1] - (a + b * p[0]) for p in pts]
    syy = sum((p[1] - my) ** 2 for p in pts)
    r2 = 1 - sum(e * e for e in res) / syy if syy else float('nan')
    return a, b, r2, st.pstdev(res)


def main(path):
    rows = [json.loads(l) for l in open(path) if not json.loads(l).get('dnf')]
    by = {}
    for r in rows:
        by.setdefault((r['stage'], r['cell'], r['arm']), []).append(r)
    print('stage cell arm n | cpu_cli/GB cpu_srv/GB | turns k/GB | dg/turn dg/hand dg/drain dg/GSO | park k/GB cli srv')
    for k in sorted(by):
        if k[0] == '68v':
            continue
        R = by[k]
        print(f'{k[0]} {k[1]} {k[2]} {len(R)} | {f(m(pg(r, "cpu_cli") for r in R))} {f(m(pg(r, "cpu_srv") for r in R))} | '
              f'{f(m(pg(r, "c_iters") for r in R) and m(pg(r, "c_iters") for r in R) / 1e3, 1)} | '
              f'{f(m(ratio(r, "c_io_tx_dg", "c_iters") for r in R))} {f(m(ratio(r, "c_io_tx_dg", "c_io_tx_batches") for r in R))} '
              f'{f(m(ratio(r, "c_io_tx_dg", "c_io_drains") for r in R))} {f(m(ratio(r, "egress_dg", "skbs") for r in R))} | '
              f'{f(m(pg(r, "c_rt_unpark") for r in R) and m(pg(r, "c_rt_unpark") for r in R) / 2e3, 0)} '
              f'{f(m(pg(r, "s_rt_unpark") for r in R) and m(pg(r, "s_rt_unpark") for r in R) / 2e3, 0)}')
    print()
    print('Realtime: cpu_cli/GB = a + b * (GSO sends k/GB), per arm and pooled')
    pooled = []
    for k in sorted(by):
        if k[0] not in ('69b_rt', '69c1_d'):
            continue
        pts = [(pg(r, 'skbs') / 1e3, pg(r, 'cpu_cli')) for r in by[k] if r.get('skbs')]
        pooled += [(p[0], p[1], k) for p in pts]
        ft = fit(pts)
        print(f'  {k[0]} {k[2]} n={len(pts)}: GSO k/GB median {m(p[0] for p in pts):.0f} [{min(p[0] for p in pts):.0f}, '
              f'{max(p[0] for p in pts):.0f}], cpu median {m(p[1] for p in pts):.1f}; '
              + ('-' if ft is None else f'slope {ft[1]*1e3:.1f} us per GSO send, r2 {ft[2]:.2f}, resid sd {ft[3]:.2f}'))
    # The line is fitted on DIAG-on rows of the arms without the gate (B, Z, Bon, Zon); G is read against it.
    ref = [p for p in pooled if p[2][2] in ('B', 'Z', 'Bon', 'Zon')]
    ft = fit([(p[0], p[1]) for p in ref])
    print(f'  fit on DIAG-on non-G rows (B, Z of rt; Bon, Zon of d), n={len(ref)}: intercept {ft[0]:.1f} s/GB, '
          f'slope {ft[1]*1e3:.1f} us per GSO send, r2 {ft[2]:.2f}, resid sd {ft[3]:.2f}; '
          f'GSO range of those rows {min(p[0] for p in ref):.0f}-{max(p[0] for p in ref):.0f} k/GB')
    for arm_set, lab in ((('B', 'G', 'Z'), '69b_rt'), (('Bon', 'Zon', 'Boff', 'Zoff'), '69c1_d')):
        print(f'  median residual against that line, {lab}: ' + ', '.join(
            f'{a} {st.median(p[1] - (ft[0] + ft[1] * p[0]) for p in pooled if p[2][2] == a and p[2][0] == lab):+.1f}'
            for a in arm_set))


if __name__ == '__main__':
    main(sys.argv[1])
