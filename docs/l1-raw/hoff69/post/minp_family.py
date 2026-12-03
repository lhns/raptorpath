import json,sys,random,bisect
ld=sys.argv[1]
rows=[json.loads(l[7:]) for l in open(ld,encoding='utf-8',errors='replace') if l.startswith('P38ROW ')]
CELLS=("c1s-400","c1d-400","c2-100","c8-100"); LONG=("c2-100","c8-100")
BYTES={r['cell']:None for r in rows}
def val(r,k):
    if k in('cpu_cli','cpu_srv'):
        b={"c1s-400":4e8,"c1d-400":4e8,"c2-100":6e8,"c8-100":6e8}[r['cell']]; return r[k]/(b/1e9)
    return r[k]
def defs(cell):
    d=[("goodput","mbps",-1),("cpu_cli/GB","cpu_cli",1),("cpu_srv/GB","cpu_srv",1),("lag_E_cli","cli_lag_E",1),("lag_E_srv","srv_lag_E",1)]
    if cell in LONG: d.append(("inorder_delay_mean","inorder_mean",1))
    return d
def mid(vals):
    idx=sorted(range(len(vals)),key=lambda i:vals[i]); out=[0.0]*len(vals); j=0
    while j<len(idx):
        k=j
        while k+1<len(idx) and vals[idx[k+1]]==vals[idx[j]]: k+=1
        for t in range(j,k+1): out[idx[t]]=(j+k)/2+1
        j=k+1
    return out
def minp(keep,seed=4141,n=10000):
    pools=[]
    for cell in CELLS:
        pr=[r for r in rows if r['cell']==cell and r['arm']=='BASE']+[r for r in rows if r['cell']==cell and r['arm']=='CAND']
        seeds=sorted({r['seed'] for r in pr}); groups={s:[i for i,r in enumerate(pr) if r['seed']==s] for s in seeds}
        true=[i for i,r in enumerate(pr) if r['arm']=='CAND']; k={s:sum(1 for i in true if pr[i]['seed']==s) for s in seeds}
        sc={}
        for nme,key,sg in defs(cell):
            v=[0.0]*len(pr)
            for s,idxs in groups.items():
                for i,rk in zip(idxs,mid([sg*val(pr[i],key) for i in idxs])): v[i]=rk
            sc[nme]=v
        pools.append((cell,seeds,groups,true,k,sc))
    allkeys=[(c,nm) for c,_,_,_,_,sc in pools for nm in sc]
    S={k:[] for k in allkeys}; rng=random.Random(seed)
    for _ in range(n):
        for cell,seeds,groups,true,k,sc in pools:
            sel=[]
            for s in seeds: sel+=rng.sample(groups[s],k[s])
            for nm,v in sc.items(): S[(cell,nm)].append(sum(v[i] for i in sel))
    St={(c,nm):sum(v[i] for i in true) for c,_,_,true,_,sc in pools for nm,v in sc.items()}
    N1=n+1; pk={}
    for k in allkeys:
        allv=sorted(S[k]+[St[k]]); pk[k]={v:(N1-bisect.bisect_left(allv,v))/N1 for v in set(allv)}
    keys=[k for k in allkeys if keep(k)]
    pt={k:pk[k][St[k]] for k in keys}; T=min(pt.values())
    hits=1+sum(1 for i in range(n) if min(pk[k][S[k][i]] for k in keys)<=T+1e-12)
    return hits/N1,T,min(pt,key=pt.get),len(keys)
cpu=lambda k:k[1].startswith('cpu')
for name,keep in (("all 22",lambda k:True),("non-CPU only (14: goodput, lag_E, in-order)",lambda k:not cpu(k)),("CPU only (8)",cpu),("all but c2 goodput (21)",lambda k:k!=("c2-100","goodput")),
                  ("goodput + in-order only (6)",lambda k:k[1] in("goodput","inorder_delay_mean")),("non-CPU without c2 goodput (13)",lambda k:not cpu(k) and k!=("c2-100","goodput"))):
    p,T,arg,nk=minp(keep); print(f"{name:48s} p={p:.4f} min-p={T:.4f} at {arg} (n clauses {nk})")
