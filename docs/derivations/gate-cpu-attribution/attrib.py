"""Where the extra CPU per GB goes: arm pairs inside one stage (post hoc, reported only).

Usage:  python -I attrib.py rows.jsonl > attrib.out

Every contrast is inside one stage (CPU is not comparable across stages,
`bbr-scoring-audit.md` item 2). Per row, each counter is divided by the row's GB
(`bytes` / 1e9); the table prints medians over the rows of each arm and the
difference of medians (X - REF). The split of the client's extra CPU:

    d_cpu_cli = d_producer + d_quinn_calls + d_rest
      producer     = sum of [DIAG] busy_us            the sender loop's body (wall)
      quinn_calls  = sum of [IOWN] (q_wall_us - q_asleep_us)   CPU inside quinn API calls the owner makes
      rest         = the remainder: the owner's own loop, quinn's driver (crypto, sendmsg,
                     ack processing, the congestion controller), tokio's scheduler

`producer` is wall time inside a non-blocking body, so a CPU share only where the
body neither blocks nor is preempted (as `net/cpuprof.rs` caveat 1).
"""
import json
import statistics as st
import sys

PAIRS = [
    # (stage, reference arm, other arm, label)
    ('69a_g1', 'BASE', 'CAND', 'G1: bbr_rs+gate vs main'),
    ('69c1_g3', 'BASE', 'CAND', 'G3: bbr_rs alone vs main'),
    ('69c1_g3', 'BASE', 'Z', 'G3: arms off vs main'),
    ('69c1_g3', 'Z', 'CAND', 'G3: bbr_rs alone vs arms off (same binary)'),
    ('69a_g2', 'BASE', 'CAND', 'G2: arms off vs main'),
    ('69c2_c', 'B', 'R4', 'C: bbr_rs alone vs main, 5 GB'),
    ('69b_k', 'B', 'R4', 'K: bbr_rs alone vs main'),
    ('69b_k', 'R4', 'G', 'K: gate (G vs bbr_rs alone)'),
    ('69b_k', 'B', 'G', 'K: bbr_rs+gate vs main'),
    ('69b_a', 'B', 'G', 'A (Auto): bbr_rs+gate vs main'),
    ('69b_a', 'B', 'Z', 'A (Auto): arms off vs main'),
    ('69b_rt', 'B', 'G', 'RT: bbr_rs+gate vs main'),
    ('69b_rt', 'B', 'Z', 'RT: arms off vs main'),
    ('69b_l', 'B', 'G', 'L (Realtime, light; B = BASE-P): bbr_rs+gate'),
    ('69b_p', 'B', 'G', 'P (Auto paced; B = BASE-P): bbr_rs+gate'),
    ('69c1_d', 'Boff', 'Bon', 'D (RT): main, DIAG on vs off'),
    ('69c1_d', 'Zoff', 'Zon', 'D (RT): arms off, DIAG on vs off'),
    ('69c1_d', 'Bon', 'Zon', 'D (RT): arms off vs main, DIAG on'),
    ('69c1_d', 'Boff', 'Zoff', 'D (RT): arms off vs main, DIAG off'),
    ('68v', 'TK2', 'GK2', '68v A/A-ish: GK2 vs twin TK2 (same binary class)'),
]

