"""Slow-leg test of the c8 below-floor count, and the [SHEDH] bind table.

Usage: python -I slowleg.py <diag-ld dir> [<diag-ld dir> ...]
Reads <row>-c.log (sender), <row>-s.log (receiver), <row>-drv.out (TRUTH).
Read-only, stdlib only. See slowleg-measure.md for what each column means.
"""
import sys, re, glob, os, statistics as st
from bisect import bisect_left


def gi(p, s, d=None):
    m = re.search(p, s) if s else None
    return int(m.group(1)) if m else d


def gf(p, s, d=None):
    m = re.search(p, s) if s else None
    return float(m.group(1)) if m else d


def paths(pat, s):
    return {int(k): v for k, v in re.findall(pat, s)}


def eta_paths(l):
    # [ETA] site=receiver ... p<i>:n=<stamped> bind=<zero frac>
    out = {}
    for pid, n, b in re.findall(r"p(\d+):n=(\d+) bind=([\d.]+|-)", l):
        n = int(n)
        b = 0.0 if b == "-" else float(b)
        tot = n / (1 - b) if b < 1 else 0
        out[int(pid)] = (n, tot)
    return out


def recv_ticks(sl):
    """Snapshot the receiver's cumulative gauges at every [RFA] line."""
    bf = 0; fst = {}; dup = {}; eta = {}; snaps = []
    for l in sl:
        if l.startswith("[RDIAG]"):
            bf = gi(r"below_floor=(\d+)", l, bf)
        elif l.startswith("[C8CONV-R]"):
            fst = {int(k): int(v) for k, v in re.findall(r"p(\d+):fst=(\d+)", l)}
            dup = {int(k): int(v) for k, v in re.findall(r"p(\d+):fst=\d+ dup=(\d+)", l)}
        elif l.startswith("[ETA] site=receiver"):
            eta = eta_paths(l)
        elif l.startswith("[RFA]"):
            g = {k: gi(k + r"=(\d+)", l) for k in ("fill_coded", "dup_src", "preempt_src", "src_n", "rep_n")}
            snaps.append(dict(bf=bf, fst=dict(fst), dup=dict(dup), eta=dict(eta), **g))
    return snaps


def bf_split(s):
    # bf_src = src_n - (first resolutions by source) - dup_src - preempt_src,
    # first resolutions by source = sum(fst) - fill_coded (fst counts every
    # first resolution, coded fills included, credited to the arrival path).
    res_src = sum(s["fst"].values()) - s["fill_coded"]
    bsrc = s["src_n"] - res_src - s["dup_src"] - s["preempt_src"]
    return bsrc, s["bf"] - bsrc


def sender_series(cl):
    """Per [DIAG] tick: t, per-path rtt (ms), hand, retx-on, sp; [SPAN] (t, ack, we)."""
    diag = []; span = []; last_t = 0.0; last_sp = {}
    for l in cl:
        if l.startswith("[DIAG] t="):
            last_t = gf(r"t=([\d.]+)s", l)
            rtt = {int(k): int(v) for k, v in re.findall(r"p(\d+):infl=.*?rtt=(\d+)/", l)}
            hand = {int(k): int(v) for k, v in re.findall(r"dgq(\d+)\[hand=(\d+)", l)}
            fo = re.search(r"fp/on((?: p\d+:\d+/\d+)*)", l)
            on = {int(k): int(v) for k, v in re.findall(r"p(\d+):\d+/(\d+)", fo.group(1))} if fo else {}
            cod, = (int(x) for x in re.search(r"cum=\d+/(\d+)/", l).groups())
            pslot = gi(r" pslot=(\d+)", l, 0)
            diag.append(dict(t=last_t, rtt=rtt, hand=hand, on=on, sp=dict(last_sp), cod=cod, pslot=pslot))
        elif l.startswith("[C8CONV-S]") and diag:
            last_sp = {int(k): int(v) for k, v in re.findall(r"p(\d+):sp=(\d+)", l)}
            diag[-1]["sp"] = dict(last_sp)
        elif l.startswith("[SPAN] t="):
            ack = gi(r"ack=(\d+)", l); we = gi(r"win=\[\d+,(\d+)\]", l)
            span.append((last_t, ack, we))
    return diag, span


def interp(ts, vs, t):
    i = bisect_left(ts, t)
    if i <= 0: return vs[0]
    if i >= len(ts): return None  # past the end: unknown
    t0, t1 = ts[i - 1], ts[i]
    return vs[i - 1] + (vs[i] - vs[i - 1]) * (t - t0) / max(1e-9, t1 - t0)


