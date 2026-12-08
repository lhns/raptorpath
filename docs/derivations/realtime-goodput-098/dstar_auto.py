# delta* near the c2 operating point and the Auto/Realtime ±2 % windows
import numpy as np, itertools
from scipy.special import erfc
exec(open('dstar.py').read().split('worst=[]')[0])
for name,lo,hi in (("Auto",0.49,0.51),("Realtime",49,51)):
    n=tot=0
    for e,s2,srtt,ts,W in itertools.product((0.005,0.01,0.03,0.06,0.1,0.2,0.3,0.45),(1.5,3,6,12,20),(0.005,0.02,0.1,0.3,0.6),(4.3e-6,4.3e-5,4.3e-4,4.3e-3,0.028),(16,64,201,512)):
        b=(s2+1)/2; p99=(1-pfec(R,e,W,s2))*1.5*srtt + b*ts*(1+R)/(R*(1-e)) + 0.5*(1+R)*W*ts
        L=np.log(0.5*srtt+p99); g=np.log1p(R)
        k=[R[np.argmin(L+g/d)] for d in (lo,hi)]; tot+=1
        if abs(k[0]-k[1])>0.0125: n+=1
    print(name,"+-2%% window: %d of %d input points step by > 2.5 grid steps"%(n,tot))
