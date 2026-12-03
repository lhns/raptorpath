#!/usr/bin/env python3
"""The seat calibration's row parser, witnesses and per-stage report (docs/derivations/seat-calibration-registration.md section 4); the battery (loopdiag_battery.sh, plans scK1 scK2) and the envelope
(loopdiag_seatcal.sh) call it where the stack session calls s_stack.py. Tables and specs are plan_seatcal.py's; the scorers are seatcal_score.py (Part 1) and seatcal_rescore.py (Part 2).

    s_seatcal.py row [<scK>] <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha>   one `P69ROW {json}` line (LD_SHA_<SEAT> = the seat's expected sha, LD_BIN_<SEAT> its path)
    s_seatcal.py score <scK> <ledger...>      the stage's report: rows, voids, per-arm medians of the six clauses, the install and GATES witnesses
    s_seatcal.py smoke <scK> <smoke.log>      PASS / FAIL criteria, then SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)
    s_seatcal.py stops <scK> <ledger...>      one line `STOPS-SEATCAL count=0` (the form has no gate to leak)

The row is the off-Bulk A stage's row (s_offbulk.row_of builds the same readings from the same primitives: pp.make_row, s69.reading, the wire windows) with the registration's own witnesses and none of the A stage's
arm asymmetries (BASE's repair witness would void one arm of an A/A: not used). It cannot call s_offbulk.row_of itself: that reads a registration file (LD_OB_REG), maps arms to the BASE / CAND seats and its plan ids
to offbulk stages. Beyond section 4 the A c8 cell's own witnesses are kept: the quinn BBR echo, window_reliable on both ends, the short-row rule (a last tick before 30 s).
Row fields beyond plan 69's:
  law["ldm[2]"], w69.law       the law gauge ldm<i>= field 2 of the data-sender path (offbulk_gauge.read_field): a clause (log1p) and a witness (> 0)
  sc_group, sc_attempt, sc_position, sc_install, sc_copy   the group (LD_SEATCAL_GROUP, else from seed and rep), the group's attempt (LD_SEATCAL_ATTEMPT: 2 on a whole-group re-run), the place in the group, K1's install index
                                (0 before the re-install of all six copies, 1 after; K2: the group), the copy (the seat the arm runs)
  install                      the envelope's install line of this (stage, group, attempt, seat): path, sha256, inode, epoch, step (install | check), read from $LD_OUTDIR/installs.txt
  gates_sha                    sha256 (16 hex) of the client's and the server's [GATES] lines: byte-identical on every row of a stage (the first row of the stage's ledger is the reference)
  wire_n, wire_egress, wire_ticks, twin_*   the wire sampler's null check and the windowed share (reported per copy, never scored)
Witnesses (VOID-WITNESS unless noted; whole-group re-run, plan_seatcal.replace_group_decision): the row's sha equals the seat's pin and the install line's sha; the install line is the row's own path (LD_BIN_<seat>);
a `step=install` line's epoch is strictly later than the seat's previous line, a `step=check` line's epoch and inode are unchanged; the sampler's null check (>= 10 samples, egress grew, TICK lines); [GATES] identical to the stage's
first row; ldm[2] > 0 (VOID-INERT: the gauge ran)."""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_seatcal as pl  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import s67_score as s67  # noqa: E402
import s69_score as s69  # noqa: E402
import stage3_parse as sp  # noqa: E402
import truth_check as tc  # noqa: E402
from threadp1_parse import inorder_delay_stats, last_tick_s  # noqa: E402

LABELS = ("VOID-WITNESS", "VOID-INERT")
INFRA, CRASH = s69.INFRA, s69.CRASH
LDM = "ldm<i>="
LDM_KEY = "ldm[2]"
MIN_WIRE_N = 10
INSTALL_RE = re.compile(r"^SEATCAL-INSTALL (.*)$")
CLAUSES = rw.SCORED_CLAUSES + ("coded_share",)      # the five of the A stage; the sixth is the law gauge (row["law"]["ldm[2]"])


def _register():
    for a in list(pl.COPIES) + ["B", "C"]:
        pp.AFAM.setdefault(a, "CAND")      # place38_parse reads the gate family of an arm name; these arms carry no gate arm


_register()


def installs(path):
    """[{kv...}] of an installs.txt (one `SEATCAL-INSTALL k=v ...` line per seat per group attempt, in the order written)."""
    out = []
    if path and os.path.exists(path):
        for ln in lc.read(path):
            m = INSTALL_RE.match(ln.strip())
            if m:
                out.append(dict(kv.split("=", 1) for kv in m.group(1).split() if "=" in kv))
    return out


