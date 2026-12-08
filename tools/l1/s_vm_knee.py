#!/usr/bin/env python3
"""The vm-knee session's row parser, void rules and readings (docs/derivations/vm-knee-plan.md sections 4 and 5; tables in plan_vm_knee.py, envelope loopdiag_vm_knee.sh). REPORTED ONLY: nothing here scores a
clause or prints a PASS / FAIL label, and no line decides a merge. The ledger lines are rejoin's (`RJROW <json>`), so s_rejoin.rows_of, plan_vm_knee.replace / check and the battery's machine-witness void work unchanged.

    s_vm_knee.py row <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli-log> <srv-log> <cot> <sha>   the battery's row call: prints `RJROW <json>` (LD_PLAN = knKR | knAD | knKA, LD_SHA_T = the seat's pin)
    s_vm_knee.py smoke <plan> <smoke.log>     the rehearsal's check: every arm has a VALID row (so every capped arm honoured its cap and every arm echoed its turn) (rc 0 / 1)
    s_vm_knee.py score <plan> <ledger>        KNREPORT / KNROW / KNVOIDS / KNMEDIAN / KNKNEE / KNMODEL / KNAD / KNSTAGE lines
    s_vm_knee.py stops <plan> <ledger>        STOPS-KN: the markers that ended or marred the stage
    s_vm_knee.py final <score.txt>...         KN-FINAL (one line per stage) and the reported lines; no decision

Row readings, all from the client's log (the data sender), over the SENDING PHASE: t >= 2 s to `end`, the last tick at which the sender's source total (the first `cum=` field of [DIAG]) grew (s_brake_dial.readings):
    r        realised repair = (cod_end - cod_2) / (src_end - src_2) from [DIAG] cum=src/cod/ack (cod_2 / src_2: the first sender tick at t >= 2 s)
    inorder_ms  the mean of threadp1_parse.inorder_delay (the VM reader: the delay series that inorder_delay_stats averages) over the ticks with 2 <= t <= end
    goodput  the summary's mean_mbps (a DNF counts 0)
    W        the median [SPAN] a_star=Some(<n>) over the window;  srtt_ms  the median [DIAG] rtt=<x>ms over the window;  x_src  source symbols per second over the window
    spare_bind  the median [HOFF] p0 spare_bind over the window
    kc / kb  the [HOFF] p0 `kc=<first>/<resend>/<repair>/<ctrl> kb=<same in bytes>` counters: the per-kind rates (datagrams and Mbit/s) = the delta from the first line at t >= 2 s to the last at t <= end over their time
             difference; total_mbit = the four kinds' bytes (the staged total)

Void rules (a void row is replaced once under the stage's cap; one token, first match wins, in this order):
    VOID-SHA          the row's binary sha is not the seat's pin
    VOID-HARNESS      driver rc 127, no client [DIAG] line, or no sending phase (no tick at which the source total grew after t = 2 s)
    VOID-MACHINE-ROW  [GATES] RWM_HOFF_GATE or the controller echo at either end is not the shipped default (gate 1, bbr_rs)
    VOID-WITNESS      no [GATES] line at an end; [GATES] RWM_DELTA not `unset` at an end; no [HOFF] gate=on line at the client
    VOID-SEAT         no [HOFF] p0 line of the client carries `kc=` and `kb=`: the binary is not the research build (test-seams)
    VOID-WITNESS      (continued) no `turn from the dial` echo at the client, or an echo at either end whose turn is not the row's (1 in KR, KA and AD's t1; 64 in AD's t64); a capped row whose realised r is above cap + 0.01
                      (or unreadable): the cap did not act
    VOID-RHO          an end's `perf configuration` line says window_reliable: false (rho = 1 everywhere); a log without the line is not a void (counted: KNREPORT rho_witness=)
A DNF is NOT a void (counts 0 goodput)."""
import json
import math
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_vm_knee as pk  # noqa: E402
import s_brake_dial as sbd  # noqa: E402  (the shared readers: clean, echoes, window_reliable, the regexes)

