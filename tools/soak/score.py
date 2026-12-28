#!/usr/bin/env python3
"""Score a soak run (tools/soak/soak.sh). Usage: score.py RUN_DIR [--json]

RUN_DIR is one leg (events.tsv in it) or a --legs run (one subdirectory per hint, each a leg): every leg is scored
by the same criteria, then the legs are shown side by side. The one difference by hint: on a Realtime leg the short-flow
completion is the TCP-inside-Realtime cost, reported and not a clause (owner, 2026-12-27: "H 0 is not meant to carry
tcp usually"); everything else gates there as it does on Auto.

The pass criteria are in docs/derivations/reg-rel-soak.md and encoded below (constants at the
top). Exit 0 when no criterion FAILs, 1 otherwise, 2 when the run directory is unusable.
INFO rows are reported, never gating.
"""
import json
import math
import pathlib
import re
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import content_stream as cs  # noqa: E402

# ---- criteria ---------------------------------------------------------------------------------
MAX_SINGLE_GAP_S = 3.0        # ping gap during and after a single-path outage
SINGLE_WINDOW_AFTER_S = 10.0  # the window runs from outage start to restore + this
BOTH_RECOVER_S = 5.0          # tunnel carries again after both paths are restored
RESTART_RECOVER_S = 10.0      # ... after the client is restarted
MIN_FLOW_RATE = 0.99
MIN_FLOWS_FOR_RATE = 100      # below this the 99 % rate is not meaningful (smoke): INFO
FLOW_BYTES = 1048576
MAX_RSS_GROWTH = 0.20
FD_SLACK = (5, 0.10)          # fd count may grow by max(5, 10 % of the baseline)
MIN_INCARNATION_S = 120.0     # a process life shorter than this is not scored for growth
AVG_N = 6                     # samples (1 min) medianed at the baseline and at the end
ANSI = re.compile(r"\x1b\[[0-9;]*m")
PANIC = re.compile(r"panicked at|stack backtrace|fatal runtime error")
PING = re.compile(r"^\[(\d+\.\d+)\].*icmp_seq=(\d+)(?:.*time=([\d.]+) ms)?")
# iperf3 -i 1 --timestamps='%s ' line: "<epoch> [  5]   3.00-4.00   sec  2.10 MBytes  17.6 Mbits/sec ..."
IPERF = re.compile(r"^(\d+) +\[ *\d+\] +([\d.]+)-([\d.]+) +sec +[\d.]+ +\w+ +([\d.]+) ([KMG]?)bits/sec")
HELD_CAP_TOL = 1.10           # held-load limit, as a share of its rate (INFO)
HELD_ROLL_S = 30              # window of the sender-interval mean
HELD_QUIET_BEFORE_S, HELD_QUIET_AFTER_S = 5.0, 30.0   # fault window kept out of the held-load ping stats
HELD_SKIP_S = 60.0            # tunnel settle at the start
SAT_SKIP_S = 10.0             # ramp-up at the start of the saturating row
OUTAGE_SKIP_S = 5.0           # path-0 outage: skip the detection time before reading goodput
HINT_LINE = re.compile(r"resolved configuration.*?\bprotocol_hint: (\w+)")
RELIABLE_LINE = re.compile(r"resolved configuration.*?\bwindow_reliable: (true|false)")
DPRICE_LINE = re.compile(r"\[DPRICE\] lambda=(\S+)(?: mu=(\S+))?")
TCP_COST_HINTS = ("realtime",)  # legs whose short-flow completion is reported as a cost, not gated (module docstring)


# ---- parsing ----------------------------------------------------------------------------------
def read_events(path):
    ev = []
    for line in path.read_text(errors="replace").splitlines():
        p = line.split("\t")
        if len(p) >= 2:
            ev.append((float(p[0]), p[1], p[2] if len(p) > 2 else ""))
    return ev


def kv(detail):
    return dict(m.split("=", 1) for m in detail.split() if "=" in m)


def read_meta(path):
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k] = v
    return out


def read_ping(path):
    t = []
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            m = PING.match(line)
            if m:
                t.append(float(m.group(1)))
    return sorted(t)


def read_ping_rtt(path):
    """-> [(reply timestamp, rtt ms)] sorted; replies without a time= field are skipped."""
    out = []
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            m = PING.match(line)
            if m and m.group(3):
                out.append((float(m.group(1)), float(m.group(3))))
    return sorted(out)


def read_iperf(path):
    """-> [(epoch s at the end of the 1 s interval, Mbit/s)] from an iperf3 -i 1 log with timestamps."""
    out = []
    if path.exists():
        scale = {"": 1e-6, "K": 1e-3, "M": 1.0, "G": 1e3}
        for line in path.read_text(errors="replace").splitlines():
            m = IPERF.match(line)
            # not the summary lines, nor the first 2 s of a connection (the socket buffer fills at ~30 Mbit/s)
            if m and float(m.group(3)) - float(m.group(2)) < 1.5 and float(m.group(2)) >= 2.0:
                out.append((float(m.group(1)), float(m.group(4)) * scale[m.group(5)]))
    return sorted(out)


