#!/usr/bin/env python3
"""The `[RJ]` idle witness of session A of the leg-rejoin guard (identity variant: the rejoin machinery must stay idle on a link that never goes dark).

`read_rj(lines)` -> {"lines": n, "deaths": d, "attempts": a, "refused": r} over the LAST `[RJ]` line of the log (the counters are cumulative; the line is silent until the first rejoin event, so a log with no
`[RJ]` line reads lines=0, all zeros: idle by absence). Per-leg counters are summed over the legs of that line. Format (engine, plan_rejoin / s_rejoin read the same):
  [RJ] t=..s leg<id>=gen:..,deaths:..,attempts:..,abandoned:..,rj_bytes:..,swaps:..,swap_live:..,incomings:..,drained:..,unread_dropped:.. refused=N
Reported, never a verdict: the identity clauses of the family decide the session; this line says whether the machinery ran at all on a row that should not have needed it."""
import re

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def read_rj(lines):
    last, n = None, 0
    for ln in lines:
        s = ANSI.sub("", ln)
        if "[RJ] " in s:
            last, n = s, n + 1
    out = {"lines": n, "deaths": 0, "attempts": 0, "refused": 0}
    if last is None:
        return out
    for k in ("deaths", "attempts"):
        out[k] = sum(int(x) for x in re.findall(r"leg\d+=[^ ]*?\b%s:(\d+)" % k, last))
    m = re.search(r"refused=(\d+)", last)
    out["refused"] = int(m.group(1)) if m else 0
    return out


def merge(a, b):
    """The two ends' readings of a row (client and server): sums."""
    return {k: a[k] + b[k] for k in a}
