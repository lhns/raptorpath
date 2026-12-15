#!/usr/bin/env python3
"""Batch 2's readers and reports for the off-Bulk guard (docs/derivations/batch2-registration.md, the draft's sections 3, 6, 7): the member tokens the switch commits print, the T-send row witness,
the frame-wait reader of stage TF, the stage reports of TF, TH, D and the B0 identity variant, the cells-based ACTS rule of the switch members, the span-bound identity member (M7), and stage E as R2
on plain rows. Everything here is read from a row (row_of's fields) or from the stage's rows; nothing here scores the S-against-B family (offbulk_family does) and nothing here enters it.

The member tokens are new in the engine and their print format is registered here, ONCE (MEMBER_TOKENS): the line tag, the side, the regex of one occurrence and how the occurrences of a line combine.
  qidr=<n>, qnfs=<n>        `[QCC] t=<s>s p<i>:qm=.. qidr=<n> ..`, one block per path; the row's reading is the sum over paths on the last `[QCC]` tick (cumulative per path)
  qwa=<moved>/<ends>        `[HOFF]` (client), the last line that prints it
  fsp=<differ>/<repairs>    the sender's `[DIAG]`, the last line
  tpc=<differ>/<calls>      the sender's `[DIAG]`, the last line
  reorder_refused=<n>       the receiver's `[CTLD]` (the SERVER log), the last line
A reading is the number at the member's `field` (default 1), cumulative, last value; None means the token never printed (the seat does not carry it or the switch is off)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# ---- the member tokens: the one table of their print formats --------------------------------------------------------------------------------------------------
MEMBER_TOKENS = {
    "qidr": {"tag": "[QCC]", "side": "cli", "re": r"\bqidr=(\d+)", "combine": "sum"},
    "qnfs": {"tag": "[QCC]", "side": "cli", "re": r"\bqnfs=(\d+)", "combine": "sum"},
    "qwa": {"tag": "[HOFF]", "side": "cli", "re": r"\bqwa=(\d+)/(\d+)", "combine": "last"},
    "fsp": {"tag": "[DIAG]", "side": "cli", "re": r"\bfsp=(\d+)/(\d+)", "combine": "last"},
    "tpc": {"tag": "[DIAG]", "side": "cli", "re": r"\btpc=(\d+)/(\d+)", "combine": "last"},
    "reorder_refused": {"tag": "[CTLD]", "side": "srv", "re": r"\breorder_refused=(\d+)", "combine": "last"},
    "stall": {"tag": "[ETA]", "side": "cli", "re": r"\bstall=([0-9]+(?:\.[0-9]+)?)", "combine": "last", "float": True},      # the stalled-leg term's bind share (rel-failover), the sender's cumulative `[ETA] site=sender` line
}


def token_name(token):
    return token.replace("<i>", "").rstrip("=")


def is_member_token(token):
    return token_name(token) in MEMBER_TOKENS


def _lines(log, tag):
    return [ln for ln in ANSI.sub("", "\n".join(log) if isinstance(log, (list, tuple)) else (log or "")).splitlines() if tag in ln]


def _t_of(ln):
    m = re.search(r"\bt=([\d.]+)s", ln)
    return float(m.group(1)) if m else 0.0


def read_member_token(token, cli, srv, field=None):
    """The row's reading of a member token (`field` 1-based into its `a/b` pair): the last tick's value, summed over the path blocks of that tick for the per-path counters. None when it never printed."""
    spec = MEMBER_TOKENS[token_name(token)]
    ls = [ln for ln in _lines(cli if spec["side"] == "cli" else srv, spec["tag"]) if re.search(spec["re"], ln)]
    if not ls:
        return None
    i = (field or 1) - 1
    if spec["combine"] == "sum":      # one line per tick holding every path's block, or one line per path: the lines of the last tick together
        tl = max(_t_of(ln) for ln in ls)
        return sum(int(m.group(1 + i)) for ln in ls if _t_of(ln) == tl for m in re.finditer(spec["re"], ln))
    v = list(re.finditer(spec["re"], ls[-1]))[-1].group(1 + i)
    return float(v) if spec.get("float") else int(v)


# ---- stage TF: the per-symbol frame wait (realtime-goodput-098.md 7.6, frames_lat.py) and the frame cod/src ---------------------------------------------------------
LAT_KEYS = ("n", "ax_n", "ax_sum", "rwxp_sum", "rwsp_sum", "rwrep_sum")
LEAD_N = 70000      # the lead-in's end, in symbols (the receiver's `n`); the witness window is [70 000, 72 000]
LEAD_N_MAX = 72000


def lat_frame(srv):
    """frames_lat.py's reading of one receiver log: the cumulative `[LAT] site=receiver` lines differenced from the first with n >= 70 000 to the last. -> dict(ax, rw, wait, n0, n1) in ms per symbol, or None
    (no line, no line past the lead-in, or no symbol in the window). The row's own witness: the first window line sits at 70 000 <= n <= 72 000."""
    ls = []
    for ln in ANSI.sub("", "\n".join(srv) if isinstance(srv, (list, tuple)) else (srv or "")).splitlines():
        if ln.startswith("[LAT] site=receiver"):
            d = {}
            for k in LAT_KEYS:
                m = re.search(" " + k + r"=(\d+)", ln)
                d[k] = int(m.group(1)) if m else 0
            ls.append(d)
    ls = [x for x in ls if x["n"] > 10]
    a = next((x for x in ls if x["n"] >= LEAD_N), None)
    if a is None:
        return None
    b = ls[-1]
    n, nd = b["ax_n"] - a["ax_n"], b["n"] - a["n"]
    if n <= 0 or nd <= 0:
        return None
    ax = (b["ax_sum"] - a["ax_sum"]) / n / 1e3
    rwv = sum(b[k] - a[k] for k in ("rwxp_sum", "rwsp_sum", "rwrep_sum")) / nd / 1e3
    return {"ax": ax, "rw": rwv, "wait": ax + rwv, "n0": a["n"], "n1": b["n"], "window_ok": LEAD_N <= a["n"] <= LEAD_N_MAX}