def read_flows(path):
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            p = line.split("\t")
            if len(p) >= 5:
                try:
                    rows.append((float(p[0]), int(p[1]), int(p[2]), int(p[3]), float(p[4])))
                except ValueError:
                    pass
    return rows


def read_samples(path):
    """-> {role: [(ts, pid, rss_kb, cpu, fds) | (ts, pid, None...)]} in file order."""
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            p = line.split("\t")
            try:
                if len(p) >= 7:
                    out.setdefault(p[1], []).append((float(p[0]), p[2], int(p[3]), float(p[4]), int(p[5])))
                elif len(p) == 4 and p[3] == "dead":
                    out.setdefault(p[1], []).append((float(p[0]), p[2], None, None, None))
            except ValueError:
                pass
    return out


def read_state(path):
    sec, cur = {}, None
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            if line.startswith("## "):
                cur = line[3:]
                sec[cur] = []
            elif cur is not None:
                sec[cur].append(line)
    return sec


# ---- checks: each returns (status, text) ------------------------------------------------------
def gaps_over(replies, lo, hi, end):
    """Largest gap between consecutive replies that overlaps [lo, hi]. `end` closes the last gap."""
    r = replies + [end] if replies and end > replies[-1] else list(replies)
    worst = 0.0
    for a, b in zip(r, r[1:]):
        if a < hi and b > lo:
            worst = max(worst, b - a)
    if not replies:
        worst = hi - lo
    return worst


def first_after(replies, t):
    for r in replies:
        if r > t:
            return r - t
    return None


def pair_events(events, start_kind, end_kind):
    out, open_ev = [], None
    for ts, kind, detail in events:
        if kind == start_kind:
            open_ev = (ts, detail)
        elif kind == end_kind and open_ev:
            out.append((open_ev[0], ts, kv(open_ev[1])))
            open_ev = None
    return out


def pct(values, q):
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)] if s else float("nan")


def rtt_text(rtts):
    if not rtts:
        return "no replies"
    return f"{len(rtts)} replies, p50 {pct(rtts, 0.5):.0f} ms, p95 {pct(rtts, 0.95):.0f} ms, max {max(rtts):.0f} ms"


def fault_windows(events):
    """[(lo, hi)] around every fault, for the held-load ping statistics."""
    w = []
    for s, e, _d in pair_events(events, "outage_start", "outage_end") + pair_events(events, "both_start", "both_end"):
        w.append((s - HELD_QUIET_BEFORE_S, e + HELD_QUIET_AFTER_S))
    for k, r in zip([t for t, kind, _ in events if kind == "client_kill"],
                    [t for t, kind, _ in events if kind == "client_restart"]):
        w.append((k - HELD_QUIET_BEFORE_S, r + HELD_QUIET_AFTER_S))
    return w


def info_held_ping(events, rtt):
    start = next((ts for ts, k, _ in events if k == "run_start"), None)
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), None)
    if start is None or end is None:
        return "no run_start/run_end"
    win = fault_windows(events)
    sel = [r for t, r in rtt if start + HELD_SKIP_S <= t <= end and not any(a <= t <= b for a, b in win)]
    return f"held load, outside fault windows (-{HELD_QUIET_BEFORE_S:.0f} s, +{HELD_QUIET_AFTER_S:.0f} s): " + rtt_text(sel)


def info_sat_ping(events, rtt):
    s = next((ts for ts, k, _ in events if k == "sat_start"), None)
    e = next((ts for ts, k, _ in events if k == "sat_end"), None)
    if s is None or e is None:
        return "no saturating row recorded"
    return f"unlimited TCP, both paths up, [{SAT_SKIP_S:.0f} s, end]: " + rtt_text([r for t, r in rtt if s + SAT_SKIP_S <= t <= e])


def roll(series, n):
    """[(t, mean of the n intervals ending at t)]: iperf3's sender interval counts bytes accepted by the socket,
    so it comes in lumps (0, 10, 21, 32 Mbit/s in the smoke) and jumps when an outage frees the socket buffer; the mean
    over n s is the offered rate. The old -b catch-up showed as 25-30 Mbit/s for 15-60 s, which a 30 s mean sees."""
    return [(series[i][0], statistics.mean(v for _, v in series[i - n + 1:i + 1])) for i in range(n - 1, len(series))]


