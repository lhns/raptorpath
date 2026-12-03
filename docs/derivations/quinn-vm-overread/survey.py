# quinn-vm-overread: list every stock-quinn client log under docs/l1-raw (loose and in .tgz), unique by hash.
import sys, os, glob, tarfile, hashlib, re
from collections import Counter
QB = b"congestion controller: BBR (shipped default"
root = sys.argv[1]
seen = set(); c = Counter(); q = Counter(); drv = Counter()
def handle(src, name, data, sib):
    b = os.path.basename(name)
    if QB not in data: return
    h = hashlib.sha256(data).hexdigest()
    if h in seen: c["dup"] += 1; return
    seen.add(h)
    cell = re.match(r"(c\d+\w*-\d+)", b).group(1)
    k = (src, cell)
    c[k] += 1
    if b"qcwnd=" in data: q[k] += 1
    if sib: drv[k] += 1
for a in sorted(glob.glob(os.path.join(root, "**", "*.tgz"), recursive=True)):
    try:
        with tarfile.open(a, "r:gz") as tf:
            mem = {m.name: m for m in tf if m.isfile()}
            for n, m in mem.items():
                if re.search(r"/c\d+[^/]*-c\.log$", "/" + n):
                    handle(os.path.relpath(a, root), n, tf.extractfile(m).read(), n[:-6] + "-drv.out" in mem)
    except Exception as e:
        print("ERR", a, e)
for p in sorted(glob.glob(os.path.join(root, "**", "c[0-9]*-c.log"), recursive=True)):
    handle(os.path.relpath(os.path.dirname(p), root), p, open(p, "rb").read(), os.path.exists(p[:-6] + "-drv.out"))
for k in sorted((k for k in c if k != "dup"), key=str):
    print(k, "rows", c[k], "with qcwnd", q[k], "with drv", drv[k])
print("dup", c["dup"], "unique", len(seen))
