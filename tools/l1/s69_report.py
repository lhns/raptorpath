#!/usr/bin/env python3
"""Plan 69b's REPORT (section 17.2: stages K, A, RT, L, P are REPORTED ONLY): per stage, per readout, the median and the row range of each arm over its LIVE rows, the ratios the registration names, and one TOL69 line per registered
pair. It prints no PASS / FAIL and no verdict label; a voided row is listed with its label, a stop reading (fs_over > 0, a G row without gate=on) is printed as STOP69.

    s69_report.py <plan> <ledger>     plan 69bk | 69ba | 69brt | 69bl | 69bp
Readouts: K: cpu_cli/GB, cpu_srv/GB, goodput, in-order delay (B, G, R4; G/R4 and R4/B).  A: coded share, hand_bind, goodput, in-order delay (B, G, Z).  RT: in-order delay, coded share, repairs per source, goodput (B, G, Z).
L: repairs per source (cod/src), in-order delay, B max (G).  P: spare_bind, coded share (B, G).

TOL69 <stage> <cell> <readout> <arm>/B diff=<d> tol=<t> inside|outside, the tolerances of section 17.5 / 17.3 on the MEDIANS of the live rows (a reading, not a label):
  goodput                                   |G or Z / B - 1| <= 1.5 %                         (Z against B in A and RT: 17.5's "inside B's row range +- A/A")
  in-order delay mean                       |Z / B - 1| <= 25 % (A, RT); L: |G / B - 1| <= 20 % (17.3); RT: G / B in 0.12..0.20 (17.3)
  coded share, repairs per source           |a - b| <= max(25 % of b, 0.005)
  A: G coded share <= 0.3 x B's (17.3); P: spare_bind of G <= 0.05; L: B max of G <= max(2, B's B max, else 4 = 68r's no-gate arms' reading when B is unread); K: G / R4 cpu_cli/GB in 1.04..1.10, R4 / B cpu_cli/GB within 3 % (17.3)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402

CPU_CLI = lambda r: r["w69"].get("cpu_cli_gb")      # noqa: E731
READOUTS = {      # stage -> [(name, getter(row) -> number | None)]
    "k": [("cpu_cli/GB", CPU_CLI), ("cpu_srv/GB", lambda r: r["w69"].get("cpu_srv_gb")), ("goodput_mbit", lambda r: r.get("mbps")), ("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms"))],
    "a": [("coded_share", lambda r: r["w69"].get("coded_share")), ("hand_bind", lambda r: r["w69"].get("hand_bind")), ("goodput_mbit", lambda r: r.get("mbps")), ("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms"))],
    "rt": [("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms")), ("coded_share", lambda r: r["w69"].get("coded_share")), ("repairs_per_source", lambda r: r["w69"].get("cod_src")),
           ("goodput_mbit", lambda r: r.get("mbps"))],
    "l": [("repairs_per_source", lambda r: r["w69"].get("cod_src")), ("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms")), ("B_max", lambda r: r["w69"].get("B_max"))],
    "p": [("spare_bind", lambda r: r["w69"].get("spare_bind")), ("coded_share", lambda r: r["w69"].get("coded_share"))],
}
RATIOS = {"k": (("G", "R4"), ("R4", "B"), ("G", "B")), "a": (("G", "B"), ("Z", "B")), "rt": (("G", "B"), ("Z", "B")), "l": (("G", "B"),), "p": (("G", "B"),)}
ABS_FLOOR = 0.005      # coded share and repairs per source: 25 % relative or 0.005 absolute, whichever is larger


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _med(v):
    v = sorted(x for x in v if _num(x))
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def _f(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


def tol_rel(a, b, tol):
    """-> (diff, tol, inside): the relative difference of the medians against a relative tolerance."""
    if not (_num(a) and _num(b)) or not b:
        return None, tol, None
    d = a / b - 1
    return d, tol, abs(d) <= tol


def tol_share(a, b):
    """coded share / repairs per source: |a - b| <= max(25 % of b, 0.005)."""
    if not (_num(a) and _num(b)):
        return None, None, None
    t = max(0.25 * abs(b), ABS_FLOOR)
    return abs(a - b), t, abs(a - b) <= t


def tol_ratio_band(a, b, lo, hi):
    if not (_num(a) and _num(b)) or not b:
        return None, f"{lo}..{hi}", None
    return a / b, f"{lo}..{hi}", lo <= a / b <= hi


def tol_max(a, limit):
    return a, f"<={limit}", (_num(a) and a <= limit) if _num(a) else None


BMAX_68R_BASE = 4      # 68r's no-gate arms read B max 3-4 on LR (registration 17.5)


def tol_bmax(g, b):
    """B max on G against B: G <= max(2, B's B max if read, else 4 = 68r's no-gate arms, which read 3-4 on LR). BASE-P prints no [HOFF], so B is normally unread."""
    lim = max(2, b) if _num(b) else max(2, BMAX_68R_BASE)
    return g, lim, (g <= lim) if _num(g) else None


def tolerances(st, med):
    """-> [(readout, arm_pair_label, (diff, tol, inside))] of the registered pairs of the stage; med(arm, readout) is the median over the live rows of a (cell, arm)."""
    out = []
    if st in ("a", "rt"):
        out += [("goodput_mbit", "Z/B", tol_rel(med("Z", "goodput_mbit"), med("B", "goodput_mbit"), 0.015)),
                ("inorder_delay_ms", "Z/B", tol_rel(med("Z", "inorder_delay_ms"), med("B", "inorder_delay_ms"), 0.25)),
                ("coded_share", "Z/B", tol_share(med("Z", "coded_share"), med("B", "coded_share")))]
    if st == "a":
        out += [("coded_share", "G/B", tol_ratio_band(med("G", "coded_share"), med("B", "coded_share"), 0.0, 0.3))]      # 17.3: G's coded share <= 0.3 x B's
    if st == "rt":
        out += [("repairs_per_source", "Z/B", tol_share(med("Z", "repairs_per_source"), med("B", "repairs_per_source"))),
                ("inorder_delay_ms", "G/B", tol_ratio_band(med("G", "inorder_delay_ms"), med("B", "inorder_delay_ms"), 0.12, 0.20))]      # 17.3 RT: G / B 0.12..0.20
    if st == "l":
        out += [("repairs_per_source", "G/B", tol_share(med("G", "repairs_per_source"), med("B", "repairs_per_source"))),
                ("inorder_delay_ms", "G/B", tol_rel(med("G", "inorder_delay_ms"), med("B", "inorder_delay_ms"), 0.20)),
                ("B_max", "G/B", tol_bmax(med("G", "B_max"), med("B", "B_max")))]      # section 17.5 (L): B max on G <= max(2, B's B max)
    if st == "p":
        out += [("coded_share", "G/B", tol_share(med("G", "coded_share"), med("B", "coded_share"))), ("spare_bind", "G/B", tol_max(med("G", "spare_bind"), 0.05))]
    if st == "k":
        out += [("cpu_cli/GB", "G/R4", tol_ratio_band(med("G", "cpu_cli/GB"), med("R4", "cpu_cli/GB"), 1.04, 1.10)), ("cpu_cli/GB", "R4/B", tol_rel(med("R4", "cpu_cli/GB"), med("B", "cpu_cli/GB"), 0.03))]
    return out


def report(plan_id, paths, out=print):
    import s69_score
    if plan_id in ("69cc", "69cd"):      # plan 69c's stages C and D: the collapse witness and the diagnostics trigger (s69c_report.py)
        import s69c_report
        return s69c_report.report(plan_id, paths, out)
    st = plan69.PLAN_STAGE[plan_id]
    rows_all, tokens = s69_score.rows_of(paths)
    last = {}      # a replaced slot: the last row of the slot is the one read; the voided original is listed below
    for r in rows_all:
        last[(r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))] = r
    rows = list(last.values())
    out(f"S69 REPORT stage={st} plan={plan_id} rows={len(rows)}/{plan69.count_rows(plan_id)} (69b: reported only, no label)")
    for r in rows_all:
        if r["status"] != "LIVE":
            out(f"VOID69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {r['status']} {'; '.join(r.get('problems') or [])}")
    stops = s69_score.stop_rows(rows_all)      # fs_over > 0 on any row run; a gate-missing fault only when the slot's final row (the replacement) lacks it: a LABEL, the report is always computed
    for r, rs in stops:
        out(f"STOP69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {'; '.join(rs)}")
    out(s69_score.stops_line("p", paths))
    s69_score.sidecar_record(paths, out)
    for cell in plan69.STAGE_CELLS[st]:
        by = {a: [r for r in rows if r["cell"] == cell and r["arm"] == a and r["status"] == "LIVE"] for a in plan69.STAGE_ARMS[st]}
        out(f"CELL69 {cell} live rows " + " ".join(f"{a}={len(v)}" for a, v in by.items()))
        meds = {}
        for name, get in READOUTS[st]:
            vals = {a: [x for x in (get(r) for r in v) if _num(x)] for a, v in by.items()}
            for a, v in vals.items():
                meds[(a, name)] = _med(v)
                out(f"READ69 {st} {cell} {name} arm={a} n={len(v)} med={_f(_med(v))} range={_f(min(v) if v else None)}..{_f(max(v) if v else None)}")
            for num, den in RATIOS[st]:
                mn, md = _med(vals[num]), _med(vals[den])
                out(f"RATIO69 {st} {cell} {name} {num}/{den} = {_f(mn / md if _num(mn) and _num(md) and md else None)}")
        for name, pair, (d, t, ok) in tolerances(st, lambda a, n: meds.get((a, n))):
            ts = _f(t) if _num(t) else ("-" if t is None else str(t))
            verdict = 'inside' if ok else 'outside' if ok is not None else 'unread'
            if name == "B_max":
                bv = meds.get(('B', 'B_max'))
                if _num(bv):
                    out(f"TOL69 {st} {cell} B_max G vs B: G={_f(d, 1)} B={_f(bv, 1)} limit=max(2,B) {verdict}")
                else:
                    out(f"TOL69 {st} {cell} B_max G vs B: G={_f(d, 1)} B=- (unread; limit {BMAX_68R_BASE} from 68r no-gate arms) limit=max(2,{BMAX_68R_BASE}) {verdict}")
            else:
                out(f"TOL69 {st} {cell} {name} {pair} diff={_f(d)} tol={ts} {verdict}")
    out(f"REPORT69 REPORTED-ONLY stage={st} rows={len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(report(sys.argv[1], sys.argv[2:]))
