"""POST HOC re-read of round 2's decision lines with a source-collapse void added (place-load-law.md §9.1).

Not a result: round 2's registered verdicts (reg7.out) stand. This asks only whether any decision line would read
differently had the class below been a registered void.

Usage: python -I posthoc9.py <round-2 scoring tree> <sim-c8-honest-inputs dir> <seconds> > posthoc9-<s>s.out

SOURCE-COLLAPSE (the review's outage3.py, as a row void): a static row (W <= 448) whose LATE [DIAG] src= stays below
half the row's LATE median for at least <seconds> on consecutive 0.25 s ticks, with the window still at W, the run
neither starting on the first LATE tick nor touching the last 4 ticks. The row is void in every field, after
round 2's own voids. Witnesses R and I are binary identity checks the void cannot change: their round-2 results
(reg7.out: both PASS) are carried, not re-run (the identity inputs are not in the extract).
"""
import contextlib
import io
import os
import re
import statistics as st
import sys

D = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) src=(\d+)sym/s cum=(\d+)/")


def collapse_s(path):
    """Longest qualifying LATE source collapse in seconds (0 if none), as outage3.py measures it."""
    tk = []
    for l in open(path, errors="replace"):
        m = D.match(l)
        if m:
            tk.append((float(m.group(1)), int(m.group(4)), int(m.group(2)) == int(m.group(3)), int(m.group(5))))
    late = [x for x in tk if x[0] >= 15.0 and x[3] > 100]
    if len(late) < 24:
        return 0.0
    late = late[:-4]
    med = st.median(x[1] for x in late)
    best, i = 0, 0
    while i < len(late):
        if late[i][1] < 0.5 * med:
            j = i
            while j < len(late) and late[j][1] < 0.5 * med:
                j += 1
            if i > 0 and j < len(late) and all(x[2] for x in late[i:j]):
                best = max(best, j - i)
            i = j
        else:
            i += 1
    return best * 0.25


def main():
    tree, sdir, secs = sys.argv[1], sys.argv[2], float(sys.argv[3])
    sys.path.insert(0, sdir)
    import score3
    orig_load = score3.load
    voided = []

    def load(dirs):
        raw, kinds, nodata, cells, cell_void = orig_load(dirs)
        for (a, w), c in cells.items():
            if w == "dyn" or w > 448:
                continue
            drop = set()
            for r in c["sh"]:
                s = collapse_s(os.path.join(dirs[0], f"c8-100@def-{a}W{w}-s{r['seed']}-r1-a1-all.log"))
                if s >= secs:
                    drop.add(r["seed"])
                    voided.append((a, w, r["seed"], s))
            c["sh"] = [r for r in c["sh"] if r["seed"] not in drop]
            c["gp"] = [r for r in c["gp"] if r["seed"] not in drop]
        return raw, kinds, nodata, cells, cell_void

    score3.load = load
    score3.witness_r = lambda: (True, "carried from reg7.out")
    score3.witness_i = lambda args: (True, "carried from reg7.out")
    print(f"POST HOC: round 2 re-scored with SOURCE-COLLAPSE >= {secs:g} s as a row void. Not a result.")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        score3.score([tree])
    print(f"== SOURCE-COLLAPSE rows voided: {len(voided)}: "
          + " ".join(f"{a}W{w}s{s}({d:.1f}s)" for a, w, s, d in sorted(voided)))
    print(buf.getvalue(), end="")


if __name__ == "__main__":
    main()
