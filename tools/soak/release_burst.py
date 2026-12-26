#!/usr/bin/env python3
"""Release-burst seat analysis, one row directory -> one JSON line (stdout).

usage: an.py ROW_DIR [ROW_DIR ...]      (ROW_DIR = .../run/D4)

Inputs: rburst-{client,server}.log ([RBURST] k=rd|wr|rel lines), ring-{client,server}.txt (ring_sampler.py),
ss10-snd.txt, ss10-rcv.txt, iperf.json, intake-client.log, counters.txt.
The loaded window is iperf's own [start, start + duration] (CLOCK_REALTIME seconds), minus its first 5 s (slow start).
Drop episodes: drop-ms of the client ring merged while the gap is below one path-0 round trip (2 x 20 ms one-way, the
rig's configured delay): drops closer than one RTT fall inside one loss-recovery round of the inner sender.
Control times: loaded ms with no client ring drop within +-100 ms (5 x the path-0 one-way delay, so none of the
lagged windows below reaches a drop), every 7th ms (a stride co-prime to the 1 s / 10 ms cadences in the engine).
AUC = P(statistic at an episode start > statistic at a control time) + 0.5 P(tie): 0.5 = no relation, no threshold.
"""
import json
import os
import re
import sys
from bisect import bisect_left

RTT_MS = 40         # 2 x the path-0 one-way delay (20 ms) of the rig: episode merge gap
CTRL_GUARD_MS = 100  # control times: no drop within this many ms
CTRL_STRIDE = 7


def dec(s):
    out = []
    for tok in s.split(","):
        if tok.startswith("0*"):
            out.extend([0] * int(tok[2:]))
        elif tok:
            out.append(int(tok))
    return out


def kv(line):
    return dict(m.groups() for m in re.finditer(r"(\w+)=(\S+)", line))


def series_from(lines, fields):
    """{field: {ms_epoch: value}} from per-second lines carrying s= and 1000-value arrays."""
    out = {f: {} for f in fields}
    for d in lines:
        s = int(d["s"]) * 1000
        for f in fields:
            if f in d:
                for i, v in enumerate(dec(d[f])):
                    if v:
                        out[f][s + i] = v
    return out


def read_rburst(path):
    rows = {"rd": [], "wr": [], "rel": []}
    if not os.path.exists(path):
        return rows
    for line in open(path, errors="replace"):
        if not line.startswith("[RBURST]") or " k=" not in line:
            continue
        d = kv(line)
        if d.get("k") in rows:
            rows[d["k"]].append(d)
    return rows


def read_ring(path):
    lines = []
    if not os.path.exists(path):
        return lines
    for line in open(path):
        if line.startswith("s="):
            lines.append(kv(line))
    return lines


def pct(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * len(v)))]


def auc(pos, neg):
    if not pos or not neg:
        return None
    neg = sorted(neg)
    tot = 0.0
    for x in pos:
        lo = bisect_left(neg, x)
        hi = bisect_left(neg, x + 1e-12) if isinstance(x, float) else bisect_left(neg, x + 1)
        tot += lo + 0.5 * (hi - lo)
    return tot / (len(pos) * len(neg))


def wmax(ser, a, b):
    return max((ser.get(t, 0) for t in range(a, b + 1)), default=0)


def wsum(ser, a, b):
    return sum(ser.get(t, 0) for t in range(a, b + 1))