def install_line(lines, stage, group, attempt, seat):
    """-> (the line, the previous line of the same stage and seat) or (None, None)."""
    prev = None
    for ln in lines:
        if ln.get("stage") != stage or ln.get("seat") != seat:
            continue
        if ln.get("group") == str(group) and ln.get("attempt") == str(attempt):
            return ln, prev
        prev = ln
    return None, prev


def install_problems(ln, prev, seat, sha, want_path, want_step=None):
    """-> [text]: the install witness of one row (module docstring)."""
    if ln is None:
        return ["no install line for this group (the envelope's installs.txt)"]
    out = []
    if want_step and ln.get("step") != want_step:
        out.append(f"install step {ln.get('step')} is not the plan's {want_step} for this group")
    if want_path and ln.get("path") != want_path:
        out.append(f"install path {ln.get('path')} is not the row's {want_path}")
    if sha and ln.get("sha256") != sha:
        out.append(f"install sha {str(ln.get('sha256'))[:12]} is not the row's {sha[:12]}")
    try:
        ep = float(ln["epoch"])
        pe = float(prev["epoch"]) if prev else None
    except (KeyError, ValueError):
        return out + ["install epoch unreadable"]
    if ln.get("step") == "install":
        if pe is not None and not ep > pe:
            out.append(f"install epoch {ep} is not later than the previous group's {pe}")
    elif prev is not None and (ep != pe or ln.get("inode") != prev.get("inode")):
        out.append(f"unchanged-copy check: epoch {ep} / inode {ln.get('inode')} differ from the previous group's {pe} / {prev.get('inode')}")
    return out


def gates_sha(cli, srv):
    g = lambda lines: "\n".join(ln for ln in lines if "[GATES]" in ln)      # noqa: E731
    return hashlib.sha256((g(cli) + "\x00" + g(srv)).encode()).hexdigest()[:16]


def first_gates(ledger_dir):
    """The gates_sha of the stage ledger's first row ($LD_OUTDIR/ld.log), None when there is none yet."""
    p = os.path.join(ledger_dir or "", "ld.log")
    if ledger_dir and os.path.exists(p):
        for ln in lc.read(p):
            if ln.startswith("P69ROW "):
                try:
                    return json.loads(ln[7:]).get("gates_sha")
                except ValueError:
                    return None
    return None


def witness_problems(w, row):
    """-> [(label, text)] of the failed witnesses that need no files (the ldm gauge, the sampler's null check, rho, the controller echo)."""
    out = []
    if not og.ran(w.get("law"), "> 0"):
        out.append(("VOID-INERT", f"the law gauge {LDM_KEY} did not run ({w.get('law')}, want > 0)"))
    if not ((row.get("wire_n") or 0) >= MIN_WIRE_N and (row.get("wire_egress") or 0) > 0 and (row.get("wire_ticks") or 0) >= 1):
        out.append(("VOID-WITNESS", f"the wire sampler's null check: wire_n={row.get('wire_n')} wire_egress={row.get('wire_egress')} wire_ticks={row.get('wire_ticks')} (want >= {MIN_WIRE_N} samples, egress grown, TICK lines)"))
    if not (w.get("wr_cli") and w.get("wr_srv")):
        out.append(("VOID-WITNESS", "window_reliable missing"))
    if w.get("cc") != "bbr":
        out.append(("VOID-WITNESS", f"cc-echo={w.get('cc')} (want quinn's BBR)"))
    return out


