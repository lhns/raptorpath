#!/usr/bin/env python3
"""The host-side merge rule of the C2 guard (docs/derivations/reg-c2-probertt-nofull.md section 5), of the resend-same-rules guard (docs/derivations/reg-resend-same-rules.md section 4) and of the idle-restart guard
(docs/derivations/reg-idle-restart.md section 5): the owner's "merge unless refuted" and the promotion lines, read from the session's stage ledgers and the guard file. The registrations share the script; stage Q
(Realtime at c8-100, resend-same-rules only) and stage TF (the frame cell, idle-restart only) are optional.

    c2_merge.py <guard.txt> A=<ld.log> R=<ld.log> P=<ld.log> M=<ld.log> [Q=<ld.log>] [TF=<ld.log>]

Prints PROMOTION L1..L4 (HOLDS / REFUTED, with the numbers), `PROMOTION L5` when P is given (idle-restart: the row maximum of qbw at P, see l5_line; `L5 UNREAD` without the reading, never refuted),
`PROMOTION-INFO TF` when TF is given (its CPU, reported) and `MERGE-RULE c2=MERGE | NO-MERGE` (the label is the script's, for every registration). L1 reads A R P M Q (not TF); L3 and L4 read every cell present, TF included; L2 is read at R c2-100 and,
when stage Q is given, again at Q c8-100 (a second PROMOTION L2 line; REFUTED if either fails). Refuted = a PROMOTION line fails, or the guard verdict is FAIL / ABS-FAIL / HOLD-CONFIRM. GUARD-BLIND, HOLD-UNPREDICTED, NEEDS-MORE and
unread readings are reported, never blocking. Arms: B (BASE) and C (CAND). A final row is a slot's last row (a replacement supersedes its void).
"""
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402

CPU_BOUND, GOODPUT_BOUND, FLOOR_FRAC = 1.12, 0.95, 0.5
REFUTING = ("FAIL", "ABS-FAIL", "HOLD-CONFIRM")
STAGES = ("A", "R", "P", "M", "Q")      # L1 reads these
SCORED = STAGES + ("TF",)      # L3 and L4 also read the frame cell
L5_BOUND = 1.24 * 12.5e6      # b-hat at P: 1.24 x c2's 12.5 MB/s link (main's own baseline reads 1.15-1.24 x)
L2_CELLS = (("R", "c2-100"), ("Q", "c8-100"))      # the Realtime goodput readings of L2: R at c2 (both registrations), Q at c8 (resend-same-rules)


def final_rows(rows, arm, cell):
    allrows = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
    return fam._final_rows(allrows)[0]


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def guard_label(path):
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln.startswith(("GUARD-VERDICT ", "GUARD-VERDICT-PARTIAL ")):
            return ln.split()[1]
    return None


def l5_line(stages):
    """PROMOTION L5 (idle-restart): the median over C's rows of the row maximum of qbw (bytes/s) at P <= 1.24 x the link; B's median, C/B and the one-sided rank-sum p (C larger) beside. -> (line, refuted)."""
    p = stages["P"]
    cell = sorted({r["cell"] for r in p})[0] if p else None
    v = {a: [r.get("qbw_max") for r in final_rows(p, a, cell) if r.get("status") == "LIVE"] for a in ("B", "C")} if cell else {"B": [], "C": []}
    v = {a: [x for x in xs if x is not None] for a, xs in v.items()}
    if not v["C"]:
        return "PROMOTION L5 UNREAD b-hat at P: no C row carries qbw_max (not refuted)", False
    mb, mc = med(v["B"]), med(v["C"])
    ratio = None if not mb else mc / mb
    pv = st.exact_rank_sum_p(v["B"], v["C"], worse=1) if v["B"] else None
    ok = mc <= L5_BOUND
    return ("PROMOTION L5 %s b-hat at P/%s: median row maximum of qbw, C %.0f B/s (bound %.0f = 1.24 x 12.5e6); B %s, C/B %s, one-sided rank-sum p (C larger) %s, rows C %d B %d"
            % ("HOLDS" if ok else "REFUTED", cell, mc, L5_BOUND, "unread" if mb is None else f"{mb:.0f}", "unread" if ratio is None else f"{ratio:.4f}", "unread" if pv is None else f"{pv:.6f}", len(v["C"]), len(v["B"])), not ok)


