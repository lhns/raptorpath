"""Zero-loss floor of BOCD predictive_loss_upper (law ledger E07): a port of raptorpath-math/src/changepoint.rs
BayesianChangepoint::update / predictive_quantile (default_fec: hazard 0.01, Beta(1,1), MAX_RUN_LENGTH 200, z(0.95)),
fed n received symbols and 0 losses per update, run to its fixed point.  python -I bocd_floor.py"""
import math,sys
M=200; H=0.01; Z=1.6448536269514722
def quant(a_rcv,b_lost):
    a=b_lost; b=a_rcv; t=a+b
    if t<2: return 0.5
    mean=a/t; var=a*b/(t*t*(t+1)); return min(1,max(0,mean+Z*math.sqrt(var)))
def run(n, steps):
    probs=[0.0]*(M+1); probs[0]=1.0
    stats=[(1.0,1.0)]*(M+1)
    for _ in range(steps):
        pred=[0.0]*(M+1)
        for r in range(M+1):
            if probs[r]<1e-300: continue
            a,b=stats[r]; pl=b/(a+b)
            pred[r]=math.exp(n*math.log(max(1e-300,1-pl)))
        new=[0.0]*(M+1); cp=0.0
        for r in range(M):
            j=probs[r]*pred[r]; new[r+1]+=j*(1-H); cp+=j*H
        j=probs[M]*pred[M]; new[M]+=j*(1-H); cp+=j*H
        new[0]=cp; s=sum(new); new=[p/s for p in new]
        st=stats[:]
        for r in range(M,0,-1):
            a,b=stats[r-1]; st[r]=(a+n,b)
        st[0]=(1.0+n,1.0); stats=st; probs=new
    wq=sum(probs[r]*quant(*stats[r]) for r in range(M+1) if probs[r]>=1e-300)
    return wq/sum(p for p in probs if p>=1e-300)
for n in [1,2,5,10,20,50,100,400,1000]:
    print(n, round(run(n,1500),5))
