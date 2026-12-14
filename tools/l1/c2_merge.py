#!/usr/bin/env python3
"""The host-side merge rule of the C2 guard (docs/derivations/reg-c2-probertt-nofull.md section 5) and of the resend-same-rules guard (docs/derivations/reg-resend-same-rules.md section 4): the owner's "merge unless
refuted" and four promotion lines, read from the session's stage ledgers and the guard file. The two registrations share the script; stage Q (Realtime at c8-100, resend-same-rules only) is optional.

    c2_merge.py <guard.txt> A=<ld.log> R=<ld.log> P=<ld.log> M=<ld.log> [Q=<ld.log>]

Prints PROMOTION L1..L4 (HOLDS / REFUTED, with the numbers) and `MERGE-RULE c2=MERGE | NO-MERGE` (the label is the script's, for either registration). L1 and L3 and L4 read every scored cell present; L2 is read at R c2-100 and,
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

CPU_BOUND, GOODPUT_BOUND, FLOOR_FRAC = 1.12, 0.95, 0.5
REFUTING = ("FAIL", "ABS-FAIL", "HOLD-CONFIRM")
STAGES = ("A", "R", "P", "M", "Q")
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


def lines(guard, ledgers):
    stages = {s: rw.load_rows(p) for s, p in ledgers.items()}
    out, bad = [], False

    def line(tag, ok, text):
        nonlocal bad
        out.append(f"PROMOTION {tag} {'HOLDS' if ok else 'REFUTED'} {text}")
        bad = bad or not ok

    cells = [(s, c) for s in STAGES if s in stages for c in sorted({r["cell"] for r in stages[s]})]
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
    for s, c in cells:
        for r in final_rows(stages[s], "C", c):
            if r.get("status") != "LIVE" or r.get("dnf") or r.get("rc") not in (0, None):
                incomplete.append(f"{s}/{c} s{r.get('seed')}r{r.get('rep')}:{'DNF' if r.get('dnf') else r.get('status')}")
    line("L3", not incomplete, "every C row completes: %s" % ("; ".join(incomplete) if incomplete else "all complete"))
    low = []
    for s, c in cells:
        bm = med([rw.clause_value(r, "goodput") for r in final_rows(stages[s], "B", c) if r.get("status") == "LIVE"])
        if not bm:
            continue
        for r in final_rows(stages[s], "C", c):
            v = rw.clause_value(r, "goodput")
            if r.get("status") == "LIVE" and v is not None and v < FLOOR_FRAC * bm:
                low.append(f"{s}/{c} s{r.get('seed')}r{r.get('rep')} {v:.3f} < {FLOOR_FRAC * bm:.3f}")
    line("L4", not low, "no C row below %.1f x B's median goodput at its cell: %s" % (FLOOR_FRAC, "; ".join(low) if low else "0 rows"))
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