def row_of(plan_id, cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None, wire=None, outdir=None):
    import offbulk_windows
    st = pl.PLAN_STAGE[plan_id]
    seat = pl.seat_of(plan_id, arm)
    hint = pl.STAGE_HINT[st]
    sp.ARM_SPEC[arm] = ("window", "Rlc", hint, "ACTIVE")
    row = pp.make_row(cell, arm, seed, rep, rc, wall, drv, cli, srv, int(cot or 0), sha, "def")
    row["plan69"], row["plan"], row["stage"], row["seat"] = True, plan_id, st, seat
    spec = pl.armspec(plan_id, cell, arm)
    row["bytes"] = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_ROW_BYTES") else (spec[0] if spec else None)
    stt = inorder_delay_stats(cli)
    row["inorder_mean"] = stt["mean"] * 1e3 if stt else None
    row["inorder_p95"] = stt["p95"] * 1e3 if stt else None
    row["tick_span_s"] = last_tick_s(cli)
    w = s69.reading(cli, srv, drv, row, row["bytes"], cell, arm)
    r7 = s67.readings(cli, srv, samples=False)
    w["wr_cli"], w["wr_srv"] = r7.get("wr_cli"), r7.get("wr_srv")
    ldm = og.read_field(cli, LDM, 2)
    row["law"] = {LDM_KEY: ldm}
    w["law"] = ldm
    tw = offbulk_windows.windows(cli, wire or [])      # the sampler's sidecar beside the driver log: absent -> UNREAD (reported, never scored)
    row["twin_share"], row["twin_unread"] = tw["share"], tw["unread"]
    row["twin_nq"], row["twin_nw"], row["twin_cov"] = tw["n_qualifying"], tw["n_windows"], tw["coverage"]
    ws = offbulk_windows.wire_series(wire or [], 0)
    row["wire_n"], row["wire_egress"] = len(ws), (ws[-1][1] - ws[0][1]) if ws else 0
    row["wire_ticks"] = sum(1 for x in (wire or []) if x.startswith("TICK "))
    row.update(tc.iown_fields(cli, srv))
    # the design coordinates of the row
    smoke = os.environ.get("LD_SMOKE") == "1"
    g = int(os.environ["LD_SEATCAL_GROUP"]) if os.environ.get("LD_SEATCAL_GROUP") else pl.group_of(st, seed, rep)
    attempt = int(os.environ.get("LD_SEATCAL_ATTEMPT") or 1)
    order = list(pl.STAGE_ARMS[st]) if smoke else list(pl.registered_orders(st)[g])
    row["sc_group"], row["sc_attempt"], row["sc_copy"] = g, attempt, seat
    row["sc_position"] = order.index(arm) if arm in order else None
    row["sc_install"] = (pl.install_of(g) if st == "K1" else g)
    outdir = outdir if outdir is not None else os.environ.get("LD_OUTDIR")
    ln, prev = install_line(installs(os.path.join(outdir or "", "installs.txt")), st, g, attempt, seat)
    row["install"] = ln
    row["gates_sha"] = gates_sha(cli, srv)
    probs = witness_problems(w, row)
    want_path = os.environ.get("LD_BIN_" + seat)
    probs += [("VOID-WITNESS", t) for t in install_problems(ln, prev, seat, sha, want_path, pl.group_step(plan_id, g, smoke))]
    ref = first_gates(outdir)
    if ref and ref != row["gates_sha"]:
        probs.append(("VOID-WITNESS", f"[GATES] differ from the stage's first row ({row['gates_sha']} vs {ref})"))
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
    elif cur == "LIVE" and not dnf and row["tick_span_s"] < pb.MIN_TICK_S:      # the 600 MB rows: a last tick before 30 s is a void (the A stage's rule)
        row["status"] = "VOID-SHORT"
        row["problems"].append(f"short-row last-tick={row['tick_span_s']}s (< {pb.MIN_TICK_S:g} s)")
    return row


def error_row(plan_id, cell, arm, seed, rep, rc, e):
    return {"plan69": True, "plan": plan_id, "cell": cell, "arm": arm, "store": "def", "seed": str(seed), "rep": int(rep), "rc": int(rc) if str(rc).lstrip("-").isdigit() else 1,
            "status": "NO_DATA", "problems": [f"parser-error {type(e).__name__}: {e}"], "dnf": None, "w69": {}, "stop69": [], "mbps": None, "cpu_cli": None, "cpu_srv": None}


def clause_values(row):
    """The six clause values of a row (raw, not logged): the five of the A stage and the law gauge ldm[2]."""
    return [rw.clause_value(row, c) for c in CLAUSES] + [(row.get("law") or {}).get(LDM_KEY)]


