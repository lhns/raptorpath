#!/usr/bin/env python3
"""Plan 69c's readings (docs/derivations/reg-bbrrs-alone.md): the G3 add-ons beside GATE-69G3 (the Z rows, R4/Z and Z/B, the CPU / non-CPU family split, both p_rest values, the section 48 ladder), stage C's collapse witness
and stage D's diagnostics trigger. Tables and constants are plan69.py's, the row parser and the G3 scorer are s69_score.py (its score69g calls g3_report here).

    s69c_report.py <69cc|69cd> <ledger...>          stage C's report (the collapse witness) or stage D's report (the diagnostics trigger)
    s69c_report.py ladder <g3 ledgers...> [-- <C ledgers...>]     the ladder on a host re-score of G3's run directory, with stage C's when given (also: s69_score.py ladder69c)

Decisions of this file where the registration is silent are listed in the harness report; every printed label line is `<NAME> <label>` so a test can read it:
    GATE-69G3 (s69_score)   WITNESS69C <MET|NOT MET|UNREAD>   TRIGGER69D <FIRED|NOT FIRED|UNRESOLVED|UNREAD>   LADDER69C <NOT-CONTROLLED|PROMOTE-ELIGIBLE|CONTROLLED-WITH-COST|REGRESSION|LADDER INCOMPLETE ...>
"""
import itertools
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bbr48_score as b48  # noqa: E402
import l1common as lc  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import plan69  # noqa: E402
import s69_score as s69  # noqa: E402
import stage3_parse as sp  # noqa: E402

C2, C8, C1S, C1D = plan69.C2, plan69.C8, plan69.C1S, plan69.C1D
LONG, C1 = (C2, C8), (C1S, C1D)
R2B_MEDIAN_MAX, R2B_ROW_MAX = b48.R2B_MEDIAN_MAX, b48.R2B_ROW_MAX      # 0.05, 0.25 (section 5, status 48)
QMIN_LATCH_US, N_LATCH, QRN_MIN, N_COLLAPSE = 500, 3, 2, 3      # section 5: exposure witnesses and "B shows the collapse"
TAIL_FRAC, COST_GOODPUT, COST_WRTT = b48.TAIL_FRAC, b48.COST_GOODPUT, b48.COST_WRTT


def design_g3():
    """Rows per arm per cell of stage G3 (12 registered; the stub run's fast mode shrinks plan 41c's blocks)."""
    return len(pp.BLOCKS41C)


def design_c():
    """Rows per arm per cell of stage C (12 registered: plan69.N_GROUPS_C)."""
    return plan69.N_GROUPS_C


