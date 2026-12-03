# quinn-stamp-main B: quinn's ProbeRtt window at each 10 s mark on stored stock-quinn-BBR c1s/c1d rows longer
# than 10 s, and the m̂ bounds it implies. usage: python -I marks.py <docs/l1-raw>
# Law (quinn-proto 0.11.14 bbr/mod.rs:263-281): in ProbeRtt window() = W_R with
#   W_R = init_cwnd                          if floor(0.75 * b̂[B/s] * m̂[us] / 1e6) == 0
#       = max(floor(0.75 * b̂ * m̂), 4*MTU)  otherwise        (init_cwnd = 200*1200 = 240 000 B, mod.rs:533)
# So a ProbeRtt tick D gives only the product P = b̂*m̂:
#   D > 4*MTU, D != init:  P in [D/0.75, (D+1)/0.75)
#   D == 4*MTU (clamp):    P < (D+1)/0.75   (censored above)
#   D == init_cwnd:        P < 1e6/0.75 B*us, i.e. m̂ == 0 us unless b̂ < 1.33 MB/s
# m̂ < 2 ms  <=>  b̂ > kappa* * C   with kappa* = P / (C * 2 ms).  Contrapositive: an honest m̂ >= 2 ms forces b̂ <= kappa* C.
# Mark identification (no fixed 0.6 x row-median rule: on a collapsed row the median is near the floor):
#   window k = ticks in [a_k - 0.35, a_k + 0.95] s, a_1 = 10 s, a_{k+1} = t(dip_k) + 10 if dip k was caught else a_k + 10
#   (quinn re-enters ProbeRtt at the first non-app-limited ack > 10 s after the last entry, mod.rs:212-218);
#   the window's lowest tick is a dip if it is <= 0.6 x the median of the leg's ticks in [a_k - 3, a_k - 0.5] s,
#   or equals the previous caught dip exactly (b̂ ratchet x lifetime m̂ repeats one value).
#   Null: the same rule on its own chain from 15 s (mid-cycle), on the same rows. The rule was chosen after seeing the rows (post hoc).
import sys, os, re, glob, tarfile, hashlib, json
from collections import Counter, defaultdict
QB = b"congestion controller: BBR (shipped default"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TICK = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
LEG = re.compile(r" p(\d+):infl=(\d+)/.*? qcwnd=(\d+) qce=(\d+) ")
QD = re.compile(r"QDISC cli(\d+): .*?rate ([\d.]+)([GMK])bit .*?Sent (\d+) bytes (\d+) pkt")
CELL = re.compile(r"(?:^|[-/_])(c1[sd])(?:-|$)")
INIT = 240000
def med(a): a = sorted(a); return a[len(a) // 2] if a else None
def is_floor(D): return D % 4 == 0 and 1200 <= D // 4 <= 1500
recs = []; seen = set(); dup = 0
def emit(src, name, data, drv):
    global dup
    base = os.path.basename(name)
    m = CELL.search(base)
    if not m or QB not in data: return
    h = hashlib.sha256(data).hexdigest()
    if h in seen: dup += 1; return
    seen.add(h)
    legs = defaultdict(list)
    for x in data.decode("utf-8", "replace").splitlines():
        mt = TICK.match(ANSI.sub("", x))
        if not mt: continue
        t = float(mt.group(1))
        for p in LEG.finditer(x): legs[int(p.group(1))].append((t, int(p.group(3)), int(p.group(2)), int(p.group(4))))
    if not legs: return
    last = max(L[-1][0] for L in legs.values())
    if last < 10.4: return
    r = dict(src=src, name=base, cell=m.group(1), last=last, legs={})
    C = {}; rate = {}; dur = None
    if drv:
        d = ANSI.sub("", drv.decode("utf-8", "replace"))
        for x in d.splitlines():
            if x.startswith("{") and '"summary":true' in x:
                j = json.loads(x); r["mbps"] = j.get("mean_mbps"); r["dnf"] = j.get("dnf"); dur = j.get("max_s")
        for leg, rt, ru, sb, sp in QD.findall(d):
            C[int(leg)] = float(rt) * {"G": 1e9, "M": 1e6, "K": 1e3}[ru] / 8
            if dur: rate[int(leg)] = int(sb) / dur
    for i, L in sorted(legs.items()):
        def scan(off):
            out = []; a = 10.0 + off; prev = None
            while a + 0.95 <= L[-1][0]:
                w = [z for z in L if a - 0.35 <= z[0] <= a + 0.95]
                ref = med([z[1] for z in L if a - 3 <= z[0] <= a - 0.5])
                if not w or ref is None: out.append(dict(a=a, caught=False, why="no ticks")); a += 10; continue
                lo = min(w, key=lambda z: z[1])
                ok = lo[1] <= 0.6 * ref or (prev is not None and lo[1] == prev)
                out.append(dict(a=round(a, 2), t=lo[0], D=lo[1], infl=lo[2], ref=ref, caught=ok))
                if ok: prev = lo[1]; a = lo[0] + 10
                else: a += 10
            return out
        r["legs"][i] = dict(C=C.get(i, 125e6), rate=rate.get(i), marks=scan(0.0), null=scan(5.0),
                            q=med([z[1] for z in L]), nticks=len(L),
                            init_t=[z[0] for z in L if z[1] == INIT], floor_t=[z[0] for z in L if is_floor(z[1])])
    recs.append(r)
root = sys.argv[1]
for a in sorted(glob.glob(os.path.join(root, "**", "*.tgz"), recursive=True)):
    with tarfile.open(a, "r:gz") as tf:
        mem = {m.name: m for m in tf if m.isfile()}
        for n, mm in sorted(mem.items()):
            if n.endswith("-c.log") and "c1" in os.path.basename(n):
                dv = mem.get(n[:-6] + "-drv.out")
                emit(os.path.relpath(a, root).replace("\\", "/") + ":" + os.path.dirname(n), n, tf.extractfile(mm).read(), tf.extractfile(dv).read() if dv else None)
for p in sorted(glob.glob(os.path.join(root, "**", "*c1*-c.log"), recursive=True)):
    dv = p[:-6] + "-drv.out"
    emit(os.path.relpath(os.path.dirname(p), root).replace("\\", "/"), p, open(p, "rb").read(), open(dv, "rb").read() if os.path.exists(dv) else None)
json.dump(recs, open(sys.argv[2], "w"))
print("rows", len(recs), "dup", dup, file=sys.stderr)
