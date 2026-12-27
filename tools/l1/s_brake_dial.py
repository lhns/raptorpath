#!/usr/bin/env python3
"""The brake-dial guard's row parser, void rules, clauses and decision (docs/derivations/reg-brake-dial.md sections 3 and 4; tables in plan_brake_dial.py, envelope loopdiag_brake_dial.sh).
The ledger lines are rejoin's (`RJROW <json>`), so s_rejoin.rows_of, plan_brake_dial.replace / check and the battery's machine-witness void work unchanged.

    s_brake_dial.py row <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli-log> <srv-log> <cot> <sha>   the battery's row call: prints `RJROW <json>` (LD_PLAN = bdIA | bdIR | bdMA | bdMR | bdIrho,
                                                                                                       LD_SHA_<seat> = the arm's seat pin)
    s_brake_dial.py smoke <plan> <smoke.log>     the rehearsal's check: every arm has a VALID row, the S rows echo the stage's turn and hold, the B rows no echo (rc 0 / 1)
    s_brake_dial.py score <plan> <ledger>        BDREPORT / BDROW / BDVOIDS / BDCLAUSE / BDMEDIAN / BDFINDING / BDSTAGE lines
    s_brake_dial.py stops <plan> <ledger>        STOPS-BD: the markers that ended or marred the stage
    s_brake_dial.py final <score.txt>...         BD-FINAL (one line per stage) and `BD-DECISION MERGE-OK | STOP -- <why>`

Row readings, all from the client's log (the data sender): goodput = the summary's mean_mbps (a DNF counts 0); coded share = cod / (src + cod) of the last [DIAG] cum= at the row's `end`
(the last tick at which the sender's source total grew; read.py's cs_whole); in-order delay = threadp1_parse.inorder_delay_stats (read.py's note: the VM reader); spare_bind = the median over the sender's
[HOFF] p0 spare_bind at t >= 2 s up to `end`; full_share / full_time = the last [HOFF] values (reported only; CAND prints them, BASE does not). Irho rows never complete (rho < 1 on a lossy link: the row runs to
its timeout): their goodput is the SENDING-PHASE rate send_rate = source symbols at `end` / `end` (symbols per second; only ratios are read).

Void rules (a void row is replaced once under the stage's cap; one token, first match wins, in this order):
    VOID-SHA          the row's binary sha is not its seat's pin
    VOID-HARNESS      driver rc 127, or no client [DIAG] line
    VOID-MACHINE-ROW  [GATES] RWM_HOFF_GATE or the controller echo at either end is not the shipped default (gate 1, bbr_rs): every arm of this guard runs it (also set from the battery's machine witness)
    VOID-WITNESS      no [GATES] line at an end; [GATES] RWM_DELTA not `unset` (IA, IR, Irho) / not 5 (MA, MR) at an end, B rows included; no [HOFF] gate=on line at the client; a seat S row without the `turn from the dial` echo at the client
    VOID-SEAT         a seat B / P row prints the echo at either end or a `full_share=` reading: its binary is not main's build
    VOID-RHO          an end's delivery-price echo (`[DPRICE] lambda=inf`; a pre-ADR-0098 log's `perf configuration ... window_reliable:` line is read the same way) says the other rho than the stage's (inf at rho 1, not inf at Irho); a log without the line is not a void (counted: BDREPORT rho_witness=)
A DNF is NOT a void (counts 0). An echo that is present with other values is NOT a void either: the row is VALID with echo_ok false and the stage's line fails (a wrong value is a finding, never replaced).

Decision (stage level). Every arm of a stage needs >= MIN_VALID valid rows, else the stage reads NOT SHOWN (also a battery cut at LD_HARD).
    HARD stages IA, IR, Irho: HOLDS iff every S row echoes the stage's (turn, pack_hold_us) AND every clause holds; any clause or echo failure is HARD-FAIL (the merge stops).
        IA, IR (seats B, P, S; medians per arm): |S/B - 1| <= max(|P/B - 1|, floor) for goodput (floor 1 %) and in-order delay (10 %); |S - B| <= max(|P - B|, floor) absolute for coded share (0.002) and spare_bind (0.02).
        Irho (no P): send_rate within 2 % (relative), coded share within 0.005, spare_bind within 0.01 (absolute).
    Scored stages MA, MR: WITNESS-HOLDS iff every S row echoes turn=8 pack_hold_us=500 and the S spare_bind median is in its band; else WITNESS-FAIL. The readings in their bands (coded share S/B; goodput S/B; in-order delay reported) are FINDINGs when outside, never a fail;
        the S spare_bind median outside its band ([0.35, 0.70] MA, [0.12, 0.45] MR) is a witness failure (WITNESS-FAIL).
    Session: MERGE-OK iff IA, IR, Irho HOLD and MA, MR are WITNESS-HOLDS; else STOP with the reason (NOT SHOWN and a missing stage stop the merge too)."""
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import plan_brake_dial as pb  # noqa: E402

