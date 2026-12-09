#!/usr/bin/env python3
"""The CPU measurement's host reader (docs/derivations/reg-cpu-main-measurement.md section 3): reported only, no verdict line.

    cpu_main.py DB=<ld.log>[,<repl.log>] D=<ld.log>[,...] DR=<ld.log>[,...]

Per stage and per clause (cpu_cli/GB, cpu_srv/GB), over the final LIVE non-DNF rows (a replacement supersedes its void; arm B = BASE / PRE, arm C = CAND / POST):
  CPUMAIN stage=<S> <clause> n=<nB>+<nC> r=<median C / median B> q=<B's half-split q95> paired_median=<median of the per-group C/B ratios> sign_p=<exact two-sided sign test against 1>
          ci95=[lo,hi] label=RESOLVED-DOWN|RESOLVED-UP|UNRESOLVED(q=<q>)
  CPUMAIN stage=<S> goodput C_over_B=<ratio>
A group is one (seed, rep) of a cell: its two arms share the netem seed. The 95 % interval of the paired median is the order-statistic interval of the sign test (exact binomial, coverage >= 95 %);
`-` where fewer than 6 usable pairs cannot give one. RESOLVED iff |r - 1| > q; q is None (and the label UNRESOLVED) when a seed has fewer than 2 B rows."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import s69c_report as sc  # noqa: E402

CLAUSES = ("cpu_cli/GB", "cpu_srv/GB")
BASE_ARM, CAND_ARM = "B", "C"


def median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)


def binom_cdf(k, n, p=0.5):
    """P(X <= k), X ~ Binomial(n, p), exact."""
    if k < 0:
        return 0.0
    return min(1.0, sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, min(k, n) + 1)))


def sign_p(ratios):
    """Exact two-sided sign test of the ratios against 1 (ties dropped); None when no ratio differs from 1."""
    up, down = sum(1 for x in ratios if x > 1), sum(1 for x in ratios if x < 1)
    n = up + down
    return None if not n else min(1.0, 2 * binom_cdf(min(up, down), n))


def median_ci95(ratios):
    """The order-statistic interval of the median: [x(j), x(n+1-j)] for the largest j with P(Bin(n, 1/2) <= j-1) <= 0.025 (coverage >= 95 %); None when j < 1 (n < 6)."""
    x = sorted(ratios)
    n = len(x)
    j = 0
    while j + 1 <= n // 2 and binom_cdf(j, n) <= 0.025:      # P(X <= j) <= 0.025 admits j + 1 as the order statistic
        j += 1
    return None if j < 1 else (x[j - 1], x[n - j])


def final_live(rows):
    """The final row of every slot, LIVE and not a DNF."""
    final, _ = fam._final_rows(rows)
    return [r for r in final if r.get("status") == "LIVE" and not r.get("dnf")]


def paired_ratios(rows, clause):
    """[C / B] per group (cell, seed, rep) whose two arms both read the clause."""
    v = {}
    for r in rows:
        x = rw.clause_value(r, clause)
        if x is not None and r["arm"] in (BASE_ARM, CAND_ARM):
            v[(r["cell"], str(r["seed"]), str(r["rep"]), r["arm"])] = x
    keys = sorted({k[:3] for k in v})
    return [v[k + (CAND_ARM,)] / v[k + (BASE_ARM,)] for k in keys if k + (BASE_ARM,) in v and k + (CAND_ARM,) in v and v[k + (BASE_ARM,)]]


def fmt(x, nd=4):
    return "None" if x is None else f"{x:.{nd}f}"


def stage_lines(stage, rows):
    live = final_live(rows)
    out = []
    for clause in CLAUSES:
        vb = [(r, rw.clause_value(r, clause)) for r in live if r["arm"] == BASE_ARM]
        vc = [rw.clause_value(r, clause) for r in live if r["arm"] == CAND_ARM]
        vb, vc = [(r, x) for r, x in vb if x is not None], [x for x in vc if x is not None]
        if not vb or not vc:
            out.append(f"CPUMAIN stage={stage} {clause} n={len(vb)}+{len(vc)} UNREAD")
            continue
        mb = median([x for _, x in vb])
        r_ = median(vc) / mb
        by_seed = {}
        for r, x in vb:
            by_seed.setdefault(str(r["seed"]), []).append(x)
        q = sc.q95_halfsplits(by_seed)
        pr = paired_ratios(live, clause)
        ci = median_ci95(pr)
        sp = sign_p(pr)
        label = "RESOLVED-" + ("DOWN" if r_ < 1 else "UP") if q is not None and abs(r_ - 1) > q else f"UNRESOLVED(q={fmt(q)})"
        out.append(f"CPUMAIN stage={stage} {clause} n={len(vb)}+{len(vc)} r={fmt(r_)} q={fmt(q)} paired_median={fmt(median(pr))} sign_p={fmt(sp)} "
                   f"ci95=[{'-,-' if ci is None else '%.4f,%.4f' % ci}] label={label}")
    gb = median([r["mbps"] for r in live if r["arm"] == BASE_ARM and r.get("mbps") is not None])
    gc = median([r["mbps"] for r in live if r["arm"] == CAND_ARM and r.get("mbps") is not None])
    out.append(f"CPUMAIN stage={stage} goodput C_over_B={fmt(None if not gb or gc is None else gc / gb)}")
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    for a in argv:
        stage, _, paths = a.partition("=")
        if not paths:
            print(f"cpu_main.py: not <stage>=<ledger>[,<ledger>]: {a!r}")
            return 2
        rows = [r for p in paths.split(",") if p for r in rw.load_rows(p)]
        print("\n".join(stage_lines(stage, rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
