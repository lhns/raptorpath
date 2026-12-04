# quinn-stamp-main A: find stored rows that carry the deep runtime gauge's endpoint-driver lines
# ([TASK] ... task=qep-<side>-p<k>, RWM_RTOBS=2) and say which also carry [QCC] (qmin_us/qrt_us) or quinn's BBR.
# usage: python -I survey.py <docs/l1-raw>   (loose files and .tgz members, read in memory)
import os, re, sys, tarfile
from collections import defaultdict
root = sys.argv[1]
QEP = re.compile(rb"^\[TASK\][^\n]*task=qep-(?:client-|server-)?p\d+", re.M)
LP = re.compile(rb"^\[LPOLL\][^\n]*task=qep-(?:client-|server-)?p\d+", re.M)
def scan(name, data):
    if b"[TASK]" not in data: return None
    n = len(QEP.findall(data))
    if not n: return None
    return dict(name=name, qep=n, lpoll_qep=len(LP.findall(data)), qcc=data.count(b"[QCC]"),
                bbr=b"congestion controller: BBR (shipped default" in data, bbrrs=b"bbr_rs" in data,
                maxpoll=b"max_poll_us" in data, asl=b"asl_inv_us" in data)
hits = []
for dp, dn, fn in os.walk(root):
    for f in sorted(fn):
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, root).replace("\\", "/")
        if f.endswith((".tgz", ".tar.gz")):
            try:
                with tarfile.open(p) as t:
                    for m in t:
                        if m.isfile() and m.size < 400_000_000:
                            r = scan(rel + "!" + m.name, t.extractfile(m).read())
                            if r: hits.append(r)
            except Exception as e:
                print("ERR", rel, e, file=sys.stderr)
        elif f.endswith((".log", ".out", ".txt")):
            r = scan(rel, open(p, "rb").read())
            if r: hits.append(r)
cell = re.compile(r"(c\d+[sd]?)-")
by = defaultdict(list)
for h in hits:
    base = h["name"].split("!")[-1].split("/")[-1]
    m = cell.match(base); h["cell"] = m.group(1) if m else "?"
    by[(h["name"].split("!")[0].rsplit("/", 1)[0], h["cell"])].append(h)
print(f"files with [TASK] task=qep lines: {len(hits)}")
print("dir | cell | files | with max_poll_us | with asl_inv_us | with [QCC] | quinn BBR | qep [LPOLL] files")
for (d, c), v in sorted(by.items()):
    print(f"{d} | {c} | {len(v)} | {sum(h['maxpoll'] for h in v)} | {sum(h['asl'] for h in v)} | {sum(h['qcc']>0 for h in v)} | {sum(h['bbr'] for h in v)} | {sum(h['lpoll_qep']>0 for h in v)}")
