import numpy as np, itertools
from scipy.special import erfc
def pfec(r,e,W,s2):
    n=r*(1-e)-e
    z=np.sqrt(W)*n/np.sqrt(e*(1-e)*(r+s2))
    p=0.5*erfc(-z/np.sqrt(2))
    return np.where(n>0,p,0.0)
h=0.005; R=0.01+h*np.arange(199)
D=np.exp(np.linspace(np.log(0.003),np.log(5000),4000))
worst=[]
for e,s2,srtt,ts,W in itertools.product((0.005,0.01,0.03,0.06,0.1,0.2,0.3,0.45),(1.5,3,6,12,20),(0.005,0.02,0.1,0.3,0.6),(4.3e-6,4.3e-5,4.3e-4,4.3e-3,0.028),(16,64,201,512)):
    b=(s2+1)/2
    p99=(1-pfec(R,e,W,s2))*1.5*srtt + b*ts*(1+R)/(R*(1-e)) + 0.5*(1+R)*W*ts
    L=np.log(0.5*srtt+p99); g=np.log1p(R)
    k=R[np.argmin(L[None,:]+g[None,:]/D[:,None],axis=1)]
    j=np.abs(np.diff(k))>0.0125   # > 2.5 grid steps between adjacent deltas (0.3 % apart)
    if j.any():
        dmax=D[1:][j].max(); worst.append((dmax,e,s2,srtt,ts,W,k[1:][j][-1],k[:-1][j][-1]))
worst.sort(reverse=True)
print(len(worst),"inputs with jumps; top delta*:")
for w in worst[:25]: print(["%.4g"%x for x in w])
print("count delta*>=0.4:",sum(w[0]>=0.4 for w in worst),"  >=5:",sum(w[0]>=5 for w in worst),"  >=40:",sum(w[0]>=40 for w in worst))
