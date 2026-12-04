"""Per-tick store cap, paused share and per-leg Copa anchor inputs from a sender [DIAG] log (full-store-holes.md §2).
usage: python -I cap_trace.py <c.log>"""
import re,sys
for l in open(sys.argv[1],encoding='utf-8',errors='replace'):
    if not l.startswith('[DIAG]'): continue
    t=float(re.search(r't=([\d.]+)s',l)[1])
    w=re.search(r'win=(\d+)/',l)[1]; pz=re.search(r'paused=(\d+)%',l)[1]
    p=re.findall(r'p(\d):infl=\d+/sinfl=\d+/bdp(\d+).*?btlbw=(\d+).*?rtp(\d+)ms',l)
    print(f"{t:6.1f} win={w:>5} paused={pz:>3}% "+" ".join(f"p{a}:bdp{b} bw{c} rtp{d}" for a,b,c,d in p))
