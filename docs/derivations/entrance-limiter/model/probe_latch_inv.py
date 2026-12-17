# Reviewer's fluid model of paper 6.9's rate stage against ONE ACK-clocked CUBIC flow. Not the engine.
# Tunnel: fixed capacity C, an elastic internal queue up to QMAX (bbr_rs's loose windows), then it refuses hand-offs.
# Variants: spec (source-limited probe repeats), norepeat (probe ends, window ages as specified), const (A = 0.9 C, CAKE-like).
import sys, math, collections
def run(variant, outside_ms=0.0, q=0.0667, qmax_ms=200.0, T=120.0, seed_chat=1.0):
    dt=0.001; MSS=1196.0; C=25e6/8; RT=0.090; EPS=0.1; P=0.25
    OUT=outside_ms/1000.0; QMAX=qmax_ms/1000.0*C
    chat=seed_chat*C; win=collections.deque([chat]*16,maxlen=16)   # start latched and honest
    rnd=0; probe=False; verdict_due=False; reprobe=False
    r_adm0=0.0; r_ack0=0.0; r_t0=0.0; r_srclim=False; prev_adm=0.0; prev_dur=RT
    cum_adm=0.0; cum_ack=0.0
    B=0.0; Q=0.0; line=collections.deque(); ackline=collections.deque()
    bdp=C*(RT+OUT)/MSS; W=0.7*bdp; Wmax=bdp; t_cut=0.0; O=0.0
    above_since=None; next_sig=0.0
    st=dict(pi=0,n=0,adm=0.0,qint=[],soj=[],sig=0,srcl=0,liml=0,rounds=0,chat=[],over=0)
    t=0.0
    while t<T:
        # source: CUBIC window, ACK clocked, unpaced
        K=(Wmax*0.3/0.4)**(1/3); tc=t-t_cut
        W=max(0.4*(tc-K)**3+Wmax, Wmax*0.7+3*0.3/1.7*tc/(RT+OUT+1e-9))
        send=max(0.0,W*MSS-O); O+=send; B+=send
        # limiter
        if variant=='const': A=(1-EPS)*C
        else: A=(1-EPS)*chat*(1+(P if probe else 0))
        room=max(0.0,QMAX-Q+C*dt)                # the tunnel refuses past its internal windows
        want=A*dt; adm=min(B,want,room)
        if B<=want and B<=room: r_srclim=True     # an admission instant found the queue empty
        B-=adm; Q+=adm; cum_adm+=adm
        dlv=min(Q,C*dt); Q-=dlv; line.append((t+RT,dlv))
        while line and line[0][0]<=t:
            _,b=line.popleft(); cum_ack+=b; ackline.append((t+OUT,b))
        while ackline and ackline[0][0]<=t:
            _,b=ackline.popleft(); O-=b
        # per-flow CoDel, reduced: signal when sojourn > T_f for I_f, then at most once per I_f
        I_f=max(RT+OUT,prev_dur); T_f=q*I_f; soj=B/max(A,1.0)
        if soj>T_f:
            if above_since is None: above_since=t
            if t-above_since>=I_f and t>=next_sig:
                Wmax=W; t_cut=t; st['sig']+=1; next_sig=t+I_f; above_since=None
        else: above_since=None
        # packet-timed round: ends when what was admitted at its start is acked
        if cum_ack>=r_adm0 and t-r_t0>0.005:
            dur=t-r_t0; s=min((cum_ack-r_ack0)/dur, prev_adm/prev_dur if prev_dur>0 else 1e18)
            st['rounds']+=1
            if variant!='const':
                was_probe=probe
                if verdict_due:                       # the sample of the probe round's last packet
                    verdict_due=False
                    if not r_prev_srclim:
                        win.append(s); chat=max(win); reprobe = s>=(1-EPS)*a_probe
                    else: reprobe = False  # the repeat is applied once, at the round's end
                elif r_srclim:
                    st['srcl']+=1
                    if s>chat: win.append(s); chat=max(win)
                else:
                    st['liml']+=1; win.append(s); chat=max(win)
                rnd+=1
                if was_probe: verdict_due=True; r_prev_srclim=r_srclim; a_probe=A
                probe = reprobe or (rnd%8==0 and not was_probe)
                if variant in('spec','inv') and was_probe and r_srclim: probe=True
                if variant=='inv' and was_probe:
                    a_r=(cum_adm-r_adm_start)/dur; d_r=(cum_ack-r_ack0)/dur
                    if d_r<0.98*a_r: win.append(d_r); chat=max(win); probe=False; verdict_due=False; rnd=1
                reprobe=False
            prev_adm=cum_adm-r_adm_start if st['rounds']>1 else A*dur; prev_dur=dur
            r_adm0=cum_adm; r_ack0=cum_ack; r_t0=t; r_srclim=False
            r_adm_start=cum_adm
        if st['rounds']==0: r_adm_start=0.0
        if t>20:
            st['n']+=1; st['pi']+=probe; st['adm']+=adm; st['qint'].append(Q/C*1000); st['soj'].append(soj*1000)
            st['chat'].append(chat/C); st['over']+= (Q>0.010*C)
        t+=dt
    n=st['n']; qi=sorted(st['qint']); so=sorted(st['soj']); ch=sorted(st['chat'])
    pc=lambda v,p: v[int(p*(len(v)-1))]
    print(f"{variant:9s} out={outside_ms:3.0f}ms q={q:.3f} | pi-share {st['pi']/n:.2f} | goodput {st['adm']/(n*dt)/C:.3f} C | "
          f"tunnel queue p50/p95/max {pc(qi,.5):.0f}/{pc(qi,.95):.0f}/{qi[-1]:.0f} ms, >10 ms {st['over']/n:.2f} of time | entrance soj p50/p95 {pc(so,.5):.0f}/{pc(so,.95):.0f} ms | "
          f"Chat/C min/med/max {ch[0]:.2f}/{pc(ch,.5):.2f}/{ch[-1]:.2f} | signals {st['sig']} | rounds src/lim {st['srcl']}/{st['liml']}")
for out in (0.0,60.0):
    run('inv',out)
run('inv',0.0,q=0.05); run('inv',0.0,q=0.10)
