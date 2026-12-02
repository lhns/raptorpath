"""Stored VM rows for full-store-holes.md §0: c8-100 arm medians from plans 54b and 56.
usage (repo root): python -I docs/derivations/full-store-holes/vm_read.py <ld.tgz> ..."""
import re, statistics as st, sys, tarfile
sys.path.insert(0, 'docs/derivations/bbrrs-c8-delay')
import waits

COLS = ['D', 'Csrc', 'F_rt', 'room_rt', 'kappa', 'pin_src', 'sack_atcap', 'sp_p50', 'r_src', 'p_loss']
for src in sys.argv[1:]:
    rows = waits.load(src, 'c8-100')
    gp = {}
    with tarfile.open(src) as tf:
        for m in tf.getmembers():
            n = waits.NAME.search(m.name)
            if n and n[1] == 'c8-100' and n[6] == 'drv':
                g = re.search(r'"mean_mbps":([\d.]+)', tf.extractfile(m).read().decode('utf-8', 'replace'))
                if g:
                    gp[(n[2], n[3], int(n[4]))] = float(g[1])
    arms = {}
    for k, v in sorted(rows.items()):
        if 'c' in v:
            o = waits.row_readout(v)
            o['gp'] = gp.get(k)
            arms.setdefault(k[0], []).append(o)
    print(src)
    print('arm n ' + ' '.join(COLS) + ' gp')
    for a, os_ in arms.items():
        med = lambda c: (lambda v: waits.fmt(st.median(v)) if v else '-')([o[c] for o in os_ if o.get(c) is not None])
        print(a, len(os_), ' '.join(med(c) for c in COLS), round(st.median([o['gp'] for o in os_ if o['gp']]), 1))
