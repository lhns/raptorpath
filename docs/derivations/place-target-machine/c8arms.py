#!/usr/bin/env python3
"""Per-arm c8 state of plan 69's stored rows (place-target-machine.md §1).

usage: python -I c8arms.py <stage dir with ld.log> <dir holding the extracted diag-ld/> <stage label>

Every field is read from the client log's tick lines; the print sites are cited in the doc (§1.1) at the binaries'
commits (BASE main 3906ac6f, CAND gate-step2 0522c480). Per row, a tick field is the median over the row's LATE ticks
(5 s <= t <= last tick - 2 s: start-up and the drained tail cut); a rate is the difference of cumulative counters over
the same window. Per arm the table gives the median over rows and the row range [min, max].

Floors: the queue-free loop is MEASURED, not the netem nominal (10 / 40 ms mean, 16 / 50 ms top): the stored VM c8 rows
at W 32 (s56 G32, store-coupling.md §2.1), where leg 0 runs at 0.17 of its link and leg 1 is near idle, read the
scheduler's wire RTT at 12.7 / 42.5 ms. q_i = wpl_i - floor_i (wpl_us, the wire RTT placement reads, in µs).
"""
import bisect
import json
import os
import re
import statistics
import sys

stage, base, label = sys.argv[1], sys.argv[2], sys.argv[3]
LD, DIAG = os.path.join(stage, "ld.log"), os.path.join(base, "diag-ld")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
HDR = re.compile(r"^=== rep=(\d+) seed=(\d+) cell=(\S+) arm=(\S+) attempt=(\d+) .*? arm_env='([^']*)' bin=(\S+) sha=(\S+)")
FLOOR = {0: 12.7, 1: 42.5}
GATED_ENV = "RWM_HOFF_GATE=1"

rows, cur = [], None
for ln in open(LD, encoding="utf-8", errors="replace"):
    m = HDR.match(ln)
    if m:
        cur = {"rep": int(m[1]), "seed": m[2], "cell": m[3], "arm": m[4], "attempt": int(m[5]), "env": m[6], "sha": m[8]}
        rows.append(cur)
        continue
    if cur is None:
        continue
    s = ln.strip()
    if s.startswith('{"bytes"') and '"summary":true' in s:
        cur["sum"] = json.loads(s)
    elif s.startswith("P69ROW"):
        cur["p"] = json.loads(s[len("P69ROW "):])
rows = [r for r in rows if r["cell"].startswith("c8")]


def readlog(r, suf):
    p = os.path.join(DIAG, f"{r['cell']}@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a{r['attempt']}-{suf}")
    if not os.path.exists(p):
        return None
    return [ANSI.sub("", x) for x in open(p, encoding="utf-8", errors="replace").read().splitlines()]


T_RE = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) ")
CUM = re.compile(r" cum=(\d+)/(\d+)/(\d+) ")
DGQ = re.compile(r" dgq(\d+)\[hand=(\d+) tx=(\d+) full=(\d+) err=\d+ sp=(\d+)\]")
LEG = re.compile(r" p(\d+):infl=(\d+)/sinfl=\d+/bdp\S+ sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*? qcwnd=(\d+) .*? wpl_us=(\d+)(?=\s)")
HOFF_T = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+)")
HOFF_LEG = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=\d+ dgq=(\d+) F=(\d+) win=(\d+) R=(\d+) tau_o=\S+ms\((\w+)\) .*? beta=([\w.-]+) hand_bind=([\w.-]+)")
C8S = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) .*? p1:sp=(\d+) ")
QDISC = re.compile(r"QDISC cli(\d+): .*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt")
TRUTH = re.compile(r"\[TRUTH\] leg=(\d+) dev=cli\d+ egress_dgrams=(\d+)")


