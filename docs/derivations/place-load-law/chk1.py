# Review check (Fable, 2026-12-03), committed as run. Usage: python -I chk1.py <dir holding fluid4.py> > chk1.out
import sys, math
sys.path.insert(0, sys.argv[1])
import fluid4 as f
# 1. floor sensitivity on the HIGH side (doc ran only <= 16.0 on leg 0)
for fl in [(16.0,50.0),(16.5,50.0),(17.0,50.0),(18.0,50.0),(16.0,46.0),(14.4,43.8)]:
    arm=("toll","fixed",f.ORACLE,0.15,fl)
    w=f.w95(lambda W: f.solve(W,arm)[1])
    row=[f.solve(W,arm) for W in (256,288,304)]
    print("toll floor",fl,"W95 %.1f"%w," ".join("S %.3f s0 %.1f"%(r[0],r[2][0]) for r in row))
# 2. true marginal store cost from the envelope vs M/M/1 toll (leg 0), ms
print("leg0 envelope segment: lam_mid, s_mid, lam*ds/dlam (ms) | q=w-16 (ms), 1.08*lam*q^2 (ms)")
for (l0,s0),(l1,s1) in zip(f.ENV[0][1:],f.ENV[0][2:]):
    lm=(l0+l1)/2; sm=(s0+s1)/2
    marg=lm*(s1-s0)/(l1-l0)
    q=max(sm-1.6-16.0,0)
    print("  %5.0f %5.2f  %7.1f | %4.2f %7.1f"%(lm,sm,marg,q,1.08*lm*q*q*1e-3))
print("leg1 envelope: lam_mid, s_mid, lam*ds/dlam (ms) | toll with floor 50 / 43.8")
for (l0,s0),(l1,s1) in zip(f.ENV[1][1:],f.ENV[1][2:]):
    lm=(l0+l1)/2; sm=(s0+s1)/2
    marg=lm*(s1-s0)/(l1-l0)
    out=[]
    for fl in (50.0,43.8):
        q=max(sm-2.6-fl,0); I=lm*sm*1e-3+15; lh=I/(sm*1e-3)
        out.append(q+lh*q*q*1e-3)
    print("  %5.0f %5.2f  %7.1f | %6.1f %6.1f"%(lm,sm,marg,out[0],out[1]))
# 3. store-optimal marginal condition: s_i + lam_i s_i' equal across legs at best split?
