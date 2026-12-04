"""Per-row CPU and loop counters from the stored VM rows (post hoc, reported only).

Usage (from any directory; each <stage dir> holds an extracted `diag-ld/`):
    python -I rows.py <stage dir> [<stage dir> ...] > rows.jsonl

One JSON line per row (the highest attempt of each slot). Every count is a whole-row
total (client `-c.log`, server `-s.log`, driver `-drv.out`); per-GB scaling is left to
`attrib.py`. A field the row does not print is empty, never 0.
"""
import glob
import json
import os
import re
import sys

NAME = re.compile(r'^(?P<cell>[^@]+)@def-(?P<arm>.+)-s(?P<seed>\d+)-r(?P<rep>\d+)-a(?P<att>\d+)-drv\.out$')
IOWN_KEYS = ('polls', 'drains', 'tx_batches', 'tx_dg', 'ack_batches', 'ack_dg', 'rx_batches', 'rx_dg',
             'ctrl_batches', 'qcalls', 'q_wall_us', 'q_asleep_us', 'drv_on', 'drv_off')
WAKE_KEYS = ('tun', 'paused', 'pace', 'nack', 'tail', 'ack', 'cmd', 'timer_acked')


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def side(path):
    """Counters of one process log (client or server)."""
    out = {}
    if not os.path.exists(path):
        return out
    lines = open(path, errors='replace').read().splitlines()
    # [IOWN] phase=run: one line per path; sum the paths.
    run = [l for l in lines if l.startswith('[IOWN] phase=run')]
    if run:
        for k in IOWN_KEYS:
            v = [num(m) for l in run for m in re.findall(r' %s=([\d.]+)' % k, l)]
            out['io_' + k] = sum(x for x in v if x is not None) if v else None
        if out.get('io_q_wall_us') is not None and out.get('io_q_asleep_us') is not None:
            out['io_qcpu_s'] = (out['io_q_wall_us'] - out['io_q_asleep_us']) / 1e6
    # [THR] rt phase=run: tokio workers' busy time and park/unpark counts.
    rt = [l for l in lines if l.startswith('[THR] rt phase=run')]
    if rt:
        out['rt_busy_s'] = sum(float(re.search(r'busy_s=([\d.]+)', l).group(1)) for l in rt)
        out['rt_park'] = sum(int(re.search(r'park=(\d+)', l).group(1)) for l in rt)
        out['rt_unpark'] = sum(int(re.search(r'unpark=(\d+)', l).group(1)) for l in rt)
    s = [l for l in lines if l.startswith('[THR] sum phase=run')]
    if s:
        out['thr_cpu_s'] = float(re.search(r'cpu_s=([\d.]+)', s[-1]).group(1))
        out['thr_wall_s'] = float(re.search(r'wall_s=([\d.]+)', s[-1]).group(1))
    # [DIAG]: the sender loop's body time and iteration count are per tick (summed);
    # the wake counters and eb_end are cumulative (last line).
    diag = [l for l in lines if l.startswith('[DIAG]')]
    if diag:
        out['busy_s'] = sum(int(x) for l in diag for x in re.findall(r' busy_us=(\d+)', l)) / 1e6
        out['iters'] = sum(int(x) for l in diag for x in re.findall(r'wait\[[^]]*? n=(\d+)', l))
        m = re.search(r'wake\[([^]]*)\]', diag[-1])
        if m:
            kv = dict(re.findall(r'(\w+)=(\d+)', m.group(1)))
            for k in WAKE_KEYS:
                out['wk_' + k] = num(kv.get(k))
        m = re.search(r'eb_end=cap:(\d+)/store:(\d+)/tokens:(\d+)/drained:(\d+)', diag[-1])
        if m:
            out['eb_cap'], out['eb_store'], out['eb_tokens'], out['eb_drained'] = map(int, m.groups())
        m = re.findall(r'dgq\d\[hand=(\d+) tx=(\d+)', diag[-1])
        if m:
            out['hand'] = sum(int(a) for a, _ in m)
    # [HOFF] (gate builds under RWM_DIAG): cumulative owner-timer counters; per path batch.
    hoff = [l for l in lines if l.startswith('[HOFF]')]
    if hoff:
        last = hoff[-1]
        for k in ('owner_timer_wakes', 'owner_timer_idle', 'probe_acks', 'owner_nudges'):
            m = re.search(r'%s=(\d+)' % k, last)
            out[k] = int(m.group(1)) if m else None
        out['gate_on'] = 1 if 'gate=on' in last else 0
        hb = re.findall(r'hand_bind=([\d.]+)', last)
        out['hand_bind0'] = float(hb[0]) if hb else None
    return out


def driver(path):
    t = open(path, errors='replace').read()
    out = {}
    m = re.search(r'CPUSRV=([\d.]+)s CPUCLI=([\d.]+)s', t)
    if m:
        out['cpu_srv'], out['cpu_cli'] = float(m.group(1)), float(m.group(2))
    js = [l for l in t.splitlines() if '"summary":true' in l]
    if js:
        out['bytes'] = float(re.search(r'"bytes":(\d+)', js[-1]).group(1))
        m = re.search(r'"mean_s":([\d.]+)', js[-1])
        out['wall_s'] = float(m.group(1)) if m else None
        out['dnf'] = int(re.search(r'"dnf":(\d+)', js[-1]).group(1))
    truth = [l for l in t.splitlines() if re.match(r'\s*\[TRUTH\] leg=', l)]
    if truth:
        out['skbs'] = sum(int(re.search(r'egress_skbs=(\d+)', l).group(1)) for l in truth)
        out['egress_dg'] = sum(int(re.search(r'egress_dgrams=(\d+)', l).group(1)) for l in truth)
    return out


def main(dirs):
    for d in dirs:
        stage = os.path.basename(os.path.normpath(d))
        slots = {}
        for f in glob.glob(os.path.join(d, 'diag-ld', '*-drv.out')):
            m = NAME.match(os.path.basename(f))
            if not m:
                continue
            key = (m['cell'], m['arm'], m['seed'], m['rep'])
            if key not in slots or int(m['att']) > slots[key][0]:
                slots[key] = (int(m['att']), f)
        for key in sorted(slots):
            f = slots[key][1]
            base = f[:-len('-drv.out')]
            r = dict(stage=stage, cell=key[0], arm=key[1], seed=key[2], rep=key[3])
            r.update(driver(f))
            for s, suf in (('c', '-c.log'), ('s', '-s.log')):
                for k, v in side(base + suf).items():
                    r[s + '_' + k] = v
            print(json.dumps(r, sort_keys=True))


if __name__ == '__main__':
    main(sys.argv[1:])