def inorder_mean_ms(ticks):
    """tools/l1/threadp1_parse.inorder_delay (the scorer's form): delay(t) = t - t_src(ack(t)), mean over ticks, ms."""
    T = [t["t"] for t in ticks]
    S = [t["cum"][0] for t in ticks]
    out = []
    for t in ticks:
        a = t["cum"][2]
        if a <= 0:
            continue
        i = bisect.bisect_left(S, a)
        if i == 0:
            ts = T[0]
        elif i >= len(S):
            continue
        else:
            s0, s1 = S[i - 1], S[i]
            ts = T[i - 1] + (T[i] - T[i - 1]) * ((a - s0) / (s1 - s0) if s1 > s0 else 0)
        out.append(t["t"] - ts)
    return 1e3 * sum(out) / len(out) if out else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def row_read(r):
    cli = readlog(r, "c.log")
    drv = readlog(r, "drv.out")
    if cli is None or drv is None:
        return None
    ticks, hoff, c8s = [], [], None
    for ln in cli:
        m = T_RE.match(ln)
        if m:
            t = {"t": float(m[1]), "store": int(m[2]), "cap": int(m[3]), "cum": tuple(int(x) for x in CUM.search(ln).groups()),
                 "dgq": {}, "leg": {}}
            for d in DGQ.finditer(ln):
                t["dgq"][int(d[1])] = (int(d[2]), int(d[3]), int(d[4]), int(d[5]))
            for g in LEG.finditer(ln):
                t["leg"][int(g[1])] = {"infl": int(g[2]), "sout": int(g[3]), "rtt": int(g[4]), "wrtt": int(g[5]),
                                       "qcwnd": int(g[6]), "wpl": int(g[7]) / 1e3}
            ticks.append(t)
            continue
        m = HOFF_T.match(ln)
        if m:
            h = {"t": float(m[1]), "gate": m[2], "leg": {}}
            for g in HOFF_LEG.finditer(ln):
                h["leg"][int(g[1])] = {"B50": int(g[2]), "F": int(g[6]), "tag": g[9], "beta": g[10], "hb": g[11]}
            hoff.append(h)
            continue
        m = C8S.match(ln)
        if m:
            c8s = (int(m[1]), int(m[2]))  # cumulative; the last line wins
    if not ticks:
        return None
    last = ticks[-1]["t"]
    late = [t for t in ticks if 5.0 <= t["t"] <= last - 2.0 and len(t["leg"]) == 2 and len(t["dgq"]) == 2]
    hl = [h for h in hoff if 5.0 <= h["t"] <= last - 2.0 and len(h["leg"]) == 2]
    o = {"n_late": len(late), "gate_on": any(h["gate"] == "on" for h in hoff), "gated_env": GATED_ENV in r["env"]}
    o["gp"] = r["sum"]["mean_mbps"]
    o["io_ms"] = inorder_mean_ms(ticks)
    o["io_ledger_ms"] = r.get("p", {}).get("inorder_mean")
    txt = "\n".join(drv)
    q = {int(m[1]): (int(m[2]), int(m[3]), int(m[4])) for m in QDISC.finditer(txt)}
    tr = {int(m[1]): int(m[2]) for m in TRUTH.finditer(txt)}
    o["share_wire"] = tr[1] / (tr[0] + tr[1]) if 0 in tr and 1 in tr else None
    o["share_src"] = c8s[1] / (c8s[0] + c8s[1]) if c8s else None
    secs = r["sum"]["mean_s"]
    size = {}
    for i in (0, 1):
        o[f"util{i}"] = q[i][1] * 8 / secs / (q[i][0] * 1e6) if i in q else None
        size[i] = q[i][1] / q[i][2] if i in q else None  # wire bytes per datagram on the leg (whole row)
    a, b = late[0], late[-1]
    dt = b["t"] - a["t"]
    tx = {i: b["dgq"][i][1] - a["dgq"][i][1] for i in (0, 1)}
    hand = {i: b["dgq"][i][0] - a["dgq"][i][0] for i in (0, 1)}
    o["share_tx_late"] = tx[1] / (tx[0] + tx[1])
    o["share_hand_late"] = hand[1] / (hand[0] + hand[1])
    o["store"] = med(t["store"] for t in late)
    o["cap"] = med(t["cap"] for t in late)
    o["store_at_cap"] = sum(1 for t in late if t["store"] >= t["cap"]) / len(late)
    o["sout_sum"] = med(t["leg"][0]["sout"] + t["leg"][1]["sout"] for t in late)
    for i in (0, 1):
        L = [t["leg"][i] for t in late]
        lam = tx[i] / dt  # datagrams/s handed to the wire by quinn on leg i
        o[f"lam{i}"] = lam
        o[f"wpl{i}"] = med(x["wpl"] for x in L)
        o[f"q{i}"] = o[f"wpl{i}"] - FLOOR[i]
        o[f"rtt{i}"] = med(x["rtt"] for x in L)
        o[f"echoq{i}"] = o[f"rtt{i}"] - FLOOR[i]
        o[f"dwell{i}"] = med(x["rtt"] - x["wpl"] for x in L)
        o[f"infl{i}"] = med(x["infl"] for x in L)
        o[f"sout{i}"] = med(x["sout"] for x in L)
        o[f"lamw{i}"] = lam * o[f"wpl{i}"] / 1e3  # Little on the wire: datagrams in flight on leg i
        o[f"qcwnd{i}"] = med(x["qcwnd"] for x in L) / size[i] if size[i] else None
        o[f"full{i}"] = b["dgq"][i][2]
        # quinn's queue. hand - tx counts what quinn still holds plus what it evicted. On rows with full = 0 (no hand-off
        # met a full buffer, io_owner.rs:1597-1599) it is the queue exactly. With full > 0 it is not, and the queue is read
        # from the free space sp instead (below, against the buffer size fitted on the full = 0 rows).
        o[f"B{i}"] = med(t["dgq"][i][0] - t["dgq"][i][1] for t in late) if b["dgq"][i][2] == 0 else None
        o[f"sp{i}"] = med(t["dgq"][i][3] for t in late)
        o[f"size{i}"] = size[i]
        o[f"Bx{i}"] = (o[f"B{i}"] / lam * 1e3) if o[f"B{i}"] is not None and lam > 0 else None  # B/x in ms
        if hl:
            o[f"F{i}"] = med(h["leg"][i]["F"] for h in hl) / size[i]
            o[f"Fcal{i}"] = o[f"lamw{i}"] / o[f"F{i}"] if o[f"F{i}"] else None
            shadow = not o["gated_env"]
            bs = [float(h["leg"][i]["beta"]) for h in hl if h["leg"][i]["beta"] not in ("-", "nan", "NaN")]
            hb = [float(h["leg"][i]["hb"]) for h in hl if h["leg"][i]["hb"] not in ("-", "nan", "NaN")]
            o[f"beta{i}" + ("_shadow" if shadow else "")] = med(bs)
            o[f"hb{i}" + ("_shadow" if shadow else "")] = med(hb)
    return o


