#!/usr/bin/env python3
"""Parser and scorer for THE V-P2a BATTERY (docs/status.md, "12. Threading
P2a — pre-registration"): the logic-actor binary (P2A) against `main`
e655484 (MAIN), one session, interleaved. Derived from threadp1_parse.py.

    threadp2a_parse.py row   <cell> <arm> <seed> <rep> <rc> <wall_s> <drv_out> <cli_log> <srv_log> [cotenant] [bin_sha]
    threadp2a_parse.py check <ledger>
    threadp2a_parse.py smoke <ledger>
    threadp2a_parse.py cost  <ledger>
    threadp2a_parse.py score <ledger> [<ackd ledger>]

`row` reuses `stage3_parse.make_row` (statuses, goodput/completion/CPU,
`[TRUTH]`, `plc`, `busy`, the two-sided `[PIPE]`/`[GATES]`/RLC/cadence/
`RWM_POOL_ANCHOR=0` witnesses) and adds:

  emit     `[GATES] RWM_EMIT_BATCH=1` on both endpoints and the "emission
           batching ACTIVE" echo on the client (shipped default, both arms);
  topo     the P2a execution witness, two-sided: the `[TOPO] logic actor`
           echo on BOTH endpoints of every P2A row and on NEITHER endpoint of
           a MAIN row; `[GATES] RWM_RTOBS=1` on both P2A endpoints (MAIN has
           no such gate: its instrument is always on);
  thr/lag  the `[THR]`/`[LAG]` window of the measured object on both ends
           (client `run=1`, server `obj=1`; both arms) — `l1common.thr_columns`;
  wake     the client's last `[DIAG]` `wake[..]` token (both arms: P1 is in
           main);
  rtp      per leg, the RTprop floor (min non-zero `rtp_us` over the
           client's `[DIAG]`);
  ctld     acks per data datagram: the server's last `[CTLD]` line,
           Σ tx / Σ rx over paths (control datagram frames sent per data
           datagram frame received; reported);
  ackdiag  (ackd block only) per path the client's last `[ACKDIAG]`
           `gap_us[p50 p90 p99 n]` — the WindowAck inter-arrival (reported).

Scoring constants are below, one definition each, restated in the
pre-registration.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import stage3_parse as sp  # noqa: E402
from threadp1_parse import rtp_floor, wake_of  # noqa: E402

# ── THE DESIGN ───────────────────────────────────────────────────────────
ARMS = {
    "MAIN": ("window", "Rlc", "bulk", "ACTIVE"),
    "P2A": ("window", "Rlc", "bulk", "ACTIVE"),
}
sp.ARM_SPEC.update(ARMS)
ARM_BIN = {"MAIN": "main", "P2A": "p2a"}
CELLS = ["c1s-400", "c1d-400", "c2-100", "c8-100"]
SEEDS = ["42", "7"]
EMB_ECHO = "emission batching ACTIVE"
TOPO_ECHO = "[TOPO] logic actor"

# §5's committed relative MDE (status.md §5 (a)): cell -> {gp, cpu}. `cpu` is
# the CPUCLI MDE; applied to CPUSRV as a declared transfer (§5 measured no
# server-CPU MDE), exactly as V-P1 (§11).
S3_REL = {
    "c1s-400": {"gp": 0.049, "cpu": 0.024},
    "c1d-400": {"gp": 0.056, "cpu": 0.065},
    "c2-100": {"gp": 0.014, "cpu": 0.063},
    "c8-100": {"gp": 0.040, "cpu": 0.116},
}
# RTprop floor and [LAG] p99: no committed MDE exists for either; both use
# V-P1's RTprop rule, max(5 %, MAIN's half-range / MAIN's median).
REL_FLOOR = 0.05
DNF_THRESHOLD = 0.20      # §5
MIN_LIVE = 3              # live rows per (cell, arm)
WITNESS_FAIL_LIMIT = 2    # failed rows per (arm, cell) that void the cell
FEED_BAND = 1.3           # P2A's plc/truth within [1/1.3, 1.3] x MAIN's, per leg
ABORT_FIRST_FIVE = sp.ABORT_FIRST_FIVE

_CTLD = re.compile(r"\bp(\d+) tx=(\d+) rx=(\d+)")
_ACKD = re.compile(r"\[ACKDIAG\] p(\d+) .*?gap_us\[p50=(\d+) p90=(\d+) p99=(\d+) n=(\d+)\]")


def ctld_ratio(srv):
    """Σ tx / Σ rx over paths on the server's LAST `[CTLD]` line, or None."""
    for ln in reversed(srv or []):
        if "[CTLD]" not in ln:
            continue
        tx = rx = 0
        for m in _CTLD.finditer(ln):
            tx += int(m.group(2))
            rx += int(m.group(3))
        return (tx / rx) if rx else None
    return None


