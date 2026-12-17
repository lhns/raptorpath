from grow import run
import sys
for kap in sys.argv[1:]:
    for kw in [dict(),dict(outside_ms=60.0),dict(djit_ms=20.0),dict(djit_ms=40.0),dict(jit=0.2,djit_ms=20.0),
               dict(sched=(50,80,0.4)),dict(sched=(50,80,0.4),outside_ms=60.0,djit_ms=20.0),dict(start=0.5),dict(start=1.5),dict(q=0.05),dict(q=0.10)]:
        run('grow',kap=kap,**kw)
    sys.stdout.flush()