ANSI = re.compile(r"\x1b\[[0-9;]*m")
RE_T = re.compile(r"\bt=([\d.]+)s")
RE_CUM3 = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
RE_MBPS = re.compile(r'"mean_mbps":\s*([\d.]+)')
RE_SPARE = re.compile(r"\bspare_bind=([\d.]+)")
RE_FULL_SHARE = re.compile(r"\bfull_share=([\d.]+)")
RE_FULL_TIME = re.compile(r"\bfull_time=([\d.]+)")
RE_TURN = re.compile(r"\bturn=(\d+)")
RE_HOLD = re.compile(r"\bpack_hold_us=(\d+)")
ECHO = "turn from the dial"      # raptorpath/src/net/mod.rs: info!(turn, pack_hold_us, "turn from the dial: first sends per producer turn and the packer's hold")
START_S = 2.0            # spare_bind is read from this tick on (read.py)

# the HARD line's bands: (reading, kind, floor). rel = |S/B - 1| <= max(|P/B - 1|, floor); abs = |S - B| <= max(|P - B|, floor)
HARD_CLAUSES = (("goodput", "rel", 0.01), ("cs", "abs", 0.002), ("inorder_ms", "rel", 0.10), ("spare_bind", "abs", 0.02))
IRHO_CLAUSES = (("goodput", "rel", 0.02), ("cs", "abs", 0.005), ("spare_bind", "abs", 0.01))      # no P arm: the bound is the floor itself
BANDS = {"ma": {"spare_bind": ("S", 0.35, 0.70), "cs": ("S/B", 1.8, 6.0), "goodput": ("S/B", 0.94, 0.995)},
         "mr": {"spare_bind": ("S", 0.12, 0.45), "cs": ("S/B", 0.45, 0.90), "goodput": ("S/B", 1.01, 1.12)}}
LABEL_OK = {"ia": "HOLDS", "ir": "HOLDS", "irho": "HOLDS", "ma": "WITNESS-HOLDS", "mr": "WITNESS-HOLDS"}
LABEL_FAIL = {"ia": "HARD-FAIL", "ir": "HARD-FAIL", "irho": "HARD-FAIL", "ma": "WITNESS-FAIL", "mr": "WITNESS-FAIL"}
VOIDS = ("VOID-SHA", "VOID-HARNESS", "VOID-MACHINE-ROW", "VOID-WITNESS", "VOID-SEAT", "VOID-RHO")


def _sj():
    import s_rejoin as sj
    return sj


def _seg(items):
    """The last run of non-decreasing t (a process that prints one axis per transfer keeps the timed one)."""
    start = 0
    for i in range(1, len(items)):
        if items[i][0] < items[i - 1][0] - 1e-9:
            start = i
    return items[start:]


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def clean(text):
    return ANSI.sub("", text or "")


# ── the readings of one client log ──
def echoes(text):
    """-> [(turn, pack_hold_us)] of every `turn from the dial` line (None for a field that did not parse)."""
    out = []
    for ln in clean(text).splitlines():
        if ECHO in ln:
            t, h = RE_TURN.search(ln), RE_HOLD.search(ln)
            out.append((int(t.group(1)) if t else None, int(h.group(1)) if h else None))
    return out


def dprice_inf(text):
    """The `[DPRICE] lambda=` echo of one end (l1common.dprice_inf): True at lambda = inf, False at a finite lambda, None when absent."""
    return lc.dprice_inf(clean(text).splitlines())


