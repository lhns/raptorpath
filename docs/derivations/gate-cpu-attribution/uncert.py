"""Bootstrap intervals for the split of the extra CPU per GB (post hoc, reported only).

Usage:  python -I uncert.py rows.jsonl > uncert.out

For the contrasts of the ranked table: resample each arm's rows with replacement
(seed 1, 4000 draws) and report the 5th-95th percentile of the difference of medians
per GB, for the client's CPU, its producer / quinn-call / rest split, the server's CPU,
the [THR] thread CPU and worker busy time (unparked time) on both sides,
and the price per owner-timer wake (rest over timer wakes, both per GB).
"""
import json
import random
import statistics as st
import sys

PAIRS = [
    ('69a_g1', 'BASE', 'CAND', 'c2-100'), ('69a_g1', 'BASE', 'CAND', 'c8-100'),
    ('69a_g1', 'BASE', 'CAND', 'c1s-400'), ('69a_g1', 'BASE', 'CAND', 'c1d-400'),
    ('69c1_g3', 'BASE', 'CAND', 'c2-100'), ('69c1_g3', 'BASE', 'CAND', 'c8-100'),
    ('69c1_g3', 'BASE', 'CAND', 'c1s-400'), ('69c1_g3', 'BASE', 'CAND', 'c1d-400'),
    ('69c1_g3', 'BASE', 'Z', 'c2-100'), ('69c1_g3', 'Z', 'CAND', 'c2-100'), ('69c1_g3', 'Z', 'CAND', 'c8-100'), ('69a_g2', 'BASE', 'CAND', 'c2-100'),
    ('69b_k', 'R4', 'G', 'c2-100'), ('69b_k', 'B', 'R4', 'c2-100'), ('69b_k', 'B', 'R4', 'c8-100'),
    ('69b_k', 'R4', 'G', 'c8-100'), ('69b_rt', 'B', 'G', 'c2-100'), ('69b_p', 'B', 'G', 'c2-100'),
]


def g(r, k):
    return r[k] / (r['bytes'] / 1e9) if r.get(k) is not None else None


def fields(r):
    cli, srv = g(r, 'cpu_cli'), g(r, 'cpu_srv')
    prod, q = g(r, 'c_busy_s'), g(r, 'c_io_qcpu_s')
    out = dict(cli=cli, srv=srv, prod=prod, q=q)
    out['rest'] = None if None in (cli, prod, q) else cli - prod - q
    out['srest'] = None if g(r, 's_io_qcpu_s') is None else srv - g(r, 's_io_qcpu_s')
    out['thr'], out['busy'] = g(r, 'c_thr_cpu_s'), g(r, 'c_rt_busy_s')
    out['sthr'], out['sbusy'] = g(r, 's_thr_cpu_s'), g(r, 's_rt_busy_s')
    out['tw'] = g(r, 'c_owner_timer_wakes') or 0.0
    out['stw'] = g(r, 's_owner_timer_wakes') or 0.0
    return out


def med(F, k):
    v = [f[k] for f in F if f[k] is not None]
    return st.median(v) if v else None


def main(path):
    rows = [json.loads(l) for l in open(path)]
    rng = random.Random(1)
    for stage, ref, oth, cell in PAIRS:
        R = [fields(r) for r in rows if (r['stage'], r['arm'], r['cell']) == (stage, ref, cell) and not r.get('dnf')]
        O = [fields(r) for r in rows if (r['stage'], r['arm'], r['cell']) == (stage, oth, cell) and not r.get('dnf')]
        if not R or not O:
            continue
        keys = ['cli', 'prod', 'q', 'rest', 'srv', 'srest', 'thr', 'busy', 'sthr', 'sbusy']
        draws = {k: [] for k in keys + ['us_wake', 'us_swake']}
        for _ in range(4000):
            r = [rng.choice(R) for _ in R]
            o = [rng.choice(O) for _ in O]
            d = {}
            for k in keys:
                a, b = med(r, k), med(o, k)
                d[k] = None if a is None or b is None else b - a
                if d[k] is not None:
                    draws[k].append(d[k])
            tw = med(o, 'tw') - med(r, 'tw')
            stw = med(o, 'stw') - med(r, 'stw')
            if tw > 1000 and d['rest'] is not None and d['q'] is not None:
                draws['us_wake'].append((d['rest'] + d['q']) / tw * 1e6)
            if stw > 1000 and d['srv'] is not None:
                draws['us_swake'].append(d['srv'] / stw * 1e6)
        parts = []
        for k in keys + ['us_wake', 'us_swake']:
            v = sorted(draws[k])
            if len(v) < 100:
                continue
            lo, hi = v[int(0.05 * len(v))], v[int(0.95 * len(v)) - 1]
            parts.append(f'{k} [{lo:+.2f}, {hi:+.2f}]')
        print(f'{stage} {oth}/{ref} {cell} n={len(R)}+{len(O)}: ' + '; '.join(parts))


if __name__ == '__main__':
    main(sys.argv[1])
