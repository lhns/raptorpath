#!/usr/bin/env python3
"""Plan 69 (the hand-off gate on bbr_rs against main, step 2: docs/derivations/reg-handoff-gate.md section 17): the row parser, the row witnesses (as row voids), the stage G1 / G2 hooks and scorer, the smokes and the block-1 / stop checks.
Tables and constants are plan69.py's; the 69b report is s69_report.py.

    s69_score.py row <plan> <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli> <srv> <cot> <sha>   one `P69ROW {json}` line (a 69b stage plan: 69bk 69ba 69brt 69bl 69bp; LD_SHA_<SEAT> = the seat's expected sha)
    s69_score.py score <plan> <ledger>          the 69b stage's REPORTED-ONLY report (s69_report.py), no label
    s69_score.py smoke <plan> <smoke.log>       PASS / FAIL criteria, then SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)
    s69_score.py stops <g|p> <ledger> [<repl ledger>]   one line `STOPS69 count=<n> rows=<...>` (always rc 0): the stop rows of a stage ledger (g: P38ROW ledgers of G1 / G2; p: P69ROW ledgers of a 69b stage)
    s69_score.py scoreg <g1|g2> <ld.log> [<repl.log>] | smokeg <g1|g2> <smoke.log> | stops <g|p> <ledger...>     stage G1 / G2 (plan 41d's P38ROW ledgers)
    hooks for place38_parse (stage G1 / G2): g_row(row, arm, cli, srv, drv, sha, sha_cand, sha_base, which)
    rows_of(paths) -> (rows, tokens): the P69ROW lines in order and the ABORT tokens.

Row witnesses (section 17.1 / 17.2). A failing PRECONDITION is a row void, replaced once under the stage's cap (41d's cap on G1 / G2: the 41d status stays WITNESS-FAIL, the registered label rides in row["void69"]):
  VOID-WITNESS  the controller echo (G and R4: bbr_rs, "burst-robust BBR" on the client; B and Z: quinn's BBR), the gate token (every G row gate=on and no other arm any gate=on; no Z row carries a [QCC] block), an unreadable
                fs_over on a G row, a null in any of the 22 clause fields (stages G1 / G2: a G, B or Z row that is not a DNF), the pacing echo (L, P), a missing seat / sha (VOID-SEAT)
  VOID-INERT    hand_bind <= 0 on a G row at c2 / c8 (stages G1 and A, the two §17.2 registers it for)
  VOID-NOREPAIR cod <= 0 on a B or Z row of stage A
  VOID-RHO      window_reliable: true missing on an end (RT, L: Realtime at rho = 1)
STOP is a LABEL, never a halt (plan 68 ran 36 / 36 rows with stops = 20): the stage runs its full table, the registered test / the report is always computed, and a stop only withholds PASS (it never masks a FAIL).
  fs_over > 0 on a G row (the gate leaked) is a stop on any row run, a voided original included. A G row without gate=on is first a VOID-WITNESS and is replaced (17.1); it is a stop (HARNESS-FAULT) only if the slot's FINAL row (the replacement) lacks it.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import plan69  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import s67_score as s67  # noqa: E402
import s68_report  # noqa: E402
import stage3_parse as sp  # noqa: E402
from threadp1_parse import inorder_delay_stats, last_tick_s  # noqa: E402

STOCK_ECHO, BRS_ECHO = "quinn congestion controller: BBR", "burst-robust BBR"      # bbr48_score.STOCK_ECHO / BRS_ECHO (a test asserts it)
INFRA = ("VOID-COTENANT", "VOID-ONDISK", "CONTAMINATED", "VOID-SEAT")
CRASH = ("VOID-RC", "NO_DATA")
LABELS = ("VOID-WITNESS", "VOID-INERT", "VOID-NOREPAIR", "VOID-RHO")
LONG_CELLS = (plan69.C2, plan69.C8)


def _register():
    for a in ("B", "G", "R4", "Z"):
        pp.AFAM.setdefault(a, "CAND")      # the stage's own witnesses are this module's; place38_parse reads them as a promoted build's


_register()


def clause_keys(cell):
    """The row keys of clause set v2's scored fields at a cell (goodput, cpu x2, lag_E x2, and inorder_delay_mean on the long cells): 22 over the four guard cells."""
    return [k for _, k, _ in pb.clause_defs(cell, "v2")]