def info_held_rate(events, client_iperf, held_mbit):
    """The held load must not catch up after a fault: largest 30 s mean of the sender's 1 s intervals, overall and
    in the 30 s after each outage, against HELD_CAP_TOL x its rate (the 1 s maximum is shown too)."""
    if not client_iperf:
        return "no iperf interval log"
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), float("inf"))
    held = [(t, v) for t, v in client_iperf if t <= end]
    if len(held) < HELD_ROLL_S:
        return "too few intervals"
    smooth = roll(held, HELD_ROLL_S)
    limit = HELD_CAP_TOL * held_mbit
    post = []
    for _s, e, _d in pair_events(events, "outage_start", "outage_end") + pair_events(events, "both_start", "both_end"):
        post.append(max([v for t, v in smooth if e <= t <= e + 30] or [0.0]))
    over = [v for _, v in smooth if v > limit]
    return (f"{held_mbit:g} Mbit/s held, limit {limit:.1f} on {HELD_ROLL_S} s means; max {max(v for _, v in smooth):.1f}, "
            f"after faults {', '.join(f'{p:.1f}' for p in post) or 'none'}; max 1 s interval {max(v for _, v in held):.1f}; "
            + (f"{len(over)} windows over the limit" if over else "none over the limit"))


def info_p0_outage_goodput(events, server_iperf):
    """What the surviving path carries: receiver goodput per 1 s interval while path 0 is dark."""
    rows = []
    for s, e, d in pair_events(events, "outage_start", "outage_end"):
        if d.get("path") != "0":
            continue
        v = [x for t, x in server_iperf if s + OUTAGE_SKIP_S <= t <= e]
        rows.append(f"{statistics.mean(v):.1f} mean, {min(v):.1f}-{max(v):.1f} range Mbit/s over {len(v)} s" if v else "no samples")
    return ("path-0 outage, receiver goodput (first " + f"{OUTAGE_SKIP_S:.0f} s skipped): " + "; ".join(rows)) if rows else "no path-0 outage"


def info_pressure(path):
    if not path.exists():
        return "no pressure.tsv"
    some = []
    for line in path.read_text().splitlines():
        m = re.search(r"avg10=([\d.]+)", line)
        if m:
            some.append(float(m.group(1)))
    if not some:
        return "/proc/pressure/cpu unavailable"
    return f"cpu some avg10: mean {statistics.mean(some):.1f} %, p95 {pct(some, 0.95):.1f} %, max {max(some):.1f} % ({len(some)} samples)"


def check_alive(events, samples, logs):
    bad = []
    panics = [name for name, text in logs.items() if PANIC.search(text)]
    if panics:
        bad.append("panic in " + ", ".join(panics))
    run_end = [d for _, k, d in events if k == "run_end"]
    if not run_end:
        bad.append("no run_end event (harness did not finish)")
    else:
        e = kv(run_end[-1])
        if e.get("server_alive") != "1":
            bad.append("server not alive at the end")
        if e.get("client_alive") != "1":
            bad.append("client not alive at the end")
    start = next((ts for ts, k, _ in events if k == "run_start"), 0.0)
    kills = [ts for ts, k, _ in events if k == "client_kill"]
    restarts = [ts for ts, k, _ in events if k == "client_restart"]
    planned = list(zip(kills, restarts))
    for role in ("server", "client"):
        for ts, _pid, rss, *_ in samples.get(role, []):
            if rss is None and ts >= start:
                if role == "client" and any(k - 1 <= ts <= r + 2 for k, r in planned):
                    continue
                bad.append(f"{role} dead at +{ts - start:.0f} s")
                break
    return ("FAIL", "; ".join(bad)) if bad else ("PASS", "no panic, both processes alive at the end")


def check_pids(events):
    """Every tracked pid must be the engine binary's process (comm = its name) (soak-fix3: a wrapper subshell was sampled instead)."""
    seen = {"server": 0, "client": 0}
    bad = []
    for _, k, d in events:
        if k != "pid_check":
            continue
        e = kv(d)
        seen[e.get("role", "?")] = seen.get(e.get("role", "?"), 0) + 1
        if not e.get("want") or e.get("comm") != e.get("want"):
            bad.append(f"{e.get('role', '?')} pid {e.get('pid', '?')} is '{e.get('comm', '?')}', not the engine binary '{e.get('want', '?')}'")
    for role in ("server", "client"):
        if not seen.get(role):
            bad.append(f"no pid_check for the {role}")
    return ("FAIL", "; ".join(bad)) if bad else ("PASS", f"tracked pids are the engine binary ({seen['server']} server, {seen['client']} client)")


def check_single(events, replies, end):
    rows = []
    for s, e, d in pair_events(events, "outage_start", "outage_end"):
        rows.append((d.get("path", "?"), s, max_gap_row(replies, s, e, end)))
    if not rows:
        return "FAIL", "no single-path outage recorded"
    bad = [r for r in rows if r[2] > MAX_SINGLE_GAP_S]
    txt = "; ".join(f"path {p} max gap {g:.1f} s" for p, _s, g in rows)
    return ("FAIL" if bad else "PASS"), f"{len(rows)} outages, limit {MAX_SINGLE_GAP_S:.0f} s: {txt}"


def max_gap_row(replies, s, e, end):
    return gaps_over(replies, s, e + SINGLE_WINDOW_AFTER_S, end)


