"""Recompute s70_score.row_metrics from plan 70a's raw row logs and compare with the ledger's t70 (reg-c8-store-place.md §12).

Usage: python3 -I recheck70.py <repo>/tools/l1 <unpacked run70a>/rep70a
"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import s70_score, l1common as lc  # noqa
d = sys.argv[2]
rows = [json.loads(l.split(" ", 1)[1]) for l in open(os.path.join(d, "ld.log"), encoding="utf-8") if l.startswith("P38ROW ")]
bad = n = 0
for r in rows:
    if not r.get("t70"):
        continue
    stem = os.path.join(d, "diag-ld", f"{r['cell']}@{r.get('store','def')}-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r.get('attempt',1)}")
    cli, srv, drv = (lc.read(stem + s) for s in ("-c.log", "-s.log", "-drv.out"))
    t = s70_score.row_metrics(cli, srv, drv, r.get("bytes"), r["cell"], r["arm"], r.get("mbps"), r.get("cpu_cli"), r.get("cpu_srv"), r.get("seconds"))
    t = json.loads(json.dumps(t))
    n += 1
    diff = [k for k in set(t) | set(r["t70"]) if t.get(k) != r["t70"].get(k)]
    if diff:
        bad += 1
        print("DIFF", r["arm"], r["seed"], r["rep"], diff[:6])
print(f"RECHECK rows={n} differing={bad}")
