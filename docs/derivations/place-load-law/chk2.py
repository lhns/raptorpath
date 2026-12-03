# Review check (Fable, 2026-12-03), committed as run. Usage: python -I chk2.py <dir holding fluid4.py> > chk2.out
"""Reviewer's variants in fluid4's own closure: does the model identify the M/M/1 toll, or just 'more gain'?"""
import sys, math
sys.path.insert(0, sys.argv[1]); import fluid4 as f
def mk(form, k=0.0, basemul=0.5, T=0.15, floor=f.W0FLOOR):
    def law_share(lam, s, arm):
        (k0,a0),(k1,a1)=f.COUNTS["fixed"]
        I=(k0*lam[0]*s[0]*1e-3+a0, k1*lam[1]*s[1]*1e-3+(a1 if lam[1]>0 else 0.0))
        w=(s[0]-f.DWELL[0], s[1]-f.DWELL[1]); ref=min(s); c=[]
        for i in (0,1):
            base=(basemul+f.EPS[i])*w[i]; q=max(w[i]-floor[i],0.0)
            if form=="lin": load=k*q
            elif form=="toll": load=q*(1.0+(I[i]/(s[i]*1e-3))*q*1e-3)
            elif form=="cube": load=q+k*q**3
            c.append((load+base)/ref+f.EPS[i]/(1-f.EPS[i]))
        return 1.0/(1.0+math.exp(max(min((c[1]-c[0])/T,700.0),-700.0)))
    return law_share
def show(name, ls):
    f.law_share=ls; arm=("x","fixed",f.ORACLE,0.15)
    w=f.w95(lambda W: f.solve(W,arm)[1])
    cells=[f.solve(W,arm) for W in (256,288,304)]
    print(f"{name:34s} W95 {w:6.1f} | "+" ".join(f"S {c[0]:.3f} s0 {c[2][0]:.1f}" for c in cells))
print("form                               W95    | W256        W288        W304   (fixed count, floors 16.0/50.0, T 0.15)")
show("toll (doc)", mk("toll"))
for k in (1,2,3,5,10,20,40): show(f"linear k*q, k={k}", mk("lin",k=k))
show("q + 3*q^3 (ms)", mk("cube",k=3))
show("toll on a full-loop base (1+eps)w", mk("toll",basemul=1.0))
show("linear k=10, full-loop base", mk("lin",k=10,basemul=1.0))