D_FLOOR = 0.03      # section 6: the registered cost floor of the diagnostics trigger
# 69a G2's Z/B medians (section 8, `docs/l1-raw/hoff69/69a/g2/host-score.txt`): printed beside this session's Z/B, a reference and not a test
ZB_G2 = {(C2, "cpu_cli/GB"): 1.026, (C2, "cpu_srv/GB"): 1.028, (C8, "cpu_cli/GB"): 1.013, (C8, "cpu_srv/GB"): 1.014}
SLOW_LEG = b48.SLOW_LEG


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _med(v):
    v = sorted(x for x in v if _num(x))
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def _f(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


def _ratio(a, b):
    return a / b if _num(a) and _num(b) and b else None


def tri_and(*v):
    """Three-valued AND: False if any is False, None (unread) if none is False and any is None."""
    if any(x is False for x in v):
        return False
    return None if any(x is None for x in v) else True


def final_rows(rows_all):
    """The last row of each slot, in first-seen order: a replaced slot reads its replacement."""
    d = {}
    for r in rows_all:
        d[s69.slot_of(r)] = r
    return list(d.values())


def first_rows(rows_all):
    d = {}
    for r in rows_all:
        d.setdefault(s69.slot_of(r), r)
    return d


# ───────────────────────────── the family split and p_rest (section 3 / 4) ─────────────────────────────
CPU_NAMES = ("cpu_cli/GB", "cpu_srv/GB")
FAMILIES = (("CPU-only (8)", ("goodput", "lag_E_cli", "lag_E_srv", "inorder_delay_mean")),
            ("non-CPU (14)", CPU_NAMES),
            ("all but c2 goodput (21)", (("c2-100", "goodput"),)))


def minp(rows, exclude, clause_set="v2"):
    """-> (statistic_rank result | None, error text | None). The guard's own statistic (N_PERM 10 000, seed 4141, stratified by seed, one-sided) over the clauses that remain after `exclude`."""
    try:
        return pb.statistic_rank(rows, "BASE", "CAND", cells=pb.CELLS_GUARD, exclude=exclude, design=pb.GUARD_DESIGN, clause_set=clause_set), None
    except Exception as e:      # a reported readout never raises into the verdict
        return None, f"{type(e).__name__}: {e}"


def _minp_line(name, r, err):
    if r is None:
        return f"{name}: unread ({err})"
    short = f" (design incomplete: {len(r['incomplete'])} short pool(s))" if r["incomplete"] else ""
    return f"{name} ({len(r['p_true'])} clauses): p={r['p']:.4f} min-p={r['T_true']:.4f} at {r['argmin'][0]} {r['argmin'][1]}{short}"


def p_rest_values(rows):
    """-> (v2, v1): status 48's p_rest on the v2 clause set (20 clauses, the one the ladder reads) and on §48's v1 set (24 clauses with rtp_floor), each (result | None, error | None)."""
    return minp(rows, b48.REST_EXCLUDE, "v2"), minp(rows, b48.REST_EXCLUDE, "v1")


def family_lines(rows, out):
    for name, excl in FAMILIES:
        r, err = minp(rows, excl, "v2")
        out(f"FAMILY69 {_minp_line(name, r, err)}")


# ───────────────────────────── the section 48 ladder (section 4) ─────────────────────────────
def r2b_of(rows, cell, arm, live_fn, n_design):
    """-> (state, text): state 'NOT' (evidence: the median above 0.05 or a row above 0.25), 'ok', 'unread'. `rows` are scored rows of one family; the evidence of the rows read survives a short or cut set."""
    rs = [r for r in live_fn(rows, cell, arm) if (r.get("b48") or {}).get("r2b") is not None]
    if not rs:
        return "unread", "no row with an R2b"
    v = [r["b48"]["r2b"] for r in rs]
    m = _med(v)
    hi = [(r["seed"], r["rep"], r["b48"]["r2b"]) for r in rs if r["b48"]["r2b"] > R2B_ROW_MAX]
    txt = f"median {m:.4f} (limit {R2B_MEDIAN_MAX}), rows above {R2B_ROW_MAX}: {hi or 'none'}, n={len(rs)}"
    if m > R2B_MEDIAN_MAX or hi:
        return "NOT", txt
    return ("ok" if len(rs) >= n_design else "unread"), txt + ("" if len(rs) >= n_design else f" (only {len(rs)} of {n_design} rows read)")


def tail_of(slot_rows, n_design):
    """The tail clause on one cell (R4's lowest row >= 0.8 x R4's median over its completed rows; a DNF or crash row counts as 0): (True | False | None, text). None: fewer rows than the design (a cut), or none completed."""
    done = [r["mbps"] for r in slot_rows if r["status"] == "LIVE" and not r.get("dnf") and _num(r.get("mbps"))]
    m = _med(done)
    if m is None or not slot_rows:
        return None, "no completed row"
    lows = [(r["mbps"] if (r["status"] == "LIVE" and not r.get("dnf") and _num(r.get("mbps"))) else 0.0) for r in slot_rows]
    lo = min(lows)
    ok = lo >= TAIL_FRAC * m
    txt = f"lowest {lo:.1f} = {lo / m:.3f} x median {m:.1f} -> {'holds' if ok else 'FAILS'}"
    if len(slot_rows) < n_design:
        return (False if not ok else None), txt + f" (only {len(slot_rows)} of {n_design} rows: UNREAD unless it fails)"
    return ok, txt


def g3_slot_rows(rows, cell, arm):
    """The slots that count at a G3 cell: LIVE rows (a DNF included) and crash rows (never replaced)."""
    return [r for r in rows if r["cell"] == cell and r["arm"] == arm and (r["status"] == "LIVE" or r["status"] in pb.CRASH_STATUSES)]


def ladder_eval(g3_rows, gate_pass, p_rest_v2, c_rows, c_cut, out):
    """The section 48 ladder transposed onto clause set v2. g3_rows: G3's scored P38 rows (BASE = B, CAND = R4); gate_pass: G3 reads PASS (no STOP, no cut); p_rest_v2: the p of the 20-clause rest family (None: unread);
    c_rows: stage C's final P69 rows (arms B, R4), or None when C is absent; c_cut: C was cut or is short. -> the label line text."""
    out("LADDER69C (section 48's ladder on clause set v2, applied in order; step 1's c1 parts and step 2's c1 tail read stage C's 5 GB R4 rows)")
    # step 1
    st1 = {}
    for cell in LONG:
        st1[cell] = r2b_of(g3_rows, cell, "CAND", pb.live, design_g3())
    for cell in C1:
        if c_rows is None:
            st1[cell] = ("unread", "stage C absent")
        else:
            st1[cell] = r2b_of(c_rows, cell, "R4", lambda rows, c, a: [r for r in rows if r["cell"] == c and r["arm"] == a and r["status"] == "LIVE"], design_c())
            if c_cut and st1[cell][0] == "ok":
                st1[cell] = ("unread", st1[cell][1] + " (C cut)")
    for cell in LONG + C1:
        out(f"  1. R2b {cell}: {st1[cell][0]}: {st1[cell][1]}")
    notc = [c for c in LONG + C1 if st1[c][0] == "NOT"]
    s1_all_ok = all(st1[c][0] == "ok" for c in LONG + C1)
    # tails
    tails = {}
    for cell in LONG:
        tails[cell] = tail_of(g3_slot_rows(g3_rows, cell, "CAND"), design_g3())
    for cell in C1:
        if c_rows is None:
            tails[cell] = (None, "stage C absent")
        else:
            tails[cell] = tail_of([r for r in c_rows if r["cell"] == cell and r["arm"] == "R4" and (r["status"] == "LIVE" or r["status"] in pb.CRASH_STATUSES)], design_c())
            if c_cut and tails[cell][0]:
                tails[cell] = (None, tails[cell][1] + " (C cut)")
    for cell in LONG + C1:
        out(f"  tail {cell}: {'holds' if tails[cell][0] else ('FAILS' if tails[cell][0] is False else 'UNREAD')}: {tails[cell][1]}")
    s2 = tri_and(gate_pass, *[tails[c][0] for c in LONG + C1])
    # step 3 conditions
    good = {}
    for cell in LONG:
        c, b = b48._goodput_med(g3_rows, cell, "CAND"), b48._goodput_med(g3_rows, cell, "BASE")
        short = min(len(pb.live(g3_rows, cell, "CAND")), len(pb.live(g3_rows, cell, "BASE"))) < design_g3()      # a cut G3 reads these conditions UNREAD, as R2b and the tail do
        good[cell] = (None if (short or c is None or not b) else c >= COST_GOODPUT * b, f"R4 {_f(c, 1)} / B {_f(b, 1)} = {_f(_ratio(c, b))} (need >= {COST_GOODPUT})")
    wr = {}
    for cell, leg, nm in ((C2, 0, "c2"), (C8, SLOW_LEG[C8], "c8 slow leg")):
        c, b = b48._wrtt_p50(g3_rows, cell, "CAND", leg), b48._wrtt_p50(g3_rows, cell, "BASE", leg)
        short = min(len(pb.live(g3_rows, cell, "CAND")), len(pb.live(g3_rows, cell, "BASE"))) < design_g3()
        wr[cell] = (None if (short or c is None or b is None) else c <= COST_WRTT * b, f"{nm}: R4 {_f(c, 1)} / B {_f(b, 1)} ms = {_f(_ratio(c, b))} (need <= {COST_WRTT})")
    prest = None if p_rest_v2 is None else p_rest_v2 > pb.P_PASS
    s3 = tri_and(prest, good[C2][0], good[C8][0], wr[C2][0], wr[C8][0], *[tails[c][0] for c in LONG + C1])
    out(f"  2. PROMOTE-ELIGIBLE: G3 {'PASS' if gate_pass else 'not PASS'}, tail clause at c2 / c8 / c1s / c1d -> {s2 if s2 is not None else 'UNREAD'}")
    out(f"  3. CONTROLLED-WITH-COST: p_rest (v2) {_f(p_rest_v2, 4)} > {pb.P_PASS}: {prest}; goodput " + "; ".join(f"{c}: {good[c][1]} -> {good[c][0]}" for c in LONG)
        + "; wrtt " + "; ".join(f"{wr[c][1]} -> {wr[c][0]}" for c in LONG) + f" -> {s3 if s3 is not None else 'UNREAD'}")
    # the label
    if notc:
        label = "NOT-CONTROLLED"
        out(f"  1. NOT-CONTROLLED: {', '.join(notc)}")
    elif s1_all_ok:
        label = "PROMOTE-ELIGIBLE" if s2 is True else ("CONTROLLED-WITH-COST" if (s2 is False and s3 is True) else ("REGRESSION" if (s2 is False and s3 is False) else "LADDER INCOMPLETE (a reading is missing)"))
    elif s2 is False and s3 is False:
        label = "REGRESSION"      # step 2 and step 3 fail on G3's rows alone (and on whatever of C was read); the c1 parts of step 1 are open: a NOT-CONTROLLED reading at c1 would outrank it
        out("  (step 1's c1 parts are UNREAD: NOT-CONTROLLED at c1 would outrank this label)")
    else:
        label = "LADDER INCOMPLETE (C cut or absent)"
    out(f"LADDER69C {label}")
    return label


def _p_of(res):
    return None if res is None or res["incomplete"] else res["p"]


def g3_report(paths, rows_all, rows, computed, stopped, truncated, out, c_paths=None):
    """Beside GATE-69G3 (reported, decides nothing): the Z rows' voids, R4/B, Z/B and R4/Z medians per clause, the family split, both p_rest values, the ladder. paths = G3's ledgers (ld.log, repl.log, replz.log);
    rows_all / rows = the P38 slots as run / after the replacements."""
    zall = [r for r in s69.rows_of(paths)[0] if r["arm"] == "Z"]
    zrows = final_rows(zall)
    out("")
    out("Z69 (reported: stage G3's Z arm, the CAND binary with both arms off; its own P69ROW family (plan 69cz), never in G3's pools)")
    for r in zall:
        if r["status"] != "LIVE":
            out(f"  VOID69Z {r['cell']} Z s{r['seed']} rep{r['rep']}: {r['status']} {'; '.join(r.get('problems') or [])}")
    zlive = {c: [r for r in zrows if r["cell"] == c and r["status"] == "LIVE" and not r.get("dnf")] for c in LONG}
    out(f"  Z rows read: c2 {len(zlive[C2])}, c8 {len(zlive[C8])} (design {design_g3()} each)")
    for cell, _ in pb.CELLS_GUARD:
        for name, key, _sg in pb.clause_defs(cell, "v2"):
            v = {a: _med([pb.value(r, cell, key) for r in pb.live(rows, cell, a)]) for a in ("BASE", "CAND")}
            z = _med([pb.value(r, cell, key) for r in zlive.get(cell, [])]) if cell in LONG else None
            ref = ZB_G2.get((cell, name))
            out(f"RATIO69C {cell} {name} R4/B={_f(_ratio(v['CAND'], v['BASE']))}" + (f" Z/B={_f(_ratio(z, v['BASE']))} R4/Z={_f(_ratio(v['CAND'], z))}" if cell in LONG else "")
                + (f" (Z/B in 69a G2: {ref})" if ref is not None else ""))
    out("  R4/Z at c1s and c1d is a cross-session ratio, (R4/B) / (Z/B of 69a G2): Z rows run only at c2 and c8, so it is not read in this session")
    out("  69a G2's Z/B at c2 and c8: goodput and in-order delay within +-1.1 % (host-score.txt)")
    out("")
    family_lines(rows, out)
    (v2, e2), (v1, e1) = p_rest_values(rows)
    out(f"P_REST69 v2 {_minp_line('rest family', v2, e2)}   <- the one this ladder reads")
    out(f"P_REST69 v1 {_minp_line('section 48 rest family (rtp_floor kept, no in-order delay)', v1, e1)}")
    out("")
    ladder_eval(rows, computed == "PASS" and not stopped and not truncated, _p_of(v2), None, True, out)


def ladder_cli(g_paths, c_paths):
    """Host re-score: the ladder from G3's ledgers and, when given, stage C's."""
    rows_all, _ = pp.rows_of(g_paths)
    rows, _ = pp.apply_replacements(rows_all)
    res = s69.score69g(g_paths, out=lambda *_a, **_k: None, which="g3", extra=False)[0]
    (v2, _e2), (v1, _e1) = p_rest_values(rows)
    c_rows, c_cut = None, True
    if c_paths:
        call, _ = s69.rows_of(c_paths)
        c_rows = final_rows(call)
        c_cut = os.path.exists(os.path.join(os.path.dirname(c_paths[0]), "TRUNCATED")) or len({s69.slot_of(r) for r in c_rows}) < 4 * design_c() or any(r["status"] not in ("LIVE",) + tuple(pb.CRASH_STATUSES) for r in c_rows)
    print(f"P_REST v2 (20 clauses, read) p={_f(_p_of(v2), 4)}   v1 (24 clauses, section 48's) p={_f(_p_of(v1), 4)}")
    ladder_eval(rows, res["computed"] == "PASS" and res["gate"] == "PASS", _p_of(v2), c_rows, c_cut, print)
    return 0


# ───────────────────────────── stage C: the collapse witness (section 5) ─────────────────────────────
def _qrows(final, cell, arm):
    return [r for r in final if r["cell"] == cell and r["arm"] == arm]


def witness_c(rows_all, truncated=False, stopped=False):
    """-> dict(cells {cell: dict}, overall, too_many, void_slots). The per-cell witness of section 5, from the P69ROW rows in ledger order (replacements after their originals)."""
    first = first_rows(rows_all)
    final = final_rows(rows_all)
    void_slots = [k for k, r in first.items() if plan69.replaceable(r["status"], r["arm"], "69cc")]
    too_many = len(void_slots) > plan69.MAX_REPLACED
    cells = {}
    for cell in C1:
        r4, bb = _qrows(final, cell, "R4"), _qrows(final, cell, "B")
        r4_live = [r for r in r4 if r["status"] == "LIVE"]
        notmet = []
        v = [r["b48"]["r2b"] for r in r4_live if (r.get("b48") or {}).get("r2b") is not None]
        if v and _med(v) > R2B_MEDIAN_MAX:
            notmet.append(f"R4 median R2b {_med(v):.4f} > {R2B_MEDIAN_MAX}")
        notmet += [f"R4 s{r['seed']} r{r['rep']} R2b {r['b48']['r2b']:.4f} > {R2B_ROW_MAX}" for r in r4_live if (r.get("b48") or {}).get("r2b") is not None and r["b48"]["r2b"] > R2B_ROW_MAX]
        notmet += [f"R4 s{r['seed']} r{r['rep']} DNF" for r in r4_live if r.get("dnf")]
        notmet += [f"R4 s{r['seed']} r{r['rep']} crash ({r['status']})" for r in r4 if r["status"] in plan69.CRASH]
        b_live = [r for r in bb if r["status"] == "LIVE"]
        b_hi = [r for r in b_live if (r.get("b48") or {}).get("r2b") is not None and r["b48"]["r2b"] > R2B_ROW_MAX]
        b_dnf = [r for r in b_live if r.get("dnf")]
        b_collapse = len(b_hi) >= N_COLLAPSE or bool(b_dnf)
        # exposure (R4 rows that completed): the latched minimum on some active leg, and ProbeRtt executed on every active leg of every row
        done = [r for r in r4_live if not r.get("dnf") and r.get("b48")]
        latched, short_qrn = 0, []
        for r in done:
            legs, qc = r["b48"]["legs"], r["b48"]["qcc"]
            act = [i for i, lg in enumerate(legs) if (lg.get("active_n") or 0) > 0]
            if any(_num(qc[i].get("qmin_us_last")) and qc[i]["qmin_us_last"] <= QMIN_LATCH_US for i in act if i < len(qc)):
                latched += 1
            bad = [i for i in act if not (i < len(qc) and _num(qc[i].get("qrn_last")) and qc[i]["qrn_last"] >= QRN_MIN)]
            if bad or not act:
                short_qrn.append(f"s{r['seed']} r{r['rep']} legs {bad or 'none active'}")
        complete = len(r4) >= design_c() and len(bb) >= design_c() and all(r["status"] == "LIVE" or r["status"] in plan69.CRASH for r in r4 + bb) and all(r["status"] == "LIVE" for r in bb)
        exposure_ok = len(done) >= design_c() and latched >= N_LATCH and not short_qrn
        reasons = []
        if truncated:
            reasons.append("C cut")
        if too_many:
            reasons.append(f"{len(void_slots)} voided slots (cap {plan69.MAX_REPLACED})")
        if not complete:
            reasons.append(f"rows R4 {len(r4)} B {len(bb)} of {design_c()} / voids unreplaced")
        if not b_collapse:
            reasons.append(f"B shows no collapse ({len(b_hi)} rows above {R2B_ROW_MAX}, {len(b_dnf)} DNF)")
        if latched < N_LATCH:
            reasons.append(f"latched minimum on {latched} of {len(done)} R4 rows (need >= {N_LATCH})")
        if short_qrn:
            reasons.append("qrn < 2 or unread: " + ", ".join(short_qrn))
        if notmet:
            state = "NOT MET"
        elif stopped:
            state, reasons = "UNREAD", reasons + ["STOP: MET withheld"]
        elif not reasons and exposure_ok and b_collapse and complete:
            state = "MET"
        else:
            state = "UNREAD"
        cells[cell] = {"state": state, "notmet": notmet, "reasons": reasons, "b_hi": len(b_hi), "b_dnf": len(b_dnf), "latched": latched, "n_done": len(done), "short_qrn": short_qrn,
                       "n_r4": len(r4), "n_b": len(bb), "b_collapse": b_collapse, "r2b_med": _med(v)}
    st = [cells[c]["state"] for c in C1]
    overall = "NOT MET" if "NOT MET" in st else ("MET" if all(s == "MET" for s in st) else "UNREAD")
    return {"cells": cells, "overall": overall, "too_many": too_many, "void_slots": void_slots}


def _binom_ge(n, k, p):
    return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))