def lines(guard, ledgers):
    stages = {s: rw.load_rows(p) for s, p in ledgers.items()}
    out, bad = [], False

    def line(tag, ok, text):
        nonlocal bad
        out.append(f"PROMOTION {tag} {'HOLDS' if ok else 'REFUTED'} {text}")
        bad = bad or not ok

    cells = [(s, c) for s in STAGES if s in stages for c in sorted({r["cell"] for r in stages[s]})]
    cells_all = [(s, c) for s in SCORED if s in stages for c in sorted({r["cell"] for r in stages[s]})]      # L3 and L4: TF's frame cell too
    cpu = []
    for s, c in cells:
        b = med([rw.clause_value(r, "cpu_cli/GB") for r in final_rows(stages[s], "B", c) if r.get("status") == "LIVE"])
        k = med([rw.clause_value(r, "cpu_cli/GB") for r in final_rows(stages[s], "C", c) if r.get("status") == "LIVE"])
        cpu.append((s, c, None if not b or k is None else k / b))
    unread = [f"{s}/{c}" for s, c, x in cpu if x is None]
    over = [f"{s}/{c} {x:.4f}" for s, c, x in cpu if x is not None and x > CPU_BOUND]
    line("L1", not over, "client CPU per GB, median C/B per cell (bound %.2f): %s%s" % (CPU_BOUND, ", ".join(f"{s}/{c} {x:.4f}" for s, c, x in cpu if x is not None) or "none read", f"; unread {unread}" if unread else ""))
    for s, c in L2_CELLS:
        if s != "R" and s not in stages:      # Q is optional: a ledger set without it prints the one L2 line as the C2 guard always did
            continue
        g = {}
        for arm in ("B", "C"):
            g[arm] = med([rw.clause_value(r, "goodput") for r in final_rows(stages.get(s, []), arm, c) if r.get("status") == "LIVE"]) if s in stages else None
        ratio = (g["C"] / g["B"]) if g["B"] and g["C"] is not None else None
        line("L2", ratio is None or ratio >= GOODPUT_BOUND, "Realtime goodput median C/B at %s %s (bound %.2f): %s (C %s B %s)" % (s, c, GOODPUT_BOUND, "unread" if ratio is None else f"{ratio:.4f}", g["C"], g["B"]))
    incomplete = []
    for s, c in cells_all:
        for r in final_rows(stages[s], "C", c):
            if r.get("status") != "LIVE" or r.get("dnf") or r.get("rc") not in (0, None):
                incomplete.append(f"{s}/{c} s{r.get('seed')}r{r.get('rep')}:{'DNF' if r.get('dnf') else r.get('status')}")
    line("L3", not incomplete, "every C row completes: %s" % ("; ".join(incomplete) if incomplete else "all complete"))
    low = []
    for s, c in cells_all:
        bm = med([rw.clause_value(r, "goodput") for r in final_rows(stages[s], "B", c) if r.get("status") == "LIVE"])
        if not bm:
            continue
        for r in final_rows(stages[s], "C", c):
            v = rw.clause_value(r, "goodput")
            if r.get("status") == "LIVE" and v is not None and v < FLOOR_FRAC * bm:
                low.append(f"{s}/{c} s{r.get('seed')}r{r.get('rep')} {v:.3f} < {FLOOR_FRAC * bm:.3f}")
    line("L4", not low, "no C row below %.1f x B's median goodput at its cell: %s" % (FLOOR_FRAC, "; ".join(low) if low else "0 rows"))
    if "P" in stages:
        txt, refuted = l5_line(stages)
        out.append(txt)
        bad = bad or refuted
    if "TF" in stages:
        for c in sorted({r["cell"] for r in stages["TF"]}):
            b = med([rw.clause_value(r, "cpu_cli/GB") for r in final_rows(stages["TF"], "B", c) if r.get("status") == "LIVE"])
            k = med([rw.clause_value(r, "cpu_cli/GB") for r in final_rows(stages["TF"], "C", c) if r.get("status") == "LIVE"])
            out.append("PROMOTION-INFO TF/%s client CPU per GB, median C/B: %s (reported, not decisive)" % (c, "unread" if not b or k is None else f"{k / b:.4f}"))
    label = guard_label(guard) if guard else None
    refuted_label = label in REFUTING
    why = []
    if bad:
        why.append("a PROMOTION line is REFUTED")
    if refuted_label:
        why.append(f"the guard verdict is {label}")
    out.append("MERGE-RULE c2=%s (guard verdict %s%s)" % ("NO-MERGE" if why else "MERGE", label, "; " + "; ".join(why) if why else "; no check REFUTED (GUARD-BLIND, HOLD-UNPREDICTED, NEEDS-MORE and unread readings do not block)"))
    return out


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    ledgers = dict(a.split("=", 1) for a in argv[1:])
    print("\n".join(lines(argv[0], ledgers)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