def null_clause_fields(row):
    return [k for k in clause_keys(row["cell"]) if row.get(k) is None]


# ── the readings ──
def reading(cli, srv, drv=None, row=None, nbytes=None, cell="c2-100", arm="G"):
    """One row's witness readings (JSON-able), from the sender's log: the controller echo, the gate token, the [QCC] block, fs_over, hand_bind, spare_bind, B max, and s68_report's row metrics."""
    m = s68_report.row_metrics(cli, srv, drv or [], nbytes, cell, arm, (row or {}).get("mbps"), row=row)
    h = m.get("hoff") or {}
    paths = list((h.get("paths") or {}).values())
    num = lambda v: [x for x in v if isinstance(x, (int, float))]      # noqa: E731
    fso = num([p.get("fs_over") for p in paths])
    r7 = s67.readings(cli, srv, samples=False)      # the sender's last [DIAG] line: cod = the cumulative repair symbols (cum=<src>/<cod>/..), the registered `cod`
    w = {"cod": r7.get("cod"), "cc": m.get("cc"), "gates": h.get("gates") or [], "hoff_lines": h.get("n_lines") or 0,
         "qcc_block": any("[QCC]" in ln for ln in cli),
         "fs_over": int(sum(fso)) if fso else None,
         "hand_bind": max(num([p.get("hand_bind_mean") for p in paths]) or [None], key=lambda x: -1 if x is None else x),
         "spare_bind": max(num([p.get("spare_bind_mean") for p in paths]) or [None], key=lambda x: -1 if x is None else x),
         "B_max": max(num([p.get("B_max") for p in paths]) or [None], key=lambda x: -1 if x is None else x),
         "cod_src": m.get("cod_src"), "coded_share": m.get("coded_share"), "rr": m.get("rr"),
         "cpu_cli_gb": m.get("cpu_cli_gb"), "cpu_srv_gb": m.get("cpu_srv_gb"), "inorder_mean_ms": m.get("inorder_mean_ms")}
    return w


def witness_problems(kind, cell, w, stage, row=None):
    """-> [(label, text)] of the failed precondition witnesses of a row of arm kind B | G | R4 | Z at `stage` (g1 g2 k a rt l p)."""
    out = []
    want_brs = kind in ("G", "R4")
    if want_brs and w["cc"] != "bbr_rs":
        out.append(("VOID-WITNESS", f"cc-echo={w['cc']} on {kind} (want bbr_rs: 'burst-robust BBR' on the client)"))
    if not want_brs and w["cc"] != "bbr":
        out.append(("VOID-WITNESS", f"cc-echo={w['cc']} on {kind} (want quinn's BBR: 'quinn congestion controller: BBR' on the client)"))
    if kind == "G":
        if w["gates"] != ["on"]:
            out.append(("VOID-WITNESS", f"gate-not-on gates={w['gates']} hoff_lines={w['hoff_lines']} on G"))
        if w["fs_over"] is None:
            out.append(("VOID-WITNESS", "fs-over-unreadable on G"))
    elif "on" in w["gates"]:
        out.append(("VOID-WITNESS", f"gate=on on {kind}"))
    if kind == "Z" and w["qcc_block"]:
        out.append(("VOID-WITNESS", "qcc-bbr_rs-block-on-Z"))
    if kind == "G" and cell in LONG_CELLS and stage in ("g1", "a") and not (w["hand_bind"] or 0) > 0:
        out.append(("VOID-INERT", f"hand_bind={w['hand_bind']} on G at {cell} (want > 0)"))
    if stage == "a" and kind in ("B", "Z") and not (w.get("cod") or 0) > 0:
        out.append(("VOID-NOREPAIR", f"cod={w.get('cod')} on {kind} (want > 0)"))
    if stage in ("g1", "g2") and row is not None and not row.get("dnf"):
        nulls = null_clause_fields(row)
        if nulls:
            out.append(("VOID-WITNESS", "null-clause-field:" + ",".join(nulls)))
    return out


