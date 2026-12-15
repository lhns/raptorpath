#!/usr/bin/env python3
"""Score a soak run (tools/soak/soak.sh). Usage: score.py RUN_DIR [--json]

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
PING = re.compile(r"^\[(\d+\.\d+)\].*icmp_seq=(\d+)")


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


def p99(values):
    s = sorted(values)
    return s[max(0, math.ceil(0.99 * len(s)) - 1)] if s else None


def check_flows(flows, events, min_flows=MIN_FLOWS_FOR_RATE):
    start = next((ts for ts, k, _ in events if k == "run_start"), 0.0)
    end = next((ts for ts, k, _ in reversed(events) if k == "run_end"), float("inf"))
    rows = [f for f in flows if start <= f[0] <= end]
    if not rows:
        return "FAIL", "no short flows recorded"
    ok = [f for f in rows if f[1] == 0 and f[2] == 200 and f[3] == FLOW_BYTES]
    rate = len(ok) / len(rows)
    times = [f[4] for f in ok]
    txt = (f"{len(ok)}/{len(rows)} complete ({rate * 100:.1f} %), time p50 "
           f"{statistics.median(times) if times else float('nan'):.2f} s, p99 "
           f"{p99(times) if times else float('nan'):.2f} s, max {max(times) if times else float('nan'):.2f} s")
    if len(rows) < min_flows:
        return "INFO", txt + f" (fewer than {min_flows} flows: the {MIN_FLOW_RATE * 100:.0f} % rate is not scored)"
    return ("PASS" if rate >= MIN_FLOW_RATE else "FAIL"), txt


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


def check_growth(samples, baseline_s):
    bad, notes, scored = [], [], 0
    for role in ("server", "client"):
        for n, inc in enumerate(incarnations(samples.get(role, [])), 1):
            life = inc[-1][0] - inc[0][0]
            tag = f"{role}#{n}"
            if life < MIN_INCARNATION_S:
                notes.append(f"{tag} skipped (lived {life:.0f} s)")
                continue
            off = min(baseline_s, 0.25 * life)
            base = [r for r in inc if r[0] >= inc[0][0] + off]
            if len(base) < 2 * AVG_N:
                notes.append(f"{tag} skipped (too few samples after the baseline)")
                continue
            scored += 1
            r0, r1 = med_at(base, 2, True), med_at(base, 2, False)
            f0, f1 = med_at(base, 4, True), med_at(base, 4, False)
            growth = (r1 - r0) / r0 if r0 else 0.0
            slack = max(FD_SLACK[0], FD_SLACK[1] * f0)
            notes.append(f"{tag} rss {r0 / 1024:.1f}->{r1 / 1024:.1f} MiB ({growth * 100:+.1f} %), fds {f0:.0f}->{f1:.0f}, baseline +{off:.0f} s")
            if growth > MAX_RSS_GROWTH:
                bad.append(f"{tag} rss growth {growth * 100:.1f} %")
            if f1 - f0 > slack:
                bad.append(f"{tag} fds {f0:.0f}->{f1:.0f}")
    if not scored:
        bad.append("no process lived long enough to score")
    return ("FAIL" if bad else "PASS"), "; ".join(bad + notes)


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


def score(d, json_out=False):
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
    rows = [
        ("no crash or panic, both alive at end", check_alive(events, samples, logs)),
        ("single-path outage: ping gap", check_single(events, replies, end)),
        ("both-paths outage: carries again", check_recovery(events, replies, "both_start", "both_end", BOTH_RECOVER_S, "both-paths outage")),
        ("client restart: carries again", check_restart(events, replies)),
        ("short flows", check_flows(read_flows(d / "flows.tsv"), events)),
        ("RSS growth and fd stability", check_growth(samples, baseline_s)),
        ("routes and resolv.conf restored", check_restore(read_state(d / "state-before.txt"), read_state(d / "state-after.txt"))),
    ]
    info = [("resources", ("INFO", cpu_summary(samples)))]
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
    print(f"soak score: {meta.get('mode', '?')} run, {meta.get('duration_s', '?')} s, bin {meta.get('bin_sha256', '?')[:12]}")
    for name, (s, t) in rows + info:
        print(f"  {s:<5} {name}: {t}")
    print("RESULT: " + ("FAIL (" + "; ".join(failed) + ")" if failed else "PASS"))
    if json_out:
        (d / "score.json").write_text(json.dumps({"result": "FAIL" if failed else "PASS", "failed": failed,
                                                  "rows": {n: {"status": s, "text": t} for n, (s, t) in rows + info}}, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(score(args[0], json_out="--json" in sys.argv))
