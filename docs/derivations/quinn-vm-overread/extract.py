# quinn-vm-overread: one record per unique stock-quinn VM row under docs/l1-raw (loose logs and .tgz members,
# read in memory, nothing extracted). usage: python -I extract.py <docs/l1-raw> > rows.jsonl
# Per row, from the client log (sender side, [DIAG] every ~0.3 s) and the sibling -drv.out:
#   dip_i   leg i's ProbeRtt window: the modal qcwnd among ticks t >= 6 s below 0.6 x the leg's median qcwnd
#           (quinn-bhat vmfloor.py's rule); dipn_i its count. b_hat*m_hat = dip_i / 0.75 (Q:bbr ProbeRtt gain).
#   marks_i per 10 s ProbeRtt mark k (ticks with |t - 10k| <= 0.6 s and qcwnd < 0.6 x median): the lowest qcwnd
#           there; on-grid only, so recovery lows off the grid (quinn-bhat section 4's tail ticks) are not dips.
#   pdip_i  the proxy: the value most marks share, if at least two marks share it (b_hat ratchets, m_hat is a
#           lifetime minimum, so one row repeats one value); else null. pdipk_i how many marks share it.
#   q_i     median qcwnd of leg i; w_i median wire RTT (wrtt, ms) of leg i; both over ticks 6 s <= t <= last - 2 s
#   occ     median store occupancy, [DIAG] win=a/b's a (place-target-machine.md row "store occupancy / cap")
#   io      in-order delay mean, ms: the scorer's form (tools/l1/threadp1_parse.inorder_delay, as stage69b.py)
#   srate   source symbols per second over 6 s <= t <= last (cum= first field), for Little's law io = occ / srate
#   share0  leg 0's share of datagrams sent (dgq0 tx / all dgq tx, last tick)
#   lag_p50, lag_p99, lag_min  the client runtime's 10 ms tick lag (us), drv.out [LAG] phase=xfer side=client:
#           host-speed co-regressors, since the dip is itself a host poll-gap extreme
#   mbps    goodput: the run's summary JSON mean_mbps (drv.out); C_i, d_i: netem rate (B/s) and cli+srv delay (ms)
import sys, os, glob, tarfile, hashlib, re, json, bisect
from collections import Counter
QB = b"congestion controller: BBR (shipped default"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
NAME = re.compile(r"^(c\w+?-\d+)(?:@(\w+))?-(.+)-s(\d+)-r(\d+)-a(\d+)-c\.log$")
TICK = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*? cum=(\d+)/(\d+)/(\d+) ")
LEG = re.compile(r" p(\d+):infl=.*? rtt=(\d+)/wrtt=(\d+)/.*? qcwnd=(\d+) ")
DGQ = re.compile(r" dgq(\d+)\[hand=\d+ tx=(\d+)")
LAGC = re.compile(r"\[LAG\] phase=xfer side=client .*?p50_us=(\d+) p99_us=(\d+) max_us=\d+ min_us=(\d+)")
QD = re.compile(r"QDISC (cli|srv)(\d+): .*? delay ([\d.]+)(us|ms) .*?rate ([\d.]+)([GMK])bit")
def med(a): a = sorted(a); return a[len(a) // 2] if a else None
def inorder(tk):
    T, S = [t[0] for t in tk], [t[1] for t in tk]; out = []
    for t, _, a in tk:
        if a <= 0: continue
        i = bisect.bisect_left(S, a)
        if i == 0: ts = T[0]
        elif i >= len(S): continue
        else:
            s0, s1 = S[i - 1], S[i]
            ts = T[i - 1] + (T[i] - T[i - 1]) * ((a - s0) / (s1 - s0) if s1 > s0 else 0)
        out.append(t - ts)
    return 1e3 * sum(out) / len(out) if out else None
def row(src, b, data, drv):
    m = NAME.match(b)
    if not m: lost["name"] += 1; return None
    cell, store, arm, seed, rep, att = m.groups()
    tk = []; legs = {}; dq = {}
    for x in data.decode("utf-8", "replace").splitlines():
        x = ANSI.sub("", x)
        mt = TICK.match(x)
        if not mt: continue
        t = float(mt.group(1))
        tk.append((t, int(mt.group(4)), int(mt.group(6)), int(mt.group(2)), int(mt.group(3))))
        for p in DGQ.finditer(x): dq[int(p.group(1))] = int(p.group(2))
        for p in LEG.finditer(x):
            legs.setdefault(int(p.group(1)), []).append((t, int(p.group(3)), int(p.group(4))))
    if len(tk) < 10: lost["<10 ticks"] += 1; return None
    last = tk[-1][0]
    r = dict(src=src, cell=cell, store=store, arm=arm, seed=seed, rep=int(rep), att=int(att), last=last,
             occ=med([o for t, _, _, o, _ in tk if 6 <= t <= last - 2]),
             cap=med([c for t, _, _, _, c in tk if 6 <= t <= last - 2]),
             occbind=(lambda s: sum(o >= c for o, c in s) / len(s) if s else None)([(o, c) for t, _, _, o, c in tk if 6 <= t <= last - 2]),
             srate=(lambda a: (tk[-1][1] - a[1]) / (last - a[0]) if a and last > a[0] else None)(next((z for z in tk if z[0] >= 6), None)),
             share0=dq[0] / sum(dq.values()) if dq and sum(dq.values()) else None,
             io=inorder([(t, s, a) for t, s, a, _, _ in tk]), np=len(legs))
    for i, L in sorted(legs.items()):
        qm = med([q for _, _, q in L])
        dips = [q for t, _, q in L if t >= 6 and q < 0.6 * qm]
        c = Counter(dips).most_common(1)
        r[f"dip{i}"], r[f"dipn{i}"] = (c[0] if c else (None, 0))
        st = [(w, q) for t, w, q in L if 6 <= t <= last - 2]
        mk = {}
        for t, _, q in L:
            k = round(t / 10)
            if k >= 1 and abs(t - 10 * k) <= 0.6 and q < 0.6 * qm: mk[k] = min(mk.get(k, q), q)
        r[f"marks{i}"] = [[k, v] for k, v in sorted(mk.items())]
        cm = Counter(mk.values()).most_common(1)
        r[f"pdip{i}"], r[f"pdipk{i}"] = (cm[0] if cm and cm[0][1] >= 2 else (None, cm[0][1] if cm else 0))
        r[f"w{i}"] = med([w for w, _ in st]); r[f"q{i}"] = med([q for _, q in st])
    if drv:
        d = ANSI.sub("", drv.decode("utf-8", "replace"))
        for x in d.splitlines():
            if x.startswith("{") and '"summary":true' in x:
                j = json.loads(x); r["mbps"] = j.get("mean_mbps"); r["dnf"] = j.get("dnf")
        lg = LAGC.search(d)
        if lg: r["lag_p50"], r["lag_p99"], r["lag_min"] = (int(g) for g in lg.groups())
        mul = {"G": 1e9, "M": 1e6, "K": 1e3}
        for side, leg, dl, du, rt, ru in QD.findall(d):
            dms = float(dl) / (1000 if du == "us" else 1)
            if side == "cli": r[f"C{leg}"] = float(rt) * mul[ru] / 8
            r[f"d{leg}"] = r.get(f"d{leg}", 0) + dms
    return r
seen = set(); dup = 0; lost = Counter()
def emit(src, name, data, drv):
    global dup
    if QB not in data: return
    h = hashlib.sha256(data).hexdigest()
    if h in seen: dup += 1; return
    seen.add(h)
    r = row(src, os.path.basename(name), data, drv)
    if r: print(json.dumps(r))
root = sys.argv[1]
for a in sorted(glob.glob(os.path.join(root, "**", "*.tgz"), recursive=True)):
    with tarfile.open(a, "r:gz") as tf:
        mem = {m.name: m for m in tf if m.isfile()}
        for n, m in sorted(mem.items()):
            if re.search(r"(^|/)c\d[^/]*-c\.log$", n):
                dv = mem.get(n[:-6] + "-drv.out")
                emit(os.path.relpath(a, root).replace("\\", "/") + ":" + os.path.dirname(n), n, tf.extractfile(m).read(), tf.extractfile(dv).read() if dv else None)
for p in sorted(glob.glob(os.path.join(root, "**", "c[0-9]*-c.log"), recursive=True)):
    dv = p[:-6] + "-drv.out"
    emit(os.path.relpath(os.path.dirname(p), root).replace("\\", "/"), p, open(p, "rb").read(), open(dv, "rb").read() if os.path.exists(dv) else None)
print("unique", len(seen), "dup", dup, "not emitted", dict(lost), file=sys.stderr)