def stop_of(kind, w):
    """-> the STOP / fault readings of a G row (never a void): fs_over > 0, no gate=on."""
    s = []
    if kind == "G":
        if (w.get("fs_over") or 0) > 0:
            s.append(f"fs_over={w['fs_over']}")
        if (w.get("hoff_lines") or 0) > 0 and w.get("gates") != ["on"]:      # a row with no [HOFF] output at all (a crash, NO_DATA) takes 41d's crash path, not a STOP
            s.append("HARNESS-FAULT gate=on missing")
    return s


# ── stage G1 / G2 (plan 41d with the seats rebound) ──
def g_kind(which, arm):
    return "B" if arm == "BASE" else plan69.G_CAND_ARM[which]


def g_row(row, arm, cli, srv, drv, sha, sha_cand, sha_base, which):
    """Stage G1 / G2's side of one row (LD_WITNESS69 = g1 | g2, plan 41d): fills row["w69"] / row["void69"] / row["stop69"], returns the problems that void the row (the seat / sha comparison and the witnesses)."""
    import pool54_score
    p = pool54_score.sha_problems(arm, sha, sha_cand, sha_base)
    kind = g_kind(which, arm)
    w = reading(cli, srv, drv, row, row.get("bytes"), row["cell"], arm)
    probs = witness_problems(kind, row["cell"], w, which, row)
    w["kind"], w["which"] = kind, which
    row["w69"] = w
    row["void69"] = sorted({lab for lab, _ in probs})
    row["stop69"] = stop_of(kind, w)
    return p + ([] if row.get("dnf") else [f"{lab}: {txt}" for lab, txt in probs])


def slot_of(r):
    return (r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))


def stop_rows(rows_all):
    """-> [(row, [reasons])]: one entry per STOP ROW (a row with two reasons counts once), from every row run in ledger order (ld.log then repl.log).
    fs_over > 0 is a stop on any row run (a voided original, a DNF included). A gate-missing fault (HARNESS-FAULT) is a stop only on the FINAL row of a slot that WAS replaced (the replacement also lacks gate=on), whatever voided the first row and whether or not the final row finished (a DNF included):
    an unreplaced gate-off row (the cap used, too little time, a cut) stays an unreplaced void (UNSCOREABLE / NO VERDICT), never a stop."""
    final, count = {}, {}
    for r in rows_all:
        final[slot_of(r)] = r
        count[slot_of(r)] = count.get(slot_of(r), 0) + 1
    out = []
    for r in rows_all:
        reasons = []
        for s in r.get("stop69") or []:
            if s.startswith("HARNESS-FAULT") and not (final[slot_of(r)] is r and count[slot_of(r)] > 1):
                continue
            reasons.append(s)
        if reasons:
            out.append((r, reasons))
    return out


def sidecar_record(paths, out):
    """The envelope's stop record, written to a user-owned sidecar beside the (root-owned) ledger: echoed here so score.txt carries it."""
    p = os.path.join(os.path.dirname(paths[0]), "stops69.txt")
    if os.path.exists(p):
        out("STOPS69-RECORD " + open(p, errors="replace").read().strip().replace("\n", " | "))


def stops_line(kind, paths):
    rows_all = (pp.rows_of(paths)[0] if kind == "g" else rows_of(paths)[0])
    st = stop_rows(rows_all)
    return f"STOPS69 count={len(st)} rows=" + (";".join(f"{r['cell']}/{r['arm']}/s{r['seed']}/r{r['rep']}:{'+'.join(rs)}" for r, rs in st) or "none")