FIELDS = [
    ("gp", "goodput Mbit/s (drv.out mean_mbps)", 1),
    ("io_ms", "in-order delay mean ms (scorer's form)", 0),
    ("share_src", "slow-leg share, source placements ([C8CONV-S] sp=, whole row)", 3),
    ("share_hand_late", "slow-leg share, engine hand-offs (dgq hand, late)", 3),
    ("share_tx_late", "slow-leg share, quinn transmits (dgq tx, late)", 3),
    ("share_wire", "slow-leg share, wire ([TRUTH] egress, whole row)", 3),
    ("util0", "leg 0 link utilisation (netem Sent bytes, WHOLE row incl. start-up and tail)", 3),
    ("util1", "leg 1 link utilisation (whole row)", 3),
    ("lam0", "leg 0 rate, datagrams/s (dgq tx, late)", 0),
    ("lam1", "leg 1 rate, datagrams/s", 0),
    ("wpl0", "leg 0 wire RTT ms (wpl_us)", 1),
    ("q0", "leg 0 wire queue ms (wpl - 12.7)", 1),
    ("wpl1", "leg 1 wire RTT ms", 1),
    ("q1", "leg 1 wire queue ms (wpl - 42.5)", 1),
    ("dwell0", "leg 0 sender wait ms (echo - wpl)", 1),
    ("dwell1", "leg 1 sender wait ms", 1),
    ("Bx0", "leg 0 B/x ms (quinn queue / rate)", 1),
    ("Bx1", "leg 1 B/x ms", 1),
    ("echoq0", "leg 0 TOTAL wait ms (echo srtt - 12.7)", 1),
    ("echoq1", "leg 1 TOTAL wait ms (echo srtt - 42.5)", 1),
    ("store", "store occupancy (win= numerator)", 0),
    ("cap", "store cap (win= denominator)", 0),
    ("store_at_cap", "share of late ticks with store >= cap", 2),
    ("sout_sum", "sout0 + sout1 (retained store, all symbols)", 0),
    ("lamw0", "leg 0 in flight, datagrams (rate x wpl)", 0),
    ("lamw1", "leg 1 in flight, datagrams (rate x wpl)", 0),
    ("F0", "leg 0 quinn in flight, datagrams ([HOFF] F= / wire size; CAND)", 0),
    ("F1", "leg 1 quinn in flight, datagrams", 0),
    ("Fcal0", "leg 0 (rate x wpl) / F", 2),
    ("Fcal1", "leg 1 (rate x wpl) / F", 2),
    ("qcwnd0", "leg 0 quinn cwnd, datagrams", 0),
    ("qcwnd1", "leg 1 quinn cwnd, datagrams", 0),
    ("infl0", "leg 0 engine in_flight (E15)", 0),
    ("infl1", "leg 1 engine in_flight (E15)", 0),
    ("B0", "leg 0 quinn queue B = hand - tx (rows with full = 0)", 0),
    ("B1", "leg 1 quinn queue B", 0),
    ("sp0", "leg 0 quinn free buffer bytes (sp=)", 0),
    ("full0", "leg 0 hand-offs into a full buffer (end of row)", 0),
    ("beta0", "leg 0 beta (gate on)", 1),
    ("beta1", "leg 1 beta (gate on)", 1),
    ("hb0", "leg 0 hand_bind (gate on)", 2),
    ("hb1", "leg 1 hand_bind (gate on)", 2),
    ("beta0_shadow", "leg 0 beta, SHADOW model (gate off: would-be value)", 1),
    ("beta1_shadow", "leg 1 beta, SHADOW model", 1),
    ("hb0_shadow", "leg 0 hand_bind, SHADOW (gate off: B >= would-be beta, not a gate)", 2),
    ("hb1_shadow", "leg 1 hand_bind, SHADOW", 2),
]