# (key, label, scale): per-GB value = row[key] / GB * scale
COUNTERS = [
    ('c_busy_s', 'producer s', 1),
    ('c_io_qcpu_s', 'quinn-call s', 1),
    ('c_thr_cpu_s', 'thread cpu s', 1),
    ('c_rt_busy_s', 'worker busy s', 1),
    ('c_iters', 'turns k', 1e-3),
    ('c_io_polls', 'owner polls k', 1e-3),
    ('c_io_drains', 'owner drains k', 1e-3),
    ('c_io_tx_batches', 'tx batches k', 1e-3),
    ('c_io_ack_batches', 'ack batches k', 1e-3),
    ('c_io_ack_dg', 'acks recv k', 1e-3),
    ('c_io_qcalls', 'quinn calls k', 1e-3),
    ('skbs', 'GSO sends k', 1e-3),
    ('egress_dg', 'egress dg k', 1e-3),
    ('c_rt_unpark', 'unparks k', 1e-3),
    ('c_owner_timer_wakes', 'timer wakes k', 1e-3),
    ('c_owner_timer_idle', 'idle wakes k', 1e-3),
    ('c_wk_ack', 'ack wakes k', 1e-3),
    ('c_wk_tun', 'tun wakes k', 1e-3),
    ('c_wk_paused', 'paused wakes k', 1e-3),
    ('c_eb_drained', 'bursts end drained k', 1e-3),
    ('c_hand_bind0', 'hand_bind p0 (x1000)', None),
    ('s_thr_cpu_s', 'srv thread cpu s', 1),
    ('s_rt_busy_s', 'srv worker busy s', 1),
    ('s_io_polls', 'srv polls k', 1e-3),
    ('s_io_drains', 'srv drains k', 1e-3),
    ('s_io_qcpu_s', 'srv quinn-call s', 1),
    ('s_io_rx_batches', 'srv rx batches k', 1e-3),
    ('s_io_ctrl_batches', 'srv ctrl batches k', 1e-3),
    ('s_rt_unpark', 'srv unparks k', 1e-3),
    ('s_owner_timer_wakes', 'srv timer wakes k', 1e-3),
    ('s_owner_timer_idle', 'srv idle wakes k', 1e-3),
]


def pergb(r, k, scale=1):
    v = r.get(k)
    if v is None or not r.get('bytes'):
        return None
    if scale is None:  # a ratio, not a count: printed as is, x1000
        return v * 1000
    return v / (r['bytes'] / 1e9) * scale


def med(rows, k, scale=1):
    v = [x for x in (pergb(r, k, scale) for r in rows) if x is not None]
    return st.median(v) if v else None


def fmt(x, nd=2):
    return '-' if x is None else f'{x:.{nd}f}'


def main(path):
    rows = [json.loads(l) for l in open(path)]
    by = {}
    for r in rows:
        if r.get('dnf'):
            continue
        by.setdefault((r['stage'], r['cell'], r['arm']), []).append(r)
    cells = sorted({(r['stage'], r['cell']) for r in rows})
    for stage, ref, oth, label in PAIRS:
        print(f'## {label}  [{stage}: {oth} against {ref}]')
        for st_, cell in cells:
            if st_ != stage or (stage, cell, ref) not in by or (stage, cell, oth) not in by:
                continue
            R, O = by[(stage, cell, ref)], by[(stage, cell, oth)]
            cc = [med(R, 'cpu_cli'), med(O, 'cpu_cli')]
            cs = [med(R, 'cpu_srv'), med(O, 'cpu_srv')]
            wall = [st.median(r['wall_s'] for r in R), st.median(r['wall_s'] for r in O)]
            print(f'{cell} n={len(R)}+{len(O)} wall {wall[0]:.1f}->{wall[1]:.1f}s  '
                  f'cpu_cli/GB {cc[0]:.2f}->{cc[1]:.2f} ({cc[1]-cc[0]:+.2f}, x{cc[1]/cc[0]:.3f})  '
                  f'cpu_srv/GB {cs[0]:.2f}->{cs[1]:.2f} ({cs[1]-cs[0]:+.2f}, x{cs[1]/cs[0]:.3f})')
            dp = dq = None
            parts = []
            for k, lab, sc in COUNTERS:
                a, b = med(R, k, sc), med(O, k, sc)
                if a is None and b is None:
                    continue
                d = None if a is None or b is None else b - a
                parts.append(f'{lab} {fmt(a)}->{fmt(b)} ({fmt(d) if d is None else f"{d:+.2f}"})')
                if k == 'c_busy_s':
                    dp = d
                if k == 'c_io_qcpu_s':
                    dq = d
            for i in range(0, len(parts), 4):
                print('    ' + ';  '.join(parts[i:i + 4]))
            if dp is not None:
                dc = cc[1] - cc[0]
                rest = dc - dp - (dq or 0)
                print(f'    SPLIT client d={dc:+.2f} s/GB: producer {dp:+.2f}, quinn calls {dq if dq is not None else 0:+.2f}, '
                      f'rest {rest:+.2f}')
        print()


if __name__ == '__main__':
    main(sys.argv[1])
