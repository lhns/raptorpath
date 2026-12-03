"""Score bbr_rs's m-hat and b-hat against the registration (store-inputs-bbrrs.md sections 3-5, commit eca7372f).

python -I -X utf8 score.py <docs/l1-raw> [--pooled] > score.out (score-pooled.out)
"""
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I drops the script dir; rows.py is ours
from rows import NETEM, ANSI, legs_of, load_rows, _members, SESSIONS  # noqa: F401

# --pooled: the registered strata (no split by the source rate; store-inputs-bbrrs.md §6.1 deviation)
POOLED = "--pooled" in sys.argv
# --registered: the key exactly as registered (§4: cell x leg x hint x gate x pool; no source, no LATE/EARLY split)
REGISTERED = "--registered" in sys.argv
Q = {"bulk": 0.100, "auto": 0.0667, "realtime": 0.050}
DIAG_T = re.compile(r"\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+)")
DIAG_P = re.compile(r"p(\d+):infl=.*? btlbw=(\d+) .*?rtp_us=(\d+)")


def med(x):
    return st.median(x) if x else float("nan")


def q3(x):
    if not x:
        return "-"
    s = sorted(x)
    f = lambda p: s[min(len(s) - 1, int(p * (len(s) - 1) + 0.5))]
    return f"{f(0.05):.3f}/{f(0.5):.3f}/{f(0.95):.3f}"


def diag_ticks(txt):
    """[DIAG] per tick: t, outstanding a, cap b, per path (btlbw sym/s, rtp_us)."""
    out = []
    for line in txt.split("\n"):
        m = DIAG_T.search(line)
        if not m:
            continue
        paths = {}
        for seg in re.split(r"(?= p\d+:infl=)", line):
            pm = DIAG_P.search(seg)
            if pm:
                paths[int(pm.group(1))] = (int(pm.group(2)), int(pm.group(3)))
        out.append((float(m.group(1)), int(m.group(2)), int(m.group(3)), paths))
    return out


def nearest(diags, t):
    best = None
    for d in diags:
        if best is None or abs(d[0] - t) < abs(best[0] - t):
            best = d
    return best if best and abs(best[0] - t) <= 0.3 else None


def leg_truth(row, k):
    leg = legs_of(row["cell"])[k]
    R, D, J = NETEM[leg]
    L = row["drv"]["legs"].get(k)
    W = L["sent_bytes"] / L["sent_pkts"] if L and L["sent_pkts"] else None
    if W is None:
        return None
    U = W - 42.0
    s_ms = 8 * W / R * 1e3
    return dict(leg=leg, R=R, D=D, J=J, W=W, U=U, Cq=R / 8 * U / W, Craw=R / 8, Cnoeth=R / 8 * U / (W - 14),
                s=s_ms, T0=2 * (D - J) + s_ms, M2=2 * D + s_ms + 1.0, nom=2 * D + s_ms)


