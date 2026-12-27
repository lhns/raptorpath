#!/usr/bin/env python3
"""The stack session's row parser, witnesses and per-stage report (docs/derivations/reg-bbr-stack-promotion.md section 4); the battery (loopdiag_battery.sh, plans stG stC stA stR stP stM stL stDB stDR) and the
envelope (loopdiag_stack.sh) call it where plan 69 calls s69_score.py. Tables and specs are plan_stack.py's; the scorer is stack_score.py.

    s_stack.py row [<stX>] <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha>   one `P69ROW {json}` line (LD_SHA_<SEAT> = the seat's expected sha)
    s_stack.py score <stX> <ledger...>      the stage's report: rows, voids, per-cell medians, STOPS-STACK
    s_stack.py smoke <stX> <smoke.log>      PASS / FAIL criteria, then SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)
    s_stack.py stops <stX> <ledger...>      one line `STOPS-STACK count=<n> rows=<...>` (always rc 0)

Rows carry the `P69ROW` prefix (s69_score.rows_of reads them) and every field place41b_score / offbulk_rows read: mbps, cpu_cli, cpu_srv, cli_lag_E, srv_lag_E, bytes, inorder_mean, tick_span_s, src, truth_egress_p<i>, the
T-loss fields, `b48` (R2b) at G c2 / c8 (a reading) and at C (a witness), and the witnesses' readings in `w69`. Witnesses (registration section 4) become row voids:
  S and F1   the bbr_rs echo; [GATES] RWM_HOFF_GATE=1; with DIAG [HOFF] gate=on and hand_bind > 0 at G c2 / c8, A, R, M (VOID-INERT; at P hand_bind is a reading); fs_over > 0 is a STOP. F1 adds [GATES] RWM_HOFF_TIMER_WANTED=1 and, with DIAG, timer_wanted=1
  R4         (stage R, reported) the bbr_rs echo, [GATES] RWM_HOFF_GATE not 1 on either end, with DIAG no [HOFF] gate=on and no hand_bind requirement; the timer scrubbed as on B
  B, B2, Z   quinn's BBR echo, no gate=on, [GATES] RWM_HOFF_GATE not 1, no RWM_HOFF_TIMER_WANTED=1 (S carries none either: the scrub witness), no [QCC] block
  off Bulk   every arm: repair sent and used (cod > 0, fill_coded > 0); B, B2 and Z also rr_med > 0 (the median of [SPAN] rr=; the gate holds it at 0 on S / F1 / R4 rows that still send and use
             repair, 69b stage A); none can be read on the diagnostics-off DR rows, the rho echoes, the pacer echo at P and L, the RWM_DELTA echo at M
  stage D    [GATES] RWM_DIAG / RWM_RDIAG / RWM_RTOBS = 0 on both ends, no [DIAG] and no [HOFF] line, the controller echo and the [GATES] RWM_HOFF_GATE token still printed, both CPU fields"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_stack as ps  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import s67_score as s67  # noqa: E402
import s68_report as s68  # noqa: E402
import s69_score as s69  # noqa: E402
import stage3_parse as sp  # noqa: E402
import truth_check as tc  # noqa: E402
from threadp1_parse import inorder_delay_stats, last_tick_s  # noqa: E402

LABELS = ("VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-NOREPAIR-RX", "VOID-RHO")
INFRA, CRASH = s69.INFRA, s69.CRASH
STOCK_ECHO, BRS_ECHO = s69.STOCK_ECHO, s69.BRS_ECHO
INERT_CELLS = {("G", ps.C2), ("G", ps.C8), ("A", ps.C2), ("A", ps.C8), ("R", ps.C2), ("M", ps.C2)}      # where hand_bind > 0 must read on an S / F1 row (registration section 4); at P it is a reading (69b P rows 0.0011-0.0139: the gate is nearly idle there)
RR_ARMS = ("B", "Z")      # arm kinds whose rows must read rr_med > 0 off Bulk (B, B2, Z): the gate arms send and use repair with rr_med 0 (69b stage A, 12 / 12 S rows)
SHORT_CELLS = {("G", ps.C2), ("G", ps.C8), ("A", ps.C2), ("A", ps.C8), ("M", ps.C2)}      # the 600 MB rows: a last tick before 30 s is a void (41d's rule)
B48_WITNESS = ("C",)                                                                      # stage C: R2b and the exposure fields are row witnesses; at G c2 / c8 they are readings
B48_READ = {("G", ps.C2), ("G", ps.C8)}
_TW = re.compile(r"\btimer_wanted=(\d+)")
_WAKES = re.compile(r"\bowner_timer_wakes=(\d+)")


def _register():
    for a in ps.ARM_SEAT:
        pp.AFAM.setdefault(a, "CAND")      # place38_parse reads the gate family of an arm name; the stack's witnesses are this module's


_register()


def hoff_extras(cli, srv):
    """The F1 gauge: timer_wanted=1 on any [HOFF] line of either end, and the LAST owner_timer_wakes of each end's [HOFF] lines (the registration reads the server's; the sender's is kept beside it)."""
    def last_wakes(lines):
        v = [int(m.group(1)) for ln in lines if "[HOFF] t=" in ln for m in [_WAKES.search(ln)] if m]
        return v[-1] if v else None
    tw = any((_TW.search(ln) or [None, "0"])[1] == "1" for ln in list(cli) + list(srv) if "[HOFF] t=" in ln)
    return {"timer_wanted": tw, "wakes_cli": last_wakes(cli), "wakes_srv": last_wakes(srv)}


