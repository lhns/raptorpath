"""15.17.3: every existing build (B'', R7', R8 at T = 0.4, 2, inf in CL-long and OV-long) and today's Realtime arms (CL-long) give the same trace under this toy2.py as under an earlier one.
    python check_ident_r9.py <path to the earlier toy2.py>   (run from tools/toy)"""
import sys, dataclasses, hashlib, importlib.util, math
sys.path.insert(0, ".")
import confirm_r8 as R8, toy2 as NEW
spec = importlib.util.spec_from_file_location("toy2_head", sys.argv[1]); OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
def tr(mod, cfg):
    cfg = mod.Cfg(**{f.name: getattr(cfg, f.name) for f in dataclasses.fields(mod.Cfg)})
    sm = mod.Sim(dataclasses.replace(cfg, want_trace=True)); r = sm.run(); h = hashlib.sha256()
    for e in r["_trace"]: h.update(repr(e).encode())
    return h.hexdigest()
bad = 0
for cell, n in (("CL-long", 60000), ("OV-long", 40000)):
    for T in (0.4, 2.0, math.inf):
        for law in ("B''", "R7'", "R8"):
            cfg = dataclasses.replace(R8.bjob(cell, ("lt", T, 0.0), law, 1).builder(0), n_total=n)
            a, b = tr(OLD, cfg), tr(NEW, cfg); bad += a != b
            print(cell, T, law, "same" if a == b else "DIFF", flush=True)
        cfg = dataclasses.replace(R8.bjob(cell, ("lt", T, 0.0), "R7'", 1, dict(wait_limit_form="rev9"), "R9").builder(0), n_total=n)
        if hasattr(OLD, "wait_limit_w9"):          # R9 itself, against an earlier toy2 that has it (15.18.1 item 8)
            a, b = tr(OLD, cfg), tr(NEW, cfg); bad += a != b
            print(cell, T, "R9", "same" if a == b else "DIFF", flush=True)
    for rt in (R8.rt_rows(cell) if cell in R8.DELTA else []):
        cfg = dataclasses.replace(rt.builder(0), n_total=n); a, b = tr(OLD, cfg), tr(NEW, cfg); bad += a != b
        print(cell, rt.design, "same" if a == b else "DIFF", flush=True)
print("DIFFS", bad)