def ackdiag_gaps(cli):
    """Per path, the client's last `[ACKDIAG]` gap_us quantiles."""
    out = {}
    for ln in cli or []:
        m = _ACKD.search(ln)
        if m:
            out[int(m.group(1))] = {"p50": int(m.group(2)), "p90": int(m.group(3)),
                                    "p99": int(m.group(4)), "n": int(m.group(5))}
    return out


# ── ROW ──────────────────────────────────────────────────────────────────
def make_row(cell, arm, seed, rep, rc, wall_s, drv, cli, srv, cotenant=0, bin_sha=None):
    row = sp.make_row(cell, arm, seed, rep, rc, wall_s, drv, cli, srv, cotenant)
    row["bin_sha"] = bin_sha
    row["bin"] = ARM_BIN[arm]
    row["emb_gate_cli"] = lc.gate(cli, "RWM_EMIT_BATCH")
    row["emb_gate_srv"] = lc.gate(srv, "RWM_EMIT_BATCH")
    row["emb_echo_cli"] = any(EMB_ECHO in ln for ln in cli)
    row["topo_cli"] = any(TOPO_ECHO in ln for ln in cli)
    row["topo_srv"] = any(TOPO_ECHO in ln for ln in srv)
    row["rtobs_gate_cli"] = lc.gate_tok(cli, "RWM_RTOBS")
    row["rtobs_gate_srv"] = lc.gate_tok(srv, "RWM_RTOBS")
    w = wake_of(cli)
    row["wake"] = w
    for i, v in rtp_floor(cli).items():
        row["rtp_floor_p%d" % i] = v
    row.update(lc.thr_columns(cli, "cli", "xfer", "run=1"))
    row.update(lc.thr_columns(srv, "srv", "xfer", "obj=1"))
    tc, ts = lc.thr(cli, "xfer", "run=1"), lc.thr(srv, "xfer", "obj=1")
    row["cli_threads"] = [(x["comm"], x["cores"]) for x in ((tc or {}).get("threads") or [])]
    row["srv_threads"] = [(x["comm"], x["cores"]) for x in ((ts or {}).get("threads") or [])]
    row["acks_per_dgram"] = ctld_ratio(srv)
    for i, g in ackdiag_gaps(cli).items():
        for k, v in g.items():
            row["ackgap_%s_p%d" % (k, i)] = v
    p = []
    if row["emb_gate_cli"] != 1 or row["emb_gate_srv"] != 1:
        p.append(f"emit-gate={row['emb_gate_cli']}/{row['emb_gate_srv']}")
    if not row["emb_echo_cli"]:
        p.append("emit-echo-missing")
    if w is None:
        p.append("wake-token-missing")
    if arm == "P2A":
        if not (row["topo_cli"] and row["topo_srv"]):
            p.append(f"topo-echo-missing={int(row['topo_cli'])}/{int(row['topo_srv'])}")
        if row["rtobs_gate_cli"] != "1" or row["rtobs_gate_srv"] != "1":
            p.append(f"rtobs-gate={row['rtobs_gate_cli']}/{row['rtobs_gate_srv']}")
    elif row["topo_cli"] or row["topo_srv"]:
        p.append(f"topo-echo-on-MAIN={int(row['topo_cli'])}/{int(row['topo_srv'])}")
    for side in ("cli", "srv"):
        if not row[f"{side}_n_workers"] or not row[f"{side}_lag_n"]:
            p.append(f"no-thr-lag-{side}")
    row["problems"].extend(p)
    if p and row["status"] == "LIVE":
        row["status"] = "WITNESS-FAIL"
    return row


def bin_check(rows, shas):
    for r in rows:
        want = shas.get(r.get("bin"))
        if want and r.get("bin_sha") and r["bin_sha"] != want and r["status"] == "LIVE":
            r["status"] = "CONTAMINATED"
            r["problems"].append("bin-sha-mismatch")
    return rows


