#!/usr/bin/env python3
"""The law-gauge witness of the off-Bulk guard (docs/derivations/guard-offbulk.md sections 4.1-4.3): does the changed law execute (VOID-INERT), does it act (ACTS / INERT), is a bound pinning it (PIN),
and the bind class of each clamp in the closure (GUARD-BIND).

The registration names the gauge: a token (`ifd=`, `taper=`, the post-bound value the decision used, 4.2), a "ran" condition read on every row of both arms (`present`, `> 0`, `>= 5`, ...) and the direction
CAND moves it against BASE (`up` | `down`; the identity variant tests both sides). A row reads the token from the sender's last [DIAG] line (read_token) and carries it as row["law"][<token>].

Per stage-cell (law_reads), in the order of 4.3: HELD-<node> | BLIND | PIN | ACTS | INERT | ACTS-UNREAD.
  ACTS needs the gauge to execute on every live row and the exact one-sided rank-sum of CAND against BASE in the registered direction at p <= 0.05 / k (k = the guard's eligible stage-cells).
  ACTS-UNREAD (not in the form; defined here, the narrowest reading of "BASE reading if the law is new"): the gauge executes on every CAND row but BASE prints none and the registration names no BASE reading,
  so no comparison exists. It does not count as the off-Bulk witness, like INERT.
Bind classes (4.2): per stage-cell over the CAND rows' post-boot bind fractions, PIN when every row >= PIN_AT (0.5), `moving` when every row is below, MIXED otherwise; a bound with no bind gauge is BIND-UNREAD."""
import operator
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402

PIN_AT = 0.5
BOOT_S = 5.0        # post-boot ticks start here (the rows' [DIAG] t=); the form says "post-boot" without a number
P_ACTS = 0.05       # divided by k
COND = re.compile(r"^\s*(present|>=|<=|==|!=|>|<)\s*(-?[\d.]+(?:[eE][-+]?\d+)?)?\s*$")
OPS = {">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le, "==": operator.eq, "!=": operator.ne}


def ran(value, cond):
    """The gauge executed on this row: `present` = it printed (value not None); else a comparison with a number. None never ran."""
    if value is None:
        return False
    m = COND.match(cond or "present")
    if not m:
        raise ValueError(f"bad ran condition {cond!r} (present | > x | >= x | < x | <= x | == x | != x)")
    if m.group(1) == "present":
        return True
    return OPS[m.group(1)](value, float(m.group(2)))


PATH_TOK = re.compile(r"(?:^|\s)%s(\d+)=([-\d./]+)")
HAND_PATH = re.compile(r"dgq(\d+)\[hand=(\d+)")


def read_field(lines, token, field=None):
    """A per-path, multi-field token (`ldm<i>=<f1>/<f2>/<f3>/<f4>`, written `ldm<i>=` in a registration; `ld<i>=`, `lfl<i>=`) from the client's [DIAG] lines: ONLY the data-sender line is read (of the lines that
    carry the token at the last `t=`, the one with the largest `dgq<i>[hand=`), cumulative counters so the last tick is the row's reading. `field` is 1-based into the `/` list (None: the whole value's first number).
    The data-sender path of a multi-path row is the one with the largest `hand=`. -> the number, or None when the token never printed (expected on BASE and S-1 rows of a batch: absence is not a failure here)."""
    name = token.replace("<i>", "").rstrip("=")
    pat = re.compile(r"(?:^|\s)%s(\d+)=([-\d./]+)" % re.escape(name))
    best = None
    for ln in lines:
        if "[DIAG] t=" not in ln or not pat.search(ln):
            continue
        t = lc.numeric_prefix(lc.field(ln, "t")) or 0.0
        hands = {m.group(1): int(m.group(2)) for m in HAND_PATH.finditer(ln)}
        key = (t, max(hands.values()) if hands else 0)
        if best is None or key >= best[0]:
            best = (key, ln, hands)
    if best is None:
        return None
    _, ln, hands = best
    vals = {m.group(1): m.group(2) for m in pat.finditer(ln)}
    path = max(vals, key=lambda p_: hands.get(p_, 0)) if hands else sorted(vals)[0]
    parts = vals[path].split("/")
    i = (field or 1) - 1
    return lc.numeric_prefix(parts[i]) if i < len(parts) else None


def read_token(lines, token):
    """The last value of `token` (`ifd=`) on the sender's [DIAG] lines, or None (the token never printed)."""
    last = None
    for ln in lines:
        if "[DIAG] t=" in ln:
            v = lc.numeric_prefix(lc.field(ln, token))
            if v is not None:
                last = v
    return last


def bind_fraction(lines, token, boot_s=BOOT_S):
    """The share of post-boot [DIAG] ticks on which the bind gauge reads > 0, or None when the token never prints (the bound has no bind gauge on this row)."""
    n = hit = 0
    seen = False
    for ln in lines:
        if "[DIAG] t=" not in ln:
            continue
        t = lc.numeric_prefix(lc.field(ln, "t"))
        v = lc.numeric_prefix(lc.field(ln, token))
        if v is not None:
            seen = True
        if t is None or t < boot_s or v is None:
            continue
        n += 1
        hit += v > 0
    return (hit / n) if seen and n else None


def bind_class(fractions):
    """PIN | moving | MIXED over the CAND rows' bind fractions; BIND-UNREAD when no row has one."""
    v = [x for x in fractions if x is not None]
    if not v or len(v) < len(fractions):
        return "BIND-UNREAD"
    if all(x >= PIN_AT for x in v):
        return "PIN"
    if all(x < PIN_AT for x in v):
        return "moving"
    return "MIXED"


def law_reads(base_rows, cand_rows, law, k, held=None, blind=False, pinned=False, identity=False):
    """-> dict(reads, p, n_base, n_cand). `law` = the registration's {"token", "ran", "direction", "base_reading"}; `k` the number of eligible stage-cells; held = a node id or None.
    identity: the two-sided rank-sum (a moved gauge is NOT-IDENTICAL, scored by the caller)."""
    cond = law.get("ran", "present")
    bv = [rw.gauge_value(r, law) for r in base_rows]
    cv = [rw.gauge_value(r, law) for r in cand_rows]
    rb = [rw.ran_value(r, law) for r in base_rows]      # the "ran" reading: the gauge itself, or its registered witness (`ran-via`)
    rc = [rw.ran_value(r, law) for r in cand_rows]
    out = {"reads": None, "p": None, "n_base": len(bv), "n_cand": len(cv)}
    if held:
        out["reads"] = f"HELD-{held}"
    elif blind:
        out["reads"] = "BLIND"
    elif pinned:
        out["reads"] = "PIN"
    elif not cv or not all(ran(v, cond) for v in rc) or (not law.get("base_reading") and bv and not all(v is None for v in rb) and not all(ran(v, cond) for v in rb)):
        out["reads"] = "BLIND"
    elif all(v is None for v in bv) and not law.get("base_reading"):
        out["reads"] = "ACTS-UNREAD"
    else:
        b = [v for v in bv if v is not None]
        if not b:
            b = [0.0] * len(bv)            # the registration names BASE's reading of the same quantity (4.1): the old law reads its zero
        if identity:
            out["p"] = st.exact_rank_sum_p(b, cv, two_sided=True)
        else:
            out["p"] = st.exact_rank_sum_p(b, cv, worse=1 if law.get("direction") == "up" else -1)
        out["reads"] = "ACTS" if out["p"] <= P_ACTS / max(k, 1) else "INERT"
    return out