def check_recovery(events, replies, start_kind, end_kind, limit, what):
    rows = pair_events(events, start_kind, end_kind)
    if not rows:
        return "FAIL", f"no {what} recorded"
    res = [first_after(replies, e) for _s, e, _d in rows]
    bad = [r for r in res if r is None or r > limit]
    txt = ", ".join("none" if r is None else f"{r:.1f} s" for r in res)
    return ("FAIL" if bad else "PASS"), f"limit {limit:.0f} s after the restore: {txt}"


def check_restart(events, replies):
    kills = [ts for ts, k, _ in events if k == "client_kill"]
    restarts = [ts for ts, k, _ in events if k == "client_restart"]
    if not kills or not restarts:
        return "FAIL", "no client kill and restart recorded"
    res = [first_after(replies, r) for r in restarts]
    bad = [r for r in res if r is None or r > RESTART_RECOVER_S]
    txt = ", ".join("none" if r is None else f"{r:.1f} s" for r in res)
    return ("FAIL" if bad else "PASS"), f"limit {RESTART_RECOVER_S:.0f} s after the restart: {txt}"


KILL_WIN_BEFORE_S = 2.0   # planned client kill: from kill - 2 s to restart + 5 s
KILL_WIN_AFTER_S = 5.0


def p99(values):
    s = sorted(values)
    return s[max(0, math.ceil(0.99 * len(s)) - 1)] if s else None


def split_flows(flows, events):
    """-> (flows in the run, scored flows, flows started in the planned client-kill window).
    Flows that start in the planned client-kill window are reported apart, not scored: the client is
    down by design and a 1 MB fetch cannot complete through it."""
    start = next((ts for ts, k, _ in events if k == "run_start"), 0.0)
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), float("inf"))
    rows = [f for f in flows if start <= f[0] <= end]
    kills = [t for t, k, _ in events if k == "client_kill"]
    restarts = [t for t, k, _ in events if k == "client_restart"]
    kwin = [(k - KILL_WIN_BEFORE_S, r + KILL_WIN_AFTER_S) for k, r in zip(kills, restarts)]
    inwin = [f for f in rows if any(a <= f[0] <= b for a, b in kwin)]
    return rows, [f for f in rows if f not in inwin], inwin


def check_flows(flows, events, min_flows=MIN_FLOWS_FOR_RATE):
    in_run, rows, inwin = split_flows(flows, events)
    if not in_run:
        return "FAIL", "no short flows recorded"
    sep = ""
    if inwin:
        iok = [f for f in inwin if f[1] == 0 and f[2] == 200 and f[3] == FLOW_BYTES]
        sep = f"; excluded, started in the client-kill window: {len(iok)}/{len(inwin)} complete"
    if not rows:
        return "FAIL", "no short flows outside the client-kill window" + sep
    ok = [f for f in rows if f[1] == 0 and f[2] == 200 and f[3] == FLOW_BYTES]
    rate = len(ok) / len(rows)
    times = [f[4] for f in ok]
    txt = (f"{len(ok)}/{len(rows)} complete ({rate * 100:.1f} %), time p50 "
           f"{statistics.median(times) if times else float('nan'):.2f} s, p99 "
           f"{p99(times) if times else float('nan'):.2f} s, max {max(times) if times else float('nan'):.2f} s") + sep
    if len(rows) < min_flows:
        return "INFO", txt + f" (fewer than {min_flows} flows: the {MIN_FLOW_RATE * 100:.0f} % rate is not scored)"
    return ("PASS" if rate >= MIN_FLOW_RATE else "FAIL"), txt


# ---- the hint witness, the TCP cost and the content row ---------------------------------------
def config_values(text, rx):
    """Distinct values of a regex group over the lines of a log, in order of first appearance."""
    out = []
    for line in text.splitlines():
        m = rx.search(line)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def check_hint(logs, meta):
    """The engine's own resolved configuration must carry the leg's hint at both ends (every start, the restarted client
    too): the flag reached the engine. A run that predates legs has no `hint` in meta: reported, not a clause."""
    want = meta.get("hint")
    if want is None:
        return "INFO", "not recorded (the run predates legs)"
    bad, seen = [], []
    for role in ("server", "client"):
        got = config_values(logs.get(role, ""), HINT_LINE)
        seen.append(f"{role} {'/'.join(got) or 'none'}")
        if not got:
            bad.append(f"no 'resolved configuration' line with protocol_hint in {role}.log")
        elif any(g.lower() != want.lower() for g in got):
            bad.append(f"{role} resolved protocol_hint {'/'.join(got)}, the leg is {want}")
    return ("FAIL", "; ".join(bad)) if bad else ("PASS", f"leg {want}; resolved protocol_hint: " + ", ".join(seen))


