#!/usr/bin/env python3
"""Seat calibration, Part 2 record scorer (docs/derivations/seat-calibration-registration.md section 5): the exact two-sided family p of the K2 ledger (arms B and C, six clauses) by ExactPool of
docs/l1-raw/seatcal/review/common_f8fa0901.py (loaded by path, unchanged). Host side, numpy.

    seatcal_rescore.py score <K2 ld.log>              rows -> the last complete attempt of each group -> ExactPool (853 776 labellings) -> pool p; p <= 0.05 FAIL, else PASS; UNSCOREABLE on an incomplete / void table
    seatcal_rescore.py selftest <aa5 ld.log> <aa7 ld.log>   the registration's test of this script: aa5 C vs B family over c2-100 and c8-100 (five clauses) must read 0.0489, aa7 C vs B pool at c8-100 must read 0.0190
                                                (the ledgers: `git show f8fa0901:docs/l1-raw/aa5/a/ld.log`, aa7 likewise)
Exit codes: 0 PASS, 3 FAIL (exact p <= 0.05), 4 UNSCOREABLE, 1 error (an unreadable ledger, a missing header), 2 usage. No Monte Carlo number is printed anywhere: the exact p is the only p.
The in-session run of this script (numpy on the box) is the same exact re-score; the host re-score of the pulled run dir is the record."""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
COMMON = os.environ.get("SEATCAL_COMMON") or os.path.join(HERE, "..", "..", "docs", "l1-raw", "seatcal", "review", "common_f8fa0901.py")
CLAUSES = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean", "coded_share", "ldm2")      # the five CL5 and the law gauge ldm[2] (val(r, 'ldm2'))
FAIL_P = 0.05


def common():
    spec = importlib.util.spec_from_file_location("seatcal_common_f8fa0901", COMMON)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LedgerError(Exception):
    """An unreadable ledger: an error, never a PASS, a FAIL or an UNSCOREABLE."""


def env_line():
    import platform
    import numpy
    return f"SEATCAL-ENV python={platform.python_version()} numpy={numpy.__version__}"


def check_ledger_headers(path):
    """The loader reads each row's start time from the `=== rep=... HH:MM:SS` line above it: a row without one, or no row at all, is a LedgerError."""
    seen_hdr, n = False, 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if ln.startswith("=== rep="):
                seen_hdr = True
            elif ln.startswith("P69ROW "):
                n += 1
                if not seen_hdr:
                    raise LedgerError(f"{path}: a P69ROW line has no `=== rep=` header above it (row {n})")
    if n == 0:
        raise LedgerError(f"{path}: no P69ROW line")


def exact_pool(cm, rows, base_arm, cand_arm, clauses):
    """-> (pool p, T, {clause: p}) of one pool: the base arm's rows then the cand arm's, every within-seed labelling."""
    base = [r for r in rows if r["arm"] == base_arm]
    cand = [r for r in rows if r["arm"] == cand_arm]
    ep = cm.ExactPool(base + cand, list(clauses))
    p, t, pc = ep.score(range(len(base), len(base) + len(cand)))
    return ep, p, t, pc


def score_k2(path, out=print):
    """The record: B against C over the six clauses. -> (verdict, p or None)."""
    import plan_seatcal as pls
    cm = common()
    out(env_line())
    check_ledger_headers(path)
    rows = cm.load(path)
    try:
        fin = pls.final_rows("K2", rows)
    except pls.Unscoreable as e:
        out(f"SEATCAL-K2 UNSCOREABLE {e}")
        return "UNSCOREABLE", None
    ep, p, t, pc = exact_pool(cm, fin, "B", "C", CLAUSES)
    out("SEATCAL-K2 exact pool: %d rows, %d labellings; per-clause two-sided p: %s" % (len(fin), ep.minp.size, "  ".join("%s %.4f" % (c, pc[c]) for c in CLAUSES)))
    verdict = "FAIL" if p <= FAIL_P else "PASS"
    out(f"SEATCAL-K2 family p={p:.4f} (min clause p {t:.4f}) {verdict} (FAIL iff p <= {FAIL_P}; the exact two-sided pool p of record, section 5)")
    return verdict, p


def selftest(ld5, ld7, out=print):
    """-> (aa5 family p, aa7 pool p): the registration wants 0.0489 and 0.0190."""
    cm = common()
    out(env_line())
    r5, r7 = cm.load(ld5), cm.load(ld7)
    pools = []
    for cell in ("c2-100", "c8-100"):
        rr = [r for r in r5 if r["cell"] == cell]
        ep, p, t, pc = exact_pool(cm, rr, "B", "C", cm.CL5)
        out(f"aa5 C/B {cell}: pool p={p:.4f} T={t:.4f}")
        pools.append((ep, t))
    fp, t = cm.family_p(pools)
    out(f"aa5 C/B FAMILY exact p={fp:.4f} (T={t:.4f})")
    rr = [r for r in r7 if r["cell"] == "c8-100"]
    ep, p7, t7, pc = exact_pool(cm, rr, "B", "C", cm.CL5)
    out(f"aa7 C/B c8-100: pool p={p7:.4f} T={t7:.4f}  " + "  ".join(f"{c}:{pc[c]:.4f}" for c in cm.CL5))
    ok = round(fp, 4) == 0.0489 and round(p7, 4) == 0.0190
    out("SEATCAL-RESCORE-SELFTEST " + ("REPRODUCED (aa5 family 0.0489, aa7 pool 0.0190)" if ok else f"NOT REPRODUCED (aa5 {fp:.4f} vs 0.0489, aa7 {p7:.4f} vs 0.0190)"))
    return fp, p7


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "score" and len(argv) >= 2:
        try:
            verdict, _ = score_k2(argv[1])
        except (LedgerError, OSError, ValueError, KeyError) as e:
            print(f"SEATCAL-K2 ERROR {type(e).__name__}: {e}")
            return 1
        return {"PASS": 0, "FAIL": 3}.get(verdict, 4)
    if argv[0] == "selftest" and len(argv) >= 3:
        fp, p7 = selftest(argv[1], argv[2])
        return 0 if round(fp, 4) == 0.0489 and round(p7, 4) == 0.0190 else 1
    print(f"unknown command {argv[0]}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