def _med(v):
    v = sorted(x for x in v if isinstance(x, (int, float)))
    return None if not v else (v[len(v) // 2] if len(v) % 2 else 0.5 * (v[len(v) // 2 - 1] + v[len(v) // 2]))


def stage_report(plan_id, paths, out=print):
    stage = pl.PLAN_STAGE[plan_id]
    rows = [r for p in paths for r in s69.rows_of([p])[0]]
    out(f"SEATCALREPORT stage={stage} plan={plan_id} rows={len(rows)} groups={len({pl.row_group(stage, r) for r in rows})}")
    labs = {}
    for r in rows:
        for lab in r.get("void69") or []:
            labs[lab] = labs.get(lab, 0) + 1
    out(f"SEATCALVOIDS {labs or 'none'}")
    try:
        final = pl.final_rows(stage, rows)
        out(f"SEATCALFINAL rows={len(final)} rerun-groups={pl.rerun_groups(stage, rows) or 'none'}")
    except pl.Unscoreable as e:
        out(f"SEATCALFINAL UNSCOREABLE {e}")
    for arm in pl.STAGE_ARMS[stage]:
        rs = [r for r in rows if r["arm"] == arm]
        lv = [r for r in rs if r["status"] == "LIVE" and not r.get("dnf")]
        v = [clause_values(r) for r in lv]
        meds = [_med([x[i] for x in v]) for i in range(len(CLAUSES) + 1)]
        out(f"SEATCALARM {stage}/{arm} seat={pl.ARM_SEAT[arm]} rows={len(rs)} live={len(lv)} statuses={sorted({r['status'] for r in rs})} " + " ".join(f"{c}={m}" for c, m in zip(CLAUSES + (LDM_KEY,), meds)) + f" twin_share={_med([r.get('twin_share') for r in lv])}")
    gs = {r.get("gates_sha") for r in rows if r.get("gates_sha")}
    out(f"SEATCALGATES distinct={len(gs)} ({'identical' if len(gs) <= 1 else 'DIFFER: a row void against the first row'})")
    ins = [r["install"] for r in rows if r.get("install")]
    out(f"SEATCALINSTALL lines={len(ins)} inodes-changed-at-install={sum(1 for x in ins if x.get('step') == 'install')}")
    out("STOPS-SEATCAL count=0 rows=none")
    return 0


def smoke(plan_id, path, out=print):
    stage = pl.PLAN_STAGE[plan_id]
    rows = s69.rows_of([path])[0]
    got = {(r["cell"], r["arm"]): r for r in rows}
    want = [(c, a) for c, _, a, _, _ in pl.plan(plan_id, True)]
    bad = []

    def crit(name, fails):
        out(("PASS " if not fails else "FAIL ") + name + ("" if not fails else ": " + "; ".join(fails)))
        bad.extend(fails)
    out(f"SMOKESEATCAL {plan_id} rows={len(rows)}/{len(want)}")
    crit("every smoke row ran (one per copy at K1, one per arm at K2)", [f"{c} {a}: no row" for c, a in want if (c, a) not in got])
    rs = [got[k] for k in want if k in got]
    crit("every smoke row is LIVE with every witness read (the install line of its path, sha and a later epoch, the wire sampler's null check, [GATES], ldm[2] > 0, rho, the controller echo)",
         [f"{r['cell']} {r['arm']}: {r['status']} {r['problems']}" for r in rs if r["status"] != "LIVE"])
    crit("the install witness is present on every smoke row (path, sha256, inode, epoch)", [f"{r['cell']} {r['arm']}: {r.get('install')}" for r in rs if not (r.get("install") and all(r["install"].get(k) for k in ("path", "sha256", "inode", "epoch")))])
    crit("ldm[2] is read and > 0 on every smoke row (the gauge ran: the S build)", [f"{r['cell']} {r['arm']}: ldm[2]={(r.get('law') or {}).get(LDM_KEY)}" for r in rs if not og.ran((r.get("law") or {}).get(LDM_KEY), "> 0")])
    crit("the wire sampler ran on every smoke row (>= 10 samples, egress grew, TICK lines) and the windows were computed", [f"{r['cell']} {r['arm']}: wire_n={r.get('wire_n')} egress={r.get('wire_egress')} ticks={r.get('wire_ticks')} windows={r.get('twin_nw')}"
                                                                                                                         for r in rs if not ((r.get("wire_n") or 0) >= MIN_WIRE_N and (r.get("wire_egress") or 0) > 0 and (r.get("wire_ticks") or 0) >= 1 and (r.get("twin_nw") or 0) >= 1)])
    gs = {r.get("gates_sha") for r in rs}
    crit("[GATES] are byte-identical on every smoke row", [] if len(gs) <= 1 else [f"{len(gs)} distinct [GATES] digests: {sorted(map(str, gs))}"])
    crit("every clause field of the six is non-null on every smoke row", [f"{r['cell']} {r['arm']}: null {c}" for r in rs for c, v in zip(CLAUSES + (LDM_KEY,), clause_values(r)) if not r.get("dnf") and v is None])
    crit("bin_sha matches the row's seat", [f"{r['cell']} {r['arm']}: {x}" for r in rs for x in r.get("problems") or [] if x.startswith("bin-sha")])
    if bad:
        out("SMOKE-FAIL " + "; ".join(bad))
        return 1
    out("SMOKE-PASS")
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        plan_id, a = (a[0], a[1:]) if a and a[0] in pl.PLAN_STAGE else (os.environ.get("LD_PLAN", ""), a)      # the battery passes no plan: LD_PLAN is the stage's token
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = a[9] if len(a) > 9 else 0
        sha = a[10] if len(a) > 10 else None
        try:
            wp = re.sub(r"-drv\.out$", "", drv) + "-wire.txt"
            if not os.path.exists(wp):      # the battery parses a row from its temp files: the sampler's sidecar is the driver output's neighbour rwm-wire.txt there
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
    if cmd == "stops":
        print("STOPS-SEATCAL count=0 rows=none")
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