def readings(cli):
    """-> dict(end, cs, send_rate, inorder_ms, spare_bind, full_share, full_time, hoff_lines): the sender's [DIAG] (cum= source / coded / acked) and [HOFF] lines of the timed segment."""
    diag, hoff = [], []
    for ln in clean(cli).splitlines():
        if "[DIAG] t=" in ln:
            mt, mc = RE_T.search(ln), RE_CUM3.search(ln)
            if mt and mc:
                diag.append((float(mt.group(1)), int(mc.group(1)), int(mc.group(2))))
        elif "[HOFF] t=" in ln:
            mt = RE_T.search(ln)
            if mt:
                sb, fs, ft = RE_SPARE.search(ln), RE_FULL_SHARE.search(ln), RE_FULL_TIME.search(ln)
                hoff.append((float(mt.group(1)), float(sb.group(1)) if sb else None, float(fs.group(1)) if fs else None, float(ft.group(1)) if ft else None))
    diag, hoff = _seg(diag), _seg(hoff)
    snd, prev = [], 0
    for d in diag:      # the data sender's lines: the source total at or above the running maximum (read.py)
        if d[1] >= prev:
            prev = d[1]
            snd.append(d)
    end = max((b[0] for a, b in zip(snd, snd[1:]) if b[1] > a[1]), default=None)
    out = {"end": end, "cs": None, "send_rate": None, "spare_bind": None, "full_share": None, "full_time": None, "hoff_lines": len(hoff)}
    if end is not None:
        last = [d for d in snd if d[0] <= end + 1e-9][-1]
        out["cs"] = round(last[2] / (last[1] + last[2]), 5) if (last[1] + last[2]) else None
        out["send_rate"] = round(last[1] / end, 3) if end > 0 else None
        out["spare_bind"] = _med([h[1] for h in hoff if START_S <= h[0] <= end])
    fs = [h[2] for h in hoff if h[2] is not None]
    ft = [h[3] for h in hoff if h[3] is not None]
    out["full_share"], out["full_time"] = (fs[-1] if fs else None), (ft[-1] if ft else None)
    return out


