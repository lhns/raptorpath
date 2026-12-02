"""Pre-data evidence for evict.py's P1 on the 69 binaries: plan 69a G1's c8-100 rows (41d, Bulk, 600 MB, --window-reliable;
BASE = the same binary as 69b's B, CAND = bbr_rs + gate = 69b's G): leg 0 full= and plc/truth at the end of each row.
usage: python -I p1_69a_g1.py <r69a run-copy/g1/diag-ld>"""
import glob, os, re, sys
for arm in ('BASE', 'CAND'):
    out = []
    for f in sorted(glob.glob(os.path.join(sys.argv[1], f'c8-100@def-{arm}-*-c.log'))):
        t = open(f[:-6] + '-drv.out', errors='replace').read()
        hint = re.search(r'RWM-C perf .*?hint=(\w+)', t).group(1)
        loss = float(re.search(r'\[TRUTH\] leg=0 .*?loss=([0-9.]+)', t).group(1))
        full = plc = None
        for l in open(f, errors='replace'):
            if l.startswith('[DIAG] '):
                m = re.search(r'dgq0\[hand=\d+ tx=\d+ full=(\d+)', l); full = int(m.group(1)) if m else full
                m = re.search(r'p0:infl=.*?plu=[0-9.]+ plc=([0-9.]+)', l); plc = float(m.group(1)) if m else plc
        out.append((hint, full, round(plc / loss, 3)))
    r = [x[2] for x in out]
    print(f"{arm} c8 rows={len(out)} hints={sorted({x[0] for x in out})} full>0 rows={sum(x[1] > 0 for x in out)} plc/truth min/max={min(r)}/{max(r)}  {[(x[1], x[2]) for x in out]}")