def frame_cod_src(cli, lead=LEAD_N):
    """cod / src over the frame phase: the client's last [DIAG] `cum=<src>/<cod>/..` minus the first with src >= `lead`. None when the phase has no source symbol."""
    cum = []
    for ln in ANSI.sub("", "\n".join(cli) if isinstance(cli, (list, tuple)) else (cli or "")).splitlines():
        m = re.search(r"\[DIAG\] t=[\d.]+s.*?\bcum=(\d+)/(\d+)/(\d+)", ln)
        if m:
            cum.append((int(m.group(1)), int(m.group(2))))
    a = next((x for x in cum if x[0] >= lead), None)
    if a is None or not cum:
        return None
    ds = cum[-1][0] - a[0]
    return (cum[-1][1] - a[1]) / ds if ds > 0 else None


def row_fields(stage, arm, cli, srv):
    """The batch-2 fields a row carries beyond the family's: {"tf": {...}} on a TF row (frame wait and frame cod/src)."""
    out = {}
    if stage == "TF":
        out["tf"] = {"lat": lat_frame(srv), "cod_src": frame_cod_src(cli)}
    return out


def _med(v):
    v = sorted(x for x in v if x is not None)
    return None if not v else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)


def _pairs(rows, a, b):
    """[(row of arm a, row of arm b)] of the live rows that share (cell, seed, rep)."""
    ra = {(r["cell"], str(r["seed"]), str(r["rep"])): r for r in rows if r["arm"] == a and r.get("status") == "LIVE"}
    rb = {(r["cell"], str(r["seed"]), str(r["rep"])): r for r in rows if r["arm"] == b and r.get("status") == "LIVE"}
    return [(k, ra[k], rb[k]) for k in sorted(ra) if k in rb]


def tf_report(rows):
    """TF (reported): per cell, the frame wait B / B0 over the row pairs whose witnesses hold (both arms' first window line at 70 000 <= n <= 72 000 and delivered symbols equal within 1 %; else the pair is unread) and the frame
    cod/src B / B0. -> [line]."""
    out = []
    for cell in sorted({r["cell"] for r in rows}):
        rs = [r for r in rows if r["cell"] == cell]
        ratios, cods, unread = [], [], 0
        for k, b, b0 in _pairs(rs, "B", "B0"):
            lb, l0 = (b.get("tf") or {}).get("lat"), (b0.get("tf") or {}).get("lat")
            wit = bool(lb and l0 and lb["window_ok"] and l0["window_ok"] and abs((l0["n1"] - l0["n0"]) / (lb["n1"] - lb["n0"]) - 1) <= 0.01)
            if not wit:
                unread += 1
                continue
            ratios.append(lb["wait"] / l0["wait"])
            cb, c0 = (b.get("tf") or {}).get("cod_src"), (b0.get("tf") or {}).get("cod_src")
            if cb is not None and c0:
                cods.append(cb / c0)
        out.append("GUARD-TF %s wait_B_over_B0=%s cod_src_B_over_B0=%s pairs=%d unread=%d (reported: predicted wait within 5 %%, cod/src <= 1.0)" % (
            cell, "-" if not ratios else "%.3f" % _med(ratios), "-" if not cods else "%.3f" % _med(cods), len(ratios), unread))
    return out