# section 17.3's bands of G / B per cell and clause (the medians of the live rows, after replacements); G2 (Z / B) has none registered
BANDS = {"c1s-400": {"goodput": (0.97, 1.03), "cpu_cli/GB": (1.00, 1.10), "cpu_srv/GB": (1.00, 1.12)}, "c1d-400": {"goodput": (0.98, 1.06)},
         "c2-100": {"goodput": (0.985, 1.005), "cpu_cli/GB": (1.04, 1.12), "cpu_srv/GB": (1.05, 1.15), "inorder_delay_mean": (0.08, 0.20)},
         "c8-100": {"goodput": (1.03, 1.15), "cpu_cli/GB": (1.03, 1.12), "cpu_srv/GB": (0.80, 0.95), "inorder_delay_mean": (0.01, 0.06)}}
BAND_KEY = {"goodput": lambda r, c: pb.value(r, c, "mbps"), "cpu_cli/GB": lambda r, c: pb.value(r, c, "cpu_cli"), "cpu_srv/GB": lambda r, c: pb.value(r, c, "cpu_srv"),
            "inorder_delay_mean": lambda r, c: pb.value(r, c, "inorder_mean")}      # place41b_score.value: the per-GB normalisation of the scored clauses (a row without its own bytes takes the cell's table size)


def _med(v):
    v = sorted(x for x in v if isinstance(x, (int, float)))
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def band69(rows, which, out):
    """One BAND69 line per cell and clause: the median ratio of the candidate arm (G in G1, Z in G2) to B against the registered band (G1 only), and a summary of the goodput and inorder_delay_mean clauses (17.5's CPU-only route needs them inside)."""
    arm = plan69.G_CAND_ARM[which]
    inside_all = True
    for cell, clauses in BANDS.items():
        for clause, (lo, hi) in clauses.items():
            def med(a):
                return _med([BAND_KEY[clause](r, cell) for r in rows if r["cell"] == cell and r["arm"] == a and r["status"] == "LIVE" and not r.get("dnf")])
            c, b = med("CAND"), med("BASE")
            ratio = None if c is None or not b else c / b
            if which == "g1":
                ok = None if ratio is None else lo <= ratio <= hi
                if clause in ("goodput", "inorder_delay_mean"):
                    inside_all = inside_all and ok is True
                out(f"BAND69 g1 {cell} {clause} {arm}/B ratio={'-' if ratio is None else '%.3f' % ratio} band={lo}..{hi} {'unread' if ok is None else 'inside' if ok else 'outside'}")
            else:
                out(f"BAND69 g2 {cell} {clause} {arm}/B ratio={'-' if ratio is None else '%.3f' % ratio} band=none (section 17.3 registers bands for G / B only)")
    if which == "g1":
        out(f"BAND69-SUMMARY g1 goodput and inorder_delay_mean clauses {'all inside' if inside_all else 'NOT all inside'} their bands (17.5's CPU-only route needs all inside)")


