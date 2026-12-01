"""Port of raptorpath-math r_saturation / p_fec_normal (lib.rs:920, :952) at f5b86db9.
usage: python -I rsat.py   (prints r_sat over srtt for the c2/c8 operating points)"""
import math
def surv(z): return 0.5 * math.erfc(z / math.sqrt(2))
def pfec(r, e, W, s2):
    if r <= 0: return 0.0
    num = r * (1 - e) - e
    if num <= 0: return 0.0
    return 1 - surv(math.sqrt(W) * num / math.sqrt(e * (1 - e) * (r + s2)))
def rsat(e, s2, W, srtt, tsym):
    b = (s2 + 1) / 2; best = (math.inf, 1.0)
    for i in range(199):
        r = 0.01 + 0.005 * i
        c = (1 - pfec(r, e, W, s2)) * 1.5 * srtt + b * tsym * (1 + r) / (r * (1 - e)) + 0.5 * (1 + r) * W * tsym
        if c < best[0]: best = (c, r)
    return best[1]
tsym = 1200 / (100e6 / 8 * 0.76)   # c2 Auto: symbol 1200 B at the measured ~76 Mbit/s goodput-rate estimate
for e in (0.0285, 0.025):
    for s2 in (13, 16.5, 30):
        print(f'eps {e} sigma2 {s2}: ' + ' '.join(f'srtt {s*1e3:.0f}ms->{rsat(e, s2, 201, s, tsym):.3f}' for s in (0.263, 0.150, 0.041, 0.020, 0.010)))
print('closed form sqrt((s2+1)/(W(1-e))) vs grid, and srtt sensitivity:')
for (e, s2, W, tsym) in ((0.048, 20, 201, 1200/(83e6/8)), (0.025, 11.5, 201, 1200/(83e6/8)), (0.025, 16.5, 201, tsym)):
    cf = math.sqrt((s2 + 1) / (W * (1 - e)))
    print(f'  eps {e} s2 {s2} W {W}: closed {cf:.3f} grid ' + ' '.join(f'{s*1e3:.0f}ms:{rsat(e, s2, W, s, tsym):.3f}' for s in (0.6, 0.25, 0.01)))
# low-rate cell: 36 sym/s, W ~ 1-2, srtt 11 ms
for W in (1, 2, 5, 20):
    print(f'  LR W {W}: ' + ' '.join(f'eps {e}: {rsat(e, 13, W, 0.011, 1/36):.3f}' for e in (0.001, 0.01, 0.025)))
