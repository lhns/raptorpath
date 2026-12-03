"""Recompute s70_score.row_metrics from plan 70a's raw row logs and compare with the ledger's t70 (reg-c8-store-place.md §12).

row_metrics also takes the row's bytes, mbps, CPU and seconds. Those come from the ledger, so each one is first
checked against the row's own driver output (drv.out: "bytes", "mean_mbps", "mean_s", CPUSRV= / CPUCLI=).

Usage: python3 -I recheck70.py <repo>/tools/l1 <unpacked run70a>/rep70a
"""
import json, os, re, sys
sys.path.insert(0, sys.argv[1])
import s70_score, l1common as lc  # noqa
d = sys.argv[2]
rows = [json.loads(l.split(" ", 1)[1]) for l in open(os.path.join(d, "ld.log"), encoding="utf-8") if l.startswith("P38ROW ")]
bad = drv_bad = n = 0
for r in rows:
    if not r.get("t70"):
        continue
    stem = os.path.join(d, "diag-ld", f"{r['cell']}@{r.get('store','def')}-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r.get('attempt',1)}")
    cli, srv, drv = (lc.read(stem + s) for s in ("-c.log", "-s.log", "-drv.out"))
    txt = " ".join(drv)
    cpu = re.search(r"CPUSRV=([\d.]+)s CPUCLI=([\d.]+)s", txt)
    num = lambda k: (lambda m: float(m[1]) if m else None)(re.search(r'"%s":\s*([\d.]+)' % k, txt))
    ins = {"bytes": (r.get("bytes"), num("bytes")), "mbps": (r.get("mbps"), num("mean_mbps")), "seconds": (r.get("seconds"), num("mean_s")),
           "cpu_srv": (r.get("cpu_srv"), float(cpu[1]) if cpu else None), "cpu_cli": (r.get("cpu_cli"), float(cpu[2]) if cpu else None)}
    off = [k for k, (a, b) in ins.items() if a is None or b is None or abs(a - b) > 1e-3]
    if off:
        drv_bad += 1
        print("DRV-DIFF", r["arm"], r["seed"], r["rep"], off)
    t = s70_score.row_metrics(cli, srv, drv, r.get("bytes"), r["cell"], r["arm"], r.get("mbps"), r.get("cpu_cli"), r.get("cpu_srv"), r.get("seconds"))
    t = json.loads(json.dumps(t))
    n += 1
    diff = [k for k in set(t) | set(r["t70"]) if t.get(k) != r["t70"].get(k)]
    if diff:
        bad += 1
        print("DIFF", r["arm"], r["seed"], r["rep"], diff[:6])
print(f"RECHECK rows={n} differing={bad} ledger-inputs-vs-drv.out differing={drv_bad}")
