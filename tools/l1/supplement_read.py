#!/usr/bin/env python3
"""The owner's supplement read rule (reg-bbr-stack-promotion.md section 10), on one ledger of the stack-sup session (or any stage-C ledger, for a check on the original rows):

    supplement_read.py <ld.log> [seed rep]      default seed 42 rep 4

Prints each row of the group, then SUPPLEMENT-PASS iff the S row at c1s is LIVE and not a DNF, its R2b (b48.r2b, the max over active legs) is <= 0.25, and qrn_last >= 2 on every active leg
(exposure_c's leg rule, stack_score.QRN_MIN). A row superseded by a replacement is read as its final row. Reads, decides nothing else: the session label stays as scored.
"""
import sys

import stack_score as sc


def read(path, seed="42", rep=4, out=print):
    rows = sc.rw.load_rows(path)
    grp = [r for r in sc.final_rows(rows) if str(r["seed"]) == str(seed) and r["rep"] == rep]
    for r in sorted(grp, key=lambda r: (r["cell"], r["arm"])):
        b = r.get("b48") or {}
        out(f"ROW {r['cell']} {r['arm']} status={r.get('status')} dnf={bool(r.get('dnf'))} r2b={b.get('r2b')} qrn_last={[q.get('qrn_last') for q in (b.get('qcc') or [])]} "
            f"active_n={[lg.get('active_n') for lg in (b.get('legs') or [])]} bin_sha={str(r.get('bin_sha'))[:12]}")
    s = [r for r in grp if r["cell"] == "c1s-400" and r["arm"] == "S"]
    if len(s) != 1:
        out(f"SUPPLEMENT-READ no unique S row at c1s-400 (got {len(s)})")
        return False
    r = s[0]
    b = r.get("b48") or {}
    qc = b.get("qcc") or []
    legs = b.get("legs")
    act = [i for i, lg in enumerate(legs) if (lg.get("active_n") or 0) > 0] if legs is not None else list(range(len(qc)))
    qrn = {i: (qc[i].get("qrn_last") if i < len(qc) else None) for i in act}
    live = r.get("status") == "LIVE" and not r.get("dnf")
    r2b = b.get("r2b")
    r2b_ok = isinstance(r2b, (int, float)) and r2b <= sc.R2B_ROW
    qrn_ok = bool(act) and all(isinstance(v, (int, float)) and v >= sc.QRN_MIN for v in qrn.values())
    out(f"SUPPLEMENT-READ S c1s-400 seed {seed} rep {rep}: LIVE-and-finishes={live} R2b={r2b} (<= {sc.R2B_ROW}: {r2b_ok}) qrn_last per active leg={qrn} (>= {sc.QRN_MIN}: {qrn_ok})")
    ok = live and r2b_ok and qrn_ok
    out("SUPPLEMENT-PASS" if ok else "SUPPLEMENT-NOT-PASS")
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(0 if read(a[0], *(a[1:3] if len(a) > 2 else ())) else 1) if a else sys.exit(2)
