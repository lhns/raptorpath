# Post-hoc reads of grid.log for bbrrs-vs-reference.md §3.2 (review of ab1a9f95). Usage: python an.py grid.log
import sys, statistics as st
from collections import defaultdict, Counter
rows=[]
for line in open(sys.argv[1],encoding='utf-8',errors='replace'):
    if not line.startswith('BR cell='): continue
    d={}
    for tok in line.split()[1:]:
        k,_,v=tok.partition('='); d[k]=v
    d['seed']=int(d['seed'])
    for k in ('gpl','idle','bl','mh','mh10','su','sux','w','wbdp','owd','ash','minfill','blmax','bl90'):
        d[k]=float(d[k])
    for k in ('nidle','pr','tail','ge'): d[k]=int(d[k])
    d['eps']=[]
    if d.get('ep'):
        for e in d['ep'].split(','):
            span,_,f=e.partition(':'); a,_,b=span.partition('-'); d['eps'].append((float(a),float(b),float(f)))
    rows.append(d)
by=defaultdict(list)
for r in rows: by[(r['cell'],r['arm'])].append(r)
print('rows',len(rows)); 
for k in sorted(by): 
    s=sorted(r['seed'] for r in by[k]); print(k,len(s),s[0],s[-1],'dup' if len(set(s))!=len(s) else '')
med=st.median
print('\n== idling epochs listing (full, quinn) ==')
for c in ('C2','C2L','C2W'):
    for a in ('full','quinn'):
        for r in by[(c,a)]:
            for e in r['eps']:
                if e[2]<0.95: print(c,a,r['seed'],e,'len',round(e[1]-e[0],2))
print('\n== k by min epoch length and threshold ==')
for c in (('C2','C2L'),('C2W',)):
    for minlen in (0.5,2,5):
        for th in (0.90,0.93,0.95,0.97,0.98):
            out=[]
            for a in ('full','ref','quinn','textbook'):
                k=sum(any(e[2]<th and e[1]-e[0]>=minlen for e in r['eps']) for cc in c for r in by[(cc,a)])
                out.append(f'{a}={k}')
            print(c,'minlen',minlen,'th',th,' '.join(out))
print('\n== epoch length distribution of idling epochs per arm (C2+C2L) ==')
for a in ('full','ref','quinn','textbook'):
    ls=[round(e[1]-e[0],1) for cc in ('C2','C2L') for r in by[(cc,a)] for e in r['eps']]
    il=[round(e[1]-e[0],1) for cc in ('C2','C2L') for r in by[(cc,a)] for e in r['eps'] if e[2]<0.95]
    print(a,'n_epochs',len(ls),'short(<5s)',sum(l<5 for l in ls),'idling',len(il),'idling short',sum(l<5 for l in il), 'eps/run',Counter(len(r['eps']) for cc in ('C2','C2L') for r in by[(cc,a)]))
print('\n== short-epoch fills (len<5) per arm C2+C2L: min/median ==')
for a in ('full','ref','quinn','textbook'):
    f=[e[2] for cc in ('C2','C2L') for r in by[(cc,a)] for e in r['eps'] if e[1]-e[0]<5]
    if f: print(a,len(f),min(f),med(f), sorted(f)[:5])
print('\n== paired gpl differences ==')
for c in ('C2','C2L','C2W','C2J0','C2G1','L1','L1L'):
    q={r['seed']:r for r in by[(c,'quinn')]}; rf={r['seed']:r for r in by[(c,'ref')]}; tb={r['seed']:r for r in by[(c,'textbook')]}
    for name,o in (('quinn',q),('ref',rf),('textbook',tb)):
        d=[r['gpl']-o[r['seed']]['gpl'] for r in by[(c,'full')] if r['seed'] in o]
        print(c,'full-'+name,'n',len(d),'med %.4f min %.4f max %.4f'%(med(d),min(d),max(d)),'full>other',sum(x>0 for x in d),'<',sum(x<0 for x in d))
print('\n== gpl distribution per arm ==')
for c in ('C2','C2L','C2W'):
    for a in ('full','ref','quinn','textbook'):
        g=sorted(r['gpl'] for r in by[(c,a)]); print(c,a,'min %.4f p10 %.4f med %.4f max %.4f mean %.4f'%(g[0],g[len(g)//10],med(g),g[-1],st.mean(g)))
print('\n== AL ==')
for c in ('AL90','AL50'):
    for a in ('full','ref','quinn','textbook'):
        v=by[(c,a)]
        print(c,a,'w min/max',min(r['w'] for r in v),max(r['w'] for r in v),'mh',sorted(set(r['mh'] for r in v))[:4],'sux',sorted(r['sux'] for r in v)[:3],sorted(r['sux'] for r in v)[-3:],'su',min(r['su'] for r in v),max(r['su'] for r in v),'pr',Counter(r['pr'] for r in v),'bl',med([r['bl'] for r in v]),'qal',v[0]['qal'],'tail',sum(r['tail'] for r in v))
print('\n== drops, sux, pr per arm ==')
for c in ('C2','C2L','C2W','L1','C2G1'):
    for a in ('full','ref','quinn','textbook'):
        v=by[(c,a)]
        print(c,a,'tail>0 rows',sum(r['tail']>0 for r in v),'tail med',med([r['tail'] for r in v]),'ge med',med([r['ge'] for r in v]),'sux med %.3f max %.3f'%(med([r['sux'] for r in v]),max(r['sux'] for r in v)),'pr',dict(Counter(r['pr'] for r in v)),'mh min/max',min(r['mh'] for r in v),max(r['mh'] for r in v),'mh10 min',min(r['mh10'] for r in v))
print('\n== S3 paired bl ref-full C2 ==')
rf={r['seed']:r for r in by[('C2','ref')]}
d=[rf[r['seed']]['bl']-r['bl'] for r in by[('C2','full')]]
print('med %.4f min %.4f max %.4f ref>=full %d/%d'%(med(d),min(d),max(d),sum(x>=0 for x in d),len(d)))
print('full bl C2 range',min(r['bl'] for r in by[('C2','full')]),max(r['bl'] for r in by[('C2','full')]),'blmax max',max(r['blmax'] for r in by[('C2','full')]))