def info_witnesses(logs):
    """Version-aware witnesses: what this binary prints, as printed. A field or line the binary does not have is said to be
    absent; nothing is mapped from another version's name."""
    out = []
    for role in ("server", "client"):
        text = logs.get(role, "")
        rel = config_values(text, RELIABLE_LINE)
        dp = []
        for line in text.splitlines():
            m = DPRICE_LINE.search(line)
            if m and (m.group(1), m.group(2)) not in dp:
                dp.append((m.group(1), m.group(2)))
        out.append(f"{role}: window_reliable " + (("= " + "/".join(rel)) if rel else "absent from the resolved config")
                   + "; [DPRICE] " + (", ".join(f"lambda={a} mu={b}" for a, b in dp) if dp else "no line (this binary does not print it)"))
    return "; ".join(out)


def tcp_cost(events, flows, server_iperf, held_mbit):
    """The TCP the leg carries: short-flow completion and time, and what the held load delivers outside the fault windows
    (receiver intervals). -> dict, or None without flows."""
    in_run, rows, _inwin = split_flows(flows, events)
    if not rows:
        return None
    ok = [f for f in rows if f[1] == 0 and f[2] == 200 and f[3] == FLOW_BYTES]
    times = [f[4] for f in ok]
    start = next((ts for ts, k, _ in events if k == "run_start"), 0.0)
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), float("inf"))
    win = fault_windows(events)
    gp = [v for t, v in server_iperf if start + HELD_SKIP_S <= t <= end and not any(a <= t <= b for a, b in win)]
    return {"flows": len(rows), "ok": len(ok), "rate": len(ok) / len(rows),
            "t_p50": statistics.median(times) if times else float("nan"), "t_p99": p99(times) if times else float("nan"),
            "t_max": max(times) if times else float("nan"),
            "gp_mean": statistics.mean(gp) if gp else float("nan"), "gp_share": statistics.mean(gp) / held_mbit if gp else float("nan"),
            "gp_n": len(gp)}


def tcp_cost_text(c):
    if not c:
        return "no short flows"
    return (f"short flows {c['ok']}/{c['flows']} complete ({c['rate'] * 100:.1f} %), time p50 {c['t_p50']:.2f} s, p99 {c['t_p99']:.2f} s, "
            f"max {c['t_max']:.2f} s; held load received outside fault windows {c['gp_mean']:.1f} Mbit/s "
            f"({c['gp_share'] * 100:.0f} % of its rate, {c['gp_n']} s)")


