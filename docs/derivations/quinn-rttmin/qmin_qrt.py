"""quinn's rtt.min() (qmin_us) against bbr_rs's own event-clock minimum (qrt_us) on every stored bbr_rs row.

Usage: python -I qmin_qrt.py <extracted-root> > qmin_qrt.out
<extracted-root> holds g3/ <- docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz and k/ <- docs/l1-raw/hoff69/69b/k/diag-ld.tgz.

Both numbers come from the same [QCC] line, the same connection and the same send stamps s_k (quinn's time_sent):
  qmin = min over ACKs of (now_poll - s_largest)   quinn: endpoint-poll stamp (quinn endpoint.rs:372)
  qrt  = m-hat, min of r_e = a_e - max s_k          bbr_rs: clock read at the ACK event's first callback
So qrt - qmin isolates the receive-side stamp. A send-stamp error would move both alike.
Floor = netem 2(D - J): c2 4 ms, c8 4 / 30 ms, c1 2 ms (no jitter).
"""
import sys, os, re, glob, json
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
FLOOR = {"c2-100": [4.0], "c8-100": [4.0, 30.0], "c1s-400": [2.0], "c1d-400": [2.0, 2.0]}
ARMS = [("g3", "CAND"), ("k", "R4"), ("k", "G")]
TOK = re.compile(r"p(\d):qm=(\w) qrt_us=(\d+) qsr_us=\d+ qbw=(\d+) qmin_us=(\d+).*?qrn=(\d+) qrus=\d+ qrb=\d+ qab=(\d+)")
T = re.compile(r"\[QCC\] t=([\d.]+)s")


def rows(cell):
    for d, arm in ARMS:
        for f in sorted(glob.glob(os.path.join(ROOT, d, "diag-ld", f"{cell}@def-{arm}-*-c.log"))):
            yield f"{d}/{os.path.basename(f)[len(cell) + 5:-6]}", f


def parse(f):
    ticks, mbps, cores = [], None, 0.0
    for line in open(f, errors="replace"):
        if "[QCC]" in line:
            t = float(T.search(line).group(1))
            ticks.append((t, {int(p): (m, int(rt), int(bw), int(qm), int(rn), int(ab)) for p, m, rt, bw, qm, rn, ab in TOK.findall(line)}))
        elif line.startswith("{") and '"summary"' in line:
            mbps = json.loads(line)["mean_mbps"]
        elif line.startswith("[THR] os") and "phase=xfer" in line:
            cores += float(re.search(r"cores=([\d.]+)", line).group(1))
    return ticks, mbps, cores


print("== A. per path-row: final qmin, lifetime-min qrt (min over ticks), first tick qmin < floor (mode there), "
      "qmin rises (a reset witness: a lifetime min only falls), goodput, client cores")
summ = {}
ctl = {"n": 0, "qmin_le_qrt": 0, "qrt_zero_ticks": 0, "qab_falls": 0}
drops = []
nticks = {}
for cell, fl in FLOOR.items():
    for name, f in rows(cell):
        ticks, mbps, cores = parse(f)
        if not ticks:
            continue
        nticks[(cell, name)] = len(ticks)
        for p in range(len(fl)):
            ser = [(t, d[p]) for t, d in ticks if p in d]
            if not ser:
                continue
            qmins = [v[3] / 1000 for _, v in ser]
            qrts = [v[1] / 1000 for _, v in ser if v[1] > 0]
            rises = sum(b > a for a, b in zip(qmins, qmins[1:]))
            qrn = ser[-1][1][4]
            # Controls: qmin <= qrt on the row (quinn's stamp is never later than bbr_rs's a_e), no qrt = 0 tick,
            # and qab (cumulative acked bytes) never falls, i.e. one controller instance over the row.
            ctl["n"] += 1
            ctl["qmin_le_qrt"] += qmins[-1] <= min(qrts)
            ctl["qrt_zero_ticks"] += sum(v[1] == 0 for _, v in ser)
            ctl["qab_falls"] += sum(b[1][5] < a[1][5] for a, b in zip(ser, ser[1:]))
            first = next(((t, v[0]) for t, v in ser if v[3] / 1000 < fl[p]), None)
            prev = None
            for t, v in ser:
                q = v[3] / 1000
                # The first tick counts too: a series already below the floor there dropped before it.
                if q < fl[p] and (prev is None or q < prev):
                    drops.append((cell, p, t, v[0], prev, q, name))
                prev = q
            s = summ.setdefault((cell, p), {"n": 0, "qmin_below": 0, "qrt_below": 0, "gap": [], "fin": [], "qrt": [], "rises": 0,
                                            "load": []})
            s["n"] += 1
            s["qmin_below"] += qmins[-1] < fl[p]
            s["qrt_below"] += min(qrts) < fl[p]
            s["gap"].append(min(qrts) - qmins[-1])
            s["fin"].append(qmins[-1])
            s["qrt"].append(min(qrts))
            s["rises"] += rises
            s["load"].append((fl[p] - qmins[-1], mbps, cores, name))
            if cell.startswith("c1"):
                print(f"{cell} p{p} {name}: qmin_final={qmins[-1]:.2f} qrt_min={min(qrts):.2f} ms "
                      f"first_below={'%.2fs(%s)' % first if first else '-'} rises={rises} probertt_entries={qrn} "
                      f"goodput={mbps:.0f}Mbit/s cores={cores:.2f} ticks={len(ser)} last_t={ser[-1][0]:.1f}s")