def lag_model(diag, span, horizon, loss, end_is_ack=False):
    """Predict, per sender tick, whether a proactive repair placed on path p
    (span end = newest seq) lands below the floor: ack(t + rtt_p) >= we(t) + horizon.
    end_is_ack: the same test for a copy of the oldest unacked seq (B0/S1 taper).
    Returns predicted below-floor coded arrivals per path and the tick count."""
    if len(span) < 3: return {}, {}
    ts = [s[0] for s in span]; acks = [s[1] for s in span]; wes = [s[2] for s in span]
    pred = {}; sent = {}
    for a, b in zip(diag, diag[1:]):
        for p in b["hand"]:
            dc = (b["hand"][p] - a["hand"].get(p, 0)) - (b["sp"].get(p, 0) - a["sp"].get(p, 0)) - (b["on"].get(p, 0) - a["on"].get(p, 0))
            if dc <= 0 or p not in b["rtt"]: continue
            t = 0.5 * (a["t"] + b["t"])
            we = interp(ts, acks if end_is_ack else wes, t)
            ack_arr = interp(ts, acks, t + b["rtt"][p] / 1000.0)
            sent[p] = sent.get(p, 0) + dc
            if we is None or ack_arr is None: continue
            if ack_arr >= we + horizon:
                pred[p] = pred.get(p, 0) + dc * (1 - loss.get(p, 0))
    return pred, sent


def row(base):
    cl = open(base + "-c.log", errors="replace").read().splitlines()
    sl = open(base + "-s.log", errors="replace").read().splitlines()
    dv = open(base + "-drv.out", errors="replace").read() if os.path.exists(base + "-drv.out") else ""
    name = os.path.basename(base)
    m = re.match(r"(c\d)-100@def-([A-Z0-9]+)-s(\d+)-r(\d+)", name)
    cell, seat, seed, rep = m.groups()
    r = dict(name=name, cell=cell, seat=seat, seed=seed, rep=rep)
    # [SHEDH]: the receiver process's last line (counters are process-global).
    sh = [l for l in sl if l.startswith("[SHEDH]")]
    if sh:
        l = sh[-1]
        r["shedh"] = dict(evals=gi(r"evals=(\d+)", l), dial=gf(r"dial_frac=([\d.]+)", l), floor=gf(r"floor_frac=([\d.]+)", l),
                          cap=gf(r"cap_frac=([\d.]+)", l), interior=gf(r"interior_frac=([\d.]+)", l), mean_us=gi(r"mean_us=(\d+)", l))
    q = [l for l in sl if l.startswith("[QCLK] site=receiver")]
    r["recv_srtt_us"] = gf(r"srtt_us_mean=([\d.]+)", q[-1]) if q else None
    loss = {int(k): float(v) for k, v in re.findall(r"\[TRUTH\] leg=(\d+) .*? loss=([\d.]+)", dv)}
    r["loss"] = loss
    dg = [l for l in cl if l.startswith("[DIAG] t=")][-1]
    N, cod, _ = map(int, re.search(r"cum=(\d+)/(\d+)/(\d+)", dg).groups())
    r.update(N=N, cod=cod, pslot=gi(r" pslot=(\d+)", dg, 0))
    fo = re.search(r"fp/on((?: p\d+:\d+/\d+)+)", dg)
    on = {int(k): int(v) for k, v in re.findall(r"p(\d+):\d+/(\d+)", fo.group(1))} if fo else {}
    snaps = recv_ticks(sl)
    fin = max(snaps, key=lambda s: s["src_n"])
    bsrc, bcod = bf_split(fin)
    bf_max = max(gi(r"below_floor=(\d+)", l) for l in sl if l.startswith("[RDIAG]"))
    # End of run: N is the sender's exact source count (the last [C8CONV-R]
    # can precede the final [RFA]), as in bfsrc.py.
    bsrc = fin["src_n"] - (N - fin["fill_coded"]) - fin["dup_src"] - fin["preempt_src"]
    bcod = bf_max - bsrc
    succ = [l for l in sl if l.startswith("[SUCC]")]
    rtx_n = gi(r"rtx_n=(\d+)", succ[-1], 0) if succ else 0
    eta = fin["eta"] or eta_paths([l for l in sl if l.startswith("[ETA] site=receiver")][-1])
    stamped = {p: v[0] for p, v in eta.items()}
    tot = {p: v[1] for p, v in eta.items()}
    R = fin["src_n"] - sum(stamped.values())          # copy (retx) arrivals, exact
    # Copies are retransmits (fp/on) on S2; on B0/S1 taper copies too, so
    # there the weight is every non-first send on the path (hand - sp; the
    # ~2 k coded symbols of those arms are inside this error).
    taper = gi(r" taper=(\d+)", dg, 0)
    hand = {int(k): int(v) for k, v in re.findall(r"dgq(\d+)\[hand=(\d+)", dg)}
    c8s = [l for l in cl if l.startswith("[C8CONV-S]")]
    sp = {int(k): int(v) for k, v in re.findall(r"p(\d+):sp=(\d+)", c8s[-1])} if c8s else {}
    if taper:
        w = {p: (hand.get(p, 0) - sp.get(p, 0)) * (1 - loss.get(p, 0)) for p in tot}
    else:
        w = {p: on.get(p, 0) * (1 - loss.get(p, 0)) for p in tot}
    Rp = {p: R * w[p] / max(1e-9, sum(w.values())) for p in tot}  # split by sent x (1 - leg loss)
    cod_arr = {p: tot[p] - stamped[p] - Rp[p] for p in tot}
    nonres = fin["dup_src"] + fin["preempt_src"] + bsrc
    fc_nonres_min = sum(stamped.values()) - (N - fin["fill_coded"] - rtx_n)
    r.update(bf=bf_max, bf_src=bsrc, bf_cod=bcod, fill=fin["fill_coded"], dup=fin["dup_src"], pre=fin["preempt_src"],
             src_n=fin["src_n"], rep_n=fin["rep_n"], rtx_n=rtx_n, R=R, Rp=Rp, stamped=stamped, tot=tot, cod_arr=cod_arr,
             nonres=nonres, fc_nonres_min=fc_nonres_min, retx_nonres_max=R - rtx_n, c8dup=fin["dup"])
    # Timeline: windows of 5 [RFA] ticks; per window the coded below-floor
    # increment against each path's unstamped (coded + copy) arrival increment.
    win = []
    for a, b in zip(snaps[::5], snaps[5::5]):
        if not a["eta"] or not b["eta"]: continue
        da = {p: (b["eta"][p][1] - b["eta"][p][0]) - (a["eta"].get(p, (0, 0))[1] - a["eta"].get(p, (0, 0))[0]) for p in b["eta"]}
        win.append((bf_split(b)[1] - bf_split(a)[1], da))
    r["win"] = win
    wcap = gi(r"wcap=(\d+)", [l for l in sl if l.startswith("[RDIAG]")][-1], 200)
    diag, span = sender_series(cl)
    r["pred"], r["sent"] = lag_model(diag, span, 2 * wcap + 1, loss)
    r["pred_copy"], _ = lag_model(diag, span, 2 * wcap + 1, loss, end_is_ack=True)
    r["taper"] = taper
    return r