def report_c(paths, out=print):
    rows_all, tokens = s69.rows_of(paths)
    final = final_rows(rows_all)
    tr = os.path.exists(os.path.join(os.path.dirname(paths[0]), "TRUNCATED"))
    stops = s69.stop_rows(rows_all, repeat=True)
    w = witness_c(rows_all, tr, bool(stops))
    out(f"S69C REPORT stage=c plan=69cc rows={len(final)}/{plan69.count_rows('69cc')} (reported witness, no PASS / FAIL label of its own)")
    for r in rows_all:
        if r["status"] != "LIVE":
            out(f"VOID69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {r['status']} {'; '.join(r.get('problems') or [])}")
    for r, rs in stops:
        out(f"STOP69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {'; '.join(rs)}")
    out(s69.stops_line("c", paths))
    s69.sidecar_record(paths, out)
    for cell in C1:
        c = w["cells"][cell]
        r4, bb = [r for r in _qrows(final, cell, "R4") if r["status"] == "LIVE"], [r for r in _qrows(final, cell, "B") if r["status"] == "LIVE"]
        out(f"CELL69C {cell} live rows B={len(bb)} R4={len(r4)}")
        for arm, rs in (("B", bb), ("R4", r4)):
            out(f"R2B69C {cell} {arm}: " + (" ".join(f"s{r['seed']}r{r['rep']}={_f((r.get('b48') or {}).get('r2b'))}{'(DNF)' if r.get('dnf') else ''}" for r in rs) or "-"))
            for i in range(sp.N_LEGS[cell] if rs else 0):
                a = [r["b48"]["legs"][i]["r2a"] for r in rs if r.get("b48")]
                out(f"R2A69C {cell} {arm} leg{i}: R2a median {_f(_med(a))} (n={len([x for x in a if x is not None])}; reported, not scored)")
        out(f"COLLAPSE69C {cell}: B rows with R2b > {R2B_ROW_MAX}: {c['b_hi']} (+ {c['b_dnf']} DNF) -> B {'shows' if c['b_collapse'] else 'does not show'} the collapse (>= {N_COLLAPSE} rows or a DNF)")
        out(f"EXPOSURE69C {cell}: latched minimum (last qmin_us <= {QMIN_LATCH_US} us on an active leg) on {c['latched']} of {c['n_done']} completed R4 rows (need >= {N_LATCH}); ProbeRtt executed (qrn >= {QRN_MIN} on every active leg of every R4 row): "
            + ("holds" if not c["short_qrn"] and c["n_done"] else f"FAILS {c['short_qrn'] or '(no completed R4 row)'}"))
        g_r, g_b = _med([r["mbps"] for r in r4 if not r.get("dnf") and _num(r.get("mbps"))]), _med([r["mbps"] for r in bb if not r.get("dnf") and _num(r.get("mbps"))])
        out(f"GOODPUT69C {cell} 5 GB median R4 {_f(g_r, 1)} / B {_f(g_b, 1)} = {_f(_ratio(g_r, g_b))} Mbit/s")
        tl = tail_of([r for r in _qrows(final, cell, "R4") if r["status"] == "LIVE" or r["status"] in pb.CRASH_STATUSES], design_c())
        out(f"TAIL69C {cell}: {tl[1]}")
        for i in range(sp.N_LEGS[cell] if r4 else 0):
            q = [r["b48"]["qcc"][i] for r in r4 if r.get("b48") and i < len(r["b48"]["qcc"])]
            occ = " ".join(f"{m}={_f(_med([x['occ'][m] for x in q if x['occ'][m] is not None]), 3)}" for m in b48.QM_VALUES)
            out(f"R4GAUGE69C {cell} leg{i}: qm occupancy {occ} | qrt_us median {_f(_med([x['qrt_us_med'] for x in q]), 0)} | loop margin median {_f(_med([x['margin_med'] for x in q]), 2)}")
        out(f"WITNESS69C-CELL {cell} {c['state']}" + (f" ({'; '.join(c['notmet'] or c['reasons'])})" if (c["notmet"] or c["reasons"]) else ""))
    p1, p2 = _binom_ge(design_c(), N_COLLAPSE, 4 / 12), _binom_ge(design_c(), N_COLLAPSE, 5 / 12)
    out(f"POWER69C if B collapses at section 48b's rate, P(>= {N_COLLAPSE} of {design_c()} B rows above {R2B_ROW_MAX}) = {p1:.2f} at c1s (p = 4/12) and {p2:.2f} at c1d (p = 5/12): both cells read with probability {p1 * p2:.2f}")
    if w["too_many"]:
        out(f"CAP69C {len(w['void_slots'])} voided slots (cap {plan69.MAX_REPLACED}): C reads UNREAD unless a NOT MET stands (NOT MET outranks the cap)")
    out(f"WITNESS69C {w['overall']}" + ("" if w["overall"] != "UNREAD" else " (" + "; ".join(f"{c}: {'; '.join(w['cells'][c]['reasons'])}" for c in C1 if w["cells"][c]["reasons"]) + ")"))
    return w


