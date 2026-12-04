"""Post-hoc readings on VM batch 1 Stage A logs (docs/l1-raw/vmb1/sa-diag-ld.tgz, sa/diag-ld only).
python -I -X utf8 stored.py <dir>   (ledger rows E04 E07 E09 E12)"""
import glob,re,sys,statistics as st,collections
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from guard import stage_a
D=stage_a(sys.argv[1])   # Stage A only; r1/diag-ld is another stage (c2 Realtime)
def med(x): return st.median(x) if x else float('nan')
def q(x,p):
    x=sorted(x); return x[min(len(x)-1,int(p*len(x)))] if x else float('nan')
B={'B0':1.0,'S1':1.0,'S2':1.0}   # b(delta) = 1: every Stage A arm is Auto (B0 = base with copies, S1 = base + gauges, S2 = no copies)
NET={'c2-100':[10.0],'c8-100':[10.0,40.0]}   # netem loop RTT per leg, ms
LINK={'c2-100':[100e6],'c8-100':[100e6,20e6]}
out=collections.defaultdict(lambda: collections.defaultdict(list))
for cell in ['c2-100','c8-100']:
  for arm in ['B0','S1','S2']:
    for f in sorted(glob.glob(f'{D}/{cell}@def-{arm}-*-c.log')):
        drv=f.replace('-c.log','-drv.out')
        truth={}; 
        for l in open(drv,encoding='utf8',errors='replace'):
            m=re.search(r'\[TRUTH\] leg=(\d).*egress_dgrams=(\d+) egress_skbs=(\d+).*loss=([\d.]+)',l)
            if m: truth[int(m.group(1))]=(float(m.group(4)),int(m.group(2))/int(m.group(3)))
        key=(cell,arm)
        prev={}; ticks=[]
        spans=[]
        for l in open(f,encoding='utf8',errors='replace'):
            if '[DIAG]' in l:
                t=float(re.search(r't=([\d.]+)s',l).group(1))
                src=float(re.search(r' src=(\d+)sym/s',l).group(1))
                rt=float(re.search(r' rtt=([\d.]+)ms',l).group(1))
                legs={}
                for m in re.finditer(r'p(\d):infl=.*?btlbw=(\d+) est=(\w) pl=([\d.]+) cmp=\S+ rtt=(\d+)/wrtt=(\d+)/rtp(\d+)ms rtp_us=(\d+) sig_us=(\S+?)/n(\d+) rvar_us=(\S+?)/n(\d+) qsp_us=(\S+?)/n.*?plu=([\d.]+) plc=([\d.]+)',l):
                    i=int(m.group(1)); legs[i]=dict(btlbw=float(m.group(2)),rtt=float(m.group(5)),wrtt=float(m.group(6)),rtp=float(m.group(8))/1e3,sig=m.group(9),rvar=m.group(11),qsp=m.group(13),plu=float(m.group(14)),plc=float(m.group(15)))
                tx={int(m.group(1)):int(m.group(2)) for m in re.finditer(r'dgq(\d)\[hand=\d+ tx=(\d+)',l)}
                ticks.append((t,src,rt,legs,tx))
            elif '[SPAN]' in l:
                m=re.search(r't=([\d.]+)s .*wsize=(\d+) a_star=Some\((\d+)\).* ar=(\d+) ',l)
                if m: spans.append((float(m.group(1)),int(m.group(2)),int(m.group(3)),float(m.group(4))))
        # per tick
        for k in range(1,len(ticks)):
            t,src,rt,legs,tx=ticks[k]; t0,_,_,_,tx0=ticks[k-1]
            if src<=0 or t<2.0 or t-t0<=0: continue
            for i,L in legs.items():
                o=out[key+(i,)]
                rate=(tx.get(i,0)-tx0.get(i,0))/(t-t0)
                if rate>0 and L['btlbw']>0:
                    o['x_tx'].append(L['btlbw']/rate)
                    o['x_link'].append(L['btlbw']/(LINK[cell][i]/8/1300.0))
                    o['txrate'].append(rate)
                if i in truth:
                    o['plu_ratio'].append(L['plu']/truth[i][0]); o['truth'].append(truth[i][0]); o['gso'].append(truth[i][1])
                    o['plu'].append(L['plu']); o['plc_ratio'].append(L['plc']/truth[i][0])
                try:
                    rv=float(L['rvar'])/1e3; 
                    if L['rtt']>0: o['rvar_over_srtt'].append(rv/L['rtt']); o['rvar_ms'].append(rv); o['rtt'].append(L['rtt']); o['wrtt'].append(L['wrtt']); o['rtp'].append(L['rtp'])
                    o['sig_ms'].append(float(L['sig'])/1e3); o['qsp_ms'].append(float(L['qsp'])/1e3)
                except ValueError: pass
        # span: ask = ar*b*rtt (worst-leg rtt unknown: use top-level rtt of nearest DIAG tick)
        ts=[x[0] for x in ticks]
        for (t,ws,a,ar) in spans:
            if t<2.0 or ar<=0: continue
            k=min(range(len(ticks)),key=lambda j:abs(ts[j]-t))
            legs=ticks[k][3]
            o=out[key+('span',)]
            o['astar'].append(a); o['wsize'].append(ws); o['ar'].append(ar)
            rts=[L['rtt'] for L in legs.values()]
            if not rts: continue
            b=B[arm]
            o['ask_lo'].append(ar*b*min(rts)/1e3); o['ask_hi'].append(ar*b*max(rts)/1e3)
            o['pin_lo'].append(ar*b*min(rts)/1e3>=ws); o['pin_obs'].append(a>=201)
            for j,r in enumerate(NET[cell]):
                o[f'ask_honest{j}'].append(ar*b*r/1e3); o[f'pin_honest{j}'].append(ar*b*r/1e3>=ws)
