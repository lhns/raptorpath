#!/usr/bin/env python3
"""Scorer for bbrrs-overread-cause.md §3 (registered). Usage: score.py grid.log [var]"""
import re
import statistics as st
import sys
from collections import defaultdict


def kv(line):
    out = {}
    for k, v in re.findall(r"(\w+)=([^\s|]+)", line):
        try:
            out[k] = float(v.rstrip("ms"))
        except ValueError:
            out[k] = v
    return out


def load(path, var):
    rows = defaultdict(dict)  # (arm, seed) -> fields
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        for tag in ("OR ", "ORW ", "ORA "):
            if line.startswith(tag):
                d = kv(line)
                if d.get("var") != var or "arm" not in d:
                    continue
                key = (d["arm"], int(d["seed"]))
                pre = tag.strip().lower() + "."
                for k, v in d.items():
                    rows[key][pre + k] = v
    return rows


def med(xs):
    xs = [x for x in xs if isinstance(x, float) and x == x]
    return st.median(xs) if xs else float("nan")


def main():
    path = sys.argv[1]
    var = sys.argv[2] if len(sys.argv) > 2 else "default"
    rows = load(path, var)
    arms = defaultdict(list)
    for (arm, seed), d in sorted(rows.items()):
        arms[arm].append(d)
    order = ["c2_none", "c2_fwd", "c2_ret", "c2_both", "c2_snd05", "c2_snd10", "c2_rcv05", "c2_rcv10",
             "c1_none", "c1_none_g10", "c1_snd010", "c1_snd025", "c1_rcv010", "c1_rcv025",
             "al_ba_both", "al_ba_fwd", "al_ba_none", "al_ba_ret", "al_ab_both", "c2w_both",
             "c1_al_none", "c1_al_snd025", "c1_al_snd050", "c1_al_rcv010", "c1_al_rcv025", "c1_al_rcv050"]
    M = {}
    print(f"var={var}")
    print("arm n | o (min..max) p95 | mhat W/BDP util idle_eps su | unit f | witness: over tf% both% sf% rho sf tf R | over: exc tfx | fall ms lag hold ret proc")
    for arm in order + sorted(a for a in arms if a not in order):
        v = arms.get(arm)
        if not v:
            continue
        g = lambda k: med([d.get(k) for d in v])
        os_ = [d.get("or.o") for d in v if isinstance(d.get("or.o"), float)]
        over = sum(d.get("orw.over", 0) for d in v)
        frac = lambda k: (sum(d.get(k, 0) for d in v) / over) if over else float("nan")
        idle = sum(int(str(d.get("or.idle_eps", "0/0")).split("/")[0]) for d in v)
        eps = sum(int(str(d.get("or.idle_eps", "0/0")).split("/")[1]) for d in v)
        M[arm] = {k: g(k) for k in ["or.o", "or.p95", "orw.sf", "orw.tf", "orw.ret", "orw.lag", "orw.hold", "orw.proc"]}
        M[arm]["tf_share"] = frac("orw.over_tf")
        M[arm]["os"] = os_
        print(
            f"{arm} {len(v)} | {g('or.o'):+.4f} ({min(os_):+.4f}..{max(os_):+.4f}) {g('or.p95'):.4f} | "
            f"{g('or.mhat'):.2f} {g('or.wbdp'):.2f} {g('or.util'):.4f} {idle}/{eps} {g('or.su'):.3f} | "
            f"{min(d.get('or.unit', 9) for d in v):.5f}..{max(d.get('or.unit', 0) for d in v):.5f} {g('or.f'):.5f} | "
            f"{int(over)} {frac('orw.over_tf'):.3f} {frac('orw.over_both_signs'):.3f} {frac('orw.over_sf'):.3f} "
            f"{g('orw.rho'):.4f} {g('orw.sf'):.4f} {g('orw.tf'):.4f} {g('orw.T'):.2f} | {g('orw.exc'):.4f} {g('orw.tfx'):.4f} | "
            f"{g('orw.lag'):+.3f} {g('orw.hold'):+.3f} {g('orw.ret'):+.3f} {g('orw.proc'):+.3f}"
        )
        if arm.startswith("al_"):
            for d in v:
                print(
                    f"   ORA s{int(d['ora.seed'])} b_sat={d.get('ora.b_sat')} first={d.get('ora.b_al_first1s')} "
                    f"last={d.get('ora.b_al_last1s')} max={d.get('ora.b_al_max')} falls={d.get('ora.falls')} "
                    f"d/C={d.get('ora.d_over_c')} su_al={d.get('ora.su_al')} qal={d.get('ora.qal_delta')}"
                )
    if var != "default":
        return
    o = lambda a: M.get(a, {}).get("or.o", float("nan"))
    print("\n== decision (§3.5) ==")
    a = abs(o("c2_fwd") - o("c2_none")) <= 0.010
    b = o("c2_ret") >= 0.02 and o("c2_ret") >= o("c2_both") - 0.015

    def wit(arm):
        m = M.get(arm, {})
        comps = {k: m.get("orw." + k, float("nan")) for k in ("lag", "hold", "ret", "proc")}
        top = max(comps, key=lambda k: comps[k] if comps[k] == comps[k] else -1e9)
        return m.get("tf_share", 0) >= 0.8 and m.get("orw.sf", 9) <= 1.005 and top == "ret", top

    wr, wb = wit("c2_ret"), wit("c2_both")
    c = wr[0] and wb[0]
    print(f"(a) |o_fwd - o_none| = {abs(o('c2_fwd') - o('c2_none')):.4f} <= 0.010: {a}")
    print(f"(b) o_ret = {o('c2_ret'):.4f} >= 0.02 and >= o_both - 0.015 = {o('c2_both') - 0.015:.4f}: {b}")
    print(f"(c) witness c2_ret {wr} c2_both {wb}: {c}")
    refuted = (o("c2_fwd") - o("c2_none") > 0.02) or o("c2_ret") < 0.01 or M.get("c2_both", {}).get("tf_share", 1) < 0.5
    print("MECHANISM:", "CONFIRMED" if (a and b and c) else ("REFUTED" if refuted else "PARTIAL"))
    base = o("c1_none")
    best = max((o(x) - base, x) for x in ["c1_snd010", "c1_snd025", "c1_rcv010", "c1_rcv025"] if x in M)
    print(f"HOST NOISE at c1: best {best[1]} o - o(c1_none) = {best[0]:+.4f}:", "REPRODUCED" if best[0] >= 0.05 else "NOT REPRODUCED")
    ok_both = ok_ctl = 0
    rat = {}
    for arm in ("al_ba_both", "al_ba_fwd", "al_ba_none"):
        rs = []
        for d in arms.get(arm, []):
            rs.append(d.get("ora.b_al_last1s", float("nan")) - d.get("ora.b_sat", float("nan")))
        rat[arm] = rs
        print(f"ratchet {arm}: rise per seed {[round(x, 4) for x in rs]}")
    r1 = sum(1 for x in rat.get("al_ba_both", []) if x >= 0.03) >= 4
    r2 = all(sum(1 for x in rat.get(a_, []) if x <= 0.01) >= 7 for a_ in ("al_ba_fwd", "al_ba_none"))
    print("RATCHET:", "CONFIRMED" if (r1 and r2) else f"NOT CONFIRMED (both>=0.03 in >=4: {r1}; controls <=0.01 in >=7: {r2})")


if __name__ == "__main__":
    main()