def th_report(rows):
    """TH (reported): coded share and goodput B / B0 (medians over live rows). Predicted: coded share about 0.65-0.70, goodput in [0.99, 1.03]."""
    def med(arm, clause):
        return _med([rw.clause_value(r, clause) for r in rows if r["arm"] == arm and r.get("status") == "LIVE" and not r.get("dnf")])
    out = []
    for clause in ("coded_share", "goodput"):
        b, b0 = med("B", clause), med("B0", clause)
        out.append("GUARD-TH %s B_over_B0=%s rows=%d+%d (reported)" % (clause, "-" if not b0 or b is None else "%.3f" % (b / b0), sum(1 for r in rows if r["arm"] == "B" and r.get("status") == "LIVE"), sum(1 for r in rows if r["arm"] == "B0" and r.get("status") == "LIVE")))
    return out


def d_report(rows):
    """Stage D (M0's CPU, reported, never in the S-v-B family): cpu_cli/GB and cpu_srv/GB, K against B, the exact one-sided rank-sum (K worse), the ratio r of medians, q = B's half-split resolution, and plan 69c's FIRED rule
    r - 1 > max(0.03, q) (s69c_report.trigger_d). FIRED goes to the coordinator and holds no other member."""
    import s69c_report as sc
    out = []
    cand = "K" if any(r["arm"] == "K" for r in rows) else "C"      # batch 2's CPU arm is K; a single change's candidate is C
    live = {a: [r for r in rows if r["arm"] == a and r.get("status") == "LIVE" and not r.get("dnf")] for a in ("B", cand)}
    live["K"] = live[cand]
    for clause in ("cpu_cli/GB", "cpu_srv/GB"):
        vb, vk = [rw.clause_value(r, clause) for r in live["B"]], [rw.clause_value(r, clause) for r in live["K"]]
        vb2, vk2 = [x for x in vb if x is not None], [x for x in vk if x is not None]
        if not vb2 or not vk2:
            out.append("GUARD-D %s UNREAD rows=%d+%d" % (clause, len(vb2), len(vk2)))
            continue
        r_ = _med(vk2) / _med(vb2)
        by_seed = {}
        for r in live["B"]:
            if rw.clause_value(r, clause) is not None:
                by_seed.setdefault(r["seed"], []).append(rw.clause_value(r, clause))
        q = sc.q95_halfsplits(by_seed)
        p = st.exact_rank_sum_p(vb2, vk2, worse=1)
        out.append("GUARD-D %s K_over_B=%.4f p=%.5f q=%s trigger=%s rows=%d+%d (reported; FIRED iff r - 1 > max(0.03, q))" % (clause, r_, p, "-" if q is None else "%.4f" % q, sc.trigger_d(r_ - 1, q), len(vb2), len(vk2)))
    gb, gk = [r.get("mbps") for r in live["B"]], [r.get("mbps") for r in live["K"]]
    if _med(gb) and _med(gk):
        mv = abs(_med(gk) / _med(gb) - 1)
        out.append("GUARD-D goodput K_over_B=%.4f %s" % (_med(gk) / _med(gb), "FINDING-AGAINST-TRACE-IDENTITY (> 0.5 %)" if mv > 0.005 else "within 0.5 %"))
    return out