def main():
    rows = []
    for d in sys.argv[1:]:
        stage = os.path.basename(os.path.dirname(os.path.abspath(d)))
        for f in sorted(glob.glob(os.path.join(d, "*-s.log"))):
            r = row(f[:-6]); r["stage"] = stage; rows.append(r)
    print("## [SHEDH] receiver-hold bind, per row (last line of the receiver process)")
    print("stage cell seat row evals dial_frac floor_frac cap_frac interior_frac mean_us recv_srtt_us")
    for r in rows:
        s = r.get("shedh")
        if s:
            print(f"{r['stage']} {r['cell']} {r['seat']} s{r['seed']}r{r['rep']} {s['evals']} {s['dial']:.4f} {s['floor']:.4f} {s['cap']:.4f} {s['interior']:.4f} {s['mean_us']} {r['recv_srtt_us']}")
    print("\n## per-path ledger, c8 rows (p0 = c2 leg, p1 = c3 leg)")
    print("seat row bf bf_src bf_cod cod pslot | stamped p0/p1 | copy arr R p0/p1 | coded arr p0/p1 | bf_cod/cod_arr1 | lower bound on p1 (bf_cod - cod_arr0) | FIFO bound bf_cod - (cod-pslot) | pred lag-model p0/p1")
    for r in rows:
        if r["cell"] != "c8": continue
        ca = r["cod_arr"]; pr = r["pred"]
        print(f"{r['seat']} s{r['seed']}r{r['rep']} {r['bf']} {r['bf_src']} {r['bf_cod']} {r['cod']} {r['pslot']} | {r['stamped'].get(0)}/{r['stamped'].get(1)} | {r['Rp'].get(0,0):.0f}/{r['Rp'].get(1,0):.0f}"
              f" | {ca.get(0,0):.0f}/{ca.get(1,0):.0f} | {r['bf_cod']/max(1,ca.get(1,1)):.3f} | {r['bf_cod']-ca.get(0,0):.0f} | {r['bf_cod']-(r['cod']-r['pslot'])}"
              f" | {pr.get(0,0):.0f}/{pr.get(1,0):.0f} | copy-model {r['pred_copy'].get(0,0):.0f}/{r['pred_copy'].get(1,0):.0f}")
    print("\n## source remainder, c8 rows: non-resolving source arrivals = dup + preempt + bf_src")
    print("seat row nonres dup pre bf_src | copies R rtx_n(lb) -> copy nonres <= R-rtx_n | first-copy nonres >= | c8dup p0/p1")
    for r in rows:
        if r["cell"] != "c8": continue
        print(f"{r['seat']} s{r['seed']}r{r['rep']} {r['nonres']} {r['dup']} {r['pre']} {r['bf_src']} | {r['R']} {r['rtx_n']} -> {r['retx_nonres_max']} | {r['fc_nonres_min']} | {r['c8dup'].get(0)}/{r['c8dup'].get(1)}")
    print("\n## timeline windows (5 [RFA] ticks), c8 rows: d bf_cod vs d unstamped arrivals per path")
    print("seat row windows | n(d bf_cod > d unst1 + 200) | n(d bf_cod > d unst0 + 200) | max d bf_cod/d unst1 | max d bf_cod/d unst0")
    for r in rows:
        if r["cell"] != "c8": continue
        W = [(db, da) for db, da in r["win"] if 1 in da and 0 in da]
        o1 = sum(1 for db, da in W if db > da[1] + 200); o0 = sum(1 for db, da in W if db > da[0] + 200)
        m1 = max((db / da[1] for db, da in W if da[1] > 500), default=0); m0 = max((db / da[0] for db, da in W if da[0] > 500), default=0)
        # 1500: the worst window overshoot of d bf_cod past BOTH paths' unstamped
        # arrivals (s7r5), i.e. the tick-alignment noise of the per-window identity.
        lb1 = sum(max(0, db - da[0] - 1500) for db, da in W)
        r["lb1"] = lb1
        print(f"{r['seat']} s{r['seed']}r{r['rep']} {len(W)} | {o1} | {o0} | {m1:.2f} | {m0:.2f} | sum max(0, d bf_cod - d unst0 - 1500) = {lb1:.0f}")
        for db, da in W:
            if db > da[1] + 200:
                print(f"    window over p1: d bf_cod={db} d unst0={da[0]:.0f} d unst1={da[1]:.0f}")
    S2 = [r for r in rows if r["cell"] == "c8" and r["seat"] == "S2"]
    if len(S2) > 2:
        xs = [r["pred"].get(1, 0) for r in S2]; ys = [r["bf_cod"] for r in S2]
        print(f"\nS2 c8: Pearson r(lag-model p1 prediction, measured bf_cod) = {st.correlation(xs, ys):.3f}; "
              f"sum pred / sum measured = {sum(xs) / sum(ys):.3f}; window lower bound on p1 "
              f"(sum max(0, d bf_cod - d unst0 - 1500)) median = {st.median(r['lb1'] for r in S2):.0f}")
    print("\n## medians by stage/cell/seat")
    keys = sorted({(r["stage"], r["cell"], r["seat"]) for r in rows})
    for k in keys:
        R = [r for r in rows if (r["stage"], r["cell"], r["seat"]) == k]
        md = lambda f: st.median(f(r) for r in R)
        line = f"{k[0]} {k[1]} {k[2]} n={len(R)} bf={md(lambda r: r['bf']):.0f} bf_src={md(lambda r: r['bf_src']):.0f} bf_cod={md(lambda r: r['bf_cod']):.0f}"
        if k[1] == "c8":
            line += (f" cod_arr p0/p1={md(lambda r: r['cod_arr'].get(0,0)):.0f}/{md(lambda r: r['cod_arr'].get(1,0)):.0f}"
                     f" bf_cod/cod_arr1={md(lambda r: r['bf_cod']/max(1,r['cod_arr'].get(1,1))):.3f}"
                     f" pred p0/p1={md(lambda r: r['pred'].get(0,0)):.0f}/{md(lambda r: r['pred'].get(1,0)):.0f}"
                     f" pred_copy p0/p1={md(lambda r: r['pred_copy'].get(0,0)):.0f}/{md(lambda r: r['pred_copy'].get(1,0)):.0f}"
                     f" fc_nonres>={md(lambda r: r['fc_nonres_min']):.0f} copy_nonres<={md(lambda r: r['retx_nonres_max']):.0f}")
        sh = [r["shedh"] for r in R if r.get("shedh")]
        if sh:
            line += (f" | SHEDH floor={min(s['floor'] for s in sh):.4f}-{max(s['floor'] for s in sh):.4f} cap={max(s['cap'] for s in sh):.4f}"
                     f" interior={min(s['interior'] for s in sh):.4f}-{max(s['interior'] for s in sh):.4f} dial={max(s['dial'] for s in sh):.4f}"
                     f" mean_us={sorted({s['mean_us'] for s in sh})}")
        print(line)


if __name__ == "__main__":
    main()