# ── LEDGER ───────────────────────────────────────────────────────────────
_HDR_SHA = re.compile(r"^=== binary (MAIN|P2A) \S+ sha256 ([0-9a-f]{64})")


def rows_of(paths):
    rows, tokens, shas = [], [], {}
    for path in paths:
        for ln in lc.read(path):
            m = _HDR_SHA.match(ln)
            if m:
                shas[m.group(1).lower()] = m.group(2)
            if ln.startswith("TP2ROW "):
                try:
                    rows.append(json.loads(ln[len("TP2ROW "):]))
                except ValueError:
                    tokens.append("MALFORMED-TP2ROW")
            for t in ABORT_FIRST_FIVE:
                if ln.startswith(t):
                    tokens.append(t)
            if ln.startswith("TRUNCATED-AT-REP-BOUNDARY"):
                tokens.append("TRUNCATED-AT-REP-BOUNDARY")
    return bin_check(rows, shas), tokens, shas


fmt = sp.fmt


def sel(live, cell, arm, seed=None):
    return [r for r in live if r["cell"] == cell and r["arm"] == arm
            and (seed is None or r["seed"] == seed)]


def vals(rows, key):
    return [r[key] for r in rows if r["dnf"] is False and r.get(key) is not None]


def per_byte(rows, key):
    out = []
    for r in rows:
        if r["dnf"] is False and r.get(key) is not None:
            b = sp.CELL_SPEC[r["cell"]][3] if len(sp.CELL_SPEC[r["cell"]]) > 3 else None
            out.append(r[key] / (b / 1e9) if b else r[key])
    return out


def reading(xv, rv, rel, higher_is_better):
    """V-P1's median clause with the min-max rule (P2A against MAIN)."""
    if not rv:
        return "VACUOUS", "reference has no value"
    if not xv:
        return "WORSE", "P2A has no value"
    xm, rm = lc.med(xv), lc.med(rv)
    lo, hi = rm * (1 - rel), rm * (1 + rel)
    det = (f"P2A={xm:.4g} [{min(xv):.4g}-{max(xv):.4g}] MAIN={rm:.4g} [{min(rv):.4g}-{max(rv):.4g}] "
           f"({100 * (xm / rm - 1):+.1f}%, rel={rel:.3f})")
    if higher_is_better:
        worse_med, better_med = xm < lo, xm > hi
        disjoint_worse, disjoint_better = max(xv) < min(rv), min(xv) > max(rv)
    else:
        worse_med, better_med = xm > hi, xm < lo
        disjoint_worse, disjoint_better = min(xv) > max(rv), max(xv) < min(rv)
    if worse_med:
        return ("WORSE" if disjoint_worse else "TREND-WORSE"), det
    if better_med:
        return ("BETTER" if disjoint_better else "TREND-BETTER"), det
    return "WITHIN", det


def spread_rel(rv):
    """max(REL_FLOOR, MAIN's half-range / MAIN's median)."""
    if not rv:
        return REL_FLOOR
    m = lc.med(rv)
    return max(REL_FLOOR, 0.5 * (max(rv) - min(rv)) / m if m else 0.0)


def witness_fails(rows, arm, cell):
    return sum(1 for r in rows if r["arm"] == arm and r["cell"] == cell
               and r["status"] in ("CONTAMINATED", "WITNESS-FAIL"))


def blockers(rows, live, cell, aborted):
    why = []
    for a in ARMS:
        nl = len(sel(live, cell, a))
        if nl < MIN_LIVE:
            why.append(f"{a} live={nl}<{MIN_LIVE}")
        wf = witness_fails(rows, a, cell)
        if wf >= WITNESS_FAIL_LIMIT:
            why.append(f"{a} witness-failed={wf}")
    if aborted:
        why.append("abort")
    return why