def score69g(paths, out=print, which="g1"):
    """score41d's output (the TRUNCATED mapping of plan 67), then the G witness table, the BAND69 lines, the STOPS69 line and `GATE-69G1|2 <class> (...)`. The class is computed in this order: UNSCOREABLE (an abort token), NO VERDICT
    (more than 4 voided slots, or 41d's own), UNSCOREABLE (an unreplaced witness void), FAIL, TRUNCATED (a cut battery), PASS. A STOP is a LABEL: it only replaces PASS / TRUNCATED (`GATE-69G1 STOP (computed PASS; ...)`) and is
    appended to any other class; it never masks a FAIL."""
    tr = s67.truncated(paths) or os.path.exists(os.path.join(os.path.dirname(paths[0]), "TRUNCATED"))      # the envelope records a cut as the user-owned TRUNCATED marker (the ledger itself is root-owned)

    def out41(ln):
        if tr and re.match(r"^(VERDICT )?GATE-41d(\[[^\]]*\])?\s", ln) and s67.passing(re.sub(r"^(VERDICT )?GATE-41d(\[[^\]]*\])?", "GATE", ln)):
            ln = re.sub(r"(GATE-41d(?:\[[^\]]*\])?)\s.*", r"\1 TRUNCATED (the battery was cut at LD_HARD)", ln)
        out(ln)
    res = pp._score_guard(paths, out41, "v2")
    rows_all, tokens = pp.rows_of(paths)
    rows, _ = pp.apply_replacements(rows_all)
    out("")
    out(f"G-WITNESS69 ({which}: row witnesses outside the min-p family; the verdict above is score41d's; arms B = BASE seat, {plan69.G_CAND_ARM[which]} = CAND seat)")
    for cell in plan69.GUARD_CELLS:
        rs = [r for r in rows if r["cell"] == cell]
        if not rs:
            continue
        labs = {}
        for r in rows_all:
            if r["cell"] == cell:
                for lab in r.get("void69") or []:
                    labs[lab] = labs.get(lab, 0) + 1
        out(f"  {cell:<8} B rows {len([r for r in rs if r['arm'] == 'BASE'])} {plan69.G_CAND_ARM[which]} rows {len([r for r in rs if r['arm'] == 'CAND'])}  voids read (every row run) {labs or 'none'}")
    unrep = [r for r in rows if r["status"] == "WITNESS-FAIL"]
    for r in unrep:
        out(f"  {'/'.join(r.get('void69') or ['WITNESS-FAIL'])} {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']} not replaced: {'; '.join(r.get('problems') or [])}")
    stops = stop_rows(rows_all)
    for r, rs in stops:
        out(f"  STOP69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']} ({r['status']}): {'; '.join(rs)}")
    out(stops_line("g", paths))
    sidecar_record(paths, out)
    aborted = sorted({t for t in tokens if t in pp.ABORT_TOKENS})
    name = "GATE-69G" + which[1:]
    band69(rows, which, out)
    _, rinfo = pp.apply_replacements(rows_all)
    # the computed class: an abort is UNSCOREABLE; more than 4 voided slots (§5.1) or 41d's own NO VERDICT is NO VERDICT; then an unreplaced void (UNSCOREABLE), FAIL, a cut battery (TRUNCATED), PASS: so this line agrees with score41d's VERDICT above
    if aborted:
        cls, txt = "UNSCOREABLE", "abort " + ",".join(aborted) + "; re-run"
    elif rinfo["too_many"] or res["gate"] == "NO VERDICT":
        cls, txt = "NO VERDICT", ("more than 4 voided slots; " if rinfo["too_many"] else "") + "GATE-41d NO VERDICT, re-run"
    elif unrep:
        cls, txt = "UNSCOREABLE", f"{len(unrep)} unreplaced witness void(s); re-run"
    elif res["gate"] == "FAIL":
        cls, txt = "FAIL", "GATE-41d FAIL"
    elif res["gate"] != "PASS":
        cls, txt = "UNSCOREABLE", f"GATE-41d {res['gate']}"
    elif tr:
        cls, txt = "TRUNCATED", "the battery was cut at LD_HARD: this is not the registered design"
    else:
        cls, txt = "PASS", ""
    computed = cls
    if stops and cls in ("PASS", "TRUNCATED"):      # a stop only withholds PASS: it never masks a FAIL, a NO VERDICT or an UNSCOREABLE
        cls, txt = "STOP", f"computed {computed}; {len(stops)} stop row(s): the gate or the harness is at fault"
    elif stops:
        txt = (txt + "; " if txt else "") + f"{len(stops)} stop row(s)"
    out(f"{name} {cls}" + (f" ({txt})" if txt else ""))
    return dict(res, truncated=tr, gate=cls, computed=computed), len(stops), len(unrep)