def reading(cli, srv, drv, row, nbytes, cell, arm):
    w = s69.reading(cli, srv, drv, row, nbytes, cell, arm)
    w.update(hoff_extras(cli, srv))
    w["timer_tok"] = {"cli": lc.gate_tok(cli, "RWM_HOFF_TIMER_WANTED"), "srv": lc.gate_tok(srv, "RWM_HOFF_TIMER_WANTED")}
    w["gate_echo"] = {"cli": lc.gate_tok(cli, "RWM_HOFF_GATE"), "srv": lc.gate_tok(srv, "RWM_HOFF_GATE")}
    wk = w["wakes_srv"] if w["wakes_srv"] is not None else w["wakes_cli"]
    w["wakes_gb"] = None if wk is None or not nbytes else wk / (nbytes / 1e9)      # the server's end when it prints [HOFF], else the sender's
    return w


def witness_problems(arm, stage, cell, w, diags_off, row=None):
    """-> [(label, text)] of the failed precondition witnesses of one row (registration section 4; this module's docstring)."""
    out = []
    kind = ps.ARM_KIND[arm]
    want_brs = kind in ("S", "F1")      # the gate arms
    want_cc = want_brs or kind == "R4"      # R4 is bbr_rs alone (RWM_QUIC_CC=bbr_rs, the gate off): the controller echo of S, the gate witnesses of B
    gate_tok = [w["gate_echo"]["cli"], w["gate_echo"]["srv"]]
    if want_cc and w["cc"] != "bbr_rs":
        out.append(("VOID-WITNESS", f"cc-echo={w['cc']} on {arm} (want bbr_rs: 'burst-robust BBR' on the client)"))
    if not want_cc and w["cc"] != "bbr":
        out.append(("VOID-WITNESS", f"cc-echo={w['cc']} on {arm} (want quinn's BBR: 'quinn congestion controller: BBR' on the client)"))
    if want_brs:
        if gate_tok != ["1", "1"]:
            out.append(("VOID-WITNESS", f"[GATES] RWM_HOFF_GATE={gate_tok[0]}/{gate_tok[1]} on {arm} (want 1 on both ends)"))
    else:
        if "1" in gate_tok:
            out.append(("VOID-WITNESS", f"[GATES] RWM_HOFF_GATE=1 on {arm}"))
    tt = [w["timer_tok"]["cli"], w["timer_tok"]["srv"]]
    if kind == "F1":
        if tt != ["1", "1"]:
            out.append(("VOID-WITNESS", f"[GATES] RWM_HOFF_TIMER_WANTED={tt[0]}/{tt[1]} on {arm} (want 1 on both ends)"))
    elif "1" in tt:
        out.append(("VOID-WITNESS", f"[GATES] RWM_HOFF_TIMER_WANTED=1 on {arm} (a leaked F1 arm: the shell's env reached the row)"))
    if not want_cc and w["qcc_block"]:
        out.append(("VOID-WITNESS", f"qcc-block-on-{arm} (a stock-BBR row prints no [QCC])"))
    if not diags_off:
        if want_brs:
            if w["gates"] != ["on"]:
                out.append(("VOID-WITNESS", f"gate-not-on gates={w['gates']} hoff_lines={w['hoff_lines']} on {arm}"))
            if w["fs_over"] is None:
                out.append(("VOID-WITNESS", f"fs-over-unreadable on {arm}"))
            if (stage, cell) in INERT_CELLS and not (w["hand_bind"] or 0) > 0:
                out.append(("VOID-INERT", f"hand_bind={w['hand_bind']} on {arm} at {stage}/{cell} (want > 0)"))
            if kind == "F1" and not w["timer_wanted"]:
                out.append(("VOID-WITNESS", f"no [HOFF] line carries timer_wanted=1 on {arm}"))
        elif "on" in w["gates"]:
            out.append(("VOID-WITNESS", f"[HOFF] gate=on on {arm}"))
        if stage in ps.OFF_BULK and stage != "DR":      # repair sent and used on every arm (the diagnostics-off DR rows print no [DIAG] / [SPAN] / [RFA] to read them from)
            if not (w.get("cod") or 0) > 0:
                out.append(("VOID-NOREPAIR", f"no repair sent on {arm}: cod={w.get('cod')}"))
            if kind in RR_ARMS and not (w.get("rr_med") or 0) > 0:
                out.append(("VOID-NOREPAIR", f"repair rate never above 0 on {arm}: rr_med={w.get('rr_med')} (the median of [SPAN] rr=)"))
            if not (w.get("fill_coded") or 0) > 0:
                out.append(("VOID-NOREPAIR-RX", f"repair not used at the receiver on {arm}: fill_coded={w.get('fill_coded')}"))
    else:      # stage D: the diagnostics switch is read from [GATES] on both ends and from the line counts
        for end in ("cli", "srv"):
            bad = [f"{k}={w['gate_tok'][end][k]}" for k in s69.DIAG_GATES if w["gate_tok"][end][k] != "0"]
            if bad:
                out.append(("VOID-WITNESS", f"diag-switch-off: [GATES] {' '.join(bad)} on {end} (want 0)"))
        if w["n_diag"] or w["n_hoff"]:
            out.append(("VOID-WITNESS", f"diag-switch-off: {w['n_diag']} [DIAG] and {w['n_hoff']} [HOFF] lines on a diagnostics-off row"))
        if w.get("cpu_cli_gb") is None or w.get("cpu_srv_gb") is None:
            out.append(("VOID-WITNESS", f"null-cpu cli={w.get('cpu_cli_gb')} srv={w.get('cpu_srv_gb')}"))
    if stage in ps.OFF_BULK and not (w.get("wr_cli") is True and w.get("wr_srv") is True):
        out.append(("VOID-RHO", f"[DPRICE] lambda=inf cli={w.get('wr_cli')} srv={w.get('wr_srv')} (want true on both ends)"))
    if stage in ps.PACED and not w.get("pace_ok"):
        out.append(("VOID-WITNESS", f"pacer echo ({w.get('pace_echo')}, gate {w.get('pace_gate_cli')})"))
    if stage == "M" and w.get("delta_echo") != "0.05":
        out.append(("VOID-WITNESS", f"RWM_DELTA echo {w.get('delta_echo')} (want 0.05)"))
    if stage == "G" and row is not None and not row.get("dnf") and not diags_off:
        nulls = null_fields(row)
        if nulls:
            out.append(("VOID-WITNESS", "null-clause-field:" + ",".join(nulls)))
    return out


