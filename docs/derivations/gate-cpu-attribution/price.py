"""Price of a worker wake: the CPU outside the producer and outside quinn calls, against
tokio worker park cycles, over every in-stage arm pair (post hoc, reported only).

Usage:  python -I price.py rows.jsonl > price.out

`[THR] rt ... unpark=` is tokio's `worker_park_unpark_count`, which counts both
transitions, so park cycles = unpark / 2. Per pair-cell (medians per GB, X - REF):

    client:  rest = d cpu_cli - d producer - d quinn_calls     against  d park cycles (client)
    server:  rest = d cpu_srv - d quinn_calls(server)          against  d park cycles (server)

The server's producer (the window sender) is idle (busy 5-9 ms per row), so the server
needs no producer term. The slope is a price per park cycle INCLUDING whatever work
the woken thread does; it is not the futex/context-switch cost alone.
"""
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from attrib import PAIRS, med  # noqa: E402

# Pairs whose decisions move the bytes sent or the run time a lot (labelled, kept apart).
DECISION_HEAVY = {('69b_a', 'B', 'G'), ('69b_rt', 'B', 'G'), ('69b_rt', 'B', 'Z')}
# Clean gate pairs: equal run time and bytes, the gate on in X only, one binary family.
CLEAN = {('69a_g1', 'c2-100'), ('69b_k', 'c2-100'), ('69b_p', 'c2-100')}


def main(path):
    rows = [json.loads(l) for l in open(path)]
    by = {}
    for r in rows:
        if not r.get('dnf'):
            by.setdefault((r['stage'], r['cell'], r['arm']), []).append(r)
    clean_rows = []
    print('pair | cell | side | d cpu | d producer | d quinn | rest | d park cycles k | d timer wakes k | us per cycle')
    for stage, ref, oth, label in PAIRS:
        for (s_, cell, arm) in sorted(by):
            if s_ != stage or arm != oth or (stage, cell, ref) not in by:
                continue
            R, O = by[(stage, cell, ref)], by[(stage, cell, oth)]
            for side in 'cs':
                pk = (med(O, f'{side}_rt_unpark') or 0, med(R, f'{side}_rt_unpark') or 0)
                if not pk[0] or not pk[1]:
                    continue
                dpark = (pk[0] - pk[1]) / 2
                dcpu = med(O, 'cpu_cli' if side == 'c' else 'cpu_srv') - med(R, 'cpu_cli' if side == 'c' else 'cpu_srv')
                dprod = (med(O, 'c_busy_s') - med(R, 'c_busy_s')) if side == 'c' else 0.0
                dq = med(O, f'{side}_io_qcpu_s') - med(R, f'{side}_io_qcpu_s')
                rest = dcpu - dprod - dq
                tw = med(O, f'{side}_owner_timer_wakes')
                tw0 = med(R, f'{side}_owner_timer_wakes') or 0
                dtw = None if tw is None else tw - tw0
                us = rest / dpark * 1e6 if abs(dpark) > 1000 else None
                heavy = (stage, ref, oth) in DECISION_HEAVY
                tag = ' (decision-heavy)' if heavy else ''
                print(f'{stage} {oth}/{ref}{tag} | {cell} | {side} | {dcpu:+.2f} | {dprod:+.2f} | {dq:+.2f} | {rest:+.2f} | '
                      f'{dpark/1e3:+.1f} | {"-" if dtw is None else f"{dtw/1e3:+.1f}"} | {"-" if us is None else f"{us:.1f}"}')
                if (stage, cell) in CLEAN and dtw and ref != 'B' or (stage, cell) in CLEAN and dtw and stage != '69b_k':
                    clean_rows.append(f'{stage} {oth}/{ref} {cell} {"client" if side == "c" else "server"}: '
                                      f'{(rest + dq) / dtw * 1e6:.1f} us per timer wake; '
                                      f'{rest / dpark * 1e6 if dpark else float("nan"):.1f} us per park cycle; '
                                      f'{dpark / dtw:.2f} park cycles per wake')
    print()
    print('No pooled slope: stage L (d park 4 M/GB) and the unclean c8 server cells (run 11 % shorter,')
    print('reorder work falls) would set it. Per clean gate pair (c2 G1 and K, P), price per owner-timer wake,')
    print('(rest + d quinn calls) / d timer wakes, and per park cycle, rest / d park cycles:')
    for p in clean_rows:
        print('  ' + p)


if __name__ == '__main__':
    main(sys.argv[1])
