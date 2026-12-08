#!/usr/bin/env python3
"""G1 c2 clause under measurement-discipline rule 16: the interface the core G1 scorer calls for its c2 throughput clause (the core scorer is not in this repository yet; reg-bbr-stack-promotion.md
section 3.1, row "G c2"). Rule 16: below 5 % headroom (shaped capacity against the baseline's measured utilisation) write NO throughput target for the cell; score a free axis. At c2 main is 99.7-99.9 %
busy, so the clause reads WIRE OVERHEAD instead of goodput: `[TRUTH]` egress datagrams over all legs per source datagram the sender counted (`src`). Above 5 % headroom the goodput ratio is scored as before.

    headroom(link_mbit, goodput_mbit)                     -> fraction of the shaped capacity left unused by the baseline
    wire_overhead(truth_egress, src_dgrams)               -> egress datagrams over all legs / source datagrams of one row
    c2_clause(s_rows, b_rows, link_mbit, bound, ...)      -> {"axis", "ratio", "ok", "detail"}; ok True / False / None (None = not readable: unknown, never a pass)

A row is a dict {"goodput_mbit": float, "egress": [dgrams per leg...], "src": source datagrams}. `bound` is the registered S/B bound for the active axis (goodput: a lower bound, the ratio must be >= bound; wire
overhead: an upper bound, the ratio must be <= bound); it is an argument, never a default here, because the registration owns it. `bound=None` (not registered yet) reads the ratio and leaves `ok` None: a reading, never a pass. Pure functions, no I/O."""
import statistics

HEADROOM_MIN = 0.05      # measurement-discipline rule 16


def headroom(link_mbit, goodput_mbit):
    return 1.0 - goodput_mbit / link_mbit


def wire_overhead(truth_egress, src_dgrams):
    """-> None when the row has no source count or no egress reading."""
    if not src_dgrams or not truth_egress:
        return None
    return sum(truth_egress) / src_dgrams


def _med(rows, f):
    v = [f(r) for r in rows]
    v = [x for x in v if x is not None]
    return statistics.median(v) if v else None


def c2_clause(s_rows, b_rows, link_mbit, bound):
    b_gp = _med(b_rows, lambda r: r.get("goodput_mbit"))
    if b_gp is None or not link_mbit:
        return {"axis": None, "ratio": None, "ok": None, "detail": "no baseline goodput or no link capacity: the headroom cannot be read"}
    hr = headroom(link_mbit, b_gp)
    if hr < HEADROOM_MIN:
        s, b = _med(s_rows, lambda r: wire_overhead(r.get("egress"), r.get("src"))), _med(b_rows, lambda r: wire_overhead(r.get("egress"), r.get("src")))
        if s is None or b is None or b == 0:
            return {"axis": "wire_overhead", "ratio": None, "ok": None, "detail": f"headroom {hr:.3f} < {HEADROOM_MIN}: wire overhead needs [TRUTH] egress and src on both arms"}
        ratio = s / b
        return {"axis": "wire_overhead", "ratio": ratio, "ok": None if bound is None else ratio <= bound,
                "detail": f"headroom {hr:.3f} < {HEADROOM_MIN} (rule 16): no throughput clause; wire overhead S/B {ratio:.3f} (S {s:.3f}, B {b:.3f}) <= {bound}"}
    s = _med(s_rows, lambda r: r.get("goodput_mbit"))
    if s is None:
        return {"axis": "goodput", "ratio": None, "ok": None, "detail": "no S goodput"}
    ratio = s / b_gp
    return {"axis": "goodput", "ratio": ratio, "ok": None if bound is None else ratio >= bound, "detail": f"headroom {hr:.3f} >= {HEADROOM_MIN}: goodput S/B {ratio:.3f} >= {bound}"}