def _cum_ticks(cli):
    """[(t, src_sent, cod_sent, src_acked)] of the sender's [DIAG] ticks: `cum=<source sent>/<coded sent>/<source cumulative in-order acked>`."""
    out = []
    for ln in cli:
        if ln.startswith("[DIAG]"):
            mt, mc = re.search(r" t=([\d.]+)s", ln), re.search(r" cum=(\d+)/(\d+)/(\d+)", ln)
            if mt and mc:
                out.append((float(mt.group(1)), int(mc.group(1)), int(mc.group(2)), int(mc.group(3))))
    return out


def _at(tk, k, t):
    """The cumulative series k (1 source sent, 2 coded sent, 3 source acked) at time t: linear between the two ticks around t, None when t is outside the ticks (a tick series that starts after t or ends before it reads nothing)."""
    if not tk or t < tk[0][0] or t > tk[-1][0]:
        return None
    for a, b in zip(tk, tk[1:]):
        if a[0] <= t <= b[0]:
            return a[k] if b[0] == a[0] else a[k] + (b[k] - a[k]) * (t - a[0]) / (b[0] - a[0])
    return float(tk[-1][k])


def r_readings(cli):
    """Stage R's reported per-row readings from the sender's [DIAG] ticks (never scored): source symbols sent and acked (the cumulative in-order ack) at t = 2 s and 5 s, the steady source rate over 5-11 s (source symbols
    per second), and the WHOLE-row coded share cod / (cod + src) over every tick including start-up (the scored coded_share reads t >= 5 s only and missed the start-up repair)."""
    tk = _cum_ticks(cli)
    out = {k: _at(tk, i, t) for k, i, t in (("src_t2", 1, 2.0), ("ack_t2", 3, 2.0), ("src_t5", 1, 5.0), ("ack_t5", 3, 5.0))}
    s5, s11 = _at(tk, 1, 5.0), _at(tk, 1, 11.0)
    out["src_rate_5_11"] = None if s5 is None or s11 is None else (s11 - s5) / 6.0
    out["coded_share_whole"] = None if not tk or tk[-1][1] + tk[-1][2] <= 0 else tk[-1][2] / (tk[-1][1] + tk[-1][2])
    return out