def bl_report(rows, cell="c2-100"):
    """Stage BL (reported, never in the family, the ACTS count or the verdict): the BL machine (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0) at R's cell on both arms. The identity family's clauses of R, two-sided, plus coded share:
    the exact two-sided rank-sum p and the median ratio C over B on the live finished rows."""
    rs = [r for r in rows if r.get("cell") == cell]
    live = lambda arm: [r for r in rs if r["arm"] == arm and r.get("status") == "LIVE" and not r.get("dnf")]      # noqa: E731
    b, c = live("B"), live("C")
    out = ["GUARD-BL cell=%s rows=%d+%d arms=B,C env=RWM_QUIC_CC=bbr,RWM_HOFF_GATE=0 never-in-the-family-the-ACTS-count-or-the-verdict (reported)" % (cell, len(b), len(c))]
    for clause in tuple(rw.SCORED_CLAUSES) + ("coded_share",):
        vb, vc = [x for x in (rw.clause_value(r, clause) for r in b) if x is not None], [x for x in (rw.clause_value(r, clause) for r in c) if x is not None]
        if not vb or not vc:
            out.append("GUARD-BL %s UNREAD rows=%d+%d (reported)" % (clause, len(vb), len(vc)))
            continue
        p2 = st.exact_rank_sum_p(vb, vc, two_sided=True)
        mb = _med(vb)
        out.append("GUARD-BL %s C_over_B=%s p2=%.5f sided=two rows=%d+%d (reported)" % (clause, "-" if not mb else "%.4f" % (_med(vc) / mb), p2, len(vb), len(vc)))
    return out


def b0_identity_report(rows, stage="A", cell="c2-100", tol=0.005):
    """The identity variant of T-send at A c2 (and at E): B0 against B on every family clause two-sided (printed), coded share included, and the goodput finding beyond `tol` (0.5 %)."""
    rs = [r for r in rows if r.get("cell") == cell]
    b, b0 = [r for r in rs if r["arm"] == "B" and r.get("status") == "LIVE"], [r for r in rs if r["arm"] == "B0" and r.get("status") == "LIVE"]
    clauses = E_B0_CLAUSES if stage == "E" else (rw.PACED_CLAUSES if stage == "P" else rw.SCORED_CLAUSES)
    out = []
    for c in tuple(clauses) + ("coded_share",):
        vb, v0 = [x for x in (rw.clause_value(r, c) for r in b) if x is not None], [x for x in (rw.clause_value(r, c) for r in b0) if x is not None]
        if not vb or not v0:
            out.append("GUARD-B0 %s/%s %s UNREAD" % (stage, cell, c))
            continue
        p2 = st.exact_rank_sum_p(vb, v0, two_sided=True)
        ratio = _med(v0) / _med(vb) if _med(vb) else None
        find = " FINDING (goodput moved beyond 0.5 %)" if c == "goodput" and ratio is not None and abs(ratio - 1) > tol else ""
        out.append("GUARD-B0 %s/%s %s p2=%.5f B0_over_B=%s sided=two (printed)%s" % (stage, cell, c, p2, "-" if ratio is None else "%.4f" % ratio, find))
    return out


# ---- members: ACTS by cells, the identity member (draft 3, 4.3) ------------------------------------------------------------------------------------------------------
def cells_acts(member, stages, arm):
    """A switch member's ACTS (the draft's rule, no B comparison: B cannot print the counter): field 1 > 0 (the row's last, cumulative value) on EVERY live row of `arm` (S) at at least one of its listed cells.
    -> dict(reads {stage/cell: ACTS | SILENT | NOROWS}, acts [stage/cell], blind bool). A member with no listed cell (`cells none`) is BLIND by construction, with no row to void."""
    import offbulk_gauge as og
    law = member["law"]
    reads = {}
    for s, cell in member.get("cells") or []:
        rows = [r for r in stages.get(s, []) if r.get("cell") == cell and r["arm"] == arm and r.get("status") == "LIVE"]
        if not rows:
            reads[f"{s}/{cell}"] = "NOROWS"
            continue
        ok = all(og.ran(rw.gauge_value(r, law), law.get("ran", "present")) for r in rows)
        reads[f"{s}/{cell}"] = "ACTS" if ok else "SILENT"
    acts = [k for k, v in reads.items() if v == "ACTS"]
    return {"reads": reads, "acts": acts, "blind": not acts}


M7_POOLS = (("A", "c2-100"), ("A", "c8-100"), ("R", "c2-100"), ("P", "c2-100"), ("M", "c2-100"), ("E", "c2-100"))
E_M7_CLAUSES = ("cpu_cli/GB", "cpu_srv/GB")      # stage E has no goodput or delay clause (7.1); its identity reading is the CPU per GB and the coded share