def smoke69g(path, which="g1", out=print):
    """The rehearsal criteria (section 17.7 item 6): a B row and a G (Z) row on each cell of the stage's smoke table, every one LIVE with its seat's binary and every witness read, and all of the cell's clause fields non-null."""
    rows, _ = pp.rows_of([path])
    got = {(r["cell"], r["arm"]): r for r in rows}
    bad = []

    def crit(name, fails):
        out(("PASS " if not fails else "FAIL ") + name + ("" if not fails else ": " + "; ".join(fails)))
        bad.extend(fails)
    want = [(c, a) for c, _, a, _, _ in plan69.g_table(which, True)]
    out(f"SMOKE69G {which} rows={len(rows)}/{len(want)}")
    crit("every smoke row ran", [f"{c} {a}: no row" for c, a in want if (c, a) not in got])
    rs = [got[k] for k in want if k in got]
    crit("every smoke row is LIVE", [f"{r['cell']} {r['arm']}: {r['status']} {r.get('problems')}" for r in rs if r["status"] != "LIVE"])
    crit(f"every witness is read and holds (controller echo, gate token, {'[QCC] block, ' if which == 'g2' else ''}fs_over, hand_bind on c2 / c8 G rows)",
         [f"{r['cell']} {r['arm']}: {r.get('void69') or 'no w69'}" for r in rs if r.get("w69") is None or r.get("void69")])
    crit("no STOP reading on any smoke row (fs_over > 0 on G, a G row without gate=on)", [f"{r['cell']} {r['arm']}: {r['stop69']}" for r in rs if r.get("stop69")])
    crit("all of the cell's clause fields are non-null on every smoke row (22 over the four cells in G1)", [f"{r['cell']} {r['arm']}: null {null_clause_fields(r)}" for r in rs if null_clause_fields(r)])
    crit("the 600 MB rows carry their size", [f"{r['cell']} {r['arm']}: bytes={r.get('bytes')}" for r in rs if r["cell"] in LONG_CELLS and r.get("bytes") != pp.BYTES41D[r["cell"]]])
    crit("bin_sha matches the row's seat", [f"{r['cell']} {r['arm']}: {x}" for r in rs for x in r.get("problems") or [] if x.startswith("bin-sha")])
    if bad:
        out("SMOKE-FAIL " + "; ".join(bad))
        return 1
    out("SMOKE-PASS")
    return 0


# ── stages K, A, RT, L, P (reported only) ──
def sha_problems(seat, sha):
    want = os.environ.get("LD_SHA_" + (seat or ""))
    if not want or not sha:
        return [f"bin-sha-uncheckable (row sha {str(sha)[:12] or None}, seat {seat} expects {str(want)[:12] or None}: LD_SHA_{seat} did not reach the parser)"]
    return [] if sha == want else [f"bin-sha={str(sha)[:12]} (want {want[:12]} for seat {seat})"]


def row_of(plan_id, cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None):
    st = plan69.PLAN_STAGE[plan_id]
    seat = plan69.seat_of(plan_id, arm)
    sp.ARM_SPEC[arm] = ("window", "Rlc", plan69.STAGE_HINT[st], "ACTIVE")
    row = pp.make_row(cell, arm, seed, rep, rc, wall, drv, cli, srv, int(cot or 0), sha, "def")
    row["plan69"], row["plan"], row["stage"], row["seat"] = True, plan_id, st, seat
    spec = plan69.armspec(plan_id, cell, arm)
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
    probs = witness_problems(arm, cell, w, st, None)
    if st in ("rt", "l") and not (w["wr_cli"] is True and w["wr_srv"] is True):
        probs.append(("VOID-RHO", f"rho-not-one-witness cli={w['wr_cli']} srv={w['wr_srv']} (want window_reliable: true on both ends)"))
    if st in ("l", "p"):
        tok = [x.split("=", 1)[1] for x in spec[3] if x.startswith("RWM_PERF_RATE_MBIT=")][0]
        if not w["pace_echo"] or w["pace_gate_cli"] != tok:
            probs.append(("VOID-WITNESS", f"pace-echo={w['pace_echo']} gate_cli={w['pace_gate_cli']} (want {tok})"))
    row["w69"], row["stop69"] = w, stop_of(arm, w)
    row["void69"] = sorted({lab for lab, _ in probs})
    sha_p = sha_problems(seat, sha)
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
    elif cur == "LIVE" and st in ("k", "a") and not dnf and row["tick_span_s"] < pb.MIN_TICK_S:
        row["status"] = "VOID-SHORT"
        row["problems"].append(f"short-row last-tick={row['tick_span_s']}s (< {pb.MIN_TICK_S:g} s)")
    return row