by_arm = {}
for r in rows:
    o = row_read(r)
    if o is None:
        print(f"UNREAD {label} {r['arm']} s{r['seed']} r{r['rep']}")
        continue
    by_arm.setdefault(r["arm"], []).append((r, o))

print(f"# {label}: c8 rows by arm: " + ", ".join(f"{a} n={len(v)}" for a, v in by_arm.items()))
for a, v in by_arm.items():
    envs = sorted({r["env"] for r, _ in v})
    print(f"#   {a}: env {envs}; [HOFF] gate=on seen {sorted({o['gate_on'] for _, o in v})}; "
          f"late ticks/row {min(o['n_late'] for _, o in v)}-{max(o['n_late'] for _, o in v)}")
chk = [(o["io_ms"], o["io_ledger_ms"]) for v in by_arm.values() for _, o in v if o["io_ledger_ms"] is not None]
if chk:
    print(f"# in-order check against the ledger's P69ROW inorder_mean: {len(chk)} rows, worst relative gap "
          f"{max(abs(x - y) / y for x, y in chk):.1e}")
# quinn's datagram buffer size, fitted where the queue is known exactly (full = 0): C = sp + B * size.
cs = [o[f"sp{i}"] + o[f"B{i}"] * o[f"size{i}"] for v in by_arm.values() for _, o in v for i in (0, 1) if o.get(f"B{i}") is not None]
if cs:
    C = statistics.median(cs)
    print(f"# quinn datagram buffer fitted on full = 0 rows: sp + B*size median {C:.0f} B (range {min(cs):.0f}-{max(cs):.0f}, n {len(cs)})")
    for v in by_arm.values():
        for _, o in v:
            for i in (0, 1):
                if o.get(f"B{i}") is None:
                    o[f"Bsp{i}"] = max(0.0, (C - o[f"sp{i}"]) / o[f"size{i}"])
                    o[f"Bx{i}"] = o[f"Bsp{i}"] / o[f"lam{i}"] * 1e3 if o[f"lam{i}"] > 0 else None
    FIELDS.insert(FIELDS.index(("sp0", "leg 0 quinn free buffer bytes (sp=)", 0)),
                  ("Bsp0", "leg 0 quinn queue from sp (rows with full > 0)", 0))
    FIELDS.insert(FIELDS.index(("sp0", "leg 0 quinn free buffer bytes (sp=)", 0)),
                  ("Bsp1", "leg 1 quinn queue from sp (rows with full > 0)", 0))
arms = list(by_arm)
print()
print("| field | " + " | ".join(f"{a} (n={len(by_arm[a])})" for a in arms) + " |")
print("|---|" + "---|" * len(arms))
for k, name, dp in FIELDS:
    cells, any_ = [], False
    for a in arms:
        xs = [o.get(k) for _, o in by_arm[a] if o.get(k) is not None]
        if not xs:
            cells.append("-")
            continue
        any_ = True
        f = lambda x: f"{x:.{dp}f}"
        cells.append(f"{f(statistics.median(xs))} [{f(min(xs))}, {f(max(xs))}]" + ("" if len(xs) == len(by_arm[a]) else f" (n={len(xs)})"))
    if any_:
        print(f"| {name} | " + " | ".join(cells) + " |")