def cell_verdict(rows, live, cell, aborted, out):
    xs, rs = sel(live, cell, "P2A"), sel(live, cell, "MAIN")
    why = blockers(rows, live, cell, aborted)
    rel = S3_REL[cell]
    clauses = {}
    clauses["goodput"] = reading(vals(xs, "mbps"), vals(rs, "mbps"), rel["gp"], True)
    clauses["cpu_cli/GB"] = reading(per_byte(xs, "cpu_cli"), per_byte(rs, "cpu_cli"), rel["cpu"], False)
    clauses["cpu_srv/GB"] = reading(per_byte(xs, "cpu_srv"), per_byte(rs, "cpu_srv"), rel["cpu"], False)
    for side in ("cli", "srv"):
        k = f"{side}_lag_p99_us"
        rv = vals(rs, k)
        clauses[f"lag_p99_{side}"] = reading(vals(xs, k), rv, spread_rel(rv), False)
    feed_bad, feed_unread = [], []
    for i in range(sp.N_LEGS[cell]):
        k = "rtp_floor_p%d" % i
        rv = vals(rs, k)
        clauses[f"rtp_floor_p{i}"] = reading(vals(xs, k), rv, spread_rel(rv), False)
        fk = "feed_ratio_p%d" % i
        fx, fr = lc.med(vals(xs, fk)), lc.med(vals(rs, fk))
        if fx is None or fr is None:
            feed_unread.append(i)
            out(f"  FEED {cell} p{i} P2A={fmt(fx, 3)} MAIN={fmt(fr, 3)} -> UNREAD")
        else:
            ok = fr / FEED_BAND <= fx <= fr * FEED_BAND
            if not ok:
                feed_bad.append(i)
            out(f"  FEED {cell} p{i} plc/truth P2A={fx:.3f} MAIN={fr:.3f} band=[{fr / FEED_BAND:.3f},"
                f"{fr * FEED_BAND:.3f}] -> {'SAME' if ok else 'FEED-MOVED'}")
    dr = (sum(1 for r in rs if r["dnf"]) / len(rs)) if rs else None
    dx = (sum(1 for r in xs if r["dnf"]) / len(xs)) if xs else None
    dnf_bad = dr is not None and dx is not None and dx - dr > DNF_THRESHOLD
    for k, (rd, det) in clauses.items():
        out(f"  CLAUSE {cell} {k}: {rd} {det}")
    worse = [k for k, (rd, _) in clauses.items() if rd == "WORSE"]
    worse += [f"feed_p{i}" for i in feed_bad] + (["dnf"] if dnf_bad else [])
    better = [k for k, (rd, _) in clauses.items()
              if rd == "BETTER" and k in ("goodput", "cpu_cli/GB", "cpu_srv/GB")]
    if why or feed_unread:
        v = "UNSCOREABLE"
    elif worse:
        v = "WORSE"
    elif better:
        v = "BETTER"
    else:
        v = "SAME"
    trend = [f"{k}:{rd}" for k, (rd, _) in clauses.items() if rd.startswith("TREND")]
    out(f"  CELL {cell} P2A n={len(xs)} MAIN n={len(rs)} dnf MAIN={fmt(dr, 2)} P2A={fmt(dx, 2)} "
        f"worse={'+'.join(worse) or '-'} better={'+'.join(better) or '-'} trend={','.join(trend) or '-'}"
        + (f" UNSCOREABLE({'; '.join(why + [f'feed-unread-p{i}' for i in feed_unread])})"
           if (why or feed_unread) else "")
        + f" => {v}")
    return v


def mmm(v, nd=2):
    m = lc.med(v)
    return "-" if m is None else f"{m:.{nd}f} [{min(v):.{nd}f}-{max(v):.{nd}f}] n={len(v)}"


def reported(live, cell, out):
    """The reported-not-gated columns, per arm."""
    for a in ARMS:
        rs = sel(live, cell, a)
        out(f"  REPORT {cell} {a} acks/dgram={mmm(vals(rs, 'acks_per_dgram'), 3)} "
            f"busy={mmm(vals(rs, 'busy_med'), 1)}")
        for side in ("cli", "srv"):
            out(f"  REPORT {cell} {a} {side} cores={mmm(vals(rs, side + '_cores'), 3)} "
                f"main_thr={mmm(vals(rs, side + '_main_cores'), 3)} "
                f"thr_r1={mmm(vals(rs, side + '_thr_r1'), 3)} thr_r2={mmm(vals(rs, side + '_thr_r2'), 3)} "
                f"thr_r3={mmm(vals(rs, side + '_thr_r3'), 3)} "
                f"parks/s={mmm(vals(rs, side + '_park_per_s'), 0)} "
                f"lag p50/p99/max={mmm(vals(rs, side + '_lag_p50_us'), 0)} / "
                f"{mmm(vals(rs, side + '_lag_p99_us'), 0)} / {mmm(vals(rs, side + '_lag_max_us'), 0)}")
        for r in rs:
            out(f"    THREADS {cell} {a} s{r['seed']} r{r['rep']} cli="
                + ",".join(f"{c}:{x:.3f}" for c, x in sorted(r.get('cli_threads') or [], key=lambda t: -(t[1] or 0))[:4])
                + " srv="
                + ",".join(f"{c}:{x:.3f}" for c, x in sorted(r.get('srv_threads') or [], key=lambda t: -(t[1] or 0))[:4]))


