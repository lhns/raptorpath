"""gate-cpu attribution (post-data, reported only): stage K's G against R4 split
into the producer's body time and the rest, against the owner timer's wake counts.

Run from docs/l1-raw/hoff69 after `tar xzf 69b/k/diag-ld.tgz -C 69b/k`:
    python -I post/gatecpu.py 69b/k
Rows move 600 MB (`bytes=600000000`). Medians over the 6 rows of each arm.
"""
import glob
import os
import re
import statistics as st
import sys

GB = 0.6


def side(path):
    lines = open(path, errors='replace').read().splitlines()
    diag = [l for l in lines if l.startswith('[DIAG]')]
    busy = sum(int(x) for l in diag for x in re.findall(r' busy_us=(\d+)', l)) / 1e6
    iters = sum(int(x) for l in diag for x in re.findall(r'wait\[.*? n=(\d+)', l))
    drained = 0
    m = re.search(r'eb_end=cap:\d+/store:\d+/tokens:\d+/drained:(\d+)', diag[-1]) if diag else None
    if m:
        drained = int(m.group(1))
    hoff = [l for l in lines if l.startswith('[HOFF]')]
    wakes = idle = 0
    if hoff:
        m = re.search(r'owner_timer_wakes=(\d+)', hoff[-1])
        wakes = int(m.group(1)) if m else 0
        m = re.search(r'owner_timer_idle=(\d+)', hoff[-1])
        idle = int(m.group(1)) if m else 0
    run = [l for l in lines if l.startswith('[IOWN] phase=run')]
    polls = sum(int(x) for l in run for x in re.findall(r' polls=(\d+)', l))
    return dict(busy=busy, iters=iters, drained=drained, wakes=wakes, idle=idle, polls=polls)


def main(d):
    rows = {}
    for f in sorted(glob.glob(os.path.join(d, 'diag-ld', '*-drv.out'))):
        b = os.path.basename(f)[:-len('-drv.out')]
        m = re.match(r'(c\d)-100@def-(\w+)-s(\d+)-r(\d)', b)
        t = open(f, errors='replace').read()
        r = dict(cli=float(re.search(r'CPUCLI=([\d.]+)s', t).group(1)),
                 srv=float(re.search(r'CPUSRV=([\d.]+)s', t).group(1)),
                 wall=float(re.search(r'"mean_s":([\d.]+)', t).group(1)))
        r['c'] = side(f[:-len('-drv.out')] + '-c.log')
        r['s'] = side(f[:-len('-drv.out')] + '-s.log')
        rows.setdefault((m.group(1), m.group(2)), []).append(r)
    for cell in ('c2', 'c8'):
        M = {}
        for arm in ('B', 'R4', 'G'):
            R = rows[(cell, arm)]
            a = {k: st.median(x[k] for x in R) for k in ('cli', 'srv', 'wall')}
            for s in 'cs':
                for k in R[0][s]:
                    a[s + k] = st.median(x[s][k] for x in R)
            M[arm] = a
            print(f"{cell} {arm:2} n={len(R)} cli/GB={a['cli']/GB:.2f} srv/GB={a['srv']/GB:.2f} wall={a['wall']:.1f}s "
                  f"busy/GB={a['cbusy']/GB:.2f} iters={a['citers']:.0f} drained={a['cdrained']:.0f} "
                  f"cli_wakes={a['cwakes']:.0f} cli_idle={a['cidle']:.0f} cli_polls={a['cpolls']:.0f} "
                  f"srv_wakes={a['swakes']:.0f} srv_idle={a['sidle']:.0f} srv_polls={a['spolls']:.0f} srv_busy={a['sbusy']:.3f}s")
        g, r = M['G'], M['R4']
        dc, ds, dp = (g['cli'] - r['cli']) / GB, (g['srv'] - r['srv']) / GB, (g['cbusy'] - r['cbusy']) / GB
        off = dc - dp
        print(f"{cell} G-R4 client {dc:+.2f} s/GB ({g['cli']/r['cli']-1:+.1%}): producer {dp:+.2f} ({dp/dc:.0%}), "
              f"off-producer {off:+.2f} ({off/dc:.0%}); server {ds:+.2f} s/GB ({g['srv']/r['srv']-1:+.1%})")
        cw, sw = g['cwakes'], g['swakes']
        print(f"{cell}   off-producer per client wake {off*GB/cw*1e6:.1f} us; client idle share {g['cidle']/cw:.2f}; "
              f"server delta per server wake {ds*GB/sw*1e6:.1f} us; server idle share {g['sidle']/sw:.2f}; "
              f"extra client polls {g['cpolls']-r['cpolls']:.0f} for {cw:.0f} wakes")
        print(f"{cell}   producer per G iteration {(g['cbusy']/g['citers'])*1e6:.1f} us against R4 {(r['cbusy']/r['citers'])*1e6:.1f} us; "
              f"iterations G/R4 {g['citers']/r['citers']:.3f}; bursts ended at a closed gate {g['cdrained']:.0f} of {g['citers']:.0f} turns")
        if cell == 'c8':
            print(f"{cell}   NOT CLEAN: G's run is {r['wall']-g['wall']:.1f} s shorter (time-proportional costs fall); server delay work changes")


if __name__ == '__main__':
    main(sys.argv[1])