def analyse(stage, arm, seed, rep, rc, drv, cli, srv, sha=None, want_sha=None):
    """-> (row dict, []). Never raises on a defective log: a log that cannot be read is a void with its reason."""
    sj = _sj()
    seat = pb.arm_seat(arm)
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else pb.STAGE_BYTES[stage]
    row = {"stage": stage, "arm": arm, "seat": seat, "seed": str(seed), "rep": str(rep), "cell": pb.STAGE_CELL[stage], "rho": pb.STAGE_RHO[stage], "rc": rc, "bin_sha": (sha or "")[:16], "status": "VALID",
           "void_why": "", "scored": arm == "S", "verdict": "REPORT", "fails": [], "unknown": [], "clauses": {}, "rep_vals": {}, "bytes": nbytes}
    parsed_c, parsed_s = sj.parse_log(cli), sj.parse_log(srv)
    completed, dnf, secs = sj.complete_of(drv, cli, rc)
    txt = clean((drv or "") + "\n" + (cli or ""))
    mb = RE_MBPS.findall(txt)
    row["completed"], row["dnf"] = bool(completed), bool(dnf or not completed)
    row["goodput"] = float(mb[-1]) if (mb and completed) else 0.0      # a DNF / died / timed-out row counts 0
    row.update(readings(cli))
    row["inorder_ms"] = _inorder(cli)
    ec, es = echoes(cli), echoes(srv)
    want = pb.ECHO_WANT[stage]
    row["echo"] = {"cli": ec, "srv": es}
    row["echo_ok"] = bool(ec) and all(e == want for e in ec + es) if seat == "S" else None
    row["wr"] = {"cli": dprice_inf(cli), "srv": dprice_inf(srv)}
    row["gate_w"] = {"fs_over": max(parsed_c["hoff"]["fs_over"], parsed_s["hoff"]["fs_over"]), "hand_bind": max(parsed_c["hoff"]["hand_bind"], parsed_s["hoff"]["hand_bind"])}

    def void(tok, why):
        row["status"], row["void_why"], row["verdict"] = tok, why, "VOID"
        return row, []

    if want_sha and sha and sha != want_sha:
        return void("VOID-SHA", f"row binary {sha[:16]} is not the {seat} seat's pin {want_sha[:16]}")
    if rc == 127:
        return void("VOID-HARNESS", "driver rc 127 (could not exec)")
    if not parsed_c["diag"]:
        return void("VOID-HARNESS", "no [DIAG] line in the client log")
    miss = []
    for e, pl in (("client", parsed_c), ("server", parsed_s)):
        if pl["gates"] is None:
            return void("VOID-WITNESS", f"no [GATES] line in the {e} log")
        if pl["gates"].get("RWM_HOFF_GATE") != "1":
            miss.append(f"[GATES] RWM_HOFF_GATE={pl['gates'].get('RWM_HOFF_GATE')} at the {e} end (want 1)")
        cc = "bbr_rs" if (pl["bbr_rs"] and not pl["stock"]) else ("bbr" if (pl["stock"] and not pl["bbr_rs"]) else "none/both")
        if cc != "bbr_rs":
            miss.append(f"controller echo {cc} at the {e} end (want bbr_rs)")
    if miss:
        return void("VOID-MACHINE-ROW", "; ".join(miss))
    want_delta = pb.STAGE_DELTA[stage]
    for e, pl in (("client", parsed_c), ("server", parsed_s)):      # the delta witness: [GATES] echoes RWM_DELTA (`unset` at the named point, the arm's value at MA / MR), on B rows too
        tok = pl["gates"].get("RWM_DELTA")
        good = (tok == "unset") if want_delta is None else _num_eq(tok, want_delta)
        if not good:
            return void("VOID-WITNESS", f"[GATES] RWM_DELTA={tok} at the {e} end (want {'unset' if want_delta is None else want_delta}): the stage's delta did not reach the row")
    if not parsed_c["hoff"]["lines"] or not parsed_c["hoff"]["gate_on"]:
        return void("VOID-WITNESS", "no [HOFF] gate=on line at the sending (client) end: spare_bind is unreadable")
    if seat == "S":
        if not ec:
            return void("VOID-WITNESS", f"no `{ECHO}` echo in the client log of an S row: the dial's turn did not reach the sender (or the binary is not the candidate)")
    elif ec or es or row["full_share"] is not None or row["full_time"] is not None:
        return void("VOID-SEAT", f"a {arm} row prints the candidate's echo / full reading (echo cli={ec} srv={es} full_share={row['full_share']}): the seat's build is not main's")
    wr_want = stage != "irho"
    row["rho_witness"] = row["wr"]["cli"] is not None
    if any(v is not None and v is not wr_want for v in row["wr"].values()):      # a printed value that is the other rho voids; a log without the line (trimmed) is reported (BDREPORT rho_witness=), not voided
        return void("VOID-RHO", f"[DPRICE] lambda=inf echo cli={row['wr']['cli']} srv={row['wr']['srv']} (want {str(wr_want).lower()}: rho {pb.STAGE_RHO[stage]})")
    return row, []


def _num_eq(tok, want):
    try:
        return float(tok) == float(want)
    except (TypeError, ValueError):
        return False


def _inorder(cli):
    try:
        import s_rejoin_r as srr
        return srr.inorder_ms(cli)
    except Exception:      # a reader that cannot run is a missing reading (UNREAD), never a fault
        return None


# ── the ledger ──
def _valid(rows):
    """{arm: [VALID rows]} (a replaced slot has one valid row: the void stays in the ledger)."""
    out = {}
    for r in rows:
        if r["status"] == "VALID":
            out.setdefault(r["arm"], []).append(r)
    return out


def med_of(rows, key):
    return _med([r.get(key) for r in rows])


def _f(x, nd=4):
    return "NA" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def hard_clause(kind, floor, s, b, p):
    """-> (ok | FAIL | UNREAD, detail): |S/B - 1| (rel) or |S - B| (abs) against max(|P - B| form, floor); p is None at Irho (the bound is the floor)."""
    if s is None or b is None or (kind == "rel" and not b):
        return "UNREAD", f"S={_f(s)} B={_f(b)}"
    dev = abs(s / b - 1) if kind == "rel" else abs(s - b)
    if p is None:
        bound, how = floor, f"floor {floor}"
    else:
        dp = abs(p / b - 1) if kind == "rel" else abs(p - b)
        bound, how = max(dp, floor), f"max(|P-B| {dp:.5f}, floor {floor})"
    return ("ok" if dev <= bound + 1e-12 else "FAIL"), f"|S-B| {'rel ' if kind == 'rel' else ''}{dev:.5f} <= {bound:.5f} [{how}] S={_f(s)} B={_f(b)} P={_f(p)}"