# ───────────────────────────── stage D: what the diagnostics cost (section 6) ─────────────────────────────
D_CLAUSES = (("cpu_cli/GB", "cpu_cli"), ("cpu_srv/GB", "cpu_srv"))
D_READOUTS = D_CLAUSES + (("goodput", "mbps"),)


def ranksum_p(a, b, n=20000, seed=12):
    """Two-sided permutation p on the rank sum of `a` in the pooled rows (ties get mid-ranks; n labellings from random.Random(seed); (hits + 1) / (n + 1)): 69b's own readout,
    `docs/l1-raw/hoff69/post/stage69b.py` ranksum_p, so this session's p reads against stage RT's. None for an empty sample."""
    import random
    if not a or not b:
        return None
    pool = list(a) + list(b)
    order = sorted(range(len(pool)), key=lambda i: pool[i])
    rk = [0.0] * len(pool)
    j = 0
    while j < len(order):
        k = j
        while k + 1 < len(order) and pool[order[k + 1]] == pool[order[j]]:
            k += 1
        for t in range(j, k + 1):
            rk[order[t]] = (j + k) / 2 + 1
        j = k + 1
    mu = len(a) * (len(pool) + 1) / 2
    obs = abs(sum(rk[:len(a)]) - mu)
    rng = random.Random(seed)
    idx = list(range(len(pool)))
    hits = 0
    for _ in range(n):
        rng.shuffle(idx)
        if abs(sum(rk[i] for i in idx[:len(a)]) - mu) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


