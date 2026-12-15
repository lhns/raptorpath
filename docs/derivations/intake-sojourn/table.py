import re,json,sys,statistics as st
def pct(a,p): a=sorted(a); return a[int(p*(len(a)-1))] if a else float('nan')
print('row | cfg | ping p50/p95/max ms | ping loss % | iperf Mb/s | inner retx cli,srv | tun TXdrop | TUNQ depth p50/max | B0,B1 mean | beta0 mean | L0 ms mean | gate hand_bind0 | store cap=4096 share | wait[paused] | cli CPU % | loadavg')
for d in sys.argv[1:]:
    try:
        meta=open(d+'/meta.txt').read().splitlines()[1]
        rt=[float(x) for x in re.findall(r'time=([\d.]+) ms',open(d+'/ping.log').read())]
        j=json.load(open(d+'/iperf.json')); rate=j['end']['sum_received']['bits_per_second']/1e6
        t0=j['start']['timestamp']['timesecs']; dur=j['start']['test_start']['duration']
        end=open(d+'/end.txt').read()
        # nstat omits zero counters, so read each namespace's section on its own
        cs,_,rest=end.partition('## server nstat'); ss_,_,_=rest.partition('## client rpath0')
        rt_=lambda t:(re.search(r'TcpRetransSegs\s+(\d+)',t) or [None,'0'])[1]
        retx=f"{rt_(cs)},{rt_(ss_)}"
        pl=re.search(r'([\d.]+)% packet loss',open(d+'/ping.log').read()); pl=pl.group(1) if pl else '-'
        drop=re.search(r'## client rpath0.*?TX:.*?\n\s+\d+\s+\d+\s+\d+\s+(\d+)',end,re.S).group(1)
        log=open(d+'/client.log',errors='replace').read()
        tq=[(int(a)/1000,int(b)) for a,b in re.findall(r'\[TUNQ\] t_ms=(\d+) depth_max=(\d+)',log)]
        tq=[b for a,b in tq if t0<=a<=t0+dur]
        hoff=re.findall(r'^\[HOFF\] t=([\d.]+)s.*?p0\[B=(\d+)/.*?L=([\d.]+)ms beta=([\d.]+) hand_bind=([\d.]+).*?p1\[B=(\d+)/',log,re.M)
        # restrict to load window: HOFF t is relative to client start; approximate with the busy lines (B or bind > 0) not possible -> use lines where t within [tstart, tstart+dur], tstart from first DIAG with good>1
        diag=re.findall(r'^\[DIAG\] t=([\d.]+)s win=\d+/(\d+) .*?good=([\d.]+)Mbit.*?wait\[tun=\d+% paused=(\d+)%',log,re.M)
        busy=[float(t) for t,c,g,p in diag if float(g)>1]
        lo,hi=(min(busy),max(busy)) if busy else (0,0)
        H=[h for h in hoff if lo<=float(h[0])<=hi]
        D=[x for x in diag if lo<=float(x[0])<=hi]
        B0=st.mean(int(h[1]) for h in H) if H else 0; B1=st.mean(int(h[5]) for h in H) if H else 0
        L0=st.mean(float(h[2]) for h in H) if H else 0; be=st.mean(float(h[3]) for h in H) if H else 0
        hb=st.mean(float(h[4]) for h in H) if H else 0
        pin=sum(1 for x in D if x[1]=='4096')/max(1,len(D)); wp=st.mean(int(x[3]) for x in D) if D else 0
        S=[l for l in open(d+'/samples.txt') if l.startswith('### t=')]
        def f(l,k):
            m=re.search(k,l); return m.group(1) if m else None
        pts=[(float(f(l,r't=([\d.]+)')),int(f(l,r' c=(\d+)j')),f(l,r'load=([\d.]+)')) for l in S]
        pts=[p for p in pts if t0<=p[0]<=t0+dur]
        cpu=(pts[-1][1]-pts[0][1])/(pts[-1][0]-pts[0][0]) if len(pts)>1 else float('nan')
        la=[float(p[2]) for p in pts if p[2]]
        cfg=re.sub(r'outage=0/0 opath=0 |netem_limit=1000 ','',meta)
        print(f"{d.split('/')[-1]} | {cfg} | {pct(rt,.5):.0f}/{pct(rt,.95):.0f}/{max(rt):.0f} | {pl} | {rate:.1f} | {retx} | {drop} | {pct(tq,.5)}/{max(tq) if tq else '-'} | {B0:.0f},{B1:.0f} | {be:.0f} | {L0:.1f} | {hb:.2f} | {pin:.2f} | {wp:.0f}% | {cpu:.0f} | {st.mean(la) if la else '-'}")
    except Exception as e:
        print(d,'ERR',repr(e))
