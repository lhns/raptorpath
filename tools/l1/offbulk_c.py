#!/usr/bin/env python3
"""Stage C of the off-Bulk guard (guard-offbulk.md 2.2, 3.3): the preset-continuity nudges, CAND only. At each preset P in {Bulk, Auto, Realtime}, the rows at P / 1.02 (plan 51's arms BM, AM, RM) against
the rows at P x 1.02 (BP, AP, RP) on the Auto carrier, per cell: s51_score's T1 statistic (two-sided rank-minp over goodput, in-order delay, cpu_cli and cpu_srv per GB, one stratum of the 6 + 6 rows, exact), FAIL at P iff the family p <= 0.05 / 3. (A within-seed stratified statistic cannot
reach that level at 6 + 6: its smallest two-sided p is 0.005 per clause.)
A FAIL needs the confirmation run (3.3: "the same rule applies to a C step at its preset"): `score_c` reports the family p; the caller applies the confirmation (a fresh run of that preset's cell, seeds 43 and 8).
Wording rule (s51-design 4): a non-rejection is "no step above d80 = x % at P", never a claim of continuity. DNF rows do not enter C (the form, 2.2, as s51's T1): they are dropped."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402
import plan_offbulk as po  # noqa: E402

def _t51(row):
    """The row in s51_score's shape (its T1 statistic is reused as is: one stratum, every relabelling of the 12 rows, exact at 924)."""
    return {"mbps": rw.clause_value(row, "goodput"), "dnf": bool(row.get("dnf")),
            "t51": {"inorder_ms": rw.clause_value(row, "inorder_delay_mean"), "cpu_cli_s_per_gb": rw.clause_value(row, "cpu_cli/GB"), "cpu_srv_s_per_gb": rw.clause_value(row, "cpu_srv/GB")}}


def score_c(rows):
    """-> dict(presets {"<Preset>@<cell>": {p, fail, n (lo, hi), d80 %, clause}}, verdict FAIL | PASS | UNSCOREABLE, fails [keys], unscoreable [keys])."""
    import s51_score
    out, fails, uns = {}, [], []
    for preset, (lo, hi) in po.C_PRESETS.items():
        for cell in sorted({r["cell"] for r in rows}):
            a = [r for r in rw.live(rows, lo, cell) if not r.get("dnf")]
            b = [r for r in rw.live(rows, hi, cell) if not r.get("dnf")]
            key = f"{preset}@{cell}"
            res = s51_score.preset_test([_t51(r) for r in a], [_t51(r) for r in b])
            if res.get("unscoreable"):
                uns.append(key)
                out[key] = {"p": 1.0, "fail": False, "n": res["n"], "d80": None, "clause": None, "unscoreable": True}
                continue
            d = st.d80(a, "goodput", rw.clause_value, -1)
            out[key] = {"p": res["p_family"], "fail": res["p_family"] <= po.C_FAIL_P, "n": res["n"], "d80": None if d is None else round(100 * d, 2), "clause": res["clause"]}
            if out[key]["fail"]:
                fails.append(key)
    return {"presets": out, "verdict": "FAIL" if fails else ("UNSCOREABLE" if uns and len(uns) == len(out) else "PASS"), "fails": fails, "unscoreable": uns}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    rows = [r for p in argv for r in rw.load_rows(p)]
    res = score_c(rows)
    for k, d in sorted(res["presets"].items()):
        print(f"OBC {k} p={d['p']:.4f} n={d['n'][0]}v{d['n'][1]} {'FAIL' if d['fail'] else 'PASS'} clause={d['clause']} d80={d['d80']}")
    print("OBC-VERDICT " + res["verdict"])
    return 1 if res["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
