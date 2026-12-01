#!/usr/bin/env python3
"""Plan 69b's REPORT (section 17.2: stages K, A, RT, L, P are REPORTED ONLY): per stage, per readout, the median and the row range of each arm over its LIVE rows, and the ratios the registration names. It prints no PASS / FAIL and
no verdict label; a voided row is listed with its label, a stop reading (fs_over > 0, a G row without gate=on) is printed as STOP69.

    s69_report.py <plan> <ledger>     plan 69bk | 69ba | 69brt | 69bl | 69bp
Readouts: K: cpu_cli/GB, cpu_srv/GB, goodput, in-order delay (B, G, R4; G/R4 and R4/B).  A: coded share, hand_bind, and goodput / in-order delay (B, G, Z).  RT: in-order delay (B, G, Z).  L: repairs per source (cod/src), B max (G).
P: spare_bind, coded share (B, G).  Z against B (stages A, RT): the Z median and whether it lies inside B's row range, for goodput, coded share and in-order delay (the G2 merge rule's input; a reading, not a label).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan69  # noqa: E402

READOUTS = {      # stage -> [(name, getter(row) -> number | None)]
    "k": [("cpu_cli/GB", lambda r: r["w69"].get("cpu_cli_gb")), ("cpu_srv/GB", lambda r: r["w69"].get("cpu_srv_gb")), ("goodput_mbit", lambda r: r.get("mbps")), ("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms"))],
    "a": [("coded_share", lambda r: r["w69"].get("coded_share")), ("hand_bind", lambda r: r["w69"].get("hand_bind")), ("goodput_mbit", lambda r: r.get("mbps")), ("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms"))],
    "rt": [("inorder_delay_ms", lambda r: r["w69"].get("inorder_mean_ms")), ("coded_share", lambda r: r["w69"].get("coded_share")), ("goodput_mbit", lambda r: r.get("mbps"))],
    "l": [("repairs_per_source", lambda r: r["w69"].get("cod_src")), ("B_max", lambda r: r["w69"].get("B_max"))],
    "p": [("spare_bind", lambda r: r["w69"].get("spare_bind")), ("coded_share", lambda r: r["w69"].get("coded_share"))],
}
RATIOS = {"k": (("G", "R4"), ("R4", "B"), ("G", "B")), "a": (("G", "B"), ("Z", "B")), "rt": (("G", "B"), ("Z", "B")), "l": (("G", "B"),), "p": (("G", "B"),)}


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


def report(plan_id, paths, out=print):
    import s69_score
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
        if r.get("stop69"):
            out(f"STOP69 {r['cell']} {r['arm']} s{r['seed']} rep{r['rep']}: {'; '.join(r['stop69'])}")
    for cell in plan69.STAGE_CELLS[st]:
        by = {a: [r for r in rows if r["cell"] == cell and r["arm"] == a and r["status"] == "LIVE"] for a in plan69.STAGE_ARMS[st]}
        out(f"CELL69 {cell} live rows " + " ".join(f"{a}={len(v)}" for a, v in by.items()))
        for name, get in READOUTS[st]:
            vals = {a: [x for x in (get(r) for r in v) if _num(x)] for a, v in by.items()}
            for a, v in vals.items():
                out(f"READ69 {st} {cell} {name} arm={a} n={len(v)} med={_f(_med(v))} range={_f(min(v) if v else None)}..{_f(max(v) if v else None)}")
            for num, den in RATIOS[st]:
                mn, md = _med(vals[num]), _med(vals[den])
                out(f"RATIO69 {st} {cell} {name} {num}/{den} = {_f(mn / md if _num(mn) and _num(md) and md else None)}")
            if "Z" in by and vals["B"] and vals["Z"]:
                zm = _med(vals["Z"])
                out(f"ZINB69 {st} {cell} {name} Z median {_f(zm)} {'inside' if min(vals['B']) <= zm <= max(vals['B']) else 'outside'} B's row range {_f(min(vals['B']))}..{_f(max(vals['B']))}")
    out(f"REPORT69 REPORTED-ONLY stage={st} rows={len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(report(sys.argv[1], sys.argv[2:]))