def error_row(plan_id, cell, arm, seed, rep, rc, e):
    return {"plan69": True, "plan": plan_id, "cell": cell, "arm": arm, "store": "def", "seed": str(seed), "rep": int(rep), "rc": int(rc) if str(rc).lstrip("-").isdigit() else 1,
            "status": "NO_DATA", "problems": [f"parser-error {type(e).__name__}: {e}"], "dnf": None, "w69": {}, "stop69": [], "mbps": None, "cpu_cli": None, "cpu_srv": None}


def rows_of(paths):
    rows, tokens = [], []
    for path in paths:
        for ln in lc.read(path):
            if ln.startswith("P69ROW "):
                try:
                    rows.append(json.loads(ln[len("P69ROW "):]))
                except ValueError:
                    tokens.append("MALFORMED-P69ROW")
            for t in pp.ABORT_TOKENS:
                if ln.startswith(t):
                    tokens.append(t)
    return rows, tokens


def live(rows, cell, arm):
    return [r for r in rows if r["cell"] == cell and r["arm"] == arm and r["status"] == "LIVE"]


def smoke(plan_id, path, out=print):
    rows, _ = rows_of([path])
    got = {(r["cell"], r["arm"]): r for r in rows}
    want = [(c, a) for c, _, a, _, _ in plan69.plan(plan_id, True)]
    bad = []

    def crit(name, fails):
        out(("PASS " if not fails else "FAIL ") + name + ("" if not fails else ": " + "; ".join(fails)))
        bad.extend(fails)
    out(f"SMOKE69 {plan_id} rows={len(rows)}/{len(want)}")
    crit("every smoke row ran", [f"{c} {a}: no row" for c, a in want if (c, a) not in got])
    rs = [got[k] for k in want if k in got]
    crit("every smoke row is LIVE with every witness read", [f"{r['cell']} {r['arm']}: {r['status']} {r['problems']}" for r in rs if r["status"] != "LIVE"])
    crit("no STOP reading on any smoke row (fs_over > 0 on G, a G row without gate=on)", [f"{r['cell']} {r['arm']}: {r['stop69']}" for r in rs if r.get("stop69")])
    crit("bin_sha matches the row's seat", [f"{r['cell']} {r['arm']}: {x}" for r in rs for x in r.get("problems") or [] if x.startswith("bin-sha")])
    if bad:
        out("SMOKE-FAIL " + "; ".join(bad))
        return 1
    out("SMOKE-PASS")
    return 0


def score(plan_id, paths, out=print):
    import s69_report
    return s69_report.report(plan_id, paths, out)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        plan_id, a = (a[0], a[1:]) if a and a[0].startswith("69") else (os.environ.get("LD_PLAN", ""), a)
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = a[9] if len(a) > 9 else 0
        sha = a[10] if len(a) > 10 else None
        os.environ.setdefault("LD_PLAN", plan_id)
        try:
            r = row_of(plan_id, cell, arm, seed, rep, rc, wall, lc.read(drv), lc.read(cli), lc.read(srv), cot, sha)
        except Exception as e:      # never raise: a parser that dies deletes the rows the abort accounting is made of
            r = error_row(plan_id, cell, arm, seed, rep, rc, e)
        print("P69ROW " + json.dumps(r, sort_keys=True, default=str))
        return 0
    if cmd == "score":
        score(a[0], a[1:])
        return 0
    if cmd == "smoke":
        return smoke(a[0], a[1])
    if cmd == "scoreg":
        score69g(a[1:], print, a[0])
        return 0
    if cmd == "smokeg":
        return smoke69g(a[1], a[0])
    if cmd == "stops":
        print(stops_line(a[0], a[1:]))
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
