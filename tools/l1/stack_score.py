#!/usr/bin/env python3
"""The stack promotion guard's scorer (docs/derivations/reg-bbr-stack-promotion.md section 3): stage G under clause set v3 (S against B), the off-Bulk core family (A R P M, held cells A c8 and L; S against B, trade band
1.12 on every CPU clause), the absolute clauses A1, A2, A8 on B and S per cell by form section 5.2's four-case rule, and the reported comparisons (B2 vs B, Z vs B, F1 vs S). It scores whatever session ledgers it is given;
a missing part reads NO VERDICT, never PASS.

    stack_score.py score [--label NAME] [--out score.txt] [--nperm N] [--stops N] [--confirm <stage>=<ledger>[,..]] [--confirm-abs <stage>/<cell>=seen|clear] <stage>=<ledger>[,<ledger>] ...      stage in G C A R P M L (D rows are not scored here: the stage-D CPU price is read by stack_report)
    prints / writes the session's score text ending in `STACK-LABEL <label>`

The label is the worse of the parts in the form's precedence (4.4): ABS-FAIL, FAIL, HOLD-CONFIRM, NO VERDICT, GUARD-BLIND (the gate member silent), TRADE, PASS. F1 is reported against S, never scored: its silence is printed
(GUARD-BLIND F1) and changes nothing. CALIBRATION-AFTER is printed: the seat calibration is not a precondition of this session (its remedies are built in) and runs before the next batch; A3-A7 are not built (cut from the registration)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import plan_offbulk as po  # noqa: E402
import plan_stack as ps  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import place41b_score as pb  # noqa: E402
import truth_check as tc  # noqa: E402
import uscore as us  # noqa: E402

CORE_STAGES = ("A", "R", "P", "M")
HELD_CELLS = ("A/c8-100", "L/c2-100")          # form 5.3 as the registration lists them: they veto and never supply ACTS
TRADE_BAND = 1.12
TRADE_SOURCE = "S06 server CPU flag (coordinator-declared band)"
CORE_TRADE = [(s, "c2-100", c, TRADE_BAND, TRADE_SOURCE) for s in CORE_STAGES for c in ("cpu_cli/GB", "cpu_srv/GB")]
# the named owner trade (lower band, goodput is higher-is-better): at R c2 the S/B goodput median may fall to 0.95, set by the owner on 2026-12-04 before any row (it replaced 0.98, item 17b's
# store-law default); the source arm is S, same stage. Outside it the family's own rule stands (a failure)
REALTIME_GOODPUT = ("R", "c2-100", "goodput", 0.95, "owner decision 2026-12-04, before rows (replaced item 17b's 0.98; source arm S, stage R)", "Realtime goodput, owner 2026-12-04")
# The owner's PROMOTE rule (2026-12-04): sessions 1 and 2 read PASS or TRADE inside these bands, every S row finishes and no S row collapses -> the default flips to bbr_rs + gate without a
# further owner question. The decision reads the session-1 and session-2 stages only.
PROMOTE_STAGES = ("G", "C", "A", "R", "P")
PROMOTE_CPU_MAX = TRADE_BAND
PROMOTE_RT_GOODPUT_MIN = 0.95
CORE_TRADE = CORE_TRADE + [REALTIME_GOODPUT]
R2B_MEDIAN, R2B_ROW = 0.05, 0.25
QMIN_LATCH_US, N_LATCH, QRN_MIN = 500, 3, 2          # the A2 exposure witness at C (s69c_report's section 5): a latched minimum on >= 3 completed S rows, ProbeRtt (qrn >= 2) on every active leg of every one
DECISION_STAGES = ("G", "C", "A", "R", "P")          # sessions 1 and 2
HELD_MIN_LIVE = 10                                   # a held pool with fewer live S rows is unread: NO VERDICT
A2_CELLS = {("G", "c2-100"), ("G", "c8-100"), ("C", "c1s-400"), ("C", "c1d-400")}
A8_STAGES = ("G", "C")          # the Bulk stages; the core's T-loss is offbulk_family's (stage cells A R P M L)
CRASH = rw.CRASH
PRECEDENCE = ("ABS-FAIL", "FAIL", "HOLD-CONFIRM", "NO VERDICT", "GUARD-BLIND", "TRADE", "PASS")
OWED = os.path.join(HERE, "truth_owed.txt")


def _slot(r):
    return (r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))


def final_rows(rows):
    """The last row of every slot (a replacement supersedes its void; a replaced B crash is no 13th worst-rank row), in first-seen order."""
    final = {}
    for r in rows:
        final[_slot(r)] = r
    return list(final.values())


# ── absolute clauses (3.2) ──
def four_case(b_pass, s_pass):
    """Form 5.2 on one cell: -> OK | ABS-FAIL (S fails, B passes) | HELD-FINDING (B fails, S passes: a finding on main, the cell vetoes) | HELD-DEFECT (both fail)."""
    if b_pass and s_pass:
        return "OK"
    if s_pass and not b_pass:
        return "HELD-FINDING"
    if b_pass and not s_pass:
        return "ABS-FAIL"
    return "HELD-DEFECT"


def a1_arm(rows, arm, cell):
    """A1: every row of the arm at the cell completes (no DNF, no VOID-RC / NO_DATA). -> (pass, detail)."""
    rs = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
    bad = [f"s{r['seed']}r{r['rep']}:{'DNF' if r.get('dnf') else r['status']}" for r in rs if r.get("dnf") or r.get("status") in CRASH]
    return (bool(rs) and not bad), (",".join(bad) or ("no rows" if not rs else "all complete"))


def a2_arm(rows, arm, cell, every_run=False):
    """A2: R2b per row (the max over active legs): the cell median <= 0.05 and no row > 0.25. An unread LIVE row fails (a collapse cannot be excluded on it). every_run: also every superseded or
    voided row that carries an R2b reading (S's rows: a collapse on a row later replaced still counts). -> (pass, detail)."""
    rs = [r for r in rows if r["cell"] == cell and r["arm"] == arm and not r.get("dnf") and (r.get("status") == "LIVE" or (every_run and (r.get("b48") or {}).get("r2b") is not None))]
    vals = [(r.get("b48") or {}).get("r2b") for r in rs]
    have = [v for v in vals if v is not None]
    if not rs or len(have) < len(rs):
        return False, f"unread {len(rs) - len(have)} of {len(rs)} rows"
    med = sorted(have)[len(have) // 2] if len(have) % 2 else 0.5 * (sorted(have)[len(have) // 2 - 1] + sorted(have)[len(have) // 2])
    return (med <= R2B_MEDIAN and max(have) <= R2B_ROW), f"median {med:.3f} max {max(have):.3f}"


def a8_cell(rows, cell, owed, cls):
    """A8: T-loss fed / truth in [0.90, 1.10] per row where the leg lost >= 1 000, else pooled (truth_check.classify). -> (b_pass, s_pass, state, detail): pass None = UNREAD-LOWCOUNT (the cell is held, neither passes nor fails)."""
    t = tc.classify(rw.live(rows, "B", cell), rw.live(rows, "S", cell), cls, owed)
    if t["verdict"] == "UNREAD-LOWCOUNT":
        return None, None, "UNREAD-LOWCOUNT", f"B {tc.fmt_span(t['base'])} S {tc.fmt_span(t['cand'])}"
    return t["n_out_base"] == 0, t["n_out_cand"] == 0, t["verdict"], f"B {tc.fmt_span(t['base'])} ({t['n_out_base']} out) S {tc.fmt_span(t['cand'])} ({t['n_out_cand']} out)"


def absolute(stages, owed=None, out=print, confirm=None):
    """A1 / A2 / A8 at every stage and cell given. -> dict(verdict ABS-FAIL | HOLD-CONFIRM | PASS | NO VERDICT, fail [...], held {"<stage>/<cell>": reading}, lines)."""
    owed = owed if owed is not None else tc.load_owed(OWED)
    cf = confirm
    fails, held, confirm, any_ = [], {}, [], False
    s_bad = []      # S's own A1 / A2 failures, whatever B reads (the PROMOTE rule: every S row finishes, no S row collapses)
    for s in ("G", "C") + CORE_STAGES + ("L",):
        every = stages.get(s) or []      # every row run, superseded ones too: S's A1 / A2 read them all (a DNF or a collapse later replaced still counts)
        rows = final_rows(every)
        for cell in sorted({r["cell"] for r in rows}):
            cls = f"{s}/{cell}"
            checks = [("A1", a1_arm(rows, "B", cell), a1_arm(every, "S", cell))]
            if (s, cell) in A2_CELLS:
                checks.append(("A2", a2_arm(rows, "B", cell), a2_arm(every, "S", cell, every_run=True)))
            for name, (bp, bd), (sp_, sd) in checks:
                any_ = True
                case = four_case(bp, sp_)
                if not sp_:
                    s_bad.append(f"{name} {cls}")
                out(f"ABS {name} {cls} B={'pass' if bp else 'FAIL'} ({bd}) S={'pass' if sp_ else 'FAIL'} ({sd}) -> {case}")
                if case == "ABS-FAIL":
                    fails.append(f"{name} {cls}")
                elif case.startswith("HELD"):
                    held[cls] = f"{name} {case}: B {bd}; S {sd}"
            if s in A8_STAGES:
                bp, sp_, state, detail = a8_cell(rows, cell, owed, cls)
                any_ = True
                if bp is None:
                    held[cls] = f"A8 UNREAD-LOWCOUNT: {detail}"
                    out(f"ABS A8 {cls} UNREAD-LOWCOUNT -> HELD ({detail})")
                    continue
                case = four_case(bp, sp_)
                n_out = tc.classify(rw.live(rows, "B", cell), rw.live(rows, "S", cell), cls, owed)["n_out_cand"]
                if case == "ABS-FAIL" and n_out < 2:      # one out-of-band S row: waits for the registered confirmation run (offbulk_family's rule); none given -> HOLD-CONFIRM
                    seen = ((cf or {}).get("abs") or {}).get(cls)
                    if seen is None:
                        confirm.append(f"A8 {cls}")
                        out(f"ABS A8 {cls} {detail} -> HOLD-CONFIRM (one S row out of band; no confirmation run given)")
                        continue
                    if not seen:
                        out(f"ABS A8 {cls} {detail} -> cleared (not seen again in the confirmation run)")
                        continue
                    out(f"ABS A8 {cls} {detail} -> seen again in the confirmation run")
                out(f"ABS A8 {cls} {detail} -> {case}")
                if case == "ABS-FAIL":
                    fails.append(f"A8 {cls}")
                elif case.startswith("HELD"):
                    held[cls] = f"A8 {case}: {detail}"
    for cls, why in sorted(held.items()):
        out(f"ABS-HELD {cls} ({why}): the cell vetoes and never supplies ACTS")
    v = "ABS-FAIL" if fails else ("HOLD-CONFIRM" if confirm else ("PASS" if any_ else "NO VERDICT"))
    return {"verdict": v, "fail": fails, "held": held, "confirm": confirm, "s_bad": s_bad}


def exposure_c(rows, out=print):
    """A2's exposure witness at C, per cell: the completed live S rows; a latched minimum (last qmin_us <= 500 us on an active leg) on >= 3 of them and ProbeRtt (qrn_last >= 2) on every
    active leg of every one. Unexposed, A2 at C tested nothing: NO VERDICT. -> {cell: (ok, detail)}"""
    res = {}
    for cell in sorted({r["cell"] for r in rows}):
        done = [r for r in final_rows(rows) if r["cell"] == cell and r["arm"] == "S" and r.get("status") == "LIVE" and not r.get("dnf")]
        latched, short = 0, []
        for r in done:
            b = r.get("b48") or {}
            qc = b.get("qcc") or []
            legs = b.get("legs")
            act = [i for i, lg in enumerate(legs) if (lg.get("active_n") or 0) > 0] if legs is not None else list(range(len(qc)))
            if any(i < len(qc) and isinstance(qc[i].get("qmin_us_last"), (int, float)) and qc[i]["qmin_us_last"] <= QMIN_LATCH_US for i in act):
                latched += 1
            bad = [i for i in act if not (i < len(qc) and isinstance(qc[i].get("qrn_last"), (int, float)) and qc[i]["qrn_last"] >= QRN_MIN)]
            if bad or not act:
                short.append(f"s{r['seed']}r{r['rep']} legs {bad or 'none active'}")
        ok = len(done) >= 12 and latched >= N_LATCH and not short
        det = f"latched minimum on {latched} of {len(done)} completed S rows (need >= {N_LATCH} of 12); qrn < {QRN_MIN}: {short[:4] or 'none'}"
        out(f"EXPOSURE C/{cell} {'OK' if ok else 'NOT-EXPOSED'}: {det}")
        res[cell] = (ok, det)
    return res


def ledger_check(stage, rows, text):
    """One decision stage's ledger against its plan: LD-BATTERY-DONE printed, every plan_stack.expect_slots slot has a row, no slot's last row an unreplaced void, no row outside the plan. -> [problems]."""
    probs = []
    if "LD-BATTERY-DONE" not in text:
        probs.append("no LD-BATTERY-DONE (the battery did not finish)")
    exp = ps.expect_slots(ps.STAGE_PLAN[stage])
    got = {_slot(r) for r in rows}
    miss = sorted(exp - got)
    if miss:
        probs.append(f"cut: {len(miss)} of {len(exp)} slots without a row ({miss[:3]})")
    unrep = [_slot(r) for r in final_rows(rows) if str(r.get("status", "")).startswith("VOID")]
    if unrep:
        probs.append(f"incomplete: {len(unrep)} slot(s) end in an unreplaced void ({unrep[:3]})")
    alien = sorted(got - exp)
    if alien:
        probs.append(f"{len(alien)} row(s) outside the plan ({alien[:3]})")
    return probs


def sha_check(rows):
    """Each row's bin_sha against plan_stack.PIN_SHA of its arm's seat (on the host, beside the battery's own check). -> [problems]."""
    bad = []
    for r in rows:
        seat = ps.ARM_SEAT.get(r["arm"], "")
        want = os.environ.get(f"LD_SHA_{seat}") if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get(f"LD_SHA_{seat}") else ps.PIN_SHA.get(seat)      # the stub seats (a test seam)
        if r.get("bin_sha") != want:
            bad.append(f"{_slot(r)} bin_sha {str(r.get('bin_sha'))[:12]} (want {str(want)[:12]})")
    return bad


def stops_of(stages):
    """Stages whose S / F1 rows carry a STOP (stop69, fs_over > 0), read from the rows."""
    return sorted(s for s, rows in stages.items() if any(r.get("stop69") and r.get("arm") in ("S", "F1") for r in rows))


def promote_cpu_clauses(stages):
    """Every (stage, cell, clause) of sessions 1 and 2 where CPU is a trade clause: G's v3 trade clauses (all four cells; c1s cpu_srv is reported only, so not one) and the core trade at
    A / R / P c2 (C carries no CPU clause)."""
    v3 = pb.GUARD_SETS["v3"]
    out = []
    for cell in sorted({r["cell"] for r in stages.get("G") or []}):
        out += [("G", cell, cl) for cl in v3["trade"] if cl not in v3["reported"].get(cell, ())]
    out += [(s, c, cl) for s, c, cl, *_ in CORE_TRADE if s in PROMOTE_STAGES and cl in v3["trade"]]
    return out


def promote(stages, label, ab, out=print):
    """The owner's PROMOTE rule (2026-12-04). yes iff: stages G C A R P all given and no session-3 stage (M, L) mixed in; the label PASS or TRADE; S finishes every row and never collapses (its own
    A1 / A2 readings); every S/B CPU-per-GB median of a CPU trade clause (promote_cpu_clauses) at most 1.12 on its point estimate (an EDGE reading, within the identical-seat shift of
    the cap, is inside only if the point estimate is <= 1.12); R c2 goodput S/B at least 0.95. -> (yes, [reasons for no])"""
    import offbulk_stats as ost
    why = []
    miss = [s for s in PROMOTE_STAGES if not stages.get(s)]
    if miss:
        why.append("stages missing: " + ",".join(miss))
    extra = [s for s in ("M", "L") if stages.get(s)]
    if extra:
        why.append("session-3 stages given (" + ",".join(extra) + "): the decision reads sessions 1 and 2 only")
    if label not in ("PASS", "TRADE"):
        why.append(f"label {label}")
    if ab.get("s_bad"):
        why.append("S does not finish or collapses: " + ", ".join(ab["s_bad"]))

    def ratio(rows, cell, clause):
        b = [x for x in (rw.clause_value(r, clause) for r in rw.live(rows, "B", cell)) if x is not None]
        s = [x for x in (rw.clause_value(r, clause) for r in rw.live(rows, "S", cell)) if x is not None]
        return None if not b or not s or not ost.median(b) else ost.median(s) / ost.median(b)
    v3 = pb.GUARD_SETS["v3"]
    for st, cell, cl in promote_cpu_clauses(stages):
        x = ratio(final_rows(stages.get(st) or []), cell, cl)
        reading = pb.trade_reading(x, cl, PROMOTE_CPU_MAX, v3["trade_res"])
        if x is not None and reading == "EDGE":       # within the identical-seat shift of the cap: inside only if the point estimate is <= 1.12
            out(f"PROMOTE-EDGE {st}/{cell} {cl} S/B {_fmt(x)}: within the identical-seat shift of {PROMOTE_CPU_MAX}, counted {'inside' if x <= PROMOTE_CPU_MAX else 'outside'} on its point estimate")
        if x is None or x > PROMOTE_CPU_MAX:
            why.append(f"{st}/{cell} {cl} S/B {_fmt(x)} (max {PROMOTE_CPU_MAX}): CPU above the band, report to the owner")
    rt = final_rows(stages.get("R") or [])
    x = ratio(rt, "c2-100", "goodput") if rt else None
    if x is None or x < PROMOTE_RT_GOODPUT_MIN:
        why.append(f"R/c2-100 goodput S/B {_fmt(x)} (min {PROMOTE_RT_GOODPUT_MIN})")
    if why:
        out("PROMOTE no (owner rule 2026-12-04): " + "; ".join(why))
    else:
        out("PROMOTE yes (owner rule 2026-12-04): sessions 1 and 2 read " + label + ", CPU per GB within +12 %, Realtime goodput at least 0.95 of main, every S row finished, no collapse: "
            "the default flips to bbr_rs + gate without a further owner question")
    return (not why), why


# ── stage G ──
def stage_g(rows, n_perm, out=print):
    rows = final_rows(rows)
    buf = []
    try:
        res = pb.score_v3(rows, "B", "S", pb.GUARD_DESIGN, out=buf.append, n_perm=n_perm)
    except pb.EmptyPool as e:
        out(f"G-V3 NO VERDICT ({e})")
        return {"label": "NO VERDICT", "p": None}
    for ln in buf:
        out("G " + ln)
    out(f"G-V3 {res['label']} p={_g(res['p'])} n_clauses={res['n_clauses']} unread={len(res['unread'])}")
    return res


def reported_g(rows, n_perm, out=print):
    """B2 against B (v2 and v3), Z against B (v2), F1 against S (per-clause medians, owner timer wakes per GB): reported, decide nothing."""
    rows = final_rows(rows)
    arms = {r["arm"] for r in rows}
    for test, label in (("B2", "B2-vs-B (same binary, the two-seat A/A)"), ("Z", "Z-vs-B (identity)")):
        if test not in arms:
            out(f"REPORTED {label}: no {test} rows")
            continue
        r2 = pb.statistic_rank(rows, "B", test, n_perm=n_perm, cells=pb.CELLS_GUARD, design=pb.GUARD_DESIGN, clause_set="v2")
        out(f"REPORTED {label} v2 rank-minp p={r2['p']:.4f} (Monte Carlo, as registered) argmin {r2['argmin']}")
        if test == "B2":
            r3 = pb.score_v3(rows, "B", "B2", pb.GUARD_DESIGN, out=lambda *_: None, n_perm=n_perm)
            out(f"REPORTED {label} v3 (exact null) {r3['label']} p={_g(r3['p'])} argmin {r3['argmin']}")
    if "F1" in arms:
        for cell, _ in pb.CELLS_GUARD:
            for _, k, _ in pb.clause_defs(cell, "v3") + pb.reported_defs(cell, "v3"):
                s_ = [pb.value(r, cell, k) for r in pb.live(rows, cell, "S")]
                f_ = [pb.value(r, cell, k) for r in pb.live(rows, cell, "F1")]
                s_, f_ = [x for x in s_ if x is not None], [x for x in f_ if x is not None]
                ms, mf = _med(s_), _med(f_)
                out(f"REPORTED F1-vs-S {cell} {k} S={_fmt(ms)} F1={_fmt(mf)} ratio={_fmt(None if not ms or mf is None else mf / ms)}")
        out(f"REPORTED F1 owner_timer_wakes/GB median {_fmt(_med([r.get('wakes_gb') for r in rows if r['arm'] == 'F1' and r.get('status') == 'LIVE' and r.get('wakes_gb') is not None]))} "
            f"(S {_fmt(_med([r.get('wakes_gb') for r in rows if r['arm'] == 'S' and r.get('status') == 'LIVE' and r.get('wakes_gb') is not None]))})")
    else:
        out("REPORTED F1-vs-S: no F1 rows")


def _g(x):
    """A p-value for the text: the exact null resolves p far below 1e-4, so four significant digits, not four decimals."""
    return f"{x:.4g}"


def _med(v):
    v = sorted(x for x in v if x is not None)
    return None if not v else (v[len(v) // 2] if len(v) % 2 else 0.5 * (v[len(v) // 2 - 1] + v[len(v) // 2]))


def _fmt(x):
    return "-" if x is None else f"{x:.4g}"


# ── the core ──
def reported_r(rows, out=print):
    """Stage R's reported readings (never scored): per arm the median and range of the [DIAG]-tick readings (source symbols sent / acked at 2 s and 5 s, the steady source rate 5-11 s, the whole-row coded share), then R4 against B and S against R4
    per clause (cell medians and their ratio)."""
    rows = [r for r in final_rows(rows) if r.get("stage") == "R" and r.get("status") == "LIVE"]
    arms = [a for a in ("B", "Z", "S", "R4") if any(r["arm"] == a for r in rows)]
    for a in arms:
        rr = [r for r in rows if r["arm"] == a]
        for k in R_READINGS:
            v = [x for x in ((r.get("r_read") or {}).get(k) for r in rr) if x is not None]
            out(f"REPORTED R-READ {a} {k} n={len(v)}/{len(rr)} median {_fmt(_med(v))} range {_fmt(min(v)) if v else '-'}..{_fmt(max(v)) if v else '-'}")
    if "R4" not in arms:
        out("REPORTED R4-vs-B / S-vs-R4: no R4 rows")
        return
    for num, den, label in (("R4", "B", "R4/B"), ("S", "R4", "S/R4")):
        for clause in rw.CLAUSES:
            n_, d_ = [_med([rw.clause_value(r, clause) for r in rows if r["cell"] == "c2-100" and r["arm"] == x]) for x in (num, den)]
            out(f"REPORTED {label} R/c2-100 {clause} {num}={_fmt(n_)} {den}={_fmt(d_)} ratio={_fmt(None if not d_ or n_ is None else n_ / d_)}")


R_READINGS = ("src_t2", "ack_t2", "src_t5", "ack_t5", "src_rate_5_11", "coded_share_whole")


def core_reg(cand, variant="law", trade=True):
    """The off-Bulk family's registration for the stack guard: the exact null on every pool (`null: exact`), no gauge."""
    return {"variant": variant, "base_arm": "B", "cand_arm": cand, "law": None, "trade": list(CORE_TRADE) if trade else [], "readouts": {}, "fixes_input": None, "members": [], "bounds": [], "pins": {}, "null": "exact"}


def core(stages, held_cells, n_perm, owed, out=print, confirm=None):
    """The family scorer over A R P M and the held cells (A c8, L) as veto pools. Readouts are reported (the registration predicts none), so a HOLD-UNPREDICTED row of 4.4 is dropped and printed."""
    st = {s: final_rows(stages[s]) for s in CORE_STAGES + ("L",) if stages.get(s)}
    if not any(s in st for s in CORE_STAGES):
        return None
    try:
        res = fam.score_guard(core_reg("S"), st, owed=owed, n_perm=n_perm, flags={"held_cells": sorted(held_cells)}, confirm=confirm)
    except pb.EmptyPool as e:
        out(f"CORE NO VERDICT ({e})")
        return {"verdict": "NO VERDICT", "res": None, "identity": None, "dropped": [], "b2": None}
    strip = lambda lab: "+".join(x for x in lab.split("+") if x != "HOLD-UNPREDICTED")      # noqa: E731
    fired = [(o, strip(lab), d) for o, lab, d in res.fired_detail if strip(lab)]
    dropped = [lab for _, lab, _ in res.fired_detail if "HOLD-UNPREDICTED" in lab]
    verdict = fired[0][1] if fired else "PASS"
    for (s, c), v in sorted(res.stage_cells.items()):
        out(f"CORE {s}/{c} role={v['role']} truth={v['truth']['verdict']} live={v['live_c']}+{v['live_b']}")
    fm = res.family
    out(f"CORE-FAMILY p={_g(fm['p'])} null={fm.get('method')} labellings={fm['n_perm']} clauses={fm['n_clauses']} argmin={fm.get('argmin_label')} trade={fm['trade']} confirm={fm['confirm']}")
    for c in res.clauses:
        out(f"CORE-CLAUSE {c['stage']}/{c['cell']} {c['clause']} S/B={_fmt(c['ratio'])} p={_g(c['p'])}")
    tres = pb.GUARD_SETS["v3"]["trade_res"]
    for t in CORE_TRADE:
        cl = next((c for c in res.clauses if (c["stage"], c["cell"], c["clause"]) == t[:3]), None)
        if cl is not None and t[2] in tres:
            out(f"CORE-TRADE-RESOLUTION {t[0]}/{t[1]} {t[2]} S/B={_fmt(cl['ratio'])} band {t[3]} res {tres[t[2]]}: {pb.trade_reading(cl['ratio'], t[2], t[3], tres)} (RESOLVED iff |ratio - band| > res; EDGE: within the measurement's resolution, the label is unchanged)")
    for nm in fm.get("trade_names") or []:
        out(f"CORE-TRADE-NAMED {nm}: inside its band, the label is TRADE")
    for t, r in fm.get("trade_out") or []:
        if len(t) > 5 and t[5]:
            out(f"named owner trade: {t[5].split(',')[0]} below {t[3]} (S/B {_fmt(r)}): not a trade, the family's own rule stands")
    for rd in res.readouts:
        out(f"CORE-READOUT {rd['name']} {rd['stage']}/{rd['cell']} moved={rd['moved']} p2={rd['p2']:.4f} (reported, not predicted)")
    for line in res.abs_lines:
        out(f"CORE-ABS {line['clause']} {line['stage']}/{line['cell']} {line['verdict']}")
    u_report(st, res, out)
    out(f"CORE {verdict} (fired {[lab for _, lab, _ in fired]})")
    ident = None
    if any(r["arm"] == "Z" for s in CORE_STAGES for r in st.get(s, [])):
        zr = fam.score_guard(core_reg("Z", "identity", trade=False), {s: [r for r in st[s]] for s in CORE_STAGES if s in st}, owed=owed, n_perm=n_perm, flags={"held_cells": sorted(held_cells)})
        ident = zr.verdict
        out(f"REPORTED Z-vs-B identity variant (A R P M): {ident} family p={_g(zr.family['p'])} argmin {zr.family.get('argmin_label')}")
    b2 = b2_vs_b(st, owed, n_perm, out)
    if st.get("R"):
        reported_r(st["R"], out)
    return {"verdict": verdict, "res": res, "identity": ident, "dropped": dropped, "b2": b2}


def u_report(st, res, out=print):
    """GUARD-U (paper 9.1) per non-paced stage-cell of the core, S against B, and at R also Z and R4 against B; GUARD-FLOOR at R (this guard has no BL arm: unread). A report: the stack guard's label
    is the offbulk-v2 family's."""
    for (s, c), r in sorted(res.u.items()):
        if not r.get("paced"):
            out(us.line(s, c, r, "arms=S/B role=%s decides=no" % r["role"]))
    for arm in ("Z", "R4"):
        rows = [r for r in st.get("R", []) if r["cell"] == "c2-100" and r.get("status") in ("LIVE",) + CRASH]
        b_ = [fam.u_entry(r) for r in rows if r["arm"] == "B"]
        c_ = [fam.u_entry(r) for r in rows if r["arm"] == arm]
        if b_ and c_:
            out(us.line("R", "c2-100", us.score(b_, c_, po.stage_price("R")), "arms=%s/B role=reported decides=no" % arm))
    if st.get("R"):
        out(us.floor_line("R", "c2-100", [], []))


def b2_vs_b(st, owed, n_perm, out=print):
    """Stage A's second BASE seat against the first at A c8 (the off-Bulk A/A: one binary, two installs): the off-Bulk family's clauses of the pool, identity variant, exact null. Reported beside the core; it decides nothing."""
    rows = [r for r in st.get("A", []) if r["cell"] == "c8-100" and r["arm"] in ("B", "B2")]
    if not any(r["arm"] == "B2" for r in rows):
        out("REPORTED B2-vs-B A/c8-100: no B2 rows")
        return None
    zr = fam.score_guard(core_reg("B2", "identity", trade=False), {"A": rows}, owed=owed, n_perm=n_perm)
    out(f"REPORTED B2-vs-B A/c8-100 (the second BASE seat against the first, same binary; off-Bulk family clauses, identity variant, exact null; decides nothing): {zr.verdict} family p={_g(zr.family['p'])} "
        f"argmin {zr.family.get('argmin_label')} labellings={zr.family['n_perm']}")
    for c in zr.clauses:
        out(f"REPORTED B2-vs-B A/c8-100 {c['clause']} B2/B={_fmt(c['ratio'])} p={_g(c['p'])} ({c['sided']}-sided)")
    return {"verdict": zr.verdict, "p": zr.family["p"], "argmin": zr.family.get("argmin_label")}


# ── the session ──
def blind_reports(stages):
    """-> (gate_silent, f1_silent): the gate member is silent when no S row anywhere has hand_bind > 0 (S rows exist); F1 when no F1 row has timer_wanted."""
    allr = [r for s in stages.values() for r in s if r.get("status") == "LIVE"]
    s_rows = [r for r in allr if r["arm"] == "S"]
    f_rows = [r for r in allr if r["arm"] == "F1"]
    gate = bool(s_rows) and not any((r.get("hand_bind") or 0) > 0 for r in s_rows)
    f1 = bool(f_rows) and not any(r.get("timer_wanted") for r in f_rows)
    return gate, f1


def combine(parts):
    """parts [(name, label)]: the worst in PRECEDENCE; labels outside it map (HOLD-* to HOLD-CONFIRM, UNSCOREABLE / TRUNCATED / NEEDS-MORE-* to NO VERDICT, PASS-AFTER-CONFIRMATION to PASS)."""
    def norm(lab):
        if lab in PRECEDENCE:
            return lab
        if lab.startswith("HOLD"):
            return "HOLD-CONFIRM"
        if lab in ("PASS-AFTER-CONFIRMATION", "IDENTICAL"):
            return "PASS"
        return "NO VERDICT"
    labs = [norm(lab) for _, lab in parts]
    return min(labs, key=PRECEDENCE.index) if labs else "NO VERDICT"


def score_session(stages, n_perm=pb.N_PERM, owed=None, out=print, stops=0, confirm=None, ledger_problems=None):
    """confirm: the registered confirmation run's result, offbulk_family's form ({"rows": {stage: rows}} re-scores the core family's argmin pool; {"p": p}; {"abs": {"<stage>/<cell>": seen}}
    for a single out-of-band T-loss row). None: no confirmation was run, so a family p <= 0.05 or a single A8 row reads HOLD-CONFIRM (never PASS, and PROMOTE no)."""
    owed = owed if owed is not None else tc.load_owed(OWED)
    parts = []
    out("STACK-SCORE stages " + " ".join(f"{s}={len(r)}" for s, r in sorted(stages.items())))
    out("CONFIRMATION " + ("none given: a family fail or a single A8 row out of band reads HOLD-CONFIRM" if confirm is None else "given: " + ",".join(sorted(confirm))))
    ab = absolute(stages, owed, out, confirm=confirm)
    parts.append(("absolute A1/A2/A8", ab["verdict"] if ab["verdict"] != "PASS" else "PASS"))
    if stages.get("G"):
        g = stage_g(stages["G"], n_perm, out)
        parts.append(("G v3", g["label"]))
        reported_g(stages["G"], n_perm, out)
    else:
        out("G: no rows (stage G is part of stack-1)")
        parts.append(("G v3", "NO VERDICT"))
    held = set(HELD_CELLS) | {c for c in ab["held"] if c.split("/")[0] in CORE_STAGES + ("L",)}
    c = core(stages, held, n_perm, owed, out, confirm=confirm)
    if c is None:
        out("CORE: no A R P M rows (stack-2)")
        parts.append(("core", "NO VERDICT"))
    else:
        parts.append(("core", c["verdict"]))
    if c is not None:
        for s in ("A", "R", "P"):
            if not stages.get(s):
                out(f"{s}: no rows: the core is scored without a decision stage")
                parts.append((f"stage {s}", "NO VERDICT"))
    for hc in HELD_CELLS:
        hs, hcell = hc.split("/")
        if stages.get(hs):
            n_live = len([r for r in final_rows(stages[hs]) if r["cell"] == hcell and r["arm"] == "S" and r.get("status") == "LIVE"])
            if n_live < HELD_MIN_LIVE:
                out(f"HELD-UNREAD {hc}: {n_live} live S rows (< {HELD_MIN_LIVE}): the veto pool is unread")
                parts.append((f"held {hc}", "NO VERDICT"))
    if not stages.get("C"):
        out("C: no rows (stage C is part of stack-1)")
        parts.append(("C", "NO VERDICT"))
    else:
        for cell, (ok, _) in exposure_c(stages["C"], out).items():
            if not ok:
                parts.append((f"A2 exposure C/{cell}", "NO VERDICT"))
    for s, probs in sorted((ledger_problems or {}).items()):
        for p in probs:
            out(f"LEDGER {s}: {p}")
        if probs:
            parts.append((f"ledger {s}", "NO VERDICT"))
    row_stops = stops_of(stages)
    if row_stops:
        out(f"STOP read from the rows: stages {row_stops} (stop69 on an S / F1 row)")
    stops = max(stops, len(row_stops))
    if stops:
        out(f"STOP: {stops} stage(s) carry a STOP label (fs_over > 0 on an S / F1 row): PASS is withheld")
        parts.append(("STOP", "NO VERDICT"))
    gate_silent, f1_silent = blind_reports(stages)
    if gate_silent:
        out("GUARD-BLIND gate: no S row has hand_bind > 0")
        parts.append(("gate member", "GUARD-BLIND"))
    if f1_silent:
        out("GUARD-BLIND F1 (reported, does not change the label): no F1 row shows timer_wanted=1")
    elif not any(r["arm"] == "F1" for s in stages.values() for r in s):
        out("F1: no rows")
    for name, lab in parts:
        out(f"PART {name}: {lab}")
    label = combine(parts)
    out("CALIBRATION-AFTER: not a precondition here (fresh install per group into a random slot, randomised order, exact null, B2 vs B in session at G and A c8); the seat calibration runs before the next batch")
    out("A3-A7 NOT-BUILT: the requirement readings are not computed by this scorer")
    prom, prom_why = promote(stages, label, ab, out)
    out("SESSION-3 reported only: runs after session 2 (L M DB DR, the diagnostics-off CPU price); it never enters PROMOTE")
    out(f"STACK-LABEL {label}")
    return {"label": label, "parts": parts, "absolute": ab, "core": c, "promote": prom, "promote_why": prom_why}


def main(argv):
    if not argv or argv[0] != "score":
        print(__doc__)
        return 2
    label, outp, n_perm, stages, stops, confirm, lprob = None, None, pb.N_PERM, {}, 0, None, {}
    it = iter(argv[1:])
    for a in it:
        if a == "--label":
            label = next(it)
        elif a == "--out":
            outp = next(it)
        elif a == "--nperm":
            n_perm = int(next(it))
        elif a == "--stops":
            stops = int(next(it))
        elif a == "--confirm":      # <stage>=<ledger>[,...]: the registered confirmation run's rows
            s, _, p = next(it).partition("=")
            confirm = confirm or {}
            confirm.setdefault("rows", {})[s] = [r for q in p.split(",") if q for r in rw.load_rows(q)]
        elif a == "--confirm-abs":      # <stage>/<cell>=seen|clear: a single out-of-band A8 row, read again in the confirmation run
            k, _, v = next(it).partition("=")
            confirm = confirm or {}
            confirm.setdefault("abs", {})[k] = v == "seen"
        else:
            s, _, p = a.partition("=")
            if s in stages or "," in p:
                sys.stderr.write(f"stack_score: one ledger per stage (got a second for {s}: {p}); refused\n")
                return 2
            stages[s] = rw.load_rows(p)
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            lprob[s] = (ledger_check(s, stages[s], text) if s in ps.STAGE_PLAN else []) + sha_check(stages[s])
    lines = []
    if label:
        lines.append(f"STACK-SESSION {label}")
    score_session(stages, n_perm=n_perm, out=lines.append, stops=stops, confirm=confirm, ledger_problems=lprob)
    text = "\n".join(lines) + "\n"
    if outp:
        with open(outp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