def stage_eval(stage, rows, truncated=False):
    """-> dict(label, why[], clauses[(name, state, detail)], findings[], meds{arm: {metric: median}}, echo_bad[])."""
    by = _valid(rows)
    arms = pb.STAGE_ARMS[stage]
    meds = {a: {k: med_of(by.get(a, []), k) for k in ("goodput", "cs", "inorder_ms", "spare_bind", "send_rate", "full_share", "full_time")} for a in arms}
    out = {"label": None, "why": [], "clauses": [], "findings": [], "meds": meds, "echo_bad": [], "n": {a: len(by.get(a, [])) for a in arms}}
    short = [f"{a}: {len(by.get(a, []))} valid of {pb.N_GROUPS[stage]} (minimum {pb.MIN_VALID})" for a in arms if len(by.get(a, [])) < pb.MIN_VALID]
    want = pb.ECHO_WANT[stage]
    out["echo_bad"] = [f"s{r['seed']} r{r['rep']} {r['echo']['cli']}" for r in by.get("S", []) if not r.get("echo_ok")]
    fail_echo, fail_clause, unread = [], [], []
    if out["echo_bad"]:
        fail_echo.append(f"S rows without the echo turn={want[0]} pack_hold_us={want[1]}: {', '.join(out['echo_bad'][:4])}")
    if stage in pb.HARD_STAGES:
        gp = "send_rate" if stage == "irho" else "goodput"
        for name, kind, floor in (IRHO_CLAUSES if stage == "irho" else HARD_CLAUSES):
            key = gp if name == "goodput" else name
            s, b = meds["S"][key], meds["B"][key]
            p = meds["Bp"][key] if "Bp" in meds else None
            if "Bp" in meds and p is None:
                state, det = "UNREAD", f"P unread S={_f(s)} B={_f(b)}"
            else:
                state, det = hard_clause(kind, floor, s, b, p)
            out["clauses"].append((name, state, det))
            if state == "FAIL":
                fail_clause.append(f"{name}: {det}")
            elif state == "UNREAD":
                unread.append(f"{name}: {det}")
    else:
        for name, (what, lo, hi) in BANDS[stage].items():
            s, b = meds["S"][name], meds["B"][name]
            v = s if what == "S" else ((s / b) if (s is not None and b) else None)
            if name == "spare_bind":      # the witness of the mechanism (reg-brake-dial.md section 4): the latch's bind inside its band shows the change acting; outside it is a witness failure
                if v is None:
                    unread.append(f"spare_bind UNREAD (S={_f(s)}; band [{lo}, {hi}])")
                elif not lo <= v <= hi:
                    fail_echo.append(f"spare_bind S median {v:.4f} outside its witness band [{lo}, {hi}]")
            elif v is None:
                out["findings"].append(f"{name} UNREAD ({what}: S={_f(s)} B={_f(b)}; band [{lo}, {hi}])")
            elif not lo <= v <= hi:
                out["findings"].append(f"{name} {what}={v:.4f} outside [{lo}, {hi}] (S={_f(s)} B={_f(b)})")
    cut = short + (["TRUNCATED at LD_HARD"] if truncated else [])
    if fail_echo or (fail_clause and not cut):      # the echo is deterministic (a wrong value fails the line at any n); a clause on too few rows is not read
        out["label"], out["why"] = LABEL_FAIL[stage], fail_echo + ([] if cut else fail_clause)
    elif cut:
        out["label"], out["why"] = "NOT SHOWN", cut
    elif unread:
        out["label"], out["why"] = "NOT SHOWN", ["unread: " + "; ".join(unread)]
    else:
        out["label"] = LABEL_OK[stage]
    return out


def u_lines(stage, rows):
    """GUARD-U (paper 9.1) of every arm against B at the stage's delta (its RWM_DELTA, else the hint's named point), on the VALID rows paired by (seed, rep); reported, the stage's label is unchanged.
    At rho < 1 the rows carry no goodput (a DNF counts 0), so U reads nothing there (read=0)."""
    import uscore as us
    delta = float(pb.STAGE_DELTA[stage]) if pb.STAGE_DELTA[stage] else us.NAMED[pb.STAGE_HINT[stage]]
    ent = lambda a: [e for r in rows if r["arm"] == a and r["status"] == "VALID" for e in [us.entry(r)] if e is not None]      # noqa: E731
    return [us.line(stage, pb.STAGE_CELL[stage], us.score(ent("B"), ent(a), delta), "arms=%s/B rho=%s decides=no" % (a, pb.STAGE_RHO[stage])) for a in pb.STAGE_ARMS[stage] if a != "B"]