def sh(x): return sum(x)/len(x) if x else float('nan')
print('== E04: btlbw over the leg wire tx rate (x_tx) and over the link rate in 1300-B datagrams (x_link), ticks t>=2s')
for k in sorted(out,key=str):
    if k[2]=='span': continue
    o=out[k]
    print(k,'n=%d txrate p50 %.0f  x_tx p10/p50/p90 %.1f/%.1f/%.1f  x_link p50 %.1f'%(len(o['x_tx']),med(o['txrate']),q(o['x_tx'],.1),med(o['x_tx']),q(o['x_tx'],.9),med(o['x_link'])))
print('== E07: plu against wire truth per leg')
for k in sorted(out,key=str):
    if k[2]=='span': continue
    o=out[k]; r=o['plu_ratio']
    if not r: continue
    print(k,'n=%d truth %.4f gso %.2f  plu p10/p50/p90 %.4f/%.4f/%.4f  below truth %.2f  above 2x %.2f  plc/truth p50 %.2f'%(len(r),med(o['truth']),med(o['gso']),q(o['plu'],.1),med(o['plu']),q(o['plu'],.9),sh([x<1 for x in r]),sh([x>2 for x in r]),med(o['plc_ratio'])))
print('== E09: measured mean deviation rvar against the app-echo srtt per leg (stand-in 0.125; floor binds iff rvar/srtt < 1/16)')
for k in sorted(out,key=str):
    if k[2]=='span': continue
    o=out[k]; r=o['rvar_over_srtt']
    if not r: continue
    print(k,'n=%d rtt p50 %.0f ms wrtt %.0f rtp %.1f  rvar p10/p50/p90 %.2f/%.2f/%.2f ms  sig p50 %.2f qsp p50 %.2f  rvar/srtt p50 %.4f p90 %.4f max %.4f  share<1/16 %.3f'%(len(r),med(o['rtt']),med(o['wrtt']),med(o['rtp']),q(o['rvar_ms'],.1),med(o['rvar_ms']),q(o['rvar_ms'],.9),med(o['sig_ms']),med(o['qsp_ms']),med(r),q(r,.9),max(r),sh([x<1/16 for x in r])))
print('== E12/S02: A* ask = ar*b*rtt against wsize (ar read on a 0.5 s window, the law on 8*srtt)')
for k in sorted(out,key=str):
    if k[2]!='span': continue
    o=out[k]
    if not o['astar']: continue
    s='%s n=%d ar p50 %.0f wsize %d-%d a_star p10/p50 %d/%d  ask(lo rtt) p10/p50 %.0f/%.0f  pinned(ask>=wsize) %.3f  a_star>=201 %.3f'%(k,len(o['astar']),med(o['ar']),min(o['wsize']),max(o['wsize']),q(o['astar'],.1),med(o['astar']),q(o['ask_lo'],.1),med(o['ask_lo']),sh(o['pin_lo']),sh(o['pin_obs']))
    for j in range(len(NET[k[0]])):
        s+='  | honest leg%d ask p50 %.0f pinned %.3f'%(j,med(o[f'ask_honest{j}']),sh(o[f'pin_honest{j}']))
    print(s)