def ackd_report(paths, out):
    rows, _, _ = rows_of(paths)
    live = [r for r in rows if r["status"] == "LIVE"]
    out("ACK-INTERARRIVAL (RWM_ACKDIAG block, reported only; client [ACKDIAG] gap_us per path)")
    for cell in CELLS:
        for a in ARMS:
            for i in range(sp.N_LEGS[cell]):
                rs = sel(live, cell, a)
                out(f"  ACKGAP {cell} {a} p{i} p50={mmm(vals(rs, 'ackgap_p50_p%d' % i), 0)} "
                    f"p90={mmm(vals(rs, 'ackgap_p90_p%d' % i), 0)} p99={mmm(vals(rs, 'ackgap_p99_p%d' % i), 0)} "
                    f"acks={mmm(vals(rs, 'ackgap_n_p%d' % i), 0)}")
    out(f"  ACKD rows={len(rows)} live={len(live)}")


def score(paths, out=print, ackd=None):
    rows, tokens, shas = rows_of(paths)
    live = [r for r in rows if r["status"] == "LIVE"]
    aborted = [t for t in ABORT_FIRST_FIVE if t in tokens]
    out(f"BINARIES main={shas.get('main', '-')} p2a={shas.get('p2a', '-')}")
    out("STATUS-TABLE (every invocation row)")
    for st in ("LIVE", "NO_DATA", "VOID-RC", "VOID-COTENANT", "CONTAMINATED", "WITNESS-FAIL"):
        out(f"  {st:<13} {sum(1 for r in rows if r['status'] == st)}")
    for r in rows:
        if r["status"] != "LIVE":
            out(f"  NONLIVE {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']} {r['status']} "
                f"rc={r['rc']} {' '.join(r['problems'])}")
    out(f"  ABORT-TOKENS {' '.join(aborted) or 'none'}; truncated="
        f"{int('TRUNCATED-AT-REP-BOUNDARY' in tokens)}")
    out("")
    out("PER-REP (rule 4): cell arm seed rep mbps cpu_cli cpu_srv busy rtp_floor feed lag_p99 cli/srv acks/dgram")
    for r in sorted(rows, key=lambda r: (CELLS.index(r["cell"]) if r["cell"] in CELLS else 9,
                                         r["arm"], r["seed"], r["rep"])):
        legs = range(sp.N_LEGS.get(r["cell"], 1))
        out(f"  {r['cell']} {r['arm']} s{r['seed']} r{r['rep']} {r['status']} mbps={fmt(r.get('mbps'), 1)} "
            f"cli={fmt(r.get('cpu_cli'), 2)} srv={fmt(r.get('cpu_srv'), 2)} busy={fmt(r.get('busy_med'), 1)} "
            f"rtp={'/'.join(str(r.get('rtp_floor_p%d' % i, '-')) for i in legs)} "
            f"feed={'/'.join(fmt(r.get('feed_ratio_p%d' % i), 3) for i in legs)} "
            f"lag99={fmt(r.get('cli_lag_p99_us'), 0)}/{fmt(r.get('srv_lag_p99_us'), 0)} "
            f"acks/dg={fmt(r.get('acks_per_dgram'), 3)}")
    out("")
    out("PER-SEED MEDIANS (goodput, cpu_cli)")
    for cell in CELLS:
        for a in ARMS:
            out(f"  {cell} {a} " + " ".join(
                f"s{s}: gp={fmt(lc.med(vals(sel(live, cell, a, s), 'mbps')), 1)} "
                f"cli={fmt(lc.med(vals(sel(live, cell, a, s), 'cpu_cli')), 2)}" for s in SEEDS))
    out("")
    verdicts = {}
    for cell in CELLS:
        out(f"[{cell}]")
        verdicts[cell] = cell_verdict(rows, live, cell, aborted, out)
        reported(live, cell, out)
    out("")
    # The c8 fast-leg RTprop re-check (V-P1's TREND-WORSE, P1 vs 8d7d8c1):
    # MAIN here carries P1's code, so its p0 floor against V-P1's MAIN
    # (8d7d8c1, 8840 [7819-9822] us) is the cross-session re-read (reported).
    for a in ARMS:
        out(f"C8-FASTLEG-RTPROP {a} p0={mmm(vals(sel(live, 'c8-100', a), 'rtp_floor_p0'), 0)} "
            f"(V-P1 MAIN 8d7d8c1: 8840 [7819-9822] n=6; V-P1 P1: 10670 [9773-10819] n=6)")
    out("VERDICT-CELLS " + " ".join(f"{c}:{verdicts[c]}" for c in CELLS))
    worse = [c for c in CELLS if verdicts[c] == "WORSE"]
    unsc = [c for c in CELLS if verdicts[c] == "UNSCOREABLE"]
    if aborted:
        v = "UNSCOREABLE (abort: " + ",".join(aborted) + ")"
    elif worse:
        v = "REFUTED-WITH-RECORD (WORSE-AT-" + ",".join(worse) + ")"
    elif unsc:
        v = "UNSCOREABLE-AT-" + ",".join(unsc)
    else:
        better = [c for c in CELLS if verdicts[c] == "BETTER"]
        v = "DELIVERED" + (" (BETTER-AT-" + ",".join(better) + ")" if better else " (SAME everywhere)")
    out("VERDICT " + v)
    if ackd:
        out("")
        ackd_report(ackd, out)
    return v