def score_path(row, k, ticks, diags):
    tr = leg_truth(row, k)
    if tr is None:
        return None
    hint = row["hint"]
    q = Q[hint]
    last = ticks[-1]["t"]
    late = [x for x in ticks if 10.5 <= x["t"] <= last - 2.0]
    regime = "LATE"
    if not late:
        late = [x for x in ticks if 1.5 <= x["t"] <= last - 1.0]
        regime = "EARLY"
    if len(late) < 8:
        return dict(tr=tr, regime=regime, n=len(late), unscoreable=True)
    idx = {id(x): i for i, x in enumerate(ticks)}
    r = dict(tr=tr, regime=regime, n=len(late), unscoreable=False)
    mh = [x["mhat"] / 1e3 for x in late]
    r["m1_viol"] = sum(1 for m in mh if m < tr["T0"])
    r["m2_share"] = sum(1 for m in mh if m <= tr["M2"]) / len(mh)
    r["m_med"] = med(mh)
    r["m_max"] = max(mh)
    r["m_min"] = min(mh)
    r["e_m"] = med([m / tr["T0"] - 1 for m in mh])
    r["m_top_share"] = sum(1 for m in mh if m <= 2 * (tr["D"] + tr["J"]) + tr["s"]) / len(mh)  # post hoc
    r["m_nom"] = med([m / tr["nom"] for m in mh])
    r["m_held"] = sum(1 for x in late if idx[id(x)] > 0 and ticks[idx[id(x)] - 1]["mhat"] == x["mhat"]) / len(late)
    r["qrn_late"] = late[-1]["qrn"] - late[0]["qrn"]
    r["late_span"] = late[-1]["t"] - late[0]["t"]
    r["qmin_med"] = med([x["qmin"] / 1e3 for x in late])
    # re-seeds over the whole row
    rs = []
    for i in range(1, len(ticks)):
        if ticks[i]["qrn"] > ticks[i - 1]["qrn"]:
            # the exit lands on a later tick: first tick after i with mode != R
            j = i
            while j < len(ticks) and ticks[j]["mode"] == "R":
                j += 1
            if j < len(ticks):
                rs.append((ticks[i - 1]["mhat"] / 1e3, ticks[j]["mhat"] / 1e3, ticks[j]["t"]))
    r["reseeds"] = rs
    # Q-witness ticks (Copa rtp on that path above M2)
    mq, copa_rtp, copa_bw = [], [], []
    for x in late:
        d = nearest(diags, x["t"])
        if d and k in d[3]:
            rtp = d[3][k][1] / 1e3
            copa_rtp.append(rtp)
            copa_bw.append(d[3][k][0] / (tr["R"] / (8 * tr["W"])))
            if rtp > tr["M2"]:
                mq.append(x["mhat"] / 1e3)
    r["q_ticks"] = len(mq)
    r["q_share"] = len(mq) / len(late)
    r["m2_share_q"] = (sum(1 for m in mq if m <= tr["M2"]) / len(mq)) if mq else float("nan")
    r["copa_rtp_med"] = med(copa_rtp)
    r["copa_rtp_m2"] = (sum(1 for v in copa_rtp if v <= tr["M2"]) / len(copa_rtp)) if copa_rtp else float("nan")
    r["copa_bw_med"] = med(copa_bw)
    # b-hat
    eb = [x["bhat"] / tr["Cq"] - 1 for x in late]
    r["eb"] = eb
    r["b_in"] = sum(1 for e in eb if abs(e) <= q) / len(eb)
    r["b_over"] = sum(1 for e in eb if e > q) / len(eb)
    r["b_under"] = sum(1 for e in eb if e < -q) / len(eb)
    r["b_med"] = med([e + 1 for e in eb])
    r["b_raw_med"] = med([x["bhat"] / tr["Craw"] for x in late])
    r["b_noeth_med"] = med([x["bhat"] / tr["Cnoeth"] for x in late])
    held = al = 0
    dl, thr = [], []
    for x in late:
        i = idx[id(x)]
        if i > 0 and ticks[i - 1]["bhat"] == x["bhat"]:
            held += 1
        is_al = i > 0 and x["al"][0] > ticks[i - 1]["al"][0]
        al += is_al
        # delivered over trailing 1 s
        j = i
        while j > 0 and x["t"] - ticks[j - 1]["t"] <= 1.0 + 1e-9:
            j -= 1
        dt = x["t"] - ticks[j]["t"]
        dd = (x["qab"] - ticks[j]["qab"]) / dt / tr["Cq"] if dt > 0.4 else None
        if dd is not None:
            dl.append(dd)
        d = nearest(diags, x["t"])
        atcap = d is not None and d[1] >= d[2]
        if dd is not None and atcap and is_al and dd < 1 - q:
            thr.append(x["bhat"] / tr["Cq"])
    r["b_held"] = held / len(late)
    r["al_share"] = al / len(late)
    r["d_med"] = med(dl)
    r["d_p95"] = sorted(dl)[int(0.95 * (len(dl) - 1))] if dl else float("nan")
    r["thr_n"] = len(thr)
    r["thr_b_med"] = med(thr)
    r["prod_T0"] = med([x["bhat"] * x["mhat"] / 1e6 / (tr["Cq"] * tr["T0"] / 1e3) for x in late])
    r["prod_nom"] = med([x["bhat"] * x["mhat"] / 1e6 / (tr["Cq"] * tr["nom"] / 1e3) for x in late])
    # cap at stored ticks (bind regime of the store on these rows)
    caps = [d[2] for d in (nearest(diags, x["t"]) for x in late) if d]
    atc = [1 for d in (nearest(diags, x["t"]) for x in late) if d and d[1] >= d[2]]
    r["cap_med"] = med(caps)
    r["store_atcap"] = len(atc) / len(late)
    return r