def score(plan_id, ledger, out=sys.stdout):
    sj = _sj()
    stage = pb.PLAN_STAGE[plan_id]
    t = open(ledger, errors="replace").read()
    rows = sj.rows_of(ledger)
    w = lambda s: print(s, file=out)  # noqa: E731
    cut = "LD-BATTERY-TRUNCATED" in t
    w(f"BDREPORT stage={stage} plan={plan_id} rows={len(rows)} truncated={int(cut)}")
    for a in pb.STAGE_ARMS[stage]:
        rs = [r for r in rows if r["arm"] == a]
        val = [r for r in rs if r["status"] == "VALID"]
        w(f"BDREPORT stage={stage} arm={a} rho={pb.STAGE_RHO[stage]} rows={len(rs)} valid={len(val)} void={len(rs) - len(val)} completed={sum(1 for r in val if r.get('completed'))} dnf={sum(1 for r in val if r.get('dnf'))} rho_witness={sum(1 for r in val if r.get('rho_witness'))}")
    for r in rows:
        body = ("why=" + r["void_why"]) if r["void_why"] else (f"goodput={_f(r.get('goodput'), 3)} send_rate={_f(r.get('send_rate'), 1)} cs={_f(r.get('cs'), 5)} inorder_ms={_f(r.get('inorder_ms'), 2)} "
                                                             f"spare_bind={_f(r.get('spare_bind'), 3)} full_share={_f(r.get('full_share'), 3)} full_time={_f(r.get('full_time'), 3)} end={_f(r.get('end'), 1)} "
                                                             f"echo_ok={r.get('echo_ok')} echo={r.get('echo', {}).get('cli')}")
        w(f"BDROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} status={r['status']} {body}")
    cnt = {k: sum(1 for r in rows if r["status"] == k) for k in VOIDS}
    w("BDVOIDS stage=%s %s slots_replaced=%d" % (stage, " ".join(f"{k}={v}" for k, v in cnt.items()), sum(1 for v in sj.plan_slots(rows).values() if len(v) > 1)))
    for r in rows:
        if r["status"] != "VALID":
            w(f"BDVOID stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {r['status']} {r['void_why']}")
    ev = stage_eval(stage, rows, cut)
    for a, m in ev["meds"].items():
        w(f"BDMEDIAN stage={stage} arm={a} n={ev['n'][a]} " + " ".join(f"{k}={_f(v, 5 if k == 'cs' else 3)}" for k, v in m.items()))
    for name, state, det in ev["clauses"]:
        w(f"BDCLAUSE stage={stage} {name}={state} {det}")
    for f in ev["findings"]:
        w(f"BDFINDING stage={stage} {f}")
    w(f"BDECHO stage={stage} want turn={pb.ECHO_WANT[stage][0]} pack_hold_us={pb.ECHO_WANT[stage][1]} s_rows={ev['n'].get('S', 0)} bad={len(ev['echo_bad'])}")
    if stage in pb.SCORED_STAGES:
        m = ev["meds"]
        w(f"BDREPORTED stage={stage} inorder_ms S={_f(m['S']['inorder_ms'], 2)} B={_f(m['B']['inorder_ms'], 2)} full_share S={_f(m['S']['full_share'], 3)} full_time S={_f(m['S']['full_time'], 3)}")
    for ln in u_lines(stage, rows):
        w(ln)
    w(f"BDSTAGE stage={stage} {ev['label']}" + (" -- " + "; ".join(ev["why"]) if ev["why"] else ""))
    return 0