def check(path):
    rows, tokens, _ = rows_of([path])
    if not rows or "MALFORMED-TP2ROW" in tokens:
        print(f"CHECK-FAIL {path} rows={len(rows)} tokens={tokens}")
        return 1
    print(f"CHECK-OK {path} rows={len(rows)} live={sum(1 for r in rows if r['status'] == 'LIVE')}")
    return 0


def smoke(path):
    """rc 0 iff every smoke row is LIVE with every gauge the scorer reads and
    both arms appear (the topo witness is part of LIVE)."""
    rows, _, _ = rows_of([path])
    bad = []
    for r in rows:
        miss = []
        if r["status"] != "LIVE":
            miss.append(r["status"])
        # Scored clauses only: a reported-only column (acks per datagram)
        # never aborts a session.
        for k in ("cpu_cli", "cpu_srv", "busy_med", "mbps", "cli_lag_p99_us", "srv_lag_p99_us"):
            if r.get(k) is None:
                miss.append(f"no-{k}")
        for i in range(sp.N_LEGS[r["cell"]]):
            for k in ("truth_loss_p%d" % i, "plc_p%d" % i, "rtp_floor_p%d" % i):
                if r.get(k) is None:
                    miss.append(f"no-{k}")
        print(f"SMOKE-ROW {r['cell']} {r['arm']} bin={r['bin']} rc={r['rc']} status={r['status']} "
              f"mbps={r.get('mbps')} cli={r.get('cpu_cli')} srv={r.get('cpu_srv')} "
              f"topo={r.get('topo_cli')}/{r.get('topo_srv')} lag99={r.get('cli_lag_p99_us')}/"
              f"{r.get('srv_lag_p99_us')} {' '.join(r['problems'] + miss)}")
        if miss:
            bad.append(r)
    arms = {r["arm"] for r in rows}
    if not rows or bad or arms != set(ARMS):
        print(f"ABORT-SMOKE rows={len(rows)} bad={len(bad)} arms={sorted(arms)}")
        return 1
    print(f"SMOKE-PASS rows={len(rows)}")
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = a[9] if len(a) > 9 else 0
        bsha = a[10] if len(a) > 10 else None
        row = make_row(cell, arm, seed, rep, rc, wall, lc.read(drv), lc.read(cli), lc.read(srv), cot, bsha)
        print("TP2ROW " + json.dumps(row, sort_keys=True))
        return 0
    if cmd == "check":
        return check(a[0])
    if cmd == "smoke":
        return smoke(a[0])
    if cmd == "cost":
        return sp.cost(a[0])
    if cmd == "score":
        score([a[0]], ackd=a[1:] or None)
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
