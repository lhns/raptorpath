"""Per cell, arm and leg: the MAX_CWND bind fraction over rows (host, post hoc). Reads scan.py's rows.tsv.

  python -I aggregate.py rows.tsv > bind.out

Seat class per row (quinn-vm-overread.md §1's rule for main arms):
  main      arm_env '' on the BASE binary dd0655d1 (main 3906ac6f; bin-BASE, vmb1 bin-S2), or 70a's P2048
            (70a's one binary, arm_env '')
  identity  arm_env '' on the CAND binary cae42aff (Z, Zon, 69a g2 CAND): main's machine, the candidate's build
  other     any arm_env, or a binary that is neither (bbr_rs, the gate, BASE-P knobs, vmb1 S1)
Per group (stage, cell, hint, arm) and leg, per window (ALL t >= 2 s; LATE t >= 15 s, c1 t >= 5 s):
  rows, median and [min, max] over rows of the row's bind share, the median row fbind (share of bind ticks
  on which round(0.85*bdp) >= 10000), the median row btlbw / link and bdp, min_rtt (Copa), wire (quinn srtt),
  and on bind ticks placement's queue term (I/W)*s in ms (qt_ms) and its share of E_i (qshare).
  Medians skip rows where a quantity is undefined (no bind tick: fbind, qt_ms, qshare print '-').
Link rate in symbols/s = netem rate / (8 * 1200 B): c2 and c8 leg 0 100 Mbit (10 417), c8 leg 1 20 Mbit
(2 083), c1s and c1d legs 1 Gbit (104 167) (QDISC lines of the rows' -drv.out).
The last block pools rows by seat class, cell and leg (ALL and LATE).
"""
import statistics
import sys
from collections import defaultdict

LINK = {("c2", 0): 10417, ("c8", 0): 10417, ("c8", 1): 2083, ("c1s", 0): 104167, ("c1d", 0): 104167, ("c1d", 1): 104167}


def seat(r):
    env, sha, cont, arm = r["arm_env"], r["sha"], r["container"], r["arm"]
    if env != "''":
        return "other"
    if sha.startswith("dd0655d1") or (cont.startswith("s70/") and arm == "P2048"):
        return "main"
    if sha.startswith("cae42aff"):
        return "identity"
    return "other"


def fnum(x):
    try:
        return float(x)
    except ValueError:
        return None


def fmt(v, f="%.2f"):
    return "-" if v is None else f % v


def summarize(rs, cellbase, leg):
    b = [fnum(r["bind"]) for r in rs if fnum(r["bind"]) is not None]
    if not b:
        return None
    fb = [fnum(r["fbind"]) for r in rs if fnum(r["fbind"]) is not None and fnum(r["fbind"]) == fnum(r["fbind"])]
    bw = [fnum(r["med_btlbw"]) for r in rs if fnum(r["med_btlbw"])]
    bdp = [fnum(r["med_bdp"]) for r in rs if fnum(r["med_bdp"])]
    rtp = [fnum(r["med_rtp_us"]) for r in rs if fnum(r["med_rtp_us"])]
    wpl = [fnum(r["med_wpl_us"]) for r in rs if fnum(r["med_wpl_us"])]
    qt = [fnum(r["qt_bind_ms"]) for r in rs if fnum(r["qt_bind_ms"]) is not None and fnum(r["qt_bind_ms"]) == fnum(r["qt_bind_ms"])]
    qs = [fnum(r["qshare_bind"]) for r in rs if fnum(r["qshare_bind"]) is not None and fnum(r["qshare_bind"]) == fnum(r["qshare_bind"])]
    link = LINK.get((cellbase, leg))
    return dict(n=len(b), med=statistics.median(b), lo=min(b), hi=max(b),
                fb=statistics.median(fb) if fb else None,
                x=(statistics.median(bw) / link) if (bw and link) else None,
                bdp=statistics.median(bdp) if bdp else None,
                rtp=statistics.median(rtp) / 1000 if rtp else None,
                wpl=statistics.median(wpl) / 1000 if wpl else None,
                qt=statistics.median(qt) if qt else None, qs=statistics.median(qs) if qs else None,
                over=sum(1 for v in b if v >= 0.5))