def identity_member(member, stages, cand_arm="C", pools=M7_POOLS, alpha=0.05):
    """The span-bound member (an identity member): S against the member's `against` arm (P = S-1), two-sided on every family clause plus coded share at p <= alpha / len(pools) in each of the pools (A c2, A c8, R, P, M, E),
    read as M7-NOT-IDENTICAL on a move. reorder_refused > 0 on any S row (any stage) is printed as a finding. -> dict(verdict, moved [..], reads [(pool, clause, p)], refused [(stage, cell, seed, rep, n)])."""
    ref = member.get("against") or "P"
    thr = alpha / len(pools)
    moved, reads = [], []
    for s, cell in pools:
        rows = [r for r in stages.get(s, []) if r.get("cell") == cell]
        a_, c_ = [r for r in rows if r["arm"] == ref and r.get("status") == "LIVE"], [r for r in rows if r["arm"] == cand_arm and r.get("status") == "LIVE"]
        if not a_ or not c_:
            continue
        cl = E_M7_CLAUSES if s == "E" else (rw.PACED_CLAUSES if s in ("P",) else rw.SCORED_CLAUSES)
        for clause in tuple(cl) + ("coded_share",):
            va, vc = [x for x in (rw.clause_value(r, clause) for r in a_) if x is not None], [x for x in (rw.clause_value(r, clause) for r in c_) if x is not None]
            if not va or not vc:
                continue
            p = st.exact_rank_sum_p(va, vc, two_sided=True)
            reads.append((f"{s}/{cell}", clause, p))
            if p <= thr:
                moved.append(f"{s}/{cell}/{clause}")
    key = member["law"]["key"]
    refused = [(r.get("stage"), r.get("cell"), r.get("seed"), r.get("rep"), (r.get("law") or {}).get(key)) for rows in stages.values() for r in rows
               if r["arm"] == cand_arm and ((r.get("law") or {}).get(key) or 0) > 0]
    return {"verdict": "M7-NOT-IDENTICAL" if moved else ("IDENTICAL" if reads else "UNREAD"), "moved": moved, "reads": reads, "refused": refused, "threshold": thr, "against": ref}


# ---- stage E on plain rows (draft 7) ------------------------------------------------------------------------------------------------------------------------------
E_B0_CLAUSES = ("wire_overhead", "cpu_cli/GB", "cpu_srv/GB")      # stage E's clauses (no goodput, no delay at rho < 1)
E_SYMBOL_BYTES = 494      # perf.rs chunk_payload_len at Realtime (plan68.CHUNK_PAYLOAD)
E_SENT_SLACK = 0.999      # the object's last source symbol has been sent: the sender's cumulative source count reaches this share of bytes / 494


def e_contract(cli, srv, nbytes):
    """Does an E row end by the rho < 1 contract (not by client_ok)? The echo on both ends (window_reliable is not true on either), the object's last source symbol sent (the sender's last [DIAG] `cum=` source count
    >= E_SENT_SLACK x bytes / 494) -> dict(end bool, echo bool, sent bool). A crash is NOT read here (the row's status says it)."""
    import s67_score as s67
    wc, ws = s67.window_reliable(cli), s67.window_reliable(srv)
    echo = wc is not True and ws is not True
    src = None
    for ln in ANSI.sub("", "\n".join(cli)).splitlines():
        m = re.search(r"\[DIAG\] t=[\d.]+s.*?\bcum=(\d+)/", ln)
        if m:
            src = int(m.group(1))
    sent = bool(nbytes) and src is not None and src >= E_SENT_SLACK * nbytes / E_SYMBOL_BYTES
    return {"end": echo and sent, "echo": echo, "sent": sent}


def is_design_row(row):
    """A DNF-by-design E row: live (not a crash, not a void), the contract's end read on it. It carries no goodput or delay clause, is never worst-ranked and is not voided for their null fields."""
    return bool(row.get("e_design"))


