#!/usr/bin/env python3
"""Ledger rows for the off-Bulk guard (docs/derivations/guard-offbulk.md, offbulk-v2): the loader and the clause values (section 3.2).

A ledger line is `P69ROW {json}` (plan 69 / plan_offbulk rows), `P67ROW {json}` (plan 67, VM batch 1) or `P38ROW {json}` (plan 41d); the json is the row.
The clause values read the scorer's own fields (w69 / w67 first, the row's top level second), so a fixture is a ledger line cut to the keys it reads.
Worse side: goodput lower; everything else higher. A DNF or crash row has no value and is the worst rank (place41b_score's rule)."""
import json
import math
import re

PREFIXES = ("P69ROW ", "P67ROW ", "P38ROW ")
CRASH = ("VOID-RC", "NO_DATA")
CLAUSES = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean", "wire_overhead", "coded_share", "T-loss-not-worse")
WORSE = {"goodput": -1, "cpu_cli/GB": 1, "cpu_srv/GB": 1, "inorder_delay_mean": 1, "wire_overhead": 1, "coded_share": 1, "T-loss-not-worse": 1}
# the clause families of section 3.2: scored pools (A, R, M: goodput; P: wire overhead, the pacer fixes goodput) and the veto pools
SCORED_CLAUSES = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean")
PACED_CLAUSES = ("wire_overhead", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean")


def load_rows(path):
    """The rows of a ledger or fixture file, in order (lines that are not rows are skipped)."""
    rows = []
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for ln in f:
            ln = ln.rstrip("\r\n")
            for p in PREFIXES:
                if ln.startswith(p):
                    rows.append(json.loads(ln[len(p):]))
    return rows


def live(rows, arm, cell=None):
    return [r for r in rows if r["arm"] == arm and (cell is None or r["cell"] == cell) and r.get("status") == "LIVE"]


def crashed(rows, arm, cell=None):
    return [r for r in rows if r["arm"] == arm and (cell is None or r["cell"] == cell) and r.get("status") in CRASH]


DESIGN_NULL = ("goodput", "inorder_delay_mean")      # a DNF-by-design row (stage E at rho < 1: the contract's end, not client_ok) has no goodput and no delay: those clauses do not exist for it


def is_bad(row):
    """A DNF or a crash: the worst rank on every clause. A DNF-by-design E row (`e_design`) is neither: it is live and never worst-ranked (it carries no goodput or delay clause, clause_value)."""
    return (bool(row.get("dnf")) and not row.get("e_design")) or row.get("status") in CRASH


def _w(row):
    return row.get("w69") or row.get("w67") or {}


def legs_of(row):
    """The leg indices that carry a [TRUTH] reading, in order."""
    return sorted(int(m.group(1)) for k in row for m in [re.fullmatch(r"truth_loss_p(\d+)", k)] if m)


def wire_overhead(row):
    """The harness's egress datagrams (all legs) per source datagram the sender counted (`src`). At Realtime the egress is GSO-packed, so the unit is only comparable between arms (a paced cell P or L reads >= 1)."""
    eg = [row.get(f"truth_egress_p{i}") for i in legs_of(row)]
    src = row.get("src")
    if not eg or any(e is None for e in eg) or not src:
        return None
    return sum(eg) / src


def t_loss_not_worse(row):
    """Per row, the max over legs of |ln(fed / truth)| (section 3.2), None when no leg has both readings; a leg that fed 0 against a lost truth reads infinity."""
    out = []
    for i in legs_of(row):
        fed, tr = row.get(f"plc_p{i}"), row.get(f"truth_loss_p{i}")
        if fed is None or not tr:
            continue
        out.append(math.inf if fed <= 0 else abs(math.log(fed / tr)))
    return max(out) if out else None


def clause_value(row, clause):
    """One row's value of a family clause; None when the row has none (a DNF row is handled by the pool as the worst rank)."""
    if row.get("dnf") and not row.get("e_design"):
        return None
    if row.get("e_design") and clause in DESIGN_NULL:
        return None
    w = _w(row)
    if clause == "goodput":
        return row.get("mbps")
    if clause in ("cpu_cli/GB", "cpu_srv/GB"):
        k = "cpu_cli" if clause == "cpu_cli/GB" else "cpu_srv"
        if w.get(k + "_gb") is not None:
            return w[k + "_gb"]
        b = row.get("bytes")
        if b and row.get("e_design") and w.get("acct_delivered"):      # per DELIVERED GB (draft 7.3) where the account line gives the delivered fraction
            b = b * w["acct_delivered"]
        return None if row.get(k) is None or not b else row[k] / (b / 1e9)
    if clause == "inorder_delay_mean":
        return w.get("inorder_mean_ms") if w.get("inorder_mean_ms") is not None else row.get("inorder_mean")
    if clause == "coded_share":
        return w.get("coded_share") if w.get("coded_share") is not None else row.get("coded_share")
    if clause == "wire_overhead":
        return wire_overhead(row)
    if clause == "T-loss-not-worse":
        return t_loss_not_worse(row)
    raise KeyError(clause)


def law_key(law):
    """The row["law"] key of a member's gauge: its explicit `key` (`ldm[2]` for field 2 of `ldm<i>=`), else the token without `=`."""
    return law.get("key") or law["token"].rstrip("=")


def ran_value(row, law):
    """The value a member's "ran" condition reads: its own gauge, or, when the registration says `ran-via <witness>`, the witness stored under law["ran_key"] (member 1: the changed charge paths fired)."""
    return gauge_value(row, {"key": law["ran_key"]}) if law.get("ran_key") else gauge_value(row, law)


def gauge_value(row, token):
    """A law gauge's value on a row: row["law"][key] (the parser's reading of the [DIAG] token; `token` may be a law dict, then its key), else the scorer's own field of that name (w69 / w67), else None."""
    tok = law_key(token) if isinstance(token, dict) else token.rstrip("=")
    law = row.get("law") or {}
    if tok in law:
        return law[tok]
    return _w(row).get(tok, row.get(tok))