def main():
    lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
    hdr = lines[0].split("\t")
    rows = [dict(zip(hdr, l.split("\t"))) for l in lines[1:]]
    groups = defaultdict(list)
    pooled = defaultdict(list)
    for r in rows:
        stage = r["container"].replace("/diag-ld.tgz", "").replace(".tgz", "")
        cb = r["cell"].split("-")[0]
        s = seat(r)
        groups[(s, stage, r["cell"], r["hint"], r["arm"], r["win"], int(r["leg"]))].append(r)
        pooled[(s, cb, r["hint"], r["win"], int(r["leg"]))].append(r)
    cols = "seat      stage            cell      hint      arm     win  leg rows  bind_med [min, max]   rows>=0.5  fbind  btlbw/link  bdp     min_rtt_ms  wire_ms  qt_ms  qshare"
    print("MAX_CWND bind share per group (row = one client log; bind = share of [DIAG] ticks with scw = 10000)")
    print(cols)
    order = {"main": 0, "identity": 1, "other": 2}
    for k in sorted(groups, key=lambda k: (order[k[0]], k[1], k[2], k[3], k[4], k[5], k[6])):
        s, stage, cell, hint, arm, win, leg = k
        m = summarize(groups[k], cell.split("-")[0], leg)
        if m is None:
            continue
        print("%-9s %-16s %-9s %-9s %-7s %-4s %3d %4d  %.2f [%.2f, %.2f]   %2d/%-2d     %5s  %6s      %6s  %6s      %5s  %5s  %5s" % (
            s, stage, cell, hint, arm, win, leg, m["n"], m["med"], m["lo"], m["hi"], m["over"], m["n"], fmt(m["fb"]),
            fmt(m["x"], "%.1f"), fmt(m["bdp"], "%.0f"), fmt(m["rtp"], "%.1f"), fmt(m["wpl"], "%.0f"), fmt(m["qt"], "%.1f"),
            fmt(m["qs"])))
    print()
    print("Pooled by seat class, cell, hint and leg")
    print("seat      cell  hint      win  leg rows  bind_med [min, max]   rows>=0.5  fbind  btlbw/link  bdp     min_rtt_ms  wire_ms  qt_ms  qshare")
    for k in sorted(pooled, key=lambda k: (order[k[0]], k[1], k[2], k[3], k[4])):
        s, cb, hint, win, leg = k
        m = summarize(pooled[k], cb, leg)
        if m is None:
            continue
        print("%-9s %-5s %-9s %-4s %3d %4d  %.2f [%.2f, %.2f]   %3d/%-3d   %5s  %6s      %6s  %6s      %5s  %5s  %5s" % (
            s, cb, hint, win, leg, m["n"], m["med"], m["lo"], m["hi"], m["over"], m["n"], fmt(m["fb"]),
            fmt(m["x"], "%.1f"), fmt(m["bdp"], "%.0f"), fmt(m["rtp"], "%.1f"), fmt(m["wpl"], "%.0f"), fmt(m["qt"], "%.1f"),
            fmt(m["qs"])))
    print()
    print("Entries into the clamp and the readers' witnesses, pooled (ALL window)")
    print("entries = ticks at MAX after a tick below it; floor = 0.85*bdp >= MAX there; bdp = bdp >= MAX there;")
    print("sat = bind ticks with infl >= scw (K04 'saturated'); witness = distinct per-row gate/feed echoes")
    print("seat      cell  hint      leg rows entries floor bdp>=MAX  sat  witness")
    for k in sorted(pooled, key=lambda k: (order[k[0]], k[1], k[2], k[3], k[4])):
        s, cb, hint, win, leg = k
        if win != "ALL":
            continue
        rs = pooled[k]
        num = lambda c: sum(int(r[c]) for r in rs if r[c] not in ("-", ""))
        wit = sorted({r["witness"] for r in rs})
        print("%-9s %-5s %-9s %3d %4d %7d %5d %8d %4d  %s" % (s, cb, hint, leg, len(rs), num("n_entries"), num("entries_floor"),
                                                             num("entries_bdp_ge_max"), num("sat_bind"), " | ".join(wit)))
    print()
    print("Leg 0, LATE, per row: Copa min_rtt / quinn wire srtt, and min_rtt - wire srtt (ms); median [min, max] over rows")
    print("bbr_rs alone = arm_env with RWM_QUIC_CC=bbr_rs and no RWM_HOFF_GATE")
    print("family         cell  hint   rows  min_rtt/wire        min_rtt - wire (ms)     min_rtt (ms)          wire (ms)")
    fam = lambda r: ("main" if seat(r) == "main" else
                     "bbr_rs alone" if ("RWM_QUIC_CC=bbr_rs" in r["arm_env"] and "HOFF_GATE" not in r["arm_env"]) else None)
    sel = defaultdict(list)
    for r in rows:
        f = fam(r)
        if f and r["win"] == "LATE" and r["leg"] == "0" and fnum(r["med_rtp_us"]) and fnum(r["med_wpl_us"]):
            sel[(f, r["cell"].split("-")[0], r["hint"])].append(r)
    q = lambda xs: "%.2f [%.2f, %.2f]" % (statistics.median(xs), min(xs), max(xs))
    for k in sorted(sel):
        rs = sel[k]
        rt = [fnum(r["med_rtp_us"]) / 1000 for r in rs]
        wi = [fnum(r["med_wpl_us"]) / 1000 for r in rs]
        print("%-14s %-5s %-6s %4d  %-18s  %-22s  %-20s  %s" % (*k, len(rs), q([a / b for a, b in zip(rt, wi)]),
                                                              q([a - b for a, b in zip(rt, wi)]), q(rt), q(wi)))
    print()
    print("Counterfactual anchor floor 0.85*bdp against MAX_CWND = 10000, main rows, LATE (c1 and short rows: ALL)")
    print("bdp = btlbw * min_rtt (medians). Honest btlbw = the link rate; honest min_rtt = the nominal netem 2D")
    print("(c1 2 ms, c2 and c8 leg 0 10 ms, c8 leg 1 40 ms). [inferred: nominal inputs, not a measured honest anchor]")
    print("cell  hint      leg  0.85*bdp(as read)  0.85*link*min_rtt  0.85*btlbw*2D  0.85*link*2D")
    base = {("c1s", 0): 0.002, ("c1d", 0): 0.002, ("c1d", 1): 0.002, ("c2", 0): 0.010, ("c8", 0): 0.010, ("c8", 1): 0.040}
    for k in sorted(pooled, key=lambda k: (k[1], k[2], k[4], k[3])):
        s, cb, hint, win, leg = k
        if s != "main":
            continue
        if win != "ALL":
            continue
        has = lambda rr: [r for r in rr if r["n"] not in ("0", "-")]
        late = has(pooled.get(("main", cb, hint, "LATE", leg), []))
        use = len(late) * 2 >= len(has(pooled[k]))
        rs = late if use else has(pooled[k])
        bw = statistics.median([fnum(r["med_btlbw"]) for r in rs if fnum(r["med_btlbw"])])
        rtp = statistics.median([fnum(r["med_rtp_us"]) for r in rs if fnum(r["med_rtp_us"])]) / 1e6
        link, d = LINK[(cb, leg)], base[(cb, leg)]
        print("%-5s %-9s %3d  %17.0f  %17.0f  %13.0f  %12.0f   (%s)" % (cb, hint, leg, 0.85 * bw * rtp, 0.85 * link * rtp,
                                                                      0.85 * bw * d, 0.85 * link * d, "LATE" if use else "ALL"))


if __name__ == "__main__":
    main()