def e_report(rows, ref="B", test="C", pairs=(("C", "B"),), with_r2=False):
    """Stage E on plain rows (revision 2, decision 10: no R2): per arm the live / design / crash counts, the delivered fraction and cpu per delivered GB (reported), the pairs S against B and B against B0 (cpu per GB ratios), and
    T-complete (every S row reaches the contract's end wherever every B row does: a failure is an ABS-FAIL). `with_r2` reads R2-HOLD on [ACCT] lines as well (twin builds only; a release build prints none).
    -> dict(lines, t_complete_fail bool, r2 {verdict, p, n, why})."""
    lines, arms = [], sorted({r["arm"] for r in rows})
    by = {a: [r for r in rows if r["arm"] == a] for a in arms}
    cpu_of = {}
    for a in arms:
        rs = by[a]
        live = [r for r in rs if r.get("status") == "LIVE"]
        crash = [r for r in rs if r.get("status") in rw.CRASH]
        des = [r for r in live if is_design_row(r)]
        dv = [(r.get("w69") or {}).get("acct_delivered") for r in live]
        dv = [x for x in dv if x is not None]
        cpu = {c: _med([rw.clause_value(r, c) for r in live]) for c in ("cpu_cli/GB", "cpu_srv/GB")}
        cpu_of[a] = cpu
        lines.append("GUARD-E arm=%s rows=%d live=%d by_design=%d crash=%d delivered_fraction=%s cpu_cli/GB=%s cpu_srv/GB=%s (reported)" % (
            a, len(rs), len(live), len(des), len(crash), "UNREAD" if not dv else "%.4f" % _med(dv), "-" if cpu["cpu_cli/GB"] is None else "%.3f" % cpu["cpu_cli/GB"], "-" if cpu["cpu_srv/GB"] is None else "%.3f" % cpu["cpu_srv/GB"]))
    bb, ss = by.get(ref, []), by.get(test, [])
    tc_fail = bool(bb) and all(r.get("status") == "LIVE" and is_design_row(r) for r in bb) and any(not (r.get("status") == "LIVE" and is_design_row(r)) for r in ss)
    if tc_fail:
        lines.append("GUARD-ABS T-complete stage=E cell=c2-100 base=- cand=- band=UNBANDED verdict=ABS-FAIL (an S row did not reach the contract's end where every B row did)")
    for a_, b_ in pairs:
        if a_ in by and b_ in by:
            rat = lambda c: "-" if not cpu_of[b_][c] or cpu_of[a_][c] is None else "%.4f" % (cpu_of[a_][c] / cpu_of[b_][c])      # noqa: E731
            lines.append("GUARD-E-PAIR %s_over_%s cpu_cli/GB=%s cpu_srv/GB=%s (reported)" % (a_, b_, rat("cpu_cli/GB"), rat("cpu_srv/GB")))
            if with_r2:
                r2 = score_r2_arms(rows, b_, a_)
                lines.append("GUARD-R2 %s_vs_%s verdict=%s rows=%s p=%s%s" % (a_, b_, r2["verdict"], ",".join("%s:%d" % kv for kv in sorted(r2["n"].items())), ",".join("%s:%.5f" % kv for kv in sorted(r2["p"].items())) or "-", (" why=" + r2["why"].replace(" ", "_")) if r2["why"] else ""))
    r2 = score_r2_arms(rows, ref, test) if with_r2 and ref in by and test in by else None
    return {"lines": lines, "t_complete_fail": tc_fail, "r2": r2}


# ---- the in-flight fix at A c8 (revision 2, decision 4): no-harm bands, reported, never family clauses --------------------------------------------------------------------------------
M6_BANDS = (("goodput", ">=", 0.97), ("coded_share", "<=", 1.10), ("inorder_delay_mean", "<=", 1.25), ("cpu_cli/GB", "<=", 1.05))      # medians S / S-1
M6_CELL = ("A", "c8-100")


