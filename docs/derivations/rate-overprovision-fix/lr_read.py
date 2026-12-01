"""Read plan 68r LR rows (docs/l1-raw/hoff68r/rep68r/diag-ld). usage: python -I lr_read.py <dir>"""
import sys, os, re, glob, statistics as st
from collections import Counter
def kv(line, k):
    m = re.search(r'(?:^|\s)' + re.escape(k) + r'=([^\s\]]+)', line)
    return m.group(1) if m else None
for c in sorted(glob.glob(os.path.join(sys.argv[1], '*LR*-c.log'))):
    rr, debt, ws, plu, rtt = [], [], [], [], []; J = Counter(); last = None
    for line in open(c, errors='replace'):
        if line.startswith('[SPAN]'):
            rr.append(float(kv(line, 'rr'))); debt.append(float(kv(line, 'debt'))); ws.append(int(kv(line, 'wsize')))
            if kv(line, 'rlaw'): J[kv(line, 'rlaw').split(',')[0][2:]] += 1
        elif line.startswith('[DIAG]') and ' cum=' in line:
            last = line
            if kv(line, 'plu'): plu.append(float(kv(line, 'plu')))
            rtt.append(float(kv(line, 'rtt').rstrip('ms')))
    cum = kv(last, 'cum').split('/'); src, cod = int(cum[0]), int(cum[1])
    retx = int(kv(last, 'retx')); rep = int(re.search(r'mpr\[rep=(\d+)', last).group(1))
    s = c[:-6] + '-s.log'; succ = rfa = None
    for line in open(s, errors='replace'):
        if line.startswith('[SUCC]'): succ = line
        if line.startswith('[RFA]'): rfa = line
    n = sum(J.values()) or 1
    print(f"{os.path.basename(c)[:-6]}: src {src} cod {cod} ({cod/src:.4f}) retx {retx} gap-reports {rep} "
          f"rr p50 {st.median(rr):.3f} debt p50 {st.median(debt):.2f} max {max(debt):.2f} wsize p50 {st.median(ws)} "
          f"plu p50 {st.median(plu) if plu else float('nan'):.4f} rtt p50 {st.median(rtt):.1f}ms "
          f"holes {kv(succ,'det')} orig {kv(succ,'orig_n')} rep {kv(succ,'rep_n')} orig_p50 {kv(succ,'orig_p50_us')} rep_p50 {kv(succ,'rep_p50_us')} "
          f"fill_coded {kv(rfa,'fill_coded')} rlaw " + ' '.join(f'{k}={v/n:.2f}' for k, v in sorted(J.items())))