RE_RTT = re.compile(r"\brtt=([0-9.]+)ms")
RE_ASTAR = re.compile(r"\ba_star=Some\((\d+)\)")
RE_KC = re.compile(r" kc=(\d+)/(\d+)/(\d+)/(\d+) kb=(\d+)/(\d+)/(\d+)/(\d+)")
START_S = 2.0
CAP_SLACK = 0.01      # realised r above cap + this: the cap did not act
KINDS = ("first", "resend", "repair", "ctrl")
VOIDS = ("VOID-SHA", "VOID-HARNESS", "VOID-MACHINE-ROW", "VOID-WITNESS", "VOID-SEAT", "VOID-RHO")
INPUT_KEYS = ("r", "inorder_ms", "W", "srtt_ms", "x_src", "first_s", "repair_s", "total_mbit")      # what the model and the per-kind report need from every row
MED_KEYS = ("r", "inorder_ms", "goodput", "W", "srtt_ms", "x_src", "spare_bind", "first_s", "resend_s", "repair_s", "ctrl_s", "first_mbit", "resend_mbit", "repair_mbit", "ctrl_mbit", "total_mbit")


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _f(x, nd=4):
    return "NA" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def _sj():
    import s_rejoin as sj
    return sj


# ── the readings of one client log ──
def readings(cli):
    """-> dict of the row's readings over the sending phase (None for a reading that could not be taken). Never raises."""
    out = {k: None for k in MED_KEYS if k != "goodput"}      # goodput is the summary's (analyse)
    out.update(end=None, kc_lines=0, kb_lines=0)
    diag, span, hoff, dlines = [], [], [], []
    for ln in sbd.clean(cli).splitlines():
        if "[DIAG] t=" in ln:
            mt, mc = sbd.RE_T.search(ln), sbd.RE_CUM3.search(ln)
            if mt and mc:
                mr = RE_RTT.search(ln)
                diag.append((float(mt.group(1)), int(mc.group(1)), int(mc.group(2)), float(mr.group(1)) if mr else None, ln[ln.index("[DIAG]"):], len(diag)))
        elif "[SPAN] t=" in ln:
            mt, ma = sbd.RE_T.search(ln), RE_ASTAR.search(ln)
            if mt:
                span.append((float(mt.group(1)), int(ma.group(1)) if ma else None, len(diag) - 1))
        elif "[HOFF] t=" in ln and " p0[" in ln:
            mt = sbd.RE_T.search(ln)
            if mt:
                sb, kc = sbd.RE_SPARE.search(ln), RE_KC.search(ln)
                hoff.append((float(mt.group(1)), float(sb.group(1)) if sb else None, [int(x) for x in kc.groups()] if kc else None, len(diag) - 1))
    diag_seg = sbd._seg([(d[0], d) for d in diag])
    diag, span, hoff = [d for _, d in diag_seg], sbd._seg(span), sbd._seg(hoff)
    snd, prev = [], 0
    for d in diag:      # the data sender's ticks: the source total at or above the running maximum
        if d[1] >= prev:
            prev = d[1]
            snd.append(d)
    # knee_read.py's `data` flag: a [SPAN] / [HOFF] line counts only where the [DIAG] tick before it is the data sender's (a no-op in a log with one emitter)
    ok_ids = {d[5] for d in snd}
    span, hoff = [x for x in span if x[2] < 0 or x[2] in ok_ids], [x for x in hoff if x[3] < 0 or x[3] in ok_ids]
    out["kc_lines"] = sum(1 for h in hoff if h[2])
    end = max((b[0] for a, b in zip(snd, snd[1:]) if b[1] > a[1]), default=None)
    out["end"] = end
    if end is None:
        return out
    win = [d for d in snd if START_S <= d[0] <= end + 1e-9]
    if len(win) < 2 or win[-1][0] <= win[0][0]:
        return out
    a, b = win[0], win[-1]
    if b[1] > a[1]:
        out["r"] = round((b[2] - a[2]) / (b[1] - a[1]), 5)
        out["x_src"] = round((b[1] - a[1]) / (b[0] - a[0]), 2)
    out["srtt_ms"] = _med([d[3] for d in win])
    out["W"] = _med([a_ for t, a_, _i in span if START_S <= t <= end + 1e-9])
    out["spare_bind"] = _med([h[1] for h in hoff if START_S <= h[0] <= end + 1e-9])
    try:
        from threadp1_parse import inorder_delay
        series = [x for t, x in inorder_delay([d[4] for d in diag]) if START_S <= t <= end + 1e-9]
        out["inorder_ms"] = round(sum(series) / len(series) * 1e3, 3) if series else None
    except ImportError:      # a reader that cannot run is a missing reading, never a fault
        pass
    kcs = [h for h in hoff if h[2]]
    k0 = next((h for h in kcs if h[0] >= START_S), None)
    k1 = [h for h in kcs if h[0] <= end + 1e-9][-1] if any(h[0] <= end + 1e-9 for h in kcs) else None
    if k0 and k1 and k1[0] > k0[0]:
        dt = k1[0] - k0[0]
        tot = 0.0
        for i, kind in enumerate(KINDS):
            out[f"{kind}_s"] = round((k1[2][i] - k0[2][i]) / dt, 2)
            mb = (k1[2][4 + i] - k0[2][4 + i]) * 8 / 1e6 / dt
            out[f"{kind}_mbit"] = round(mb, 4)
            tot += mb
        out["total_mbit"] = round(tot, 4)
    return out