def q(v, x):
    v = sorted(v)
    return v[min(len(v) - 1, int(x * len(v)))]


print()
print("== B. per cell and leg: rows with final qmin < floor, rows with lifetime-min qrt < floor; "
      "qmin / qrt min, median, max (ms); qrt - qmin median; qmin rises in total")
for (cell, p), s in summ.items():
    print(f"{cell} p{p}: rows={s['n']} qmin<floor={s['qmin_below']} qrt<floor={s['qrt_below']} "
          f"qmin {min(s['fin']):.2f}/{q(s['fin'], .5):.2f}/{max(s['fin']):.2f} "
          f"qrt {min(s['qrt']):.2f}/{q(s['qrt'], .5):.2f}/{max(s['qrt']):.2f} "
          f"gap_med={q(s['gap'], .5):.2f} gap_max={max(s['gap']):.2f} rises={s['rises']}")
print(f"controls: final qmin <= lowest qrt on {ctl['qmin_le_qrt']} of {ctl['n']} path-rows; "
      f"ticks with qrt = 0: {ctl['qrt_zero_ticks']}; ticks where qab falls: {ctl['qab_falls']}")
print(f"total: {len(nticks)} rows, {sum(s['n'] for s in summ.values())} path-rows, "
      f"qrt < floor on {sum(s['qrt_below'] for s in summ.values())}, qmin rises {sum(s['rises'] for s in summ.values())}")

print()
print("== C. every tick at which qmin fell to a new value below the floor: cell, leg, t, bbr_rs mode, before -> after (ms)")
for cell, p, t, m, a, b, n in drops:
    print(f"{cell} {n} p{p} t={t:.2f}s mode={m} {'first tick' if a is None else f'{a:.2f}'} -> {b:.2f}")
hist = {}
for cell, p, t, m, a, b, n in drops:
    hist.setdefault(cell, []).append(t)
modes = {}
for cell, p, t, m, a, b, n in drops:
    modes[(cell, m)] = modes.get((cell, m), 0) + 1
print("drop ticks by bbr_rs mode:", ", ".join(f"{c} {m}={k}" for (c, m), k in sorted(modes.items())))
# Same-tick coincidence on c1d: a host-wide stall would hit both paths' endpoint drivers in one tick
# (each path has its own quinn Endpoint and driver, io_owner.rs bind_endpoint).
both = {}
for cell, p, t, m, a, b, n in drops:
    if cell == "c1d-400":
        both.setdefault((n, t), set()).add(p)
ticks_d = len(both)
coinc = sum(len(v) == 2 for v in both.values())
exp = 0.0
for n in {n for (n, t) in both}:
    k0 = sum(1 for (m, t), v in both.items() if m == n and 0 in v)
    k1 = sum(1 for (m, t), v in both.items() if m == n and 1 in v)
    exp += k0 * k1 / nticks[("c1d-400", n)]
print(f"c1d: {ticks_d} (row, tick) pairs carry a drop; {coinc} of them on both paths in the same 0.25 s tick "
      f"(expected {exp:.1f} if the two paths' drop ticks were independent and uniform over each row's ticks)")
for cell, ts in hist.items():
    print(f"{cell}: {len(ts)} drop ticks, t min/median/max {min(ts):.2f}/{q(ts, .5):.2f}/{max(ts):.2f} s")

print()
print("== D. c1 deficit (floor - final qmin, ms) against load, per path-row, sorted by deficit")
for cell in ("c1s-400", "c1d-400"):
    L = [x for (c, p), s in summ.items() if c == cell for x in s["load"]]
    for d, mb, co, n in sorted(L):
        print(f"{cell} {n}: deficit={d:+.2f} goodput={mb:.0f} cores={co:.2f}")
    print(f"{cell}: goodput median {q([x[1] for x in L], .5):.0f} Mbit/s, client cores median {q([x[2] for x in L], .5):.2f}")
