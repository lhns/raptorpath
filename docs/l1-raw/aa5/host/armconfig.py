import sys, json, collections
rows=[json.loads(l[7:]) for l in open(sys.argv[1], encoding='utf-8', errors='replace') if l.startswith('P69ROW ')]
keys=['gates_cli','gates_srv','gates_absent','gate_pool_cli','gate_pool_srv','gate_store','gate_wire_cli','gate_wire_srv','gate_wdiv_cli','gate_wdiv_srv','header','law','plan69','plan','seat','src','store','pa_cli','pa_srv','cad_cli','cad_srv','cadoff_cli','cadoff_srv','pipe_cli','pipe_srv','pool_info_cli','pool_info_srv','one_leg','locked','summary','winline_cli','winline_srv','stage']
for k in keys:
    by=collections.defaultdict(set)
    for r in rows:
        by[r['arm']].add(json.dumps(r.get(k), sort_keys=True)[:300])
    allv=set().union(*by.values())
    if len(allv)>1 or k in ('seat','header','gates_cli','law','plan69'):
        print(k, {a: sorted(v)[:3] for a,v in by.items()})