def analyse(stage, arm, seed, rep, rc, drv, cli, srv, sha=None, want_sha=None):
    """-> (row dict, []). Never raises on a defective log: a log that cannot be read is a void with its reason."""
    sj = _sj()
    seat = pk.arm_seat(arm)
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else pk.STAGE_BYTES[stage]
    cap = pk.arm_cap(arm) if pk.arm_capped(stage, arm) else None
    row = {"stage": stage, "arm": arm, "seat": seat, "seed": str(seed), "rep": str(rep), "cell": pk.STAGE_CELL[stage], "rho": pk.STAGE_RHO[stage], "rc": rc, "bin_sha": (sha or "")[:16], "status": "VALID",
           "void_why": "", "scored": False, "verdict": "REPORT", "fails": [], "unknown": [], "clauses": {}, "rep_vals": {}, "bytes": nbytes, "cap": cap, "turn_want": pk.echo_want(stage, arm)}
    parsed_c, parsed_s = sj.parse_log(cli), sj.parse_log(srv)
    completed, dnf, secs = sj.complete_of(drv, cli, rc)
    txt = sbd.clean((drv or "") + "\n" + (cli or ""))
    mb = sbd.RE_MBPS.findall(txt)
    row["completed"], row["dnf"] = bool(completed), bool(dnf or not completed)
    row["goodput"] = float(mb[-1]) if (mb and completed) else 0.0      # a DNF / died / timed-out row counts 0
    row.update(readings(cli))
    ec, es = sbd.echoes(cli), sbd.echoes(srv)
    row["echo"] = {"cli": ec, "srv": es}
    row["wr"] = {"cli": sbd.window_reliable(cli), "srv": sbd.window_reliable(srv)}

    def void(tok, why):
        row["status"], row["void_why"], row["verdict"] = tok, why, "VOID"
        return row, []

    if want_sha and sha and sha != want_sha:
        return void("VOID-SHA", f"row binary {sha[:16]} is not the seat's pin {want_sha[:16]}")
    if rc == 127:
        return void("VOID-HARNESS", "driver rc 127 (could not exec)")
    if not parsed_c["diag"]:
        return void("VOID-HARNESS", "no [DIAG] line in the client log")
    if row["end"] is None or row["r"] is None:
        return void("VOID-HARNESS", f"no sending phase after t = {START_S:g} s (end={row['end']}, r={row['r']})")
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
    for e, pl in (("client", parsed_c), ("server", parsed_s)):      # the delta witness: RWM_DELTA is unset at the named points
        tok = pl["gates"].get("RWM_DELTA")
        if tok != "unset":
            return void("VOID-WITNESS", f"[GATES] RWM_DELTA={tok} at the {e} end (want unset): the row is not at the named point")
    if not parsed_c["hoff"]["lines"] or not parsed_c["hoff"]["gate_on"]:
        return void("VOID-WITNESS", "no [HOFF] gate=on line at the sending (client) end: spare_bind is unreadable")
    if not row["kc_lines"]:
        return void("VOID-SEAT", "no [HOFF] p0 line carries kc= kb= at the client: the binary is not the research build (built without --features test-seams, or not fixa-delay-check)")
    want = row["turn_want"]
    if not ec:
        return void("VOID-WITNESS", f"no `{sbd.ECHO}` echo in the client log: the dial's turn did not reach the sender")
    wrong = [e for e in ec + es if e[0] != want]
    if wrong:
        return void("VOID-WITNESS", f"`{sbd.ECHO}` echo {wrong[:3]} is not turn={want}: the stage's turn did not reach the row")
    if cap is not None and row["r"] > cap + CAP_SLACK:
        return void("VOID-WITNESS", f"realised repair {row['r']:.4f} is above the cap {cap} + {CAP_SLACK}: RWM_TEST_R_CAP did not act (a build without the research seams?)")
    if any(v is False for v in row["wr"].values()):      # a printed window_reliable: false voids; a log without the line (trimmed) is reported (KNREPORT rho_witness=), not voided
        return void("VOID-RHO", f"perf configuration window_reliable cli={row['wr']['cli']} srv={row['wr']['srv']} (want true: rho 1)")
    row["rho_witness"] = row["wr"]["cli"] is not None
    return row, []