def null_fields(row):
    """The v3 clause keys (scored and reported) a stage-G row lacks: a LIVE row without one would be a neutral rank fill (unread_rows)."""
    cell = row["cell"]
    return sorted({k for _, k, _ in pb.clause_defs(cell, "v3") + pb.reported_defs(cell, "v3") if pb.value(row, cell, k) is None})


def stop_of(arm, w, diags_off):
    """-> the STOP / fault readings of an S / F1 row (never a void): fs_over > 0 (the gate leaked), a gate-missing fault."""
    if ps.ARM_KIND[arm] not in ("S", "F1") or diags_off:
        return []
    return s69.stop_of("G", w)


def row_of(plan_id, cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None):
    st = ps.PLAN_STAGE[plan_id]
    seat = ps.seat_of(plan_id, arm)
    kind = ps.ARM_KIND[arm]
    diags_off = arm in ps.DIAG_OFF_ARMS
    hint = ps.STAGE_HINT[st]
    sp.ARM_SPEC[arm] = ("window", "Rlc", hint, "ACTIVE")
    row = pp.make_row(cell, arm, seed, rep, rc, wall, drv, cli, srv, int(cot or 0), sha, "def")
    row["plan69"], row["plan"], row["stage"], row["seat"] = True, plan_id, st, seat
    row["slot"] = int(os.environ["LD_ROW_SLOT"]) if os.environ.get("LD_ROW_SLOT", "").isdigit() else None      # the binary slot the row ran from (the battery's per-group fresh copy of the seat's binary) and its path
    row["bin_path"] = os.environ.get("LD_ROW_BIN") or None
    spec = ps.armspec(plan_id, cell, arm)
    row["bytes"] = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_ROW_BYTES") else (spec[0] if spec else None)
    if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"] and any(s67.REALTIME_ECHO in ln for ln in cli)
            and any(s67.REALTIME_ECHO in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
        row["problems"].remove("window-line-missing-on-window")      # a Realtime row never prints the reliable-window line (plan 59's rule)
        if row["status"] == "WITNESS-FAIL" and not row["problems"]:
            row["status"] = "LIVE"
    stt = inorder_delay_stats(cli)
    row["inorder_mean"] = stt["mean"] * 1e3 if stt else None
    row["inorder_p95"] = stt["p95"] * 1e3 if stt else None
    row["tick_span_s"] = last_tick_s(cli)
    w = reading(cli, srv, drv, row, row["bytes"], cell, arm)
    r7 = s67.readings(cli, srv, samples=False)
    w["wr_cli"], w["wr_srv"], w["pace_echo"], w["pace_gate_cli"] = r7.get("wr_cli"), r7.get("wr_srv"), r7.get("pace_echo"), r7.get("pace_gate_cli")
    w["fill_coded"], w["rr_med"] = r7.get("fill_coded"), r7.get("rr_med")
    if st == "R":
        row["r_read"] = r_readings(cli)      # reported at stage R on every arm
    row.update(tc.iown_fields(cli, srv))      # the engine's datagram loss on a single-path row (the T-loss truth; [TRUTH] over every packet over-reads at low rate)
    tok = [x.split("=", 1)[1] for x in (spec[3] if spec else []) if x.startswith("RWM_PERF_RATE_MBIT=")]
    w["pace_ok"] = True if st not in ps.PACED else (bool(w["pace_echo"]) and bool(tok) and w["pace_gate_cli"] == tok[0])
    w["delta_echo"] = lc.gate_tok(cli, "RWM_DELTA") if st == "M" else None
    probs = witness_problems(arm, st, cell, w, diags_off, row)
    if (st, cell) in B48_READ or st in B48_WITNESS:      # R2b per row (the max over active legs); at C its problems are witnesses, at G c2 / c8 a reading
        try:
            import bbr48_score
            row["b48"], p48 = bbr48_score.row_readouts(cli, srv, cell, "CAND" if kind in ("S", "F1") else "BASE")
            if st in B48_WITNESS:
                probs += [("VOID-WITNESS", "b48:" + x) for x in p48]
        except Exception as e:
            row["b48"], row["b48_error"] = None, f"{type(e).__name__}: {e}"
            if st in B48_WITNESS:
                probs.append(("VOID-WITNESS", "b48-unreadable:" + type(e).__name__))
    row["w69"], row["stop69"] = w, stop_of(arm, w, diags_off)
    row["wakes_gb"], row["hand_bind"], row["timer_wanted"] = w["wakes_gb"], w["hand_bind"], w["timer_wanted"]
    row["void69"] = sorted({lab for lab, _ in probs})
    sha_p = s69.sha_problems(seat, sha)
    dnf = bool(row.get("dnf"))
    cur = row["status"]
    if sha_p:
        row["problems"].extend(sha_p)
        row["status"] = cur if cur in INFRA + CRASH else "VOID-SEAT"
    elif cur in INFRA + CRASH:
        pass
    elif cur == "WITNESS-FAIL" and not dnf:      # make_row's own witness failure (a gauge or pipe echo): the same replaceable void
        row["status"] = "VOID-WITNESS"
        row["problems"].extend(f"{lab}: {txt}" for lab, txt in probs)
    elif probs and not dnf:
        row["problems"].extend(f"{lab}: {txt}" for lab, txt in probs)
        row["status"] = sorted((lab for lab, _ in probs), key=LABELS.index)[0]
    elif cur == "LIVE" and not dnf and (st, cell) in SHORT_CELLS and row["tick_span_s"] < pb.MIN_TICK_S:
        row["status"] = "VOID-SHORT"
        row["problems"].append(f"short-row last-tick={row['tick_span_s']}s (< {pb.MIN_TICK_S:g} s)")
    return row


def error_row(plan_id, cell, arm, seed, rep, rc, e):
    return {"plan69": True, "plan": plan_id, "cell": cell, "arm": arm, "store": "def", "seed": str(seed), "rep": int(rep), "rc": int(rc) if str(rc).lstrip("-").isdigit() else 1,
            "status": "NO_DATA", "problems": [f"parser-error {type(e).__name__}: {e}"], "dnf": None, "w69": {}, "stop69": [], "mbps": None, "cpu_cli": None, "cpu_srv": None}


# ── stage reports, stops, smoke ──
def final_rows(rows):
    """The last row of every slot (a replacement supersedes its void), in first-seen order."""
    final = {}
    for r in rows:
        final[(r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))] = r
    return list(final.values())