def content_stats(d, events, meta):
    """The content row of a leg from its segments (content-<k>-{sent,recv}.txt): delivered share sigma (distinct received /
    accepted by the socket), reorder (arrived after a higher seq), one-way delay percentiles (CLOCK_MONOTONIC, exact), all
    packets and the ones sent outside the fault windows. -> dict, None when the run asked for none."""
    pps = int(meta.get("content_pps", "0") or 0)
    if pps <= 0:
        return None
    off = int(meta.get("mono_offset_ns", "0"))
    win = fault_windows(events)
    quiet = lambda t: not any(a <= t <= b for a, b in win)  # noqa: E731
    tot = {"segs": 0, "sched": 0, "sent": 0, "refused": 0, "got": 0, "dups": 0, "reorder": 0, "neg": 0, "secs": 0.0,
           "q_sched": 0, "q_got": 0}
    delay, qdelay = [], []
    for sp in sorted(pathlib.Path(d).glob("content-*-sent.txt")):
        rp = sp.with_name(sp.name.replace("-sent.txt", "-recv.txt"))
        if not rp.exists() or not sp.read_text().strip():
            continue
        sent = cs.parse_sent(sp.read_text().splitlines()[0])
        first, dups = cs.first_arrivals(cs.parse_recv(rp.read_text().splitlines()))
        tot["segs"] += 1
        tot["sched"] += sent["n"]
        tot["sent"] += sent.get("sent_ok", sent["n"])
        tot["refused"] += sent["n"] - sent.get("sent_ok", sent["n"])
        tot["got"] += len(first)
        tot["dups"] += dups
        tot["reorder"] += cs.reorder_count(first)
        tot["secs"] += sent["n"] / sent["pps"]
        for i in range(sent["n"]):
            if quiet((sent["start_ns"] + i * cs.NS // sent["pps"] + off) / 1e9):
                tot["q_sched"] += 1
        for _seq, a, t in first:
            x = (a - t) / 1e6
            if x < 0:
                tot["neg"] += 1
                continue
            delay.append(x)
            if quiet((t + off) / 1e9):
                qdelay.append(x)
                tot["q_got"] += 1
    tot["delay"], tot["qdelay"] = delay, qdelay
    tot["failed_segs"] = sum(1 for _, k, _ in events if k == "content_seg_failed")
    return tot


def content_text(c):
    if c is None:
        return "no content row requested"
    if not c["segs"]:
        return "none of the content segments produced data"

    def dist(v):
        return (f"p50 {cs.pct(v, 0.5):.0f} ms, p95 {cs.pct(v, 0.95):.0f} ms, p99 {cs.pct(v, 0.99):.0f} ms, max {max(v):.0f} ms, "
                f"mean {statistics.mean(v):.0f} ms") if v else "no delivered packets"
    sig = c["got"] / c["sent"] if c["sent"] else float("nan")
    qsig = c["q_got"] / c["q_sched"] if c["q_sched"] else float("nan")
    return (f"{c['segs']} segments, {c['secs'] / 3600:.2f} h sent; delivered share {sig * 100:.2f} % ({c['got']}/{c['sent']} accepted, "
            f"{c['refused']} refused, {c['dups']} duplicates), reorder {c['reorder']} ({c['reorder'] / max(c['got'], 1) * 100:.3f} %); "
            f"one-way delay, all: {dist(c['delay'])}; outside fault windows: share {qsig * 100:.2f} %, {dist(c['qdelay'])}"
            + (f"; {c['failed_segs']} segment(s) failed to start" if c["failed_segs"] else "")
            + (f"; {c['neg']} negative delays dropped" if c["neg"] else ""))


def incarnations(rows):
    out, cur, pid = [], [], None
    for r in rows:
        if r[2] is None:
            continue
        if r[1] != pid:
            if cur:
                out.append(cur)
            cur, pid = [], r[1]
        cur.append(r)
    if cur:
        out.append(cur)
    return out


def med_at(rows, idx, first):
    seg = rows[:AVG_N] if first else rows[-AVG_N:]
    return statistics.median(r[idx] for r in seg)


# Fault kinds of a leg's schedule: (start event, end event, recovery window after the end).
FAULT_KINDS = (("outage_start", "outage_end", SINGLE_WINDOW_AFTER_S),
               ("both_start", "both_end", BOTH_RECOVER_S),
               ("client_kill", "client_restart", RESTART_RECOVER_S))


def fault_cycle(events):
    """-> (t_base, last_start). t_base: the first moment every fault kind in this schedule has occurred once and
    recovered (its first end + its recovery window, the latest over the kinds present); None when no fault ran.
    last_start: the start of the schedule's last fault (None when none ran)."""
    firsts, starts = [], []
    for k0, k1, win in FAULT_KINDS:
        ends = [t for t, k, _ in events if k == k1]
        if ends:
            firsts.append(min(ends) + win)
        starts += [t for t, k, _ in events if k == k0]
    starts.sort()
    return (max(firsts) if firsts else None), (starts[-1] if starts else None)


def check_growth(samples, baseline_s, events=()):
    """RSS growth is judged from the first complete fault cycle to the end of the leg: RSS steps up at the first
    fault of each kind (buffers grown) and is flat between faults, so a baseline before that cycle counts the
    fault high-water mark as growth. "Not measurable", not PASS, when growth cannot be read: (a) fewer than
    2 * AVG_N samples after the baseline, so the baseline median (first AVG_N samples) and the end median (last
    AVG_N) would share samples; (b) no fault starts after the baseline, so the span cannot show whether a fault
    leaves RSS higher, which is what the clause is for. Both follow from the clause's purpose and AVG_N; neither is a
    tuned number. AVG_N (1 min of the sampler's 10 s samples) and the 20 % limit are existing, recorded debt. The 20 % limit is the existing criterion; its provenance is recorded debt, not new.
    The old rule (baseline at min(baseline_s, 25 % of the process life)) is printed beside it, not gated."""
    bad, notes, scored, unmeasured = [], [], {}, {}
    t_base, last_start = fault_cycle(events)
    for role in ("server", "client"):
        scored[role] = 0
        for n, inc in enumerate(incarnations(samples.get(role, [])), 1):
            life = inc[-1][0] - inc[0][0]
            tag = f"{role}#{n}"
            if life < MIN_INCARNATION_S:
                notes.append(f"{tag} skipped (lived {life:.0f} s)")
                continue
            old = [r for r in inc if r[0] >= inc[0][0] + min(baseline_s, 0.25 * life)]
            old_txt = ""
            if len(old) >= 2 * AVG_N:
                o0, o1 = med_at(old, 2, True), med_at(old, 2, False)
                old_txt = f"; old rule (baseline +{min(baseline_s, 0.25 * life):.0f} s) {(o1 - o0) / o0 * 100 if o0 else 0.0:+.1f} %, not gated"
            t0 = inc[0][0] if t_base is None else max(t_base, inc[0][0])
            base = [r for r in inc if r[0] >= t0]
            if len(base) < 2 * AVG_N or last_start is None or last_start <= t0:
                notes.append(f"{tag} not measurable (fewer than {2 * AVG_N} samples, or no fault starts, after the first complete fault cycle){old_txt}")
                continue
            scored[role] += 1
            r0, r1 = med_at(base, 2, True), med_at(base, 2, False)
            f0, f1 = med_at(base, 4, True), med_at(base, 4, False)
            growth = (r1 - r0) / r0 if r0 else 0.0
            slack = max(FD_SLACK[0], FD_SLACK[1] * f0)
            notes.append(f"{tag} rss {r0 / 1024:.1f}->{r1 / 1024:.1f} MiB ({growth * 100:+.1f} %), fds {f0:.0f}->{f1:.0f}, baseline +{t0 - inc[0][0]:.0f} s (first complete fault cycle){old_txt}")
            if growth > MAX_RSS_GROWTH:
                bad.append(f"{tag} rss growth {growth * 100:.1f} %")
            if f1 - f0 > slack:
                bad.append(f"{tag} fds {f0:.0f}->{f1:.0f}")
    unmeasured = [r for r, c in scored.items() if not c]
    if bad:
        return "FAIL", "; ".join(bad + notes)
    if unmeasured:
        return "N/M", "not measurable: " + ", ".join(unmeasured) + "; " + "; ".join(notes)
    return "PASS", "; ".join(notes)


def check_restore(before, after):
    if not before or not after:
        return "FAIL", "state snapshot missing"
    bad = [k for k in before if before[k] != after.get(k)]
    return ("FAIL", "differs after exit: " + ", ".join(bad)) if bad else ("PASS", "routes and resolv.conf equal before and after")


def cpu_summary(samples):
    out = []
    for role in ("server", "client"):
        v = [r[3] for r in samples.get(role, []) if r[3] is not None]
        rss = [r[2] for r in samples.get(role, []) if r[2] is not None]
        if v:
            out.append(f"{role}: cpu mean {statistics.mean(v):.1f} % max {max(v):.1f} %, rss max {max(rss) / 1024:.1f} MiB")
    return "; ".join(out) or "no samples"


def error_lines(logs):
    found = {}
    for name, text in logs.items():
        for line in text.splitlines():
            line = ANSI.sub("", line)
            if re.search(r"\bERROR\b", line):
                key = (name, re.sub(r"\d+(\.\d+)?", "N", line)[:160])
                found[key] = found.get(key, 0) + 1
    return found


def score(d, json_out=False, stats=None, title=""):
    """Score one leg (or a legacy single run). `stats`, when given, is filled for the side-by-side leg rows."""
    d = pathlib.Path(d)
    if not (d / "events.tsv").exists():
        print(f"score: {d}/events.tsv missing", file=sys.stderr)
        return 2
    events = read_events(d / "events.tsv")
    meta = read_meta(d / "meta.txt")
    replies = read_ping(d / "ping.log")
    samples = read_samples(d / "samples.tsv")
    logs = {n: ANSI.sub("", (d / f"{n}.log").read_text(errors="replace"))
            for n in ("server", "client") if (d / f"{n}.log").exists()}
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), replies[-1] if replies else 0.0)
    baseline_s = float(meta.get("baseline_s", 3600))
    # the saturating row runs after run_end: its memory and fds are not the steady state
    samples_main = {r: [x for x in v if x[0] <= end] for r, v in samples.items()}
    rtt = read_ping_rtt(d / "ping.log")
    client_iperf, server_iperf = read_iperf(d / "iperf.log"), read_iperf(d / "iperf-server.log")
    hint = meta.get("hint", "auto")  # a run that predates legs was an Auto soak
    flows = read_flows(d / "flows.tsv")
    cost = tcp_cost(events, flows, server_iperf, float(meta.get("bulk_mbit", 18)))
    content = content_stats(d, events, meta)
    if stats is not None:
        stats.update(hint=hint, cost=cost, content=content)
    flows_row = ("short flows", check_flows(flows, events))
    if hint in TCP_COST_HINTS:  # same numbers, reported as the cost of TCP in this leg, not a clause
        flows_row = ("short flows: the TCP cost in this leg (not a clause)", ("INFO", flows_row[1][1]))
    rows = [
        ("protocol hint reached the engine", check_hint(logs, meta)),
        ("sampled pids are the engine process", check_pids(events)),
        ("no crash or panic, both alive at end", check_alive(events, samples, logs)),
        ("single-path outage: ping gap", check_single(events, replies, end)),
        ("both-paths outage: carries again", check_recovery(events, replies, "both_start", "both_end", BOTH_RECOVER_S, "both-paths outage")),
        ("client restart: carries again", check_restart(events, replies)),
        flows_row,
        ("RSS growth and fd stability", check_growth(samples_main, baseline_s, events)),
        ("routes and resolv.conf restored", check_restore(read_state(d / "state-before.txt"), read_state(d / "state-after.txt"))),
    ]
    if content is not None:  # asked for, so a row with no data is a harness defect
        rows.append(("content row produced data", ("PASS", "") if content["segs"] else ("FAIL", content_text(content))))
    info = [("TCP cost", ("INFO", tcp_cost_text(cost))),
            ("content row: delivered share, reorder, delay", ("INFO", content_text(content))),
            ("binary witnesses (as printed)", ("INFO", info_witnesses(logs))),
            ("binary", ("INFO", meta.get("bin_version", "not recorded"))),
            ("resources", ("INFO", cpu_summary(samples))),
            ("cpu pressure (host, 10 s)", ("INFO", info_pressure(d / "pressure.tsv"))),
            ("ping under the held load", ("INFO", info_held_ping(events, rtt))),
            ("ping under saturation", ("INFO", info_sat_ping(events, rtt))),
            ("held load stays at its rate", ("INFO", info_held_rate(events, client_iperf, float(meta.get("bulk_mbit", 18))))),
            ("path-0 outage: carried goodput", ("INFO", info_p0_outage_goodput(events, server_iperf))),
            ("cpu pinning", ("INFO", meta.get("cpus", "not recorded")))]
    sd = [d_ for _, k, d_ in events if k == "startdown_result"]
    info.append(("one path down at client start", ("INFO", sd[-1] if sd else "not recorded")))
    stale = [d_ for _, k, d_ in events if k == "resolv_stale_after_kill"]
    info.append(("resolv.conf after the SIGKILL", ("INFO", stale[0] if stale else "restored or untouched")))
    errs = error_lines(logs)
    top = sorted(errs.items(), key=lambda kv_: -kv_[1])[:5]
    info.append(("ERROR log lines", ("INFO", f"{sum(errs.values())} lines, {len(errs)} distinct" + "".join(f"\n      {n}x [{f}] {m}" for (f, m), n in top))))
    diag = sum(1 for n in ("server", "client") for ln in logs.get(n, "").splitlines() if "[DIAG]" in ln or "[RJ]" in ln)
    info.append(("[DIAG]/[RJ] lines", ("INFO", str(diag))))
    failed = [n for n, (s, _) in rows if s == "FAIL"]
    print(f"{title}soak score: {meta.get('mode', '?')} run, {meta.get('duration_s', '?')} s, hint {hint}, bin {meta.get('bin_sha256', '?')[:12]}")
    for name, (s, t) in rows + info:
        print(f"  {s:<5} {name}: {t}")
    print(f"{title}RESULT: " + ("FAIL (" + "; ".join(failed) + ")" if failed else "PASS"))
    if json_out:
        (d / "score.json").write_text(json.dumps({"result": "FAIL" if failed else "PASS", "failed": failed,
                                                  "rows": {n: {"status": s, "text": t} for n, (s, t) in rows + info}}, indent=1))
    return 1 if failed else 0


