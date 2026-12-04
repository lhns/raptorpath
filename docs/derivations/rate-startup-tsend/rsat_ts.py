# r_saturation grid (raptorpath-math lib.rs) as a Python copy: r_sat against t_sym. python -I rsat_ts.py
import math
def surv(z): return 0.5*math.erfc(z/math.sqrt(2))
def pfec(r,e,w,s2):
    n=r*(1-e)-e
    if n<=0: return 0.0
    d=math.sqrt(e*(1-e)*(r+s2)); return 1-surv(math.sqrt(w)*n/d)
def rsat(e,s2,w,srtt,ts):
    b=(s2+1)/2; best=(1.0,float('inf'))
    for i in range(199):
        r=0.01+0.005*i
        c=(1-pfec(r,e,w,s2))*1.5*srtt+b*ts*(1+r)/(r*(1-e))+0.5*(1+r)*w*ts
        if c<best[1]: best=(r,c)
    return best[0]
for w in (64,128,256):
  for srtt in (0.012,0.02,0.04):
    row=[]
    for k in (0.125,0.25,0.5,1,2,4,8,64):
        ts=508/12.5e6*k   # Realtime symbol 508 B at 100 Mbit/s
        row.append(f"{k}:{rsat(0.03,3.0,w,srtt,ts):.3f}")
    print(w,srtt," ".join(row))
print("wide")
for e in (0.01,0.03,0.1):
  for w in (16,128):
    print(e,w," ".join(f"{ts:.0e}:{rsat(e,3.0,w,0.02,ts):.3f}" for ts in (1e-6,1e-5,4e-5,1e-4,3e-4,1e-3,3e-3,1e-2)))
