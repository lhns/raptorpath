# Per-second time series: ping RTT (max in the second), TUNQ depth, netem backlogs, store win, paused%, iperf rate, CPU.
import re,sys,json,collections
d=sys.argv[1]
ping=collections.defaultdict(list)
for m in re.finditer(r'\[(\d+\.\d+)\].*?time=([\d.]+) ms',open(d+'/ping.log').read()):
    ping[int(float(m.group(1)))].append(float(m.group(2)))
# ping sent time = recv time - rtt
tunq={}
diag={}
for line in open(d+'/client.log',errors='replace'):
    m=re.match(r'\[TUNQ\] t_ms=(\d+) depth_max=(\d+) depth_mean=(\d+)',line)
    if m: tunq[int(m.group(1))//1000]=(int(m.group(2)),int(m.group(3)))
samples=[]
cur=None
for line in open(d+'/samples.txt'):
    if line.startswith('### t='):
        m=re.match(r'### t=([\d.]+) el=(\d+) c=(\d+)j max_thr=(\d+)j\((\S*)\) s=(\d+)j max_thr=(\d+)j\((\S*)\)',line)
        cur={'t':int(float(m.group(1))),'el':int(m.group(2)),'ccpu':int(m.group(3)),'cthr':int(m.group(4)),'cthrn':m.group(5),'scpu':int(m.group(6)),'sthr':int(m.group(7))}
        samples.append(cur)
    elif line.startswith('### OUTAGE'):
        samples.append({'ev':line.strip()})
    elif cur is not None:
        k=line.split()[0]
        if k=='tc':
            dev=line.split()[1]
            m=re.search(r'backlog (\S+) (\d+)p',line); cur['bl_'+dev]=int(m.group(2)) if m else -1
        elif k=='tun':
            m=re.search(r'TX: bytes packets errors dropped carrier collsns\s+(\d+) (\d+) (\d+) (\d+)',line)
            cur['tundrop']=int(m.group(4)) if m else -1
        elif k=='tunq':
            m=re.search(r'backlog (\S+) (\d+)p',line); cur['tunqbl']=int(m.group(2)) if m else -1
        elif k=='ss':
            m=re.search(r' cwnd:(\d+)',line); cur['cwnd']=int(m.group(1)) if m else 0
            m=re.search(r' rtt:([\d.]+)',line); cur['srtt']=float(m.group(1)) if m else 0
print('el  pingmax  tunq(max/mean) bl_c0 bl_c1 tundrop tunqbl cwnd tcp_srtt ccpu%(maxthr) scpu%')
for s in samples:
    if 'ev' in s: print(s['ev']); continue
    t=s['t']; p=ping.get(t,[]); tq=tunq.get(t,('-','-'))
    print('%3d %7s %10s %5s %5s %6s %5s %5s %7s %4d(%d %s) %4d'%(s['el'],'%.0f'%max(p) if p else '-', '%s/%s'%tq, s.get('bl_c0'),s.get('bl_c1'),s.get('tundrop'),s.get('tunqbl'),s.get('cwnd'),s.get('srtt'),s['ccpu'],s['cthr'],s['cthrn'],s['scpu']))
