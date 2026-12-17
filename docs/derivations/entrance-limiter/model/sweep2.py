from grow import run
import sys
for kw in [dict(),dict(outside_ms=60.0),dict(djit_ms=20.0),dict(djit_ms=40.0),dict(jit=0.2,djit_ms=20.0),
           dict(sched=(50,80,0.4)),dict(sched=(50,80,0.4),rt_dn=1.8),dict(sched=(50,80,0.4),rt_dn=1.8,outside_ms=60.0,djit_ms=20.0),
           dict(start=0.5),dict(start=1.5),dict(q=0.05),dict(q=0.10),dict(qmax_ms=100.0)]:
    kw.update(eval(sys.argv[1]) if len(sys.argv)>1 else {})
    run('aimd',**kw); sys.stdout.flush()