def m6_bands(stages, cand="C", ref="P", bands=M6_BANDS, cell=M6_CELL):
    """S against S-1 (the in-flight fix alone, both with the switches on) at A c8: the medians' ratios against the registered no-harm bands; outside reads `M6-HARM-<clause>` (a hold for the owner). Also S against B, and each leg's
    share of the sent datagrams (truth_egress_p<i>) per arm where the rows carry them. -> dict(lines, harm [clause])."""
    rows = [r for r in stages.get(cell[0], []) if r.get("cell") == cell[1] and r.get("status") == "LIVE"]
    by = lambda a: [r for r in rows if r["arm"] == a]      # noqa: E731
    out, harm = [], []
    if not by(cand) or not by(ref):
        return {"lines": ["GUARD-M6-BAND UNREAD (no live %s or %s rows at %s/%s)" % (cand, ref, cell[0], cell[1])], "harm": []}
    for clause, op, lim in bands:
        mc, mr = _med([rw.clause_value(r, clause) for r in by(cand) if not r.get("dnf")]), _med([rw.clause_value(r, clause) for r in by(ref) if not r.get("dnf")])
        mb = _med([rw.clause_value(r, clause) for r in by("B") if not r.get("dnf")])
        if mc is None or not mr:
            out.append("GUARD-M6-BAND %s UNREAD" % clause)
            continue
        ratio = mc / mr
        bad = ratio < lim if op == ">=" else ratio > lim
        if bad:
            harm.append(clause)
        out.append("GUARD-M6-BAND %s %s_over_%s=%.4f band=%s%.2f%s verdict=%s (reported, not a family clause)" % (clause, cand, ref, ratio, op, lim, "" if ref == "B" else " S_over_B=%s" % ("-" if not mb else "%.4f" % (mc / mb)), ("M6-HARM-" + clause) if bad else "ok"))
    for a in dict.fromkeys(("B", ref, cand)):
        legs = {}
        for r in by(a):
            eg = [(k, v) for k, v in r.items() if k.startswith("truth_egress_p") and v is not None]
            tot = sum(v for _, v in eg)
            if tot:
                for k, v in eg:
                    legs.setdefault(k[len("truth_egress_"):], []).append(v / tot)
        if legs:
            out.append("GUARD-M6-LEGS arm=%s %s (median share of sent datagrams per leg, reported)" % (a, " ".join("%s=%.3f" % (k, _med(v)) for k, v in sorted(legs.items()))))
    return {"lines": out, "harm": harm}


def score_r2_arms(rows, ref, test, min_rows=6):
    """offbulk_b1.score_r2 for any pair of arms (twins or plain): exact one-sided rank-sums (the arm `test` worse) on U = O_serv + O_strand and on oldest_unchanged_max, p <= 0.05 on either = FIRED. A row counts only with its
    [ACCT] reading; fewer than `min_rows` such rows on an arm, or a counted row without a field, is UNSCOREABLE with the reason (never read as `did not fire`)."""
    import s67_score
    tw = {a: [r for r in rows if r["arm"] == a and r.get("status") == "LIVE" and (r.get("w69") or {}).get("acct")] for a in (ref, test)}
    n = {a: len(v) for a, v in tw.items()}
    if min(n.values()) < min_rows:
        why = ("no [ACCT] line on any %s row: a release build compiles no account (net/mod.rs: cfg(debug_assertions or test-seams)); R2-HOLD needs the twins or a printing counter" % ("/".join((ref, test)))) if max(n.values()) == 0 else "live [ACCT] rows %s (minimum %d per arm)" % (n, min_rows)
        return {"verdict": "UNSCOREABLE", "p": {}, "n": n, "why": why}
    w = lambda r: r["w69"]      # noqa: E731
    miss = [nm for nm, get in (("U", lambda r: w(r).get("acct_U")), ("oldest_unchanged_max", lambda r: w(r)["acct"].get("oldest_unchanged_max"))) if any(get(r) is None for v in tw.values() for r in v)]
    if miss:
        return {"verdict": "UNSCOREABLE", "p": {}, "n": n, "why": "a counted row lacks " + ", ".join(miss)}
    ps = {}
    for nm, get in (("U", lambda r: w(r)["acct_U"]), ("oldest_unchanged_max", lambda r: w(r)["acct"]["oldest_unchanged_max"])):
        ps[nm] = s67_score.exact_mw_p([get(r) for r in tw[ref]], [get(r) for r in tw[test]])[0]
    return {"verdict": "FIRED" if any(p <= 0.05 for p in ps.values()) else "CLEAR", "p": ps, "n": n, "why": ""}


def m6_kwargs(reg):
    """The no-harm band reading a registration asks for, or None: a single change's `No-harm bands:` line (candidate against B at its cell), or batch 2's in-flight member (S against S-1, the form's defaults)."""
    nh = reg.get("no_harm")
    if nh:
        names = {"inorder_delay": "inorder_delay_mean"}
        return {"cand": "C", "ref": "B", "cell": nh["cell"], "bands": tuple((names.get(c, c), op, lim) for c, op, lim in nh["bands"])}
    if any(m["name"] == "inflight-fix" for m in reg.get("members") or ()):
        return {}
    return None
