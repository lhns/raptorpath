# quinn-bhat: read the [QBBR] lines (stock BBR's Debug per DIAG tick, diag-qbbr.patch) of sim rows.
# usage: python -I qbbr.py <rows dir>     (*-all.log of sim_full_store rows run with RWM_DIAG_QBBR=1)
# The process runs both peers: the server's connection on a path (the reply sender, idle, never leaves Startup)
# prints too. Its lines are told apart as mode Startup with is_at_full_bandwidth false after t = 2 s.
# Per row, path and role: b_hat (max_filter value) over the row, whether it is s x 1000 B/s (one packet per 1 ms), min_rtt,
# mode counts, and in ProbeBw the cwnd and its ack-height term. Then every leg-0 DIAG tick at the floor (qcwnd < 9000 B)
# is checked against floor(0.75 * b_hat * min_rtt) from the NEXT path-0 client [QBBR] line, which must be in mode
# ProbeRtt (one rule; absolute pin, mod.rs:263-279). The [QBBR] read follows the DIAG tick in the owner's snapshot,
# and ProbeRtt refreshes min_rtt, so the next line is the one holding the window's inputs.
import glob, os, re, sys
from collections import Counter
Q = re.compile(r"^\[QBBR\] t_us=(\d+) path=(\d+) ")
def num(line, key):
    i = line.index(key) + len(key); j = i
    while j < len(line) and (line[j].isdigit()): j += 1
    return int(line[i:j])
def mf(line, key):  # first MinMaxSample value after key
    i = line.index(key); return num(line[i:], "value: ")
def mrtt_us(line):
    m = re.search(r"min_rtt: ([\d.]+)(ns|µs|us|ms|s),", line)
    v, u = float(m.group(1)), m.group(2)
    return v * {"ns": 1e-3, "µs": 1, "us": 1, "ms": 1e3, "s": 1e6}[u]
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*? p0:infl=\d+/.*?qcwnd=(\d+) ")
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*-all.log"))):
    name = os.path.basename(f).replace("-r1-a1-all.log", "")
    st = {}; checks = Counter(); bad = []; pending = []
    for x in open(f, encoding="utf-8", errors="replace"):
        m = Q.match(x)
        if m:
            p = int(m.group(2)); b = mf(x, "max_filter: MinMax"); mr = mrtt_us(x)
            mode = re.search(r"mode: (\w+)", x).group(1)
            t = (int(m.group(1)) % 10**9) / 1e6
            role = "server" if mode == "Startup" and "is_at_full_bandwidth: false" in x and t > 2 else "client"
            s = st.setdefault((p, role), {"b": Counter(), "m": Counter(), "mode": Counter(), "cw": [], "ah": []})
            s["b"][b] += 1; s["m"][mr] += 1; s["mode"][mode] += 1
            if mode == "ProbeBw":
                s["cw"].append(num(x, " cwnd: ")); s["ah"].append(mf(x, "max_ack_height: MinMax"))
            if p == 0 and role == "client":
                for (tq, q) in pending:  # floor ticks since the previous line, checked against this (the next) one
                    want = max(int(0.75 * b * mr / 1e6), 4 * 1350)
                    k = ("eq" if q == want else "ne") + ("" if mode == "ProbeRtt" else " (next line not ProbeRtt)")
                    checks[k] += 1
                    if k != "eq": bad.append((tq, q, want, mode))
                pending = []
            continue
        d = DIAG.match(x)
        if d and float(d.group(1)) >= 6 and int(d.group(2)) < 9000:
            pending.append((d.group(1), int(d.group(2))))
    print(f"== {name}")
    for (p, role), s in sorted(st.items()):
        bs = sorted(s["b"]); final = bs[-1]
        # every value should be s / D with s a packet size and D a whole number of ms (1 ms grid)
        sd = [next((f"{b*k//1000}/{k}ms" for k in range(1, 6) if b * k % 1000 == 0), f"{b}?") for b in bs if b]
        cw = sorted(s["cw"]); ah = sorted(s["ah"])
        mpos = min([v for v in s["m"] if v > 0] or [0])
        print(f"  path {p} {role}: b_hat values {len(bs)} (final {final} B/s = {final*8e-6:.2f} Mbit/s = {final//1000} B per 1 ms; "
              f"history as s/D: {sd}); min_rtt us {sorted(s['m'])}; modes {dict(s['mode'])}")
        if cw:
            print(f"    ProbeBw: cwnd median {cw[len(cw)//2]} B, max_ack_height median {ah[len(ah)//2]} B "
                  f"(target 2*b_hat*m = {int(2*final*mpos/1e6)} B; true BDP = link x m = {int((12.5e6, 2.5e6)[p] * mpos / 1e6)} B)")
    print(f"  leg-0 floor ticks vs floor(0.75 b_hat m) of the next [QBBR] line: {dict(checks)} {bad[:5]}")
