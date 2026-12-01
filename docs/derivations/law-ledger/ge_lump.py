"""Gilbert-Elliott state after an outage lump (law ledger E08): a port of raptorpath-math/src/gilbert_elliott.rs
record_symbol / p_gb / p_bg / mean_burst_length and lib.rs burst_variance_factor. A 3 % iid stream, then L losses,
then lr receives in the same record_batch call (control/estimator.rs:323-330). python -I ge_lump.py"""
import random
class GE:
    def __init__(s): s.gg=s.gb=s.bg=s.bb=0.0; s.st='G'
    def rec(s,ok):
        for k in ('gg','gb','bg','bb'): setattr(s,k,getattr(s,k)*0.999)
        n='G' if ok else 'B'; setattr(s,{('G','G'):'gg',('G','B'):'gb',('B','G'):'bg',('B','B'):'bb'}[(s.st,n)],getattr(s,{('G','G'):'gg',('G','B'):'gb',('B','G'):'bg',('B','B'):'bb'}[(s.st,n)])+1); s.st=n
    def pgb(s): t=s.gg+s.gb; return 0 if t<1 else s.gb/t
    def pbg(s): t=s.bg+s.bb; return 0 if t<1 else s.bg/t
    def B(s): p=s.pbg(); return 1.0 if p<1e-10 else 1/p
    def s2(s):
        p,q=s.pgb(),s.pbg()
        if p<=0 or q<=0: return 1.0
        return max(1,1+2*(1-p-q)/(p+q))
random.seed(1)
for L in [1000,3000,15000]:
  for lr in [1,2,10,100]:
    g=GE()
    for _ in range(20000): g.rec(random.random()>0.03)
    for _ in range(L): g.rec(False)
    mid=g.B()
    for _ in range(lr): g.rec(True)
    print(f"L={L} lr={lr}: mid-lump B={mid:.3g}; after call B={g.B():.4g} sigma2={g.s2():.4g}")
