#!/usr/bin/env python3
"""The off-Bulk guard's row parser, witnesses and per-stage report (docs/derivations/guard-offbulk.md offbulk-v2, section 4.1); the battery (loopdiag_battery.sh, plans obA obR obP obM obL obE obC) and the
envelope (loopdiag_offbulk.sh) call it where plan 69 calls s69_score.py. The tables and specs are plan_offbulk.py's (the registration is the file LD_OB_REG names); the scorer is offbulk_family.py.

    s_offbulk.py row [<obX>] <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha>   one `P69ROW {json}` line (LD_SHA_<SEAT> = the seat's expected sha)
    s_offbulk.py score <obX> <ledger...>      the stage's report: rows, voids, per-stage-cell readings (the family scorer on this stage alone), STOPS-OB
    s_offbulk.py smoke <obX> <smoke.log>      PASS / FAIL criteria, then SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)
    s_offbulk.py gjson <score.txt> <ld.log>   the Bulk 41d stage's guard.txt facts as json
    s_offbulk.py g1r16 <ledger...>            stage G's rule-16 reading of the c2 clause (OBG1-RULE16: axis, headroom, S / B ratio; reported, bound unset)
    s_offbulk.py stops <ledger...>            the STOPS-OB line alone (the envelope's stop sidecar)
Rows carry the `P69ROW` prefix and the s69_score.rows_of loader reads them. Row fields beyond plan 69's: law {<token>: last [DIAG] value}, bind {<gauge>: post-boot bind fraction}, tcount_ratio (tcount.py, c2),
w69.fill_coded / rr_med (BASE's repair witnesses, 4.1). Witnesses (plan_offbulk.witness_problems): BASE sent AND used repair (BASE only), the law gauge ran (both arms), rho, pacer, RWM_DELTA echo.
Machine (ADR-0086): the plans are the `new` machine (bbr_rs + the hand-off gate, run with NO pin). The row reads its own echo (machine_witness.problems over both endpoints' [GATES] RWM_HOFF_GATE and controller echo,
the arm's own RWM_QUIC_CC / RWM_HOFF_GATE on top) and a disagreement VOIDs it (VOID-MACHINE-ROW, replaced once like any witness void). LD_MACHINE unset aborts (ABORT-MACHINE, rc 3): no default.
STOP: fs_over > 0 on any row of a gate-on machine (any stage, a voided original included) is a STOP row; `STOPS-OB count=<n> rows=<cell/arm/seed/rep:fs_over=..>` is the stop record, and the guard withholds PASS on it
(offbulk_guard `stops` flag). A gate-on row whose fs_over cannot be read (no [HOFF] line) is a VOID-WITNESS, so a stop cannot hide behind a missing line. hand_bind is read per row and printed per cell (OBHAND), never scored."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import machine_witness as mw  # noqa: E402
import offbulk_b1 as b1  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_offbulk as po  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import s67_score as s67  # noqa: E402
import s69_score as s69  # noqa: E402
import stage3_parse as sp  # noqa: E402
import tcount  # noqa: E402
import truth_check as tc  # noqa: E402
from threadp1_parse import inorder_delay_stats, last_tick_s  # noqa: E402

LABELS = ("VOID-MACHINE-ROW", "VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-NOREPAIR-RX", "VOID-RHO")
INFRA, CRASH = s69.INFRA, s69.CRASH
C2_ONLY = "c2-100"
CUM_BINDS = ("rwz", "swp")      # the bounds whose bind gauge is a cumulative binds/calls/mass triple


def _register():
    for a in ("B", "C", "Z", "G", "P", "B0", "K") + tuple(po.TWIN_ARMS) + po.C_ARMS:
        pp.AFAM.setdefault(a, "CAND")      # place38_parse reads the gate family of an arm name (plan 69's s69_score._register does the same for its arms): the off-Bulk arms carry no gate arm


_register()


def _hint(stage, arm):
    if stage == "C":
        import plan51
        return plan51.arm_hint(arm)
    return po.STAGE_HINT[stage]


def machine_problems(cli, srv, arm_env):
    """The row's machine witness (ADR-0086), read from the row's own logs: the [GATES] RWM_HOFF_GATE token and the controller echo of BOTH endpoints against the declared machine (LD_MACHINE; unset aborts) with the
    arm's own RWM_QUIC_CC / RWM_HOFF_GATE on top. The off-Bulk stages carry no controller arm, so the declared machine's echo is the one every row must show. -> [("VOID-MACHINE-ROW", text)]"""
    mach = mw.declared()
    return [("VOID-MACHINE-ROW", t) for t in mw.problems(mach, cli, srv, arm_env)]


RE_RJ_DEAD = re.compile(r"\bdead_tx:(\d+),dead_rx:(\d+)")
RE_RJ_DEATHS = re.compile(r"\bleg\d+=gen:\d+,deaths:(\d+)")


def dead_closes(cli, srv):
    """-> {"tx": n, "rx": n, "deaths": n, "total": tx + rx} or None: the sums over every leg of the last `[RJ]` line of each end (a build without the fields, or an end with no rejoin event, reads 0; `deaths` is the
    leg-death counter of the same lines, reported beside the DEAD closes). None when NEITHER log has any content: a row with no log is UNREAD, never a zero."""
    logs = [log if isinstance(log, str) else "\n".join(log or []) for log in (cli, srv)]
    if not any(t.strip() for t in logs):
        return None
    out = {"tx": 0, "rx": 0, "deaths": 0}
    for txt in logs:
        last = [ln for ln in re.sub(r"\x1b\[[0-9;]*m", "", txt).splitlines() if "[RJ]" in ln]
        if last:
            for m in RE_RJ_DEAD.finditer(last[-1]):
                out["tx"] += int(m.group(1))
                out["rx"] += int(m.group(2))
            for m in RE_RJ_DEATHS.finditer(last[-1]):
                out["deaths"] += int(m.group(1))
    out["total"] = out["tx"] + out["rx"]
    return out


def symbol_size_echo(cli):
    """The start-up echo `symbol_size=` of the client log (net/mod.rs, the TUN-MTU clamp line), or None. ANSI escapes sit around the `=`; `local_symbol_size=` and `peer_symbol_size=` do not match."""
    m = re.search(r"\bsymbol_size=(\d+)", re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(cli) if isinstance(cli, (list, tuple)) else (cli or "")))
    return int(m.group(1)) if m else None


def row_of(plan_id, cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None, wire=None):
    reg = po.reg_from_env()
    mach = mw.declared()      # ABORT-MACHINE (rc 3) when LD_MACHINE is unset: the scorer never guesses the machine
    stage = po.STAGE_OF_PLAN[plan_id]
    seat = "CAND" if stage == "C" else po.seat_of(arm)
    hint = _hint(stage, arm)
    sp.ARM_SPEC[arm] = ("window", "Rlc", hint, "ACTIVE")
    tcell = po.topo_cell(cell)      # TF's f200 / f400 are labels of a burst source on the c2-100 topology: the shared parsers read the topology
    row = pp.make_row(tcell, arm, seed, rep, rc, wall, drv, cli, srv, int(cot or 0), sha, "def")
    row["cell"] = cell
    row["dead_closes"] = dead_closes(cli, srv)      # on EVERY row with logs, a void included (rec-liveness-oneway-gap: the DEAD closes either end sent or read, [RJ] dead_tx / dead_rx; None = no log = UNREAD)
    row["plan69"], row["plan"], row["stage"], row["seat"] = True, plan_id, stage, seat
    if os.environ.get("LD_ROW_SLOT", "").isdigit():      # `order: randomised`: the binary slot the row ran from (absent keys otherwise: the cyclic form's rows are unchanged)
        row["slot"], row["bin_path"] = int(os.environ["LD_ROW_SLOT"]), os.environ.get("LD_ROW_BIN") or None
    spec = po.armspec_of(reg, plan_id, cell, arm)
    arm_env = list(spec[3]) if spec else []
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
    w = s69.reading(cli, srv, drv, row, row["bytes"], tcell, arm)
    r7 = s67.readings(cli, srv, samples=False)
    w["wr_cli"], w["wr_srv"], w["pace_echo"], w["pace_gate_cli"] = r7.get("wr_cli"), r7.get("wr_srv"), r7.get("pace_echo"), r7.get("pace_gate_cli")
    w["fill_coded"], w["rr_med"] = r7.get("fill_coded"), r7.get("rr_med")
    w["ack_merge"], w["release_1to1"] = lc.gate_tok(cli, "RWM_ACK_MERGE"), lc.gate_tok(cli, "RWM_RELEASE_1TO1")      # [GATES]: the changed charge / release paths are defined under ack merge on and the 1-to-1 release off
    w["symbol_size"] = symbol_size_echo(cli)      # witness `symbol-size` (reg-rt-symbol-1200)
    if arm in po.TWIN_ARMS:      # R2's twins (stage E): the account lines the R2-HOLD readings come from
        for k in ("acct", "acct_rx", "acct_U", "acct_label", "acct_identity", "acct_delivered"):
            w[k] = r7.get(k)
    law = reg.get("law")
    members = reg.get("members") or []
    if members:      # a batch: every member's gauge on every row it prints on (6.1); w["law"] is the last member's, the one S adds over S-1
        def _val(spec):
            tok = spec.get("base_token") if (spec.get("base_token") and arm == "B") else spec["token"]      # BASE's own token for the same quantity (`p0:infl=`), not an assumed zero
            if b2.is_member_token(spec["token"]):      # batch 2's counters: one print format table (offbulk_b2.MEMBER_TOKENS), the line and the side it is on
                return b2.read_member_token(spec["token"], cli, srv, spec.get("field"))
            if spec.get("stat") in ("median", "max"):      # the row statistic of a level gauge (`infl=`: the post-boot median, 5 s on): the last tick is the drained count at the row's end
                return b1.row_stat(cli, tok, spec["stat"])
            return og.read_field(cli, tok, spec.get("field")) if "<i>" in tok or spec.get("field") else og.read_token(cli, tok)
        row["law"] = {}
        for m in members:
            row["law"][m["law"]["key"]] = _val(m["law"])
            if m["law"].get("ran_via"):      # "ran" is another reading: the changed charge paths fired on the row (retransmits; the margin half has no token and is reported unread)
                if m["law"]["ran_via"] == "start-join":      # ADR-0089: the client's [START] lines (every leg joined at attempt 1 on an all-up row)
                    cw = b1.start_witness(cli)
                    row["law"][m["law"]["ran_key"]] = cw["ran"]
                    row["start_witness"] = cw
                else:
                    cw = b1.charge_witness(cli)
                    row["law"][m["law"]["ran_key"]] = cw["ran"]
                    row["charge_witness"] = cw
            if m["law"].get("stat") == "median":
                row["law"][m["law"]["key"] + "^max"] = b1.row_stat(cli, m["law"]["token"], "max")      # the row's maximum beside its median (reported)
            for c in m.get("conds") or []:
                row["law"][c["key"]] = _val(c)
        w["law"] = row["law"][members[-1]["law"]["key"]]
    elif law:
        if b2.is_member_token(law["token"]):      # a counter or share on the sender's lines (`qidr=` on [QCC], `stall=` on [ETA]): offbulk_b2.MEMBER_TOKENS; a BASE that never prints it reads None (the registered BASE reading, 0)
            v = b2.read_member_token(law["token"], cli, srv, law.get("field"))
        else:
            v = b1.row_stat(cli, law["token"], law["stat"]) if law.get("stat") else og.read_token(cli, law["token"])      # a level gauge (`infl=`): the post-boot median, as a batch member's
        row["law"] = {law["token"].rstrip("="): v}
        w["law"] = v
    fx = reg.get("fixes_input")
    if po.wants_wire(reg) and stage == "A" and cell == po.WIRE_CELL:      # the windowed clause is read at A c8 leg 0 only (loss-feed doc 9); every arm is sampled there (the load of the sampler is then the same on all of them)
        import offbulk_windows
        tw = offbulk_windows.windows(cli, wire or [])      # the sidecar `<row>-wire.txt` beside the drv log (the driver's per-tick wire counts, owed): absent -> UNREAD, share None, never a pass
        row["twin_share"], row["twin_unread"] = tw["share"], tw["unread"]
        row["twin_nq"], row["twin_nw"], row["twin_ndil"], row["twin_cov"], row["twin_lag"] = tw["n_qualifying"], tw["n_windows"], tw["n_diluted"], tw["coverage"], tw["lag_s"]
        row["twin_rtt"], row["twin_wrtt"], row["twin_period"] = tw["rtt_ms"], tw["wrtt_ms"], tw["period_s"]
        if tw["wrtt_ms"] is not None:      # the A/A measures which lag is right: the same row read with wrtt as the lag, REPORTED (never scored)
            row["twin_share_wrtt"] = offbulk_windows.windows(cli, wire or [], lag_s=min(offbulk_windows.LAG_MAX_S, tw["wrtt_ms"] / 1000.0))["share"]
        ws = offbulk_windows.wire_series(wire or [], 0)      # the sampler's own null check (the rehearsal reads it): samples, and the egress they saw
        row["wire_n"], row["wire_egress"] = len(ws), (ws[-1][1] - ws[0][1]) if ws else 0
        row["wire_ticks"] = sum(1 for x in (wire or []) if x.startswith("TICK "))
    if reg.get("idle_witness"):      # the leg-rejoin guard's idle witness: what the `[RJ]` readout says at both ends of the row (reported by stage_report, never a verdict)
        import offbulk_rj
        row["rj"] = offbulk_rj.merge(offbulk_rj.read_rj(cli), offbulk_rj.read_rj(srv))
    row["bind"] = {g.rstrip("="): og.bind_fraction(cli, g) for _, g in (reg.get("bounds") or []) if g and g.rstrip("=") not in CUM_BINDS}
    row["bindx"] = {}
    for _, g in (reg.get("bounds") or []):      # a cumulative bind gauge (rwz=, swp=): delta binds / delta calls plus the mass, per path (offbulk_b1.cum_bind); row["bind"] holds the row's combined fraction
        if g and g.rstrip("=") in CUM_BINDS:
            cb = b1.cum_bind(cli, g.rstrip("="))
            row["bindx"][g.rstrip("=")] = cb
            row["bind"][g.rstrip("=")] = None if cb is None else cb["frac"]
    if row["bindx"]:
        row["copa_cap"] = b1.copa_cap(cli)      # reported as GUARD-BIND copa-cap, never a class
    if "IFD-ID" in (po.fixes_of(reg) or ()) and arm != reg.get("base_arm", "B") and po.prints_ifd(reg, arm):      # the arms that print ifd= (S-1 and S); B is not read
        row["ifd_id"] = b1.ifd_id(cli)
    row.update(tc.iown_fields(cli, srv))      # the engine's datagram loss on a single-path row (truth_check: the T-loss truth; [TRUTH] over every packet over-reads at low rate)
    if cell == C2_ONLY:
        tcr = tcount.read_tcount(cli)      # one quantity on every arm: infl / sout on flat pairs (count > 100 at both ticks); reported, no band (no ifd branch)
        row["tcount_ratio"], row["tcount_pairs"] = tcr["ratio"], tcr["pairs"]
    if stage in po.PACED or stage == "TH":
        tok = [x.split("=", 1)[1] for x in (spec[3] if spec else []) if x.startswith("RWM_PERF_RATE_MBIT=")]
        w["pace_ok"] = bool(w["pace_echo"]) and bool(tok) and w["pace_gate_cli"] == tok[0]
    else:
        w["pace_ok"] = True
    if stage == "TF":      # the burst source's echo (plan 68's witness): `offered-load pacing ACTIVE` and the row's own RWM_PERF_BURST token on a line of either log
        btok = [x.split("=", 1)[1] for x in (spec[3] if spec else []) if x.startswith("RWM_PERF_BURST=")]
        w["burst_echo"] = bool(btok) and any("offered-load pacing ACTIVE" in ln and "RWM_PERF_BURST=" + btok[0] in ln for ln in list(cli) + list(srv))      # perf.rs: `offered-load pacing ACTIVE (RWM_PERF_BURST=<k>/33+<lead>)`
    if stage in po.STAGE_DELTA:
        w["delta_echo"] = lc.gate_tok(cli, "RWM_DELTA")
    if stage == "BL":      # the BL machine's client echo (RWM_QUIC_CC=bbr, the gate witness is the [HOFF] gate=off the reading already holds in w["gates"])
        w["bl_echo"] = any(po.BL_ECHO in ln for ln in cli)
    if stage == "C":
        import plan51
        w["delta_echo"] = lc.gate_tok(cli, "RWM_DELTA")
        want = plan51.delta_token(arm)
        probs = [] if w["delta_echo"] == want else [("VOID-WITNESS", f"RWM_DELTA echo {w['delta_echo']} (want {want})")]
    else:
        probs = po.witness_problems(stage, cell, arm, w, reg, mach, arm_env)
        # a batch's member gauges are read per member by the scorer (offbulk_family): a silent member leaves the rows live for the others and reads GUARD-BLIND, never VOID-INERT here
    probs.extend(machine_problems(cli, srv, arm_env))
    gate_machine = po.gate_row(mach, arm_env)
    if gate_machine and not row.get("dnf") and w.get("fs_over") is None and stage != "D":      # D prints no [HOFF]
        probs.append(("VOID-WITNESS", f"fs-over-unreadable on a gate-on row (no [HOFF] line at either end) on {arm}"))
    row.update(b2.row_fields(stage, arm, cli, srv))
    if stage == "E":      # the rho < 1 contract's end: such a row is live, DNF by design (offbulk_b2.e_report, offbulk_rows.is_bad); a crash keeps its status
        ec = b2.e_contract(cli, srv, row["bytes"])
        row["e_end"] = ec
        row["e_design"] = bool(ec["end"]) and row["status"] not in CRASH and rc in (0, "0", None)
    row["w69"], row["stop69"] = w, ([f"fs_over={w['fs_over']}"] if gate_machine and (w.get("fs_over") or 0) > 0 else [])
    row["void69"] = sorted({lab for lab, _ in probs})
    sha_p = s69.sha_problems(seat, sha)
    dnf = bool(row.get("dnf"))
    cur = row["status"]
    if sha_p:
        row["problems"].extend(sha_p)
        row["status"] = cur if cur in INFRA + CRASH else "VOID-SEAT"
    elif cur in INFRA + CRASH:
        pass
    elif cur == "WITNESS-FAIL" and not dnf:
        row["status"] = "VOID-WITNESS"
        row["problems"].extend(f"{lab}: {txt}" for lab, txt in probs)
    elif probs and not dnf:
        row["problems"].extend(f"{lab}: {txt}" for lab, txt in probs)
        row["status"] = sorted((lab for lab, _ in probs), key=LABELS.index)[0]
    elif cur == "LIVE" and not dnf and stage in ("A", "M", "C") and row["tick_span_s"] < pb.MIN_TICK_S:      # the 600 MB rows: a row whose last tick is before 30 s is a void (plan 69 stage A / K)
        row["status"] = "VOID-SHORT"
        row["problems"].append(f"short-row last-tick={row['tick_span_s']}s (< {pb.MIN_TICK_S:g} s)")
    return row


def error_row(plan_id, cell, arm, seed, rep, rc, e):
    return {"plan69": True, "plan": plan_id, "cell": cell, "arm": arm, "store": "def", "seed": str(seed), "rep": int(rep), "rc": int(rc) if str(rc).lstrip("-").isdigit() else 1,
            "status": "NO_DATA", "problems": [f"parser-error {type(e).__name__}: {e}"], "dnf": None, "w69": {}, "stop69": [], "mbps": None, "cpu_cli": None, "cpu_srv": None}


def stage_report(plan_id, paths, out=print):
    """The stage's report: row counts per (cell, arm), the void labels, and the family scorer's readings on this stage alone (the session verdict is offbulk_guard's)."""
    import offbulk_family as fam
    reg = po.reg_from_env()
    stage = po.STAGE_OF_PLAN[plan_id]
    rows = [r for p in paths for r in s69.rows_of([p])[0]]
    out(f"OBREPORT stage={stage} plan={plan_id} rows={len(rows)}")
    out(f"OBORDER {po.order_line(reg)}")      # the session's draw: which seed fixed the arm order and binary slots of this registration (session A 20261204, the rejoin stages' ORDER_SEED is their own)
    labs = {}
    for r in rows:
        for lab in r.get("void69") or []:
            labs[lab] = labs.get(lab, 0) + 1
    out(f"OBVOIDS {labs or 'none'}")
    for cell in sorted({r["cell"] for r in rows}):
        for arm in sorted({r["arm"] for r in rows if r["cell"] == cell}):
            rs = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
            out(f"OBCELL {stage}/{cell} arm={arm} rows={len(rs)} live={sum(1 for r in rs if r['status'] == 'LIVE')} statuses={sorted({r['status'] for r in rs})}")
    for cell in sorted({r["cell"] for r in rows}):      # hand_bind (the gate's hand-off bind fraction) and fs_over per cell and arm: read on every gate-on row, printed, never scored
        for arm in sorted({r["arm"] for r in rows if r["cell"] == cell}):
            hb = sorted(x for x in ((r.get("w69") or {}).get("hand_bind") for r in rows if r["cell"] == cell and r["arm"] == arm) if x is not None)
            fso = [(r.get("w69") or {}).get("fs_over") for r in rows if r["cell"] == cell and r["arm"] == arm]
            out(f"OBHAND {stage}/{cell} arm={arm} rows={len(fso)} hand_bind={'/'.join('%.3f' % x for x in (hb[0], hb[len(hb) // 2], hb[-1])) if hb else 'unread'} (min/median/max) fs_over_sum={sum(x for x in fso if x) if any(x is not None for x in fso) else 'unread'}")
    if reg.get("idle_witness"):
        for arm in sorted({r["arm"] for r in rows}):
            rs = [r for r in rows if r["arm"] == arm and r.get("rj")]
            seat = "CAND" if stage == "C" else po.seat_of(arm)
            out(f"OBRJ stage={stage} arm={arm} seat={seat} rows={len(rs)} with_rj_lines={sum(1 for r in rs if r['rj']['lines'])} deaths={sum(r['rj']['deaths'] for r in rs)} attempts={sum(r['rj']['attempts'] for r in rs)} "
                f"refused={sum(r['rj']['refused'] for r in rs)}" + (" (idle)" if rs and not any(r["rj"]["deaths"] or r["rj"]["attempts"] or r["rj"]["refused"] for r in rs) else ""))
    if stage == "C":
        import offbulk_c
        res = offbulk_c.score_c(rows)
        for pre, d in res["presets"].items():
            out(f"OBC {pre} p={d['p']:.4f} n={d['n']} {'FAIL' if d['fail'] else 'PASS'} (no step above d80 = {d['d80']}; FAIL iff p <= {po.C_FAIL_P:.4f})")
        out(f"OBC-VERDICT {res['verdict']}")
        out(stops_line(paths))
        return 0
    if stage == "BL":      # the reported BL-machine pool: its identity readings, never a verdict (offbulk_b2.bl_report)
        import offbulk_b2
        for ln in offbulk_b2.bl_report(rows):
            out(ln)
    if stage in fam.FAMILY_STAGES:
        owed = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
        r1 = dict(reg, base_arm="B", cand_arm=reg["cand_arm"])
        res = fam.score_guard(r1, {stage: rows}, owed=owed, n_perm=int(os.environ.get("LD_OB_NPERM", "2000")))
        for (s, c), v in sorted(res.stage_cells.items()):
            out(f"OBREAD {s}/{c} role={v['role']} truth={v['truth']['verdict']} law_reads={v['law_reads']} live={v['live_c']}+{v['live_b']}")
        out(f"OBFAMILY p={res.family['p']:.4f} clauses={res.family['n_clauses']} (this stage alone; the session's family is the guard's)")
        import offbulk_guard as gd
        for ln in gd.u_lines(r1, res):      # paper 9.1: GUARD-U / GUARD-RAIL / GUARD-FLOOR on this stage alone (the session's lines are the guard's)
            out(ln)
    out(stops_line(paths))
    return 0


def stops_line(paths):
    """`STOPS-OB count=<n> rows=<cell/arm/seed/rep:reason;..>`: the rows (every row run, a voided original included) whose stop69 holds a reason (fs_over > 0 on a gate-on row)."""
    return s69.stops_line("p", list(paths)).replace("STOPS69 ", "STOPS-OB ", 1)


def g1_rule16(paths, out=print):
    """The G1 c2 clause under measurement-discipline rule 16 (g1_rule16.py), REPORTED beside the guard's verdict and never an input to it: the headroom of the baseline's measured goodput against the shaped link, the axis the rule
    selects (wire overhead below 5 % headroom, goodput above) and the S / B ratio on it. The registration's `bound` is copied from the stack registration at freeze and is not in the repository, and the 41d family has no slot for a bound:
    the line prints `bound=UNSET` and `ok` stays unread. Rows: stage G's P38ROW ledgers (BASE seat, CAND seat), LIVE and finished, at c2-100."""
    import g1_rule16 as g1
    import plan68
    rows = [r for p in paths for r in pp.rows_of([p])[0] if r.get("cell") == "c2-100" and r.get("status") == "LIVE" and not r.get("dnf")]
    mk = lambda arm: [{"goodput_mbit": r.get("mbps"), "egress": [r.get("truth_egress_p0")] if r.get("truth_egress_p0") is not None else None, "src": r.get("src")} for r in rows if r["arm"] == arm]      # noqa: E731
    s, b = mk("CAND"), mk("BASE")
    c = g1.c2_clause(s, b, plan68.LINK_MBIT, None)
    bg = sorted(x["goodput_mbit"] for x in b if x["goodput_mbit"] is not None)
    out(f"OBG1-RULE16 cell=c2-100 axis={c['axis'] or 'unread'} headroom={'%.3f' % g1.headroom(plan68.LINK_MBIT, bg[len(bg) // 2]) if bg else 'unread'} (min {g1.HEADROOM_MIN}) ratio_S_over_B={'%.3f' % c['ratio'] if c['ratio'] is not None else 'unread'} "
        f"rows={len(s)}+{len(b)} bound=UNSET (copied from the stack registration at freeze) ok={c['ok']} REPORTED, never a verdict input: {c['detail']}")
    return c


def smoke(plan_id, path, out=print):
    reg = po.reg_from_env()
    rows = s69.rows_of([path])[0]
    got = {(r["cell"], r["arm"]): r for r in rows}
    want = [(c, a) for c, _, a, _, _ in po.stage_table(plan_id, reg, smoke=True)]
    bad = []

    def crit(name, fails):
        out(("PASS " if not fails else "FAIL ") + name + ("" if not fails else ": " + "; ".join(fails)))
        bad.extend(fails)
    out(f"SMOKEOB {plan_id} rows={len(rows)}/{len(want)}")
    crit("every smoke row ran", [f"{c} {a}: no row" for c, a in want if (c, a) not in got])
    rs = [got[k] for k in want if k in got]
    crit("every smoke row is LIVE with every witness read (the law gauge printed, rho, the pacer echo, the delta echo, BASE's repair sent and used)", [f"{r['cell']} {r['arm']}: {r['status']} {r['problems']}" for r in rs if r["status"] != "LIVE"])
    if po.wants_wire(reg):      # the windowed clause scores a sampled sidecar: a smoke row that should have one and has none (or a flat one) would make every real row UNREAD
        crit("the wire sampler ran on every smoke row at A c8 (all arms): a sidecar of >= 10 samples whose egress grew, TICK lines present, and the windows were computed (a null sampler reads UNREAD on every row, never a pass)",
             [f"{r['cell']} {r['arm']} stage {r.get('stage')}: wire_n={r.get('wire_n')} wire_egress={r.get('wire_egress')}" for r in rs if po.wire_env(reg, r.get("stage"), r["cell"], r["arm"]) and not ((r.get("wire_n") or 0) >= 10 and (r.get("wire_egress") or 0) > 0 and (r.get("wire_ticks") or 0) >= 1 and (r.get("twin_nw") or 0) >= 1)])
    if po.wants_wire(reg) and po.STAGE_OF_PLAN[plan_id] == "A":      # only the stage that carries the wire cell (A c8) must READ; R, P, M run no sampler
        wrows = [r for r in rs if po.wire_env(reg, r.get("stage"), r["cell"], r["arm"])]
        crit("at least one smoke row at A c8 READS the windowed clause (share not None: >= 5 qualifying windows, ~10 s of engine time, hand != egress tolerated inside the 2 % bound): a sampler whose rows are all UNREAD would make every real row UNREAD",
             [] if any(r.get("twin_share") is not None for r in wrows) else [f"{r['cell']} {r['arm']}: share None ({r.get('twin_unread')})" for r in wrows] or ["no smoke row at the wire cell"])
    crit("bin_sha matches the row's seat", [f"{r['cell']} {r['arm']}: {x}" for r in rs for x in r.get("problems") or [] if x.startswith("bin-sha")])
    crit("every family clause field is non-null on every smoke row", [f"{r['cell']} {r['arm']}: null {c}" for r in rs for c in po.smoke_clauses(r.get("stage")) if not r.get("dnf") and not r.get("e_design") and rw.clause_value(r, c) is None])
    if bad:
        out("SMOKE-FAIL " + "; ".join(bad))
        return 1
    out("SMOKE-PASS")
    return 0


def gjson(score_path, ledger):
    """The Bulk 41d stage's facts for GUARD-STAGE G: live rows over rows, the class and the 41d p."""
    import re
    t = open(score_path, errors="replace").read()
    m = re.search(r"^GATE-69G\d (\S+(?: \S+)?)", t, re.M)
    cls = (m.group(1).split(" (")[0].split()[0]) if m else "UNREAD"
    p = re.search(r"GATE-41d[^\n]*?p\s*=\s*([\d.]+)", t)
    rows = pp.rows_of([ledger])[0]
    st = re.search(r"^STOPS69 count=(\d+) rows=(\S*)", t, re.M)
    hb = sorted(x for x in ((r.get("w69") or {}).get("hand_bind") for r in rows) if x is not None)
    return {"live": "%d/%d" % (sum(1 for r in rows if r.get("status") == "LIVE"), len(rows)), "verdict": cls, "p": p.group(1) if p else "-",
            "stops": int(st.group(1)) if st else 0, "stop_rows": st.group(2) if st else "none",
            "hand_bind": "%.3f" % hb[len(hb) // 2] if hb else "unread", "fs_over_sum": sum((r.get("w69") or {}).get("fs_over") or 0 for r in rows)}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        plan_id, a = (a[0], a[1:]) if a and a[0] in po.STAGE_OF_PLAN else (os.environ.get("LD_PLAN", ""), a)      # the battery passes no plan: LD_PLAN is the stage's token
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = a[9] if len(a) > 9 else 0
        sha = a[10] if len(a) > 10 else None
        try:
            wp = re.sub(r"-drv\.out$", "", drv) + "-wire.txt"
            if not os.path.exists(wp):      # the battery parses a row from its temp files: the sampler's sidecar is the driver output's neighbour rwm-wire.txt there (copied to <row>-wire.txt beside the ledger)
                wp = os.path.join(os.path.dirname(drv), "rwm-wire.txt")
            r = row_of(plan_id, cell, arm, seed, rep, rc, wall, lc.read(drv), lc.read(cli), lc.read(srv), cot, sha, wire=lc.read(wp) if os.path.exists(wp) else None)
        except Exception as e:      # never raise: a parser that dies deletes the rows the abort accounting is made of
            r = error_row(plan_id, cell, arm, seed, rep, rc, e)
        print("P69ROW " + json.dumps(r, sort_keys=True, default=str))
        return 0
    if cmd == "score":
        return stage_report(a[0], a[1:])
    if cmd == "smoke":
        return smoke(a[0], a[1])
    if cmd == "g1r16":
        g1_rule16(a)
        return 0
    if cmd == "gjson":
        print(json.dumps(gjson(a[0], a[1])))
        return 0
    if cmd == "stops":
        print(stops_line(a))
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