def stop_rows(rows_all):
    """-> [(row, [reasons])]: fs_over > 0 on any S / F1 row run (a voided original included). A gate-missing fault counts on the FINAL row of a replaced slot only (as plan 69)."""
    return s69.stop_rows(rows_all)


def stops_line(paths):
    rows = [r for p in paths for r in s69.rows_of([p])[0]]
    st = stop_rows(rows)
    return f"STOPS-STACK count={len(st)} rows=" + (";".join(f"{r['cell']}/{r['arm']}/s{r['seed']}/r{r['rep']}:{'+'.join(rs)}" for r, rs in st) or "none")


def _med(v):
    v = sorted(x for x in v if isinstance(x, (int, float)))
    return None if not v else (v[len(v) // 2] if len(v) % 2 else 0.5 * (v[len(v) // 2 - 1] + v[len(v) // 2]))


def stage_report(plan_id, paths, out=print):
    stage = ps.PLAN_STAGE[plan_id]
    rows = [r for p in paths for r in s69.rows_of([p])[0]]
    fin = final_rows(rows)
    out(f"STACKREPORT stage={stage} plan={plan_id} rows={len(rows)} slots={len(fin)}")
    labs = {}
    for r in rows:
        for lab in r.get("void69") or []:
            labs[lab] = labs.get(lab, 0) + 1
    out(f"STACKVOIDS {labs or 'none'}")
    for cell in sorted({r["cell"] for r in fin}):
        for arm in ps.cell_arms(stage, cell):
            rs = [r for r in fin if r["cell"] == cell and r["arm"] == arm]
            if not rs:
                continue
            lv = [r for r in rs if r["status"] == "LIVE" and not r.get("dnf")]
            f = lambda k: _med([rw.clause_value(r, k) for r in lv])      # noqa: E731
            wk = _med([r.get("wakes_gb") for r in lv])
            hb = _med([r.get("hand_bind") for r in lv])
            out(f"STACKCELL {stage}/{cell} arm={arm} rows={len(rs)} live={len(lv)} statuses={sorted({r['status'] for r in rs})} goodput={f('goodput')} cpu_cli/GB={f('cpu_cli/GB')} cpu_srv/GB={f('cpu_srv/GB')} "
                f"inorder={f('inorder_delay_mean')} hand_bind={hb} owner_wakes/GB={wk}")
    out(stops_line(paths))
    return 0


def smoke(plan_id, path, out=print):
    stage = ps.PLAN_STAGE[plan_id]
    rows = s69.rows_of([path])[0]
    got = {(r["cell"], r["arm"]): r for r in rows}
    want = [(c, a) for c, _, a, _, _ in ps.plan(plan_id, True)]
    bad = []

    def crit(name, fails):
        out(("PASS " if not fails else "FAIL ") + name + ("" if not fails else ": " + "; ".join(fails)))
        bad.extend(fails)
    out(f"SMOKESTACK {plan_id} rows={len(rows)}/{len(want)}")
    crit("every smoke row ran", [f"{c} {a}: no row" for c, a in want if (c, a) not in got])
    rs = [got[k] for k in want if k in got]
    crit("every smoke row is LIVE with every witness read (controller echo, [GATES] tokens, the gate and hand_bind on S / F1, repair off Bulk, rho, pacer, RWM_DELTA)", [f"{r['cell']} {r['arm']}: {r['status']} {r['problems']}" for r in rs if r["status"] != "LIVE"])
    crit("no STOP reading on any smoke row (fs_over > 0, a gate fault)", [f"{r['cell']} {r['arm']}: {r['stop69']}" for r in rs if r.get("stop69")])
    crit("bin_sha matches the row's seat", [f"{r['cell']} {r['arm']}: {x}" for r in rs for x in r.get("problems") or [] if x.startswith("bin-sha")])
    crit("every row ran from its group's binary slot (<slot root>/slot-<j>/raptorpath, j = plan_stack.py slot <stage> 0 <arm>)",
         [f"{r['cell']} {r['arm']}: slot {r.get('slot')} path {r.get('bin_path')}" for r in rs if r.get("slot") != ps.slot_map(stage, 0)[r["arm"]] or not (r.get("bin_path") or "").endswith(f"/slot-{r.get('slot')}/raptorpath")])
    if stage == "G":
        crit("every v3 clause field (scored and reported) is non-null on every G smoke row (18 scored over the four cells)", [f"{r['cell']} {r['arm']}: null {null_fields(r)}" for r in rs if not r.get("dnf") and null_fields(r)])
        crit("R2b is read (b48) on every smoke row at G c2 / c8", [f"{r['cell']} {r['arm']}: b48 {r.get('b48_error') or 'unread'}" for r in rs if (r["cell"] in (ps.C2, ps.C8)) and (r.get("b48") or {}).get("r2b") is None])
        crit("the 600 MB rows carry their size", [f"{r['cell']} {r['arm']}: bytes={r.get('bytes')}" for r in rs if r["cell"] in (ps.C2, ps.C8) and r.get("bytes") != plan69_bytes()])
    elif stage in ps.OFF_BULK and stage != "DR":
        crit("every family clause field is non-null on every smoke row", [f"{r['cell']} {r['arm']}: null {c}" for r in rs for c in (rw.PACED_CLAUSES if stage in ps.PACED else rw.SCORED_CLAUSES) if not r.get("dnf") and rw.clause_value(r, c) is None])
    if stage == "C":
        def unread(r):
            b = r.get("b48") or {}
            miss = [k for k in ("span_s", "r2b") if b.get(k) is None]
            if r["arm"] == "S":
                qc = b.get("qcc") or []
                miss += [f"leg{i}.{k}" for i, q in enumerate(qc) for k in ("qrn_last", "qmin_us_last") if q.get(k) is None] + ([] if qc else ["qcc"])
            return miss
        crit("a B and an S row at each C cell: R2b and the span read, and on S qrn and the last qmin_us parsed per leg", [f"{r['cell']} {r['arm']}: unread {unread(r)}" for r in rs if unread(r)])
        crit("the rows are 5 GB rows", [f"{r['cell']} {r['arm']}: bytes={r.get('bytes')}" for r in rs if r.get("bytes") != ps.plan69.BYTES_C])
    if stage in ("DB", "DR"):      # registration section 2: the rehearsal must show both echoes on a diagnostics-off row, or stage D aborts
        def bad_off(r):
            w = r["w69"]
            want_cc = "bbr_rs" if ps.ARM_KIND[r["arm"]] in ("S", "F1") else "bbr"
            return not (w.get("cc") == want_cc and w["gate_echo"]["cli"] is not None and all(w["gate_tok"][e][k] == "0" for e in ("cli", "srv") for k in s69.DIAG_GATES) and not w.get("n_diag") and not w.get("n_hoff")
                        and w.get("cpu_cli_gb") is not None and w.get("cpu_srv_gb") is not None and (ps.ARM_KIND[r["arm"]] != "F1" or w["timer_tok"]["cli"] == "1"))
        crit("a diagnostics-off row of each arm shows the controller echo, the [GATES] line (RWM_HOFF_GATE, RWM_HOFF_TIMER_WANTED on F1off, RWM_DIAG / RWM_RDIAG / RWM_RTOBS all 0 on both ends), no [DIAG], no [HOFF] and both CPU fields",
             [f"{r['cell']} {r['arm']}: echo={r['w69'].get('cc')} gate={r['w69'].get('gate_echo')} gates={r['w69'].get('gate_tok')} n_diag={r['w69'].get('n_diag')} n_hoff={r['w69'].get('n_hoff')} cpu={r['w69'].get('cpu_cli_gb')}/{r['w69'].get('cpu_srv_gb')}"
              for r in rs if r["w69"] and bad_off(r)] + ([] if len([r for r in rs if r["arm"] in ps.DIAG_OFF_ARMS]) == 3 else ["not three diagnostics-off rows"]))
    if bad:
        out("SMOKE-FAIL " + "; ".join(bad))
        return 1
    out("SMOKE-PASS")
    return 0


def plan69_bytes():
    return ps.plan69.BYTES_BIG


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        plan_id, a = (a[0], a[1:]) if a and a[0] in ps.PLAN_STAGE else (os.environ.get("LD_PLAN", ""), a)      # the battery passes no plan: LD_PLAN is the stage's token
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = a[9] if len(a) > 9 else 0
        sha = a[10] if len(a) > 10 else None
        try:
            r = row_of(plan_id, cell, arm, seed, rep, rc, wall, lc.read(drv), lc.read(cli), lc.read(srv), cot, sha)
        except Exception as e:      # never raise: a parser that dies deletes the rows the abort accounting is made of
            r = error_row(plan_id, cell, arm, seed, rep, rc, e)
        print("P69ROW " + json.dumps(r, sort_keys=True, default=str))
        return 0
    if cmd == "score":
        return stage_report(a[0], a[1:])
    if cmd == "smoke":
        return smoke(a[0], a[1])
    if cmd == "stops":
        print(stops_line(a[1:]))
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
