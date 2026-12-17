# Fluid model of the re-derived entrance rate stage (paper 6.9 rev 2) against ONE ACK-clocked CUBIC flow.
# Built on Fable's probe_latch.py (same source, same reduced per-flow CoDel, same elastic tunnel queue).
# Rate law under test:
#   kappa_k = inflight at round end > C_hat * R_min          (the tunnel holds a queue: a capacity reading)
#   C_hat  <- s_k                                             if kappa_k
#   C_hat  <- C_hat * (1 + g)                                 if not kappa_k and the round was limiter-limited
#   C_hat  <- C_hat                                           otherwise (source-limited)
#   A = (1 - eps) * C_hat ,  (1 + g)^8 = 1/(1 - eps)
# Capacity schedule: C0 until t_dn, frac*C0 until t_up, C0 after. Optional per-10ms capacity jitter.
import sys, math, random, collections, heapq
def run(variant='grow', outside_ms=0.0, q=0.0667, qmax_ms=200.0, T=140.0, eps=0.1, sched=(1e9,1e9,1.0),
        jit=0.0, seed=1, start=1.0, rmin_jit=0.0, quiet=False, kap='K1', djit_ms=0.0, rt_dn=1.0, theta=0.05, nmin=2, wmin=16):
    rng=random.Random(seed)
    dt=0.001; MSS=1196.0; C0=25e6/8; RT=0.090; OUT=outside_ms/1000.0; QMAX=qmax_ms/1000.0*C0
    g=(1-eps)**(-1/8)-1
    chat=start*C0
    r_adm0=0.0; r_ack0=0.0; r_t0=0.0; r_srclim=False; r_adm_start=0.0; prev_adm=0.0; prev_dur=RT
    cum_adm=0.0; cum_ack=0.0; rmin=1e9; durs=collections.deque(maxlen=64); rv=0.0; sr=RT
    B=0.0; Q=0.0; hl=[]; ackline=collections.deque()
    bdp=C0*(RT+OUT)/MSS; W=0.7*bdp; Wmax=bdp; t_cut=0.0; O=0.0
    above_since=None; next_sig=0.0; cj=1.0
    st=dict(ac=[],n=0,adm=0.0,qint=[],soj=[],sig=0,k=0,lim=0,src=0,rounds=0,chat=[],seg=collections.defaultdict(lambda:[0,0.0,0.0,[]]))
    t=0.0; follow=None; recover=None
    while t<T:
        C=C0*(sched[2] if sched[0]<=t<sched[1] else 1.0)
        if jit>0 and int(t*1000)%10==0: cj=1.0+rng.uniform(-jit,jit)
        Ce=C*cj
        K=(Wmax*0.3/0.4)**(1/3); tc=t-t_cut
        W=max(0.4*(tc-K)**3+Wmax, Wmax*0.7+3*0.3/1.7*tc/(RT+OUT+1e-9))
        send=max(0.0,W*MSS-O); O+=send; B+=send
        A=(1-eps)*C0 if variant=='const' else (1-eps)*chat
        room=max(0.0,QMAX-Q+Ce*dt)
        want=A*dt; adm=min(B,want,room)
        if B<=want and B<=room: r_srclim=True
        B-=adm; Q+=adm; cum_adm+=adm
        dlv=min(Q,Ce*dt); Q-=dlv; heapq.heappush(hl,(t+RT*(rt_dn if sched[0]<=t<sched[1] else 1.0)+rng.uniform(0,djit_ms/1000.0),dlv))
        while hl and hl[0][0]<=t:
            _,b=heapq.heappop(hl); cum_ack+=b; ackline.append((t+OUT,b))
        while ackline and ackline[0][0]<=t:
            _,b=ackline.popleft(); O-=b
        I_f=max(RT+OUT,prev_dur); T_f=q*I_f; soj=B/max(A,1.0)
        if soj>T_f:
            if above_since is None: above_since=t
            if t-above_since>=I_f and t>=next_sig:
                Wmax=W; t_cut=t; st['sig']+=1; next_sig=t+I_f; above_since=None
        else: above_since=None
        if cum_ack>=r_adm0 and t-r_t0>0.005:
            dur=t-r_t0
            a_fl=prev_adm/prev_dur if prev_dur>0 else 1e18
            s=min((cum_ack-r_ack0)/dur, a_fl)
            st['rounds']+=1
            A_now=(1-eps)*chat
            if st['rounds']>2: rmin=min(rmin, dur*(1+rng.uniform(-rmin_jit,rmin_jit)))
            durs.append(dur)
            if variant=='aimd' and st['rounds']>2:
                rm=min(list(durs)[-wmin:]); sq=min(list(durs)[-nmin:])-rm; d=(cum_ack-r_ack0)/dur
                rv=rv+0.25*(abs(dur-sr)-rv); sr=sr+0.125*(dur-sr)
                thr=theta*rm+(4*rv if kap=='RV' else 0.0)
                if sq>thr and not r_srclim: chat=min(chat,d); st['k']+=1
                elif sq>thr: st['src']+=1
                elif not r_srclim: chat*=1+g; st['lim']+=1
                else: st['src']+=1
            if variant=='grow' and st['rounds']>2:
                inflight=cum_adm-cum_ack; d=(cum_ack-r_ack0)/dur
                k1=inflight>chat*rmin; k2=d<(1-eps/2)*a_fl
                k4=d<(1-eps/2)*A_now
                kk={'K1':k1,'K2':k2,'K3':k1 and k2,'K4':k1 and k4,'K5':k4 and not r_srclim,'K6':k4}[kap]
                if kk:
                    chat=d; st['k']+=1
                elif not r_srclim:
                    chat*=1+g; st['lim']+=1
                else: st['src']+=1
            prev_adm=cum_adm-r_adm_start; prev_dur=dur
            r_adm0=cum_adm; r_ack0=cum_ack; r_t0=t; r_srclim=False; r_adm_start=cum_adm
        if follow is None and t>=sched[0] and chat<=1.1*C: follow=t-sched[0]
        if recover is None and t>=sched[1] and chat>=0.95*C0/(1) : recover=t-sched[1]
        seg='dn' if sched[0]<=t<sched[1] else ('post' if t>=sched[1] else 'pre')
        if t>20:
            sg=st['seg'][seg]; sg[0]+=1; sg[1]+=adm; sg[2]+=C*dt; sg[3].append(Q/C*1000)
            st['ac'].append(((1-eps)*chat if variant!='const' else (1-eps)*C0)/C)
            st['n']+=1; st['adm']+=adm; st['qint'].append(Q/C*1000); st['soj'].append(soj*1000); st['chat'].append(chat/C)
        t+=dt
    pc=lambda v,p: sorted(v)[int(p*(len(v)-1))] if v else float('nan')
    out=[]
    for k in ('pre','dn','post'):
        sg=st['seg'][k]
        if sg[0]: out.append(f"{k}: good {sg[1]/sg[2]:.3f} C, tq p50/p95 {pc(sg[3],.5):.0f}/{pc(sg[3],.95):.0f} ms")
    ch=st['chat']
    line_=(f"{variant:5s} {kap} rtdn={rt_dn} th={theta} n={nmin} dj={djit_ms:.0f} out={outside_ms:3.0f} q={q:.3f} jit={jit:.2f} eps={eps:.2f} sched={sched} | "+" | ".join(out)+
           f" | entr soj p50/p95 {pc(st['soj'],.5):.0f}/{pc(st['soj'],.95):.0f} | Chat/C min/p50/max {min(ch):.2f}/{pc(ch,.5):.2f}/{max(ch):.2f}"
           f" | rounds k/lim/src {st['k']}/{st['lim']}/{st['src']} | follow {follow} recover {recover} | sig {st['sig']}")
    if not quiet: print(line_)
    return line_