MAX_SPLITS, SAMPLED_SPLITS, SPLIT_SEED = 100_000, 20_000, 20261209      # enumerate every half-split up to MAX_SPLITS (<= 10 rows per seed), above it draw SAMPLED_SPLITS from a fixed seed


def q95_halfsplits(vals_by_seed):
    """B-off's resolution: q95 of |x| over the half-per-seed splits (place41b_score.resolution's rule on one arm), `vals_by_seed` = {seed: [value, ...]}. None when a seed has fewer than 2 values."""
    flat, groups = [], {}
    for s, vs in sorted(vals_by_seed.items()):
        groups[s] = list(range(len(flat), len(flat) + len(vs)))
        flat += vs
    if not flat or any(len(g) < 2 for g in groups.values()):
        return None
    if math.prod(math.comb(len(g), len(g) // 2) for g in groups.values()) > MAX_SPLITS:      # 18 rows per seed (n = 36) is 2.4e9 splits: a fixed-seed sample of the same distribution, SAMPLED_SPLITS of them
        rng = random.Random(SPLIT_SEED)
        splits = [sum((tuple(rng.sample(g, len(g) // 2)) for g in groups.values()), ()) for _ in range(SAMPLED_SPLITS)]
    else:
        splits = [sum(c, ()) for c in itertools.product(*[list(itertools.combinations(g, len(g) // 2)) for g in groups.values()])]
    xv = []
    for sel in splits:
        ss = set(sel)
        x = pb.x_of(flat, list(sel), [i for i in range(len(flat)) if i not in ss], 1)
        if x is not None:
            xv.append(abs(x))
    return pb.q95(xv)


def trigger_d(r_minus_1, q):
    """Section 6: FIRED iff r - 1 > max(0.03, q); NOT FIRED iff r - 1 <= 0.03 and q <= 0.03; UNRESOLVED otherwise."""
    if r_minus_1 is None or q is None:
        return "UNREAD"
    if r_minus_1 > max(D_FLOOR, q):
        return "FIRED"
    if r_minus_1 <= D_FLOOR and q <= D_FLOOR:
        return "NOT FIRED"
    return "UNRESOLVED"


def report_d(paths, out=print):
    rows_all, tokens = s69.rows_of(paths)
    final = final_rows(rows_all)
    stops = s69.stop_rows(rows_all, repeat=True)
    first = first_rows(rows_all)
    void_slots = [k for k, r in first.items() if plan69.replaceable(r["status"], r["arm"], "69cd")]
    too_many = len(void_slots) > plan69.MAX_REPLACED
    out(f"S69C REPORT stage=d plan=69cd rows={len(final)}/{plan69.count_rows('69cd')} (reported, with the registered trigger)")
    for r in rows_all:
        if r["status"] != "LIVE":
            out(f"VOID69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {r['status']} {'; '.join(r.get('problems') or [])}")
    for r, rs in stops:
        out(f"STOP69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {'; '.join(rs)}")
    out(s69.stops_line("c", paths))
    s69.sidecar_record(paths, out)
    live = {a: [r for r in final if r["arm"] == a and r["status"] == "LIVE" and not r.get("dnf")] for a in plan69.STAGE_ARMS["d"]}
    out("CELL69D c2-100 Realtime 100 MB rho = 1 live rows " + " ".join(f"{a}={len(v)}" for a, v in live.items()))
    val = lambda r, key: pb.value(r, C2, key)      # noqa: E731
    med = {(a, name): _med([val(r, key) for r in live[a]]) for a in live for name, key in D_READOUTS}
    for a in live:
        for name, key in D_READOUTS:
            v = [x for x in (val(r, key) for r in live[a]) if _num(x)]
            out(f"READ69D {a} {name} n={len(v)} med={_f(med[(a, name)])} range={_f(min(v) if v else None)}..{_f(max(v) if v else None)}")
    for num, den, lab in (("Zoff", "Boff", "Z/B off"), ("Zon", "Bon", "Z/B on")):
        for name, _ in D_READOUTS:
            out(f"RATIO69D {lab} {name} = {_f(_ratio(med[(num, name)], med[(den, name)]), 4)}")
    for name, _ in D_READOUTS:
        zb_off, zb_on = _ratio(med[("Zoff", name)], med[("Boff", name)]), _ratio(med[("Zon", name)], med[("Bon", name)])
        out(f"COUNTER69D {name}: the DIAG-on pair's counter price, Z/B on {_f(zb_on, 4)} against Z/B off {_f(zb_off, 4)} -> {_f(_ratio(zb_on, zb_off), 4)}")
    out(f"CAP69D {len(void_slots)} voided slots (cap {plan69.MAX_REPLACED})" + (": D reads UNREAD" if too_many else ""))
    verdicts = []
    for name, key in D_CLAUSES:
        r = _ratio(med[("Zoff", name)], med[("Boff", name)])
        seeds = {}
        for x in live["Boff"]:
            if _num(val(x, key)):
                seeds.setdefault(str(x["seed"]), []).append(val(x, key))
        q = q95_halfsplits(seeds)
        p = ranksum_p([val(x, key) for x in live["Zoff"] if _num(val(x, key))], [val(x, key) for x in live["Boff"] if _num(val(x, key))])
        trig = "UNREAD" if (too_many or len(live["Boff"]) < 4 or len(live["Zoff"]) < 4) else trigger_d(None if r is None else r - 1, q)
        verdicts.append(trig)
        out(f"TRIGGER69D-CLAUSE {name}: r = Z-off/B-off median {_f(r, 4)}, q = B-off q95|x| over half-per-seed splits {_f(q, 4)}, rank-sum p (two-sided, Z-off against B-off) {_f(p, 4)} -> {trig}")
    if "FIRED" in verdicts:
        overall = "FIRED"
    elif verdicts and all(v == "NOT FIRED" for v in verdicts):
        overall = "NOT FIRED"
    elif "UNREAD" in verdicts:
        overall = "UNREAD"
    else:
        overall = "UNRESOLVED"
    out(f"TRIGGER69D {overall}" + (" (a clause fired: the work the arms-off build does moves behind the arm before any default change)" if overall == "FIRED" else (" (sent to the owner with the numbers)" if overall == "UNRESOLVED" else "")))
    return overall


def report(plan_id, paths, out=print):
    if plan_id == "69cc":
        report_c(paths, out)
    else:
        report_d(paths, out)
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "ladder":
        a = argv[1:]
        g, c = (a[:a.index("--")], a[a.index("--") + 1:]) if "--" in a else (a, [])
        return ladder_cli(g, c)
    return report(argv[0], argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