def smoke(plan_id, path, out=sys.stdout):
    sj = _sj()
    stage = pb.PLAN_STAGE[plan_id]
    rows = sj.rows_of(path)
    bad = []
    for cell, _, arm, seed, _rep in pb.smoke_table(stage):
        rs = [r for r in rows if r["arm"] == arm and r["cell"] == cell]
        if not rs:
            bad.append(f"{arm}: no row at {cell}")
        elif rs[-1]["status"] != "VALID":
            bad.append(f"{arm}: {rs[-1]['status']} ({rs[-1]['void_why']})")
        elif arm == "S" and not rs[-1].get("echo_ok"):
            bad.append(f"S: echo {rs[-1]['echo']['cli']} is not turn={pb.ECHO_WANT[stage][0]} pack_hold_us={pb.ECHO_WANT[stage][1]}")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {plan_id}: {len(pb.smoke_table(stage))} rows valid (machine echo, [HOFF] gate=on, rho witness, the dial's echo on S and none on B)", file=out)
    return 0


def stops(plan_id, ledger, out=sys.stdout):
    sj = _sj()
    t = open(ledger, errors="replace").read() if os.path.exists(ledger) else ""
    marks = []
    for pat in ("ABORT-RC", "ABORT-SHA", "ABORT-BIN", "ABORT-SEAT", "ABORT-SLOT", "LDROW-PARSE-FAIL", "UNKNOWN-ARM", "UNKNOWN-SLOT", "LD-BATTERY-TRUNCATED", "REPLACE-RJ"):
        n = len(re.findall(r"^" + pat, t, re.M))
        if n:
            marks.append(f"{pat}={n}")
    if "LD-BATTERY-DONE" not in t:
        marks.append("no-LD-BATTERY-DONE")
    rows = sj.rows_of(ledger) if os.path.exists(ledger) else []
    capped = [f"{a} s{s} r{rp}" for (c, a, s, rp), v in sj.plan_slots(rows).items() if all(x["status"] != "VALID" for x in v)]
    if capped:
        marks.append("slots-without-a-valid-row=" + ",".join(capped))
    print("STOPS-BD " + (" ".join(marks) if marks else "none"), file=out)
    return 0


def final(paths, out=sys.stdout):
    """-> 0. Reads each stage's score.txt (BDSTAGE / BDFINDING lines) and prints BD-FINAL per stage and the session's BD-DECISION."""
    w = lambda s: print(s, file=out)  # noqa: E731
    labels, findings = {}, []
    for p in paths:
        for ln in (open(p, errors="replace").read().splitlines() if os.path.exists(p) else []):
            m = re.match(r"BDSTAGE stage=(\w+) (.*)$", ln)
            if m:
                labels[m.group(1)] = m.group(2)
            elif ln.startswith("BDFINDING "):
                findings.append(ln)
    stop = []
    for s in pb.STAGES:
        lab = labels.get(s)
        head = lab.split(" -- ")[0] if lab else None
        w(f"BD-FINAL stage={s} {lab if lab else 'NOT RUN (no score line)'}")
        if head != LABEL_OK[s]:
            stop.append(f"{pb.STAGE_LABEL[s]} {head or 'NOT RUN'}" + (f" ({lab.split(' -- ', 1)[1]})" if lab and " -- " in lab else ""))
    for f in findings:
        w(f)
    w("BD-DECISION " + ("MERGE-OK" if not stop else "STOP -- " + "; ".join(stop)))
    return 0


def _read(p):
    try:
        return open(p, errors="replace").read()
    except OSError:
        return ""


def row_cmd(a):
    cell, arm, seed, rep, rc, wall, drv, cli, srv, cot, sha = a[:11]
    stage = pb.PLAN_STAGE[os.environ.get("LD_PLAN", "")]
    seat = pb.arm_seat(arm)
    want = os.environ.get(f"LD_SHA_{seat}", "")
    row, _ = analyse(stage, arm, seed, rep, int(rc), _read(drv), _read(cli), _read(srv), sha, want or None)
    row["wall"], row["cotenant"] = int(float(wall)), int(float(cot or 0))
    print("RJROW " + json.dumps(row, sort_keys=True))
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        return row_cmd(a)
    if cmd == "smoke":
        return smoke(a[0], a[1])
    if cmd == "score":
        try:
            return score(a[0], a[1])
        except Exception as e:      # a scorer fault is its own abort (ABORT-SCORE), never a label
            print(f"ABORT-SCORE plan={a[0]} {type(e).__name__}: {e}")
            return 4
    if cmd == "stops":
        return stops(a[0], a[1])
    if cmd == "final":
        return final(a)
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