# ── the hole-wait model (paper section 4.4 research block; port of full-term-research/knee_read.py) ──
def phi(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def pfec(r, W, eps=pk.EPS, sig2=pk.SIGMA2):
    """P_fec(r) = Phi(sqrt(W) (r (1 - eps) - eps) / sqrt(eps (1 - eps) (r + sig2))); 0 where the numerator is not positive (the reference's, and the shipped p_fec_normal's, cut)."""
    if r <= 0:
        return 0.0
    num = r * (1 - eps) - eps
    if num <= 0:
        return 0.0
    return phi(math.sqrt(W) * num / math.sqrt(eps * (1 - eps) * (r + sig2)))


def hole_delay(r, inp, eps=pk.EPS):
    """d(r) = d_inf + T_h - (1 - exp(-lam T_h)) / lam, T_h = (SRTT + 1 ms) / (1 - eps), lam = (1 - P_fec(r)) x_src / W (per ms). inp: d_inf, W, srtt (ms), x_src (symbols per second)."""
    th = (inp["srtt"] + 1.0) / (1 - eps)
    lam = (1 - pfec(r, inp["W"])) * inp["x_src"] / inp["W"] / 1e3
    if lam <= 0:
        return inp["d_inf"]
    return inp["d_inf"] + th - (1 - math.exp(-lam * th)) / lam


def derived_rate(inp, D, delta, eps=pk.EPS):
    """The first r above eps / (1 - eps) (steps of 0.001 up to 0.6) where -d'(r) / d(r) <= D / (delta (1 + D r)); None if there is none."""
    r50 = eps / (1 - eps)
    for i in range(int(r50 * 1000) + 1, 600):
        r, h = i / 1000, 1e-4
        d = hole_delay(r, inp)
        if d <= 0:
            continue
        lhs = -(hole_delay(r + h, inp) - hole_delay(r - h, inp)) / (2 * h) / d
        if lhs <= D / (delta * (1 + D * r)):
            return r
    return None


# ── the ledger ──
def _valid(rows):
    out = {}
    for r in rows:
        if r["status"] == "VALID":
            out.setdefault(r["arm"], []).append(r)
    return out


def arm_medians(rs):
    return {k: _med([r.get(k) for r in rs]) for k in MED_KEYS}


def stage_eval(stage, rows, truncated=False):
    """-> dict(meds{arm: medians}, n{arm}, short[], notes[], knee, model[], derived, ad)."""
    by = _valid(rows)
    arms = pk.STAGE_ARMS[stage]
    meds = {a: arm_medians(by.get(a, [])) for a in arms}
    n = {a: len(by.get(a, [])) for a in arms}
    short = [f"{a}: {n[a]} valid of {pk.N_GROUPS[stage]} (minimum {pk.MIN_VALID})" for a in arms if n[a] < pk.MIN_VALID]
    out = {"meds": meds, "n": n, "short": short, "notes": [], "knee": None, "model": [], "derived": None, "ad": None}
    why = (["TRUNCATED at LD_HARD"] if truncated else []) + short
    if stage == "ad":
        a64, a1 = meds["t64"], meds["t1"]
        need = [k for k in ("goodput", "inorder_ms") if a64[k] is None or a1[k] is None or a64[k] <= 0 or a1[k] <= 0]
        if need:
            why = why + [f"unread: {', '.join(need)}"]
        if not why:
            dlx, dld = math.log(a1["goodput"] / a64["goodput"]), math.log(a1["inorder_ms"] / a64["inorder_ms"])
            out["ad"] = {"dlogx": dlx, "dlogd": dld, "U": dlx - pk.AD_DELTA * dld}
        out["notes"] = why
        return out
    unc, caps = meds["rN"], [a for a in arms if a != "rN"]
    need = [k for k in ("r", "inorder_ms", "W", "srtt_ms", "x_src", "goodput") if unc[k] is None]
    if need:
        why = why + [f"uncapped arm unread: {', '.join(need)}"]
    if meds[caps[0]]["inorder_ms"] is None:
        why = why + [f"smallest cap {caps[0]} unread (in-order delay)"]
    out["notes"] = why
    if why:
        return out
    d_inf, d0 = unc["inorder_ms"], meds[caps[0]]["inorder_ms"]
    half = d_inf + 0.5 * (d0 - d_inf)
    pts = [(meds[a]["r"], meds[a]["inorder_ms"]) for a in caps if meds[a]["r"] is not None and meds[a]["inorder_ms"] is not None]
    ok = [r for r, d in pts if d <= half]
    out["knee"] = {"d0": d0, "d_inf": d_inf, "half": half, "knee": min(ok) if ok else None, "r50": pk.EPS / (1 - pk.EPS)}
    inp = {"d_inf": d_inf, "W": unc["W"], "srtt": unc["srtt_ms"], "x_src": unc["x_src"]}
    out["model"] = [(a, meds[a]["r"], meds[a]["inorder_ms"], (hole_delay(meds[a]["r"], inp) if meds[a]["r"] is not None else None)) for a in arms]
    D, dl = pk.D_OF[stage], pk.DELTA_OF[stage]
    rstar = derived_rate(inp, D, dl)
    th = (inp["srtt"] + 1.0) / (1 - pk.EPS)
    out["derived"] = {"inp": inp, "T_h": th, "D": D, "delta": dl, "r_law": unc["r"], "r_star": rstar, "G_unc": unc["goodput"],
                      "G_pred": (unc["goodput"] * (1 + D * unc["r"]) / (1 + D * rstar)) if rstar is not None else None,
                      "r90": next((i / 1000 for i in range(1, 1000) if pfec(i / 1000, inp["W"]) >= 0.9), None)}
    return out


def score(plan_id, ledger, out=sys.stdout):
    sj = _sj()
    stage = pk.PLAN_STAGE[plan_id]
    t = open(ledger, errors="replace").read()
    rows = sj.rows_of(ledger)
    w = lambda s: print(s, file=out)  # noqa: E731
    cut = "LD-BATTERY-TRUNCATED" in t
    w(f"KNREPORT stage={stage} plan={plan_id} rows={len(rows)} truncated={int(cut)} reported_only=1")
    for a in pk.STAGE_ARMS[stage]:
        rs = [r for r in rows if r["arm"] == a]
        val = [r for r in rs if r["status"] == "VALID"]
        w(f"KNREPORT stage={stage} arm={a} cap={_f(pk.arm_cap(a) if stage != 'ad' else None, 2)} rows={len(rs)} valid={len(val)} void={len(rs) - len(val)} completed={sum(1 for r in val if r.get('completed'))} "
          f"dnf={sum(1 for r in val if r.get('dnf'))} rho_witness={sum(1 for r in val if r.get('rho_witness'))}")
    for r in rows:
        body = ("why=" + r["void_why"]) if r["void_why"] else " ".join(f"{k}={_f(r.get(k), 4)}" for k in MED_KEYS) + f" end={_f(r.get('end'), 1)}"
        w(f"KNROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} status={r['status']} {body}")
    cnt = {k: sum(1 for r in rows if r["status"] == k) for k in VOIDS}
    w("KNVOIDS stage=%s %s slots_replaced=%d" % (stage, " ".join(f"{k}={v}" for k, v in cnt.items()), sum(1 for v in sj.plan_slots(rows).values() if len(v) > 1)))
    for r in rows:
        if r["status"] != "VALID":
            w(f"KNVOID stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {r['status']} {r['void_why']}")
    ev = stage_eval(stage, rows, cut)
    for a, m in ev["meds"].items():
        cap = pk.arm_cap(a) if stage != "ad" else None
        w(f"KNMEDIAN stage={stage} arm={a} cap={_f(cap, 2)} n={ev['n'][a]}{' short' if ev['n'][a] < pk.MIN_VALID else ''} " + " ".join(f"{k}={_f(v, 4)}" for k, v in m.items()))
    if ev["notes"]:
        w(f"KNSTAGE stage={stage} NOT SHOWN -- " + "; ".join(ev["notes"]))
        return 0
    if stage == "ad":
        a64, a1, ad = ev["meds"]["t64"], ev["meds"]["t1"], ev["ad"]
        w(f"KNAD stage={stage} t64 inorder_ms={_f(a64['inorder_ms'], 3)} goodput={_f(a64['goodput'], 3)} t1 inorder_ms={_f(a1['inorder_ms'], 3)} goodput={_f(a1['goodput'], 3)} spare_bind t64={_f(a64['spare_bind'], 3)} t1={_f(a1['spare_bind'], 3)}")
        w(f"KNAD stage={stage} U at delta={pk.AD_DELTA}: dlog_x={ad['dlogx']:+.5f} dlog_d={ad['dlogd']:+.5f} U={ad['U']:+.5f} sign={'+' if ad['U'] > 0 else ('-' if ad['U'] < 0 else '0')} (t1 against t64: + = the one-symbol arm is ahead)")
        w(f"KNSTAGE stage={stage} SHOWN")
        return 0
    k, d = ev["knee"], ev["derived"]
    w(f"KNKNEE stage={stage} fitted={_f(k['knee'], 4)} d0={_f(k['d0'], 2)} d_inf={_f(k['d_inf'], 2)} half={_f(k['half'], 2)} model_knee=[{k['r50']:.3f}, {_f(d['r90'], 3)}]")
    w(f"KNMODEL stage={stage} inputs eps={pk.EPS} sig2={pk.SIGMA2} W={_f(d['inp']['W'], 1)} srtt_ms={_f(d['inp']['srtt'], 2)} x_src={_f(d['inp']['x_src'], 1)} T_h={_f(d['T_h'], 2)}ms d_inf={_f(d['inp']['d_inf'], 2)}ms r_law={_f(d['r_law'], 4)}")
    for a, r, meas, mod in ev["model"]:
        err = (mod - meas) if (mod is not None and meas is not None) else None
        pct = (100 * err / meas) if (err is not None and meas) else None
        w(f"KNMODEL stage={stage} arm={a} r={_f(r, 4)} measured_ms={_f(meas, 2)} model_ms={_f(mod, 2)} err_ms={_f(err, 2)} err_pct={_f(pct, 1)}")
    w(f"KNMODEL stage={stage} derived r_star={_f(d['r_star'], 3)} D={d['D']} delta={d['delta']} G_unc={_f(d['G_unc'], 3)} G_pred={_f(d['G_pred'], 3)} G_ratio={_f(d['G_pred'] / d['G_unc'] if d['G_pred'] else None, 4)} (model value at the uncapped arm's inputs; not a measured goodput)")
    w(f"KNSTAGE stage={stage} SHOWN")
    return 0


def smoke(plan_id, path, out=sys.stdout):
    sj = _sj()
    stage = pk.PLAN_STAGE[plan_id]
    rows = sj.rows_of(path)
    bad = []
    for cell, _, arm, seed, _rep in pk.smoke_table(stage):
        rs = [r for r in rows if r["arm"] == arm and r["cell"] == cell]
        if not rs:
            bad.append(f"{arm}: no row at {cell}")
        elif rs[-1]["status"] != "VALID":
            bad.append(f"{arm}: {rs[-1]['status']} ({rs[-1]['void_why']})")
        else:      # a valid row whose model inputs cannot be read would end the stage NOT SHOWN after the whole session: the rehearsal must see it ([SPAN] needs RWM_DIAG and the unified span law)
            unread = [k for k in INPUT_KEYS if rs[-1].get(k) is None]
            if unread:
                bad.append(f"{arm}: unread model input(s) {', '.join(unread)}")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {plan_id}: {len(pk.smoke_table(stage))} rows valid (machine echo, [HOFF] gate=on, kc= kb= present, the turn echo, every capped row at or under its cap, RWM_DELTA unset, rho witness, every model input read)", file=out)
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
    print("STOPS-KN " + (" ".join(marks) if marks else "none"), file=out)
    return 0


def final(paths, out=sys.stdout):
    """-> 0. Reads each stage's score.txt and prints KN-FINAL per stage and the reported knee / model / AD lines. No decision: the session is reported only."""
    w = lambda s: print(s, file=out)  # noqa: E731
    status, lines = {}, []
    for p in paths:
        for ln in (open(p, errors="replace").read().splitlines() if os.path.exists(p) else []):
            m = re.match(r"KNSTAGE stage=(\w+) (.*)$", ln)
            if m:
                status[m.group(1)] = m.group(2)
            elif re.match(r"(KNKNEE|KNAD) ", ln) or re.match(r"KNMODEL stage=\w+ derived ", ln):
                lines.append(ln)
    for s in pk.STAGES:
        w(f"KN-FINAL stage={s} {status.get(s, 'NOT RUN (no score line)')}")
    for ln in lines:
        w(ln)
    w("KN-SESSION reported only: no label, no merge decision (docs/derivations/vm-knee-plan.md section 6)")
    return 0


def _read(p):
    try:
        return open(p, errors="replace").read()
    except OSError:
        return ""


def row_cmd(a):
    cell, arm, seed, rep, rc, wall, drv, cli, srv, cot, sha = a[:11]
    stage = pk.PLAN_STAGE[os.environ.get("LD_PLAN", "")]
    seat = pk.arm_seat(arm)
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
