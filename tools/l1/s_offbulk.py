#!/usr/bin/env python3
"""The off-Bulk guard's row parser, witnesses and per-stage report (docs/derivations/guard-offbulk.md offbulk-v2, section 4.1); the battery (loopdiag_battery.sh, plans obA obR obP obM obL obE obC) and the
envelope (loopdiag_offbulk.sh) call it where plan 69 calls s69_score.py. The tables and specs are plan_offbulk.py's (the registration is the file LD_OB_REG names); the scorer is offbulk_family.py.

    s_offbulk.py row [<obX>] <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha>   one `P69ROW {json}` line (LD_SHA_<SEAT> = the seat's expected sha)
    s_offbulk.py score <obX> <ledger...>      the stage's report: rows, voids, per-stage-cell readings (the family scorer on this stage alone), STOPS-OB
    s_offbulk.py smoke <obX> <smoke.log>      PASS / FAIL criteria, then SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)
    s_offbulk.py gjson <score.txt> <ld.log>   the Bulk 41d stage's guard.txt facts as json
    s_offbulk.py tcount <obX> ...             (reserved)
Rows carry the `P69ROW` prefix and the s69_score.rows_of loader reads them. Row fields beyond plan 69's: law {<token>: last [DIAG] value}, bind {<gauge>: post-boot bind fraction}, tcount_ratio (tcount.py, c2),
w69.fill_coded / rr_med (BASE's repair witnesses, 4.1). Witnesses (plan_offbulk.witness_problems): BASE sent AND used repair (BASE only), the law gauge ran (both arms), rho, pacer, RWM_DELTA echo.
STOP: the form has none (no gate to leak); a stop reader prints `STOPS-OB count=0` so the envelope's sidecar is uniform."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import offbulk_b1 as b1  # noqa: E402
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

LABELS = ("VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-NOREPAIR-RX", "VOID-RHO")
INFRA, CRASH = s69.INFRA, s69.CRASH
C2_ONLY = "c2-100"
CUM_BINDS = ("rwz", "swp")      # the bounds whose bind gauge is a cumulative binds/calls/mass triple


def _register():
    for a in ("B", "C", "Z", "G", "P") + tuple(po.TWIN_ARMS) + po.C_ARMS:
        pp.AFAM.setdefault(a, "CAND")      # place38_parse reads the gate family of an arm name (plan 69's s69_score._register does the same for its arms): the off-Bulk arms carry no gate arm


_register()


def _hint(stage, arm):
    if stage == "C":
        import plan51
        return plan51.arm_hint(arm)
    return po.STAGE_HINT[stage]


def row_of(plan_id, cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None, wire=None):
    reg = po.reg_from_env()
    stage = po.STAGE_OF_PLAN[plan_id]
    seat = "CAND" if stage == "C" else po.seat_of(arm)
    hint = _hint(stage, arm)
    sp.ARM_SPEC[arm] = ("window", "Rlc", hint, "ACTIVE")
    row = pp.make_row(cell, arm, seed, rep, rc, wall, drv, cli, srv, int(cot or 0), sha, "def")
    row["plan69"], row["plan"], row["stage"], row["seat"] = True, plan_id, stage, seat
    if os.environ.get("LD_ROW_SLOT", "").isdigit():      # `order: randomised`: the binary slot the row ran from (absent keys otherwise: the cyclic form's rows are unchanged)
        row["slot"], row["bin_path"] = int(os.environ["LD_ROW_SLOT"]), os.environ.get("LD_ROW_BIN") or None
    spec = po.armspec_of(reg, plan_id, cell, arm)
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
    w = s69.reading(cli, srv, drv, row, row["bytes"], cell, arm)
    r7 = s67.readings(cli, srv, samples=False)
    w["wr_cli"], w["wr_srv"], w["pace_echo"], w["pace_gate_cli"] = r7.get("wr_cli"), r7.get("wr_srv"), r7.get("pace_echo"), r7.get("pace_gate_cli")
    w["fill_coded"], w["rr_med"] = r7.get("fill_coded"), r7.get("rr_med")
    w["ack_merge"], w["release_1to1"] = lc.gate_tok(cli, "RWM_ACK_MERGE"), lc.gate_tok(cli, "RWM_RELEASE_1TO1")      # [GATES]: the changed charge / release paths are defined under ack merge on and the 1-to-1 release off
    if arm in po.TWIN_ARMS:      # R2's twins (stage E): the account lines the R2-HOLD readings come from
        for k in ("acct", "acct_rx", "acct_U", "acct_label", "acct_identity", "acct_delivered"):
            w[k] = r7.get(k)
    law = reg.get("law")
    members = reg.get("members") or []
    if members:      # a batch: every member's gauge on every row it prints on (6.1); w["law"] is the last member's, the one S adds over S-1
        def _val(spec):
            tok = spec.get("base_token") if (spec.get("base_token") and arm == "B") else spec["token"]      # BASE's own token for the same quantity (`p0:infl=`), not an assumed zero
            if spec.get("stat") in ("median", "max"):      # the row statistic of a level gauge (`infl=`: the post-boot median, 5 s on): the last tick is the drained count at the row's end
                return b1.row_stat(cli, tok, spec["stat"])
            return og.read_field(cli, tok, spec.get("field")) if "<i>" in tok or spec.get("field") else og.read_token(cli, tok)
        row["law"] = {}
        for m in members:
            row["law"][m["law"]["key"]] = _val(m["law"])
            if m["law"].get("ran_via"):      # "ran" is another reading: the changed charge paths fired on the row (retransmits; the margin half has no token and is reported unread)
                cw = b1.charge_witness(cli)
                row["law"][m["law"]["ran_key"]] = cw["ran"]
                row["charge_witness"] = cw
            if m["law"].get("stat") == "median":
                row["law"][m["law"]["key"] + "^max"] = b1.row_stat(cli, m["law"]["token"], "max")      # the row's maximum beside its median (reported)
            for c in m.get("conds") or []:
                row["law"][c["key"]] = _val(c)
        w["law"] = row["law"][members[-1]["law"]["key"]]
    elif law:
        v = og.read_token(cli, law["token"])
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
    row["bind"] = {g.rstrip("="): og.bind_fraction(cli, g) for _, g in (reg.get("bounds") or []) if g and g.rstrip("=") not in CUM_BINDS}
    row["bindx"] = {}
    for _, g in (reg.get("bounds") or []):      # a cumulative bind gauge (rwz=, swp=): delta binds / delta calls plus the mass, per path (offbulk_b1.cum_bind); row["bind"] holds the row's combined fraction
        if g and g.rstrip("=") in CUM_BINDS:
            cb = b1.cum_bind(cli, g.rstrip("="))
            row["bindx"][g.rstrip("=")] = cb
            row["bind"][g.rstrip("=")] = None if cb is None else cb["frac"]
    if row["bindx"]:
        row["copa_cap"] = b1.copa_cap(cli)      # reported as GUARD-BIND copa-cap, never a class
    if "IFD-ID" in (po.fixes_of(reg) or ()) and arm != reg.get("base_arm", "B"):      # the arms that print ifd= (S-1 and S); B is not read
        row["ifd_id"] = b1.ifd_id(cli)
    row.update(tc.iown_fields(cli, srv))      # the engine's datagram loss on a single-path row (truth_check: the T-loss truth; [TRUTH] over every packet over-reads at low rate)
    if cell == C2_ONLY:
        tcr = tcount.read_tcount(cli)      # one quantity on every arm: infl / sout on flat pairs (count > 100 at both ticks); reported, no band (no ifd branch)
        row["tcount_ratio"], row["tcount_pairs"] = tcr["ratio"], tcr["pairs"]
    if stage in po.PACED:
        tok = [x.split("=", 1)[1] for x in (spec[3] if spec else []) if x.startswith("RWM_PERF_RATE_MBIT=")]
        w["pace_ok"] = bool(w["pace_echo"]) and bool(tok) and w["pace_gate_cli"] == tok[0]
    else:
        w["pace_ok"] = True
    if stage in po.STAGE_DELTA:
        w["delta_echo"] = lc.gate_tok(cli, "RWM_DELTA")
    if stage == "C":
        import plan51
        w["delta_echo"] = lc.gate_tok(cli, "RWM_DELTA")
        want = plan51.delta_token(arm)
        probs = [] if w["delta_echo"] == want else [("VOID-WITNESS", f"RWM_DELTA echo {w['delta_echo']} (want {want})")]
    else:
        probs = po.witness_problems(stage, cell, arm, w, reg)
        # a batch's member gauges are read per member by the scorer (offbulk_family): a silent member leaves the rows live for the others and reads GUARD-BLIND, never VOID-INERT here
    cc = w.get("cc")
    if cc != "bbr":
        probs.append(("VOID-WITNESS", f"cc-echo={cc} (want quinn's BBR: the off-Bulk stages carry no controller arm)"))
    row["w69"], row["stop69"] = w, []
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
    labs = {}
    for r in rows:
        for lab in r.get("void69") or []:
            labs[lab] = labs.get(lab, 0) + 1
    out(f"OBVOIDS {labs or 'none'}")
    for cell in sorted({r["cell"] for r in rows}):
        for arm in sorted({r["arm"] for r in rows if r["cell"] == cell}):
            rs = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
            out(f"OBCELL {stage}/{cell} arm={arm} rows={len(rs)} live={sum(1 for r in rs if r['status'] == 'LIVE')} statuses={sorted({r['status'] for r in rs})}")
    if stage == "C":
        import offbulk_c
        res = offbulk_c.score_c(rows)
        for pre, d in res["presets"].items():
            out(f"OBC {pre} p={d['p']:.4f} n={d['n']} {'FAIL' if d['fail'] else 'PASS'} (no step above d80 = {d['d80']}; FAIL iff p <= {po.C_FAIL_P:.4f})")
        out(f"OBC-VERDICT {res['verdict']}")
        return 0
    if stage in fam.FAMILY_STAGES:
        owed = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
        r1 = dict(reg, base_arm="B", cand_arm=reg["cand_arm"])
        res = fam.score_guard(r1, {stage: rows}, owed=owed, n_perm=int(os.environ.get("LD_OB_NPERM", "2000")))
        for (s, c), v in sorted(res.stage_cells.items()):
            out(f"OBREAD {s}/{c} role={v['role']} truth={v['truth']['verdict']} law_reads={v['law_reads']} live={v['live_c']}+{v['live_b']}")
        out(f"OBFAMILY p={res.family['p']:.4f} clauses={res.family['n_clauses']} (this stage alone; the session's family is the guard's)")
    out("STOPS-OB count=0 rows=none")
    return 0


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
    crit("every family clause field is non-null on every smoke row", [f"{r['cell']} {r['arm']}: null {c}" for r in rs for c in (rw.PACED_CLAUSES if r.get("stage") in po.PACED else rw.SCORED_CLAUSES) if not r.get("dnf") and rw.clause_value(r, c) is None])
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
    return {"live": "%d/%d" % (sum(1 for r in rows if r.get("status") == "LIVE"), len(rows)), "verdict": cls, "p": p.group(1) if p else "-"}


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
    if cmd == "gjson":
        print(json.dumps(gjson(a[0], a[1])))
        return 0
    if cmd == "stops":
        print("STOPS-OB count=0 rows=none")
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