def hist_stats(rel_lines):
    """Event size/age from the per-second 2D histograms: size bucket floor(log2 pkts) (cap 12), age bucket
    0 (<1 ms) or 1 + floor(log2 ms) (cap 10)."""
    cells = {}
    for d in rel_lines:
        h = d.get("h", "")
        for item in filter(None, h.split(";")):
            sa, c = item.split(":")
            s, a = sa.split(".")
            cells[(int(s), int(a))] = cells.get((int(s), int(a)), 0) + int(c)
    n = sum(cells.values())
    if not n:
        return {"events": 0}
    by_size = {}
    by_age = {}
    for (s, a), c in cells.items():
        by_size[s] = by_size.get(s, 0) + c
        by_age.setdefault(a, {}).setdefault(s, 0)
        by_age[a][s] += c

    def q_size(q):
        acc = 0
        for s in sorted(by_size):
            acc += by_size[s]
            if acc >= q * n:
                return 2 ** s
        return None
    # Spearman on bucket ranks (ties by bucket): size vs age over events
    def ranks(margin):
        r, acc = {}, 0
        for k in sorted(margin):
            r[k] = acc + (margin[k] + 1) / 2.0
            acc += margin[k]
        return r
    age_m = {}
    for (s, a), c in cells.items():
        age_m[a] = age_m.get(a, 0) + c
    rs, ra = ranks(by_size), ranks(age_m)
    ms_ = sum(rs[s] * c for (s, a), c in cells.items()) / n
    ma_ = sum(ra[a] * c for (s, a), c in cells.items()) / n
    cov = sum((rs[s] - ms_) * (ra[a] - ma_) * c for (s, a), c in cells.items())
    vs = sum((rs[s] - ms_) ** 2 * c for (s, a), c in cells.items())
    va = sum((ra[a] - ma_) ** 2 * c for (s, a), c in cells.items())
    rho = cov / (vs * va) ** 0.5 if vs > 0 and va > 0 else None
    # median size bucket per age bucket
    med_by_age = {}
    for a, sd in sorted(by_age.items()):
        tot, acc = sum(sd.values()), 0
        for s in sorted(sd):
            acc += sd[s]
            if acc >= tot / 2:
                med_by_age[a] = (2 ** s, tot)
                break
    big = sum(c for (s, a), c in cells.items() if s >= 8)  # events of >= 256 packets (bucket edge, reporting only)
    return {"events": n, "size_p50": q_size(0.5), "size_p90": q_size(0.9), "size_p99": q_size(0.99),
            "size_p999": q_size(0.999), "rho_size_age": rho, "med_size_by_agebucket": med_by_age,
            "events_ge256": big, "size_hist": dict(sorted(by_size.items()))}


def ss_blocks(path, lo, hi, key):
    """Per '## t' block within [lo, hi) ms, the data connection's (Recv-Q, detail line): the connection with the
    largest `key` counter (the iperf control connection carries a few bytes)."""
    out = []
    if not os.path.exists(path):
        return out
    t, conns, pend = None, [], None
    def close():
        if t is not None and conns and lo <= t < hi:
            out.append(max(conns, key=lambda c: c[2]))
    for line in open(path, errors="replace"):
        if line.startswith("## "):
            close()
            t, conns = float(line[3:]) * 1000, []
        elif line[:1].isdigit():
            pend = int(line.split()[0])
        elif line.startswith("\t") and pend is not None:
            m = re.search(key + r":(\d+)", line)
            conns.append((pend, line, int(m.group(1)) if m else 0))
            pend = None
    close()
    return out


def ss_snd(path, lo, hi):
    bl = ss_blocks(path, lo, hi, "bytes_acked")
    if not bl:
        return {}
    rl, below, cw = None, 0, []
    for _, line, _ in bl:
        m = re.search(r"rwnd_limited:\d+ms\(([\d.]+)%\)", line)
        if m:
            rl = float(m.group(1))
        c = re.search(r"cwnd:(\d+)", line)
        mss = re.search(r" mss:(\d+)", line)
        w = re.search(r"snd_wnd:(\d+)", line)
        if c:
            cw.append(int(c.group(1)))
        if c and mss and w and int(w.group(1)) < int(c.group(1)) * int(mss.group(1)):
            below += 1
    return {"rwnd_limited_pct_end": rl, "snd_wnd_below_cwnd_frac": below / len(bl),
            "cwnd_p50": pct(cw, 0.5), "cwnd_max": max(cw) if cw else None, "n": len(bl)}