def main(root):
    rows = load_rows(root)
    # client text again for [DIAG] (load_rows keeps parsed QCC only)
    diag_by = {}
    for sess, (rel, _) in SESSIONS.items():
        for name, b in _members(os.path.join(root, rel)):
            if name.endswith("-c.log") and "diag-smoke" not in name:
                diag_by[(sess, name.rsplit("/", 1)[1][:-6])] = diag_ticks(ANSI.sub("", b.decode("utf8", "replace")))
    strata = {}
    print("# per path-row (unit of analysis). columns: stratum | row | regime n | m-hat: med min max ms, M1viol, M2share, "
          "M2share on Q ticks (Q share), e_m, held, qrn in LATE | b-hat: med b/Cq, raw b/(R/8), in/over/under share, held, AL, "
          "d med | throttled n, b/Cq on them | Copa rtp med ms (M2 share), Copa btlbw/C")
    for row in rows:
        key = f"{row['cell']}-{row['drv']['legs'] and ''}"
        name = f"{row['cellname']}@{row['hint_tag']}-{row['arm']}-s{row['seed']}-r{row['rep']}-a{row['att']}"
        diags = diag_by.get((row["session"], name), [])
        for k, ticks in sorted(row["paths"].items()):
            r = score_path(row, k, ticks, diags)
            if r is None:
                print(f"  NO-TRUTH {row['session']} {name} p{k}")
                continue
            hg = row["gates"].get("RWM_HOFF_GATE", "?")
            pool = row["gates"].get("RWM_STORE_PATH_POOL", "?")
            sk = (row["cell"], k, r["tr"]["leg"], row["hint"], f"hoff={hg}", f"pool={pool}", ("src=*" if POOLED else f"src={row['drv']['offered']}"), r["regime"])
            if REGISTERED:
                sk = sk[:6]
            strata.setdefault(sk, []).append((row, r))
            if r["unscoreable"]:
                print(f"  {sk} {row['session']} {name} p{k} {r['regime']} n={r['n']} UNSCOREABLE-PATHROW")
                continue
            print(f"  {'/'.join(map(str, sk))} | {row['session']} {name} p{k} | {r['regime']} {r['n']} | "
                  f"m {r['m_med']:.2f} {r['m_min']:.2f} {r['m_max']:.2f} M1v={r['m1_viol']} M2={r['m2_share']:.3f} "
                  f"M2q={r['m2_share_q']:.3f}({r['q_share']:.2f}) e_m={r['e_m']:.3f} held={r['m_held']:.2f} qrnL={r['qrn_late']} | "
                  f"b {r['b_med']:.3f} raw {r['b_raw_med']:.3f} in/ov/un {r['b_in']:.2f}/{r['b_over']:.2f}/{r['b_under']:.2f} "
                  f"held={r['b_held']:.2f} al={r['al_share']:.2f} d={r['d_med']:.3f} | thr {r['thr_n']} {r['thr_b_med']:.3f} | "
                  f"copa rtp {r['copa_rtp_med']:.1f} ({r['copa_rtp_m2']:.2f}) bw {r['copa_bw_med']:.1f}x | "
                  f"cap {r['cap_med']} atcap {r['store_atcap']:.2f} W {r['tr']['W']:.1f}")
    print("\n# strata (registration sections 5.1-5.3)")
    print("stratum | path-rows | m-hat verdict (M1 viol rows, M2<0.95 rows) med e_m [per-seed m med] | "
          "b-hat verdict (over rows, under rows) med b/Cq [p05/p50/p95 ticks] raw | held>=0.9 rows | C1")
    summary = []
    for sk, lst in sorted(strata.items()):
        sc = [(row, r) for row, r in lst if not r["unscoreable"]]
        q = Q[sk[3]]
        if len(sc) < 4:
            print(f"  {'/'.join(map(str, sk))} | {len(sc)} | UNSCOREABLE")
            continue
        m1 = sum(1 for _, r in sc if r["m1_viol"] > 0)
        m2 = sum(1 for _, r in sc if r["m2_share"] < 0.95)
        mv = "DISHONEST-LOW" if m1 else ("DISHONEST-HIGH" if m2 else "HONEST")
        # §5.2: a DEGENERATE-HELD path-row (HELD >= 0.90) gives no e_b reading
        sb = [(row, r) for row, r in sc if r["b_held"] < 0.90]
        ov = sum(1 for _, r in sb if r["b_over"] > 0.10)
        un = sum(1 for _, r in sb if r["b_under"] > 0.10)
        hold = len(sc) - len(sb)
        bv = []
        if ov:
            bv.append("OVER-READ")
        if un:
            bv.append("UNDER-READ")
        if not bv:
            bv = (["HONEST"] if all(r["b_in"] >= 0.90 for _, r in sb) else ["NEITHER"]) if sb else ["NO-E_B-VERDICT(all held)"]
        live = [r for _, r in sc if r["thr_n"] >= 10]
        if len(live) < 4:
            c1 = f"VACUOUS({len(live)} live)"
        else:
            m = med([r["thr_b_med"] for r in live])
            c1 = ("CIRCULAR" if m < 1 - q else "NON-CIRCULAR") + f"({len(live)} live, med {m:.3f})"
        seeds = {}
        for row, r in sc:
            seeds.setdefault(row["seed"], []).append(r["m_med"])
        allb = [e + 1 for _, r in sb for e in r["eb"]]
        print(f"  {'/'.join(map(str, sk))} | {len(sc)} | {mv} ({m1}, {m2}) e_m {med([r['e_m'] for _, r in sc]):.3f} "
              f"[{' '.join(f's{s}={med(v):.2f}' for s, v in sorted(seeds.items()))}] | {'+'.join(bv)} ({ov}, {un}) "
              f"{med([r['b_med'] for _, r in sc]):.3f} [{q3(allb)}] raw {med([r['b_raw_med'] for _, r in sc]):.3f} | {hold} | {c1}")
        summary.append((sk, mv, bv, c1, sc))
    # §5.1 registered qrn finding: a path-row whose qrn never increments over >= 20 s of LATE ticks
    allr = [r for lst in strata.values() for _, r in lst if not r["unscoreable"]]
    long_ = [r for r in allr if r["late_span"] >= 20.0]
    print(f"\n# qrn finding (§5.1): path-rows with >= 20 s of scored ticks and no ProbeRtt entry in them: "
          f"{sum(1 for r in long_ if r['qrn_late'] == 0)} of {len(long_)} ({len(allr)} scored path-rows)")
    # C2 on 70a
    print("\n# C2 (70a, c8, pool varied): per leg, arm medians of path-row median d/Cq and b/Cq")
    for k in (0, 1):
        arms = {}
        for sk, lst in strata.items():
            if sk[0] == "c8" and sk[1] == k and sk[5] in ("pool=1024", "pool=1536", "pool=2048"):
                for row, r in lst:
                    if row["session"] == "70a" and not r["unscoreable"]:
                        arms.setdefault(sk[5], []).append(r)
        if not arms:
            continue
        dm = {a: med([r["d_med"] for r in v]) for a, v in arms.items()}
        bm = {a: med([r["b_med"] for r in v]) for a, v in arms.items()}
        dspan = max(dm.values()) - min(dm.values())
        bspan = max(bm.values()) - min(bm.values())
        live = dspan >= 0.05
        order = sorted(dm, key=dm.get)
        moves = bm[order[-1]] - bm[order[0]]
        if not live:
            v = "VACUOUS -> NEEDS-MORE-ROWS(knee)"
        elif bspan < 0.025:
            v = "NON-CIRCULAR"
        elif moves >= dspan / 2:
            v = "CIRCULAR"
        else:
            v = "AMBIGUOUS"
        print(f"  leg {k}: " + "  ".join(f"{a} n={len(arms[a])} d={dm[a]:.3f} b={bm[a]:.3f}" for a in sorted(arms)) +
              f" | d span {dspan:.3f}, b span {bspan:.3f} -> {v}")
    # post hoc (not registered): m-hat against the zero-queue top 2(D+J)+s, and Copa's inputs on the same ticks
    print("\n# POST HOC (outside the registered set): per stratum, m-hat max over path-rows and the path-rows with every"
          " tick <= 2(D+J)+s; m-hat median / (2D+s); Copa rtp median ms and Copa btlbw / link (datagrams) on the same ticks")
    for sk, lst in sorted(strata.items()):
        sc = [r for _, r in lst if not r["unscoreable"]]
        if not sc:
            continue
        tr = sc[0]["tr"]
        crtp = med([r["copa_rtp_med"] for r in sc])
        print(f"  {'/'.join(map(str, sk))}: m max {max(r['m_max'] for r in sc):.2f} ms (2D+s+1 {tr['M2']:.2f}, 2(D+J)+s "
              f"{2 * (tr['D'] + tr['J']) + tr['s']:.2f}); rows all <= top {sum(1 for r in sc if r['m_top_share'] == 1.0)}/{len(sc)}; "
              f"m/(2D+s) {med([r['m_nom'] for r in sc]):.3f}; Copa rtp {crtp:.1f} ms (= {crtp / tr['nom']:.1f} x 2D+s), "
              f"Copa btlbw {med([r['copa_bw_med'] for r in sc]):.1f} x link")
    # re-seeds
    print("\n# m-hat re-seeds (ProbeRtt exits): per stratum, after/before ratio p05/p50/p95, share of re-seeds holding M2")
    for sk, lst in sorted(strata.items()):
        ratios, ok, n = [], 0, 0
        for row, r in lst:
            if r["unscoreable"]:
                continue
            for b, a, t in r["reseeds"]:
                n += 1
                ratios.append(a / b if b else float("nan"))
                ok += a <= r["tr"]["M2"]
        if n:
            print(f"  {'/'.join(map(str, sk))}: {n} re-seeds, after/before {q3(ratios)}, M2 held {ok}/{n}")
    # m-hat against quinn's rtt.min() on the same rows (for the rate-free law's map row)
    print("\n# m-hat vs quinn rtt.min() (qmin) on the same ticks: per stratum, median of path-row (m-hat med - qmin med) ms")
    for sk, lst in sorted(strata.items()):
        v = [r["m_med"] - r["qmin_med"] for _, r in lst if not r["unscoreable"]]
        if v:
            print(f"  {'/'.join(map(str, sk))}: {med(v):.3f} (min {min(v):.3f}, max {max(v):.3f})")
    # product
    print("\n# product b*m over Cq*T0 and over Cq*(2D+s): per stratum, median over path-rows")
    for sk, lst in sorted(strata.items()):
        sc = [r for _, r in lst if not r["unscoreable"]]
        if sc:
            print(f"  {'/'.join(map(str, sk))}: {med([r['prod_T0'] for r in sc]):.3f} / {med([r['prod_nom'] for r in sc]):.3f}"
                  f"  (store at cap {med([r['store_atcap'] for r in sc]):.2f}, cap med {med([r['cap_med'] for r in sc])},"
                  f" b held {med([r['b_held'] for r in sc]):.2f}, AL {med([r['al_share'] for r in sc]):.2f},"
                  f" d/Cq {med([r['d_med'] for r in sc]):.3f}, Eth-free b/C {med([r['b_noeth_med'] for r in sc]):.3f})")


if __name__ == "__main__":
    main(sys.argv[1])