def ratio(a, b):
    return f"{b / a:.2f}x" if a and a == a and b == b else "n/a"


def legs_side_by_side(stats):
    """INFO lines comparing the legs: the TCP cost and the content row of each, and the ratio to the first leg."""
    out = []
    for name, st in stats.items():
        c, ct = st["cost"], st["content"]
        out.append(f"{name}: " + tcp_cost_text(c))
        if ct and ct["segs"]:
            out.append(f"{name}: content share {ct['got'] / max(ct['sent'], 1) * 100:.2f} %, reorder {ct['reorder']}, "
                       f"delay p50 {cs.pct(ct['delay'], 0.5):.0f} ms, p95 {cs.pct(ct['delay'], 0.95):.0f} ms")
    names = list(stats)
    if len(names) >= 2:
        a, b = stats[names[0]]["cost"], stats[names[1]]["cost"]
        if a and b:
            out.append(f"{names[1]} against {names[0]}: flow time p50 {ratio(a['t_p50'], b['t_p50'])}, p99 {ratio(a['t_p99'], b['t_p99'])}, "
                       f"completion {a['rate'] * 100:.1f} % -> {b['rate'] * 100:.1f} %, held-load goodput {ratio(a['gp_mean'], b['gp_mean'])}")
    return out


def score_legs(d, json_out=False):
    """A --legs run: every subdirectory with events.tsv is a leg. A leg named in legs.log that has none failed to run."""
    d = pathlib.Path(d)
    legs = sorted((p for p in d.iterdir() if (p / "events.tsv").exists()), key=lambda p: (p.name != "auto", p.name))
    asked = re.findall(r"^=== leg (\w+) \d+$", (d / "legs.log").read_text(errors="replace"), re.M) if (d / "legs.log").exists() else []
    missing = [a for a in asked if not (d / a / "events.tsv").exists()]
    if not legs:
        print(f"score: no leg with events.tsv under {d}", file=sys.stderr)
        return 2
    rcs, stats = {}, {}
    for p in legs:
        stats[p.name] = {}
        rcs[p.name] = score(p, json_out, stats[p.name], title=f"[{p.name}] ")
    print("legs side by side (INFO):")
    for line in legs_side_by_side(stats):
        print("  " + line)
    bad = [n for n, rc in rcs.items() if rc] + [f"{m}: leg did not run" for m in missing]
    print("OVERALL: " + ("FAIL (" + "; ".join(bad) + ")" if bad else "PASS"))
    return 1 if bad else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    fn = score if (pathlib.Path(args[0]) / "events.tsv").exists() or not pathlib.Path(args[0]).is_dir() else score_legs
    sys.exit(fn(args[0], json_out="--json" in sys.argv))