def ss_rcv(path, lo, hi):
    bl = ss_blocks(path, lo, hi, "bytes_received")
    if not bl:
        return {}
    rq = [b[0] for b in bl]
    rb = [int(m.group(1)) for _, line, _ in bl for m in [re.search(r"rb(\d+)", line)] if m]
    return {"recvq_p50": pct(rq, 0.5), "recvq_p99": pct(rq, 0.99), "recvq_max": max(rq),
            "rcvbuf_max": max(rb) if rb else None, "n": len(bl)}


def row(dirp):
    out = {"row": dirp}
    try:
        ij = json.load(open(os.path.join(dirp, "iperf.json")))
        t0 = ij["start"]["timestamp"]["timesecs"]
        dur = ij["start"]["test_start"]["duration"]
        out["goodput"] = ij["end"]["sum_received"]["bits_per_second"] / 1e6
    except Exception as e:  # noqa
        out["error"] = f"iperf: {e}"
        return out
    lo, hi = (t0 + 5) * 1000, (t0 + dur) * 1000
    rc = read_ring(os.path.join(dirp, "ring-client.txt"))
    rs = read_ring(os.path.join(dirp, "ring-server.txt"))
    ring = series_from(rc, ["arr", "skb", "rd", "drop", "wr", "out", "occmax", "occmin"])
    ring_s = series_from(rs, ["drop"])
    bc = read_rburst(os.path.join(dirp, "rburst-client.log"))
    bs = read_rburst(os.path.join(dirp, "rburst-server.log"))
    rel_s = series_from(bs["rel"], ["sum", "max"])
    rel_c = series_from(bc["rel"], ["sum", "max"])
    rde = series_from(bc["rd"], ["sum", "wmax"])
    rd_eng, rd_wmax = rde["sum"], rde["wmax"]
    wre = series_from(bc["wr"], ["sum", "wmax"])
    out["samples_per_s_client"] = pct([int(d["n"]) for d in rc], 0.5)
    drops = sorted(t for t, v in ring["drop"].items() if lo <= t < hi)
    out["ring_drops"] = sum(ring["drop"][t] for t in drops)
    out["ring_drops_server"] = sum(v for t, v in ring_s["drop"].items() if lo <= t < hi)
    eps = []
    for t in drops:
        if eps and t - eps[-1][1] < RTT_MS:
            eps[-1][1] = t
            eps[-1][2] += ring["drop"][t]
        else:
            eps.append([t, t, ring["drop"][t]])
    out["episodes"] = len(eps)
    out["ep_drops_p50"] = pct([e[2] for e in eps], 0.5)
    occ = [ring["occmax"].get(t, 0) for t in range(lo, hi)]
    out["occ_p50"], out["occ_p99"], out["occ_max"] = pct(occ, 0.5), pct(occ, 0.99), max(occ) if occ else None
    out["occ_at_drop_p50"] = pct([ring["occmax"].get(t, 0) for t in drops], 0.5)
    arr_loaded = [ring["arr"].get(t, 0) for t in range(lo, hi)]
    rd_loaded = [ring["rd"].get(t, 0) for t in range(lo, hi)]
    out["arr_ms_p50"], out["arr_ms_max"] = pct(arr_loaded, 0.5), max(arr_loaded) if arr_loaded else None
    out["rd_ms_p50"], out["rd_ms_p99"], out["rd_ms_max"] = pct(rd_loaded, 0.5), pct(rd_loaded, 0.99), max(rd_loaded) if rd_loaded else None
    out["rd_kernel_vs_engine"] = (sum(rd_loaded), sum(rd_eng.get(t, 0) for t in range(lo, hi)))
    # release events
    out["rel_server"] = hist_stats(bs["rel"])
    out["rel_client"] = hist_stats(bc["rel"])
    mxs = [int(d["mx"].split("/")[0]) for d in bs["rel"] if "mx" in d and lo <= int(d["s"]) * 1000 < hi]
    out["rel_server_max_event"] = max(mxs) if mxs else None
    # correlation at episode starts vs control times
    dropset = set(drops)
    starts = [e[0] for e in eps]
    ctrl = [t for t in range(lo + 200, hi - 10, CTRL_STRIDE)
            if not any((t + k) in dropset for k in range(-CTRL_GUARD_MS, CTRL_GUARD_MS + 1))]
    out["n_ctrl"] = len(ctrl)
    stats = {
        "arr_sum_3ms": lambda t: wsum(ring["arr"], t - 3, t),
        "rd_sum_3ms": lambda t: wsum(ring["rd"], t - 3, t),
        "ackwr_sum_5ms": lambda t: wsum(ring["wr"], t - 5, t),
        "cli_rel_max_5ms": lambda t: wmax(rel_c["max"], t - 5, t),
        "srv_rel_max_10_100ms": lambda t: wmax(rel_s["max"], t - 100, t - 10),
        "srv_rel_sum_10_100ms": lambda t: wsum(rel_s["sum"], t - 100, t - 10),
        "occ_before_10ms": lambda t: ring["occmax"].get(t - 10, 0),
    }
    corr = {}
    for k, f in stats.items():
        pe = [f(t) for t in starts]
        pc = [f(t) for t in ctrl]
        corr[k] = {"ep_p50": pct(pe, 0.5), "ctrl_p50": pct(pc, 0.5), "ctrl_p99": pct(pc, 0.99), "auc": auc(pe, pc)}
    out["corr"] = corr
    # per episode: offered vs read in [t0 - 3, t0 + 2] ms, and the reader's idle ms just before t0
    drain = []
    for t in starts:
        a_ = wsum(ring["arr"], t - 3, t + 2)
        r_ = wsum(ring["rd"], t - 3, t + 2)
        idle = 0
        while idle < 50 and ring["rd"].get(t - 1 - idle, 0) == 0:
            idle += 1
        drain.append((a_, r_, idle))
    out["ep_arr_6ms_p50"] = pct([d[0] for d in drain], 0.5)
    out["ep_rd_6ms_p50"] = pct([d[1] for d in drain], 0.5)
    out["ep_reader_idle_ms_p50"] = pct([d[2] for d in drain], 0.5)
    ctrl_idle = []
    for t in ctrl[::10]:
        idle = 0
        while idle < 50 and ring["rd"].get(t - 1 - idle, 0) == 0:
            idle += 1
        ctrl_idle.append(idle)
    out["ctrl_reader_idle_ms_p50"] = pct(ctrl_idle, 0.5)
    # reader stalls: loaded ms in which the ring never emptied (occmin > 0) yet nothing was read
    nonempty = [t for t in range(lo, hi) if ring["occmin"].get(t, 0) > 0]
    stalled = [t for t in nonempty if ring["rd"].get(t, 0) == 0]
    out["ms_nonempty"] = len(nonempty)
    out["stall_frac_of_nonempty"] = len(stalled) / len(nonempty) if nonempty else None
    run, best, prev = 0, 0, None
    for t in stalled:
        run = run + 1 if prev == t - 1 else 1
        best, prev = max(best, run), t
    out["stall_run_max_ms"] = best
    ep20 = [(wsum(ring["arr"], t - 20, t), wsum(ring["rd"], t - 20, t),
             sum(1 for k in range(t - 20, t + 1) if ring["occmin"].get(k, 0) > 0 and ring["rd"].get(k, 0) == 0))
            for t in starts]
    out["ep_arr_20ms_p50"] = pct([e[0] for e in ep20], 0.5)
    out["ep_rd_20ms_p50"] = pct([e[1] for e in ep20], 0.5)
    out["ep_stalled_ms_of_21_p50"] = pct([e[2] for e in ep20], 0.5)
    # counterfactual: the same arrivals against a reader that drains every ms at its own p99 per-ms rate in this
    # row (a rate it demonstrably reaches): the ring peak that reader would have seen
    rmax = pct([v for v in rd_loaded if v > 0], 0.99) or 0
    q, qpk = 0, 0
    for t in range(lo, hi):
        q = max(0, q + ring["arr"].get(t, 0) - rmax)
        qpk = max(qpk, q)
    out["reader_p99_rate_per_ms"] = rmax
    # the reader's own await: per episode the longest read await (us) in the 20 ms before t0, vs control times
    pe = [wmax(rd_wmax, t - 20, t + 30) for t in starts]
    pc = [wmax(rd_wmax, t - 20, t + 30) for t in ctrl[::5]]
    out["rd_await_max20_ep_p50_us"], out["rd_await_max20_ctrl_p50_us"] = pct(pe, 0.5), pct(pc, 0.5)
    out["rd_await_max20_auc"] = auc(pe, pc)
    ne_await = [rd_wmax.get(t, 0) for t in nonempty]
    out["rd_await_us_when_nonempty_p50_p99"] = (pct(ne_await, 0.5), pct(ne_await, 0.99))
    out["wr_await_us_p99_max"] = (pct([v for t, v in wre["wmax"].items() if lo <= t < hi], 0.99),
                                 max([v for t, v in wre["wmax"].items() if lo <= t < hi], default=None))
    out["ring_peak_if_reader_steady"] = qpk
    # lag profile: mean server release sum at t0 - lag (per ms) over episode starts / over control times
    prof = {}
    for lag in range(0, 201, 5):
        e = sum(wsum(rel_s["sum"], t - lag - 4, t - lag) for t in starts) / max(1, len(starts))
        c = sum(wsum(rel_s["sum"], t - lag - 4, t - lag) for t in ctrl) / max(1, len(ctrl))
        prof[lag] = round(e / c, 2) if c else None
    out["srv_rel_lag_ratio"] = prof
    prof = {}
    for lag in range(0, 21):
        e = sum(ring["wr"].get(t - lag, 0) for t in starts) / max(1, len(starts))
        c = sum(ring["wr"].get(t - lag, 0) for t in ctrl) / max(1, len(ctrl))
        prof[lag] = round(e / c, 2) if c else None
    out["ackwr_lag_ratio"] = prof
    out["ss_snd"] = ss_snd(os.path.join(dirp, "ss10-snd.txt"), lo, hi)
    out["ss_rcv"] = ss_rcv(os.path.join(dirp, "ss10-rcv.txt"), lo, hi)
    cf = 0
    p = os.path.join(dirp, "intake-client.log")
    if os.path.exists(p):
        for line in open(p):
            m = re.search(r"chan_full=(\d+)/", line)
            if m:
                cf += int(m.group(1))
    out["intake_chan_full"] = cf
    # client rpath0 TX dropped over the whole row (counters.txt, the rp-c namespace): works without the sampler
    p = os.path.join(dirp, "counters.txt")
    if os.path.exists(p):
        sec, dev, txh = None, None, False
        for line in open(p, errors="replace"):
            if line.startswith("=== "):
                sec = line.split()[1]
            mdev = re.match(r"\d+: (\S+?)[:@]", line)
            if mdev:
                dev = mdev.group(1)
            if line.strip().startswith("TX:") and "bytes" in line:
                txh = True
                continue
            if txh:
                txh = False
                if sec and sec.startswith("rp-c-") and dev == "rpath0":
                    out["counters_ring_drops"] = int(line.split()[3])
    # host CPU over the loaded window from /proc/stat (aggregate line): busy and steal shares
    p = os.path.join(dirp, "stat.txt")
    snaps = []
    if os.path.exists(p):
        t = None
        for line in open(p):
            if line.startswith("## "):
                t = float(line[3:]) * 1000
            elif line.startswith("cpu ") and t is not None and lo <= t < hi:
                snaps.append([int(x) for x in line.split()[1:]])
    if len(snaps) >= 2:
        d = [b - a for a, b in zip(snaps[0], snaps[-1])]
        tot = sum(d[:8])
        out["host_busy_frac"] = 1 - (d[3] + d[4]) / tot if tot else None
        out["host_steal_frac"] = d[7] / tot if tot else None
    return out


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(json.dumps(row(d)))
