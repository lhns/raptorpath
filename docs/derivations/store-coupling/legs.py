"""Per-leg decomposition of the two-path static store maps (host, post hoc).

Usage: python -I legs.py <extracted-root> > legs.out
<extracted-root> holds, unpacked from the stored tarballs:
  s56/   <- docs/l1-raw/s56/rep56-diag-ld.tgz        s60a/  <- docs/l1-raw/s60/rep60a-diag-ld.tgz
  s54/   <- docs/l1-raw/s54/rep54b-diag-ld.tgz       s57b/  <- docs/l1-raw/s57/rep57b-diag-ld.tgz
  s61a/ s61b/ s61c/ <- docs/l1-raw/s61/rep61{a,b,c}-diag-ld.tgz

Per row, sender log, LATE window (t >= 15 s; c1 cells t >= 5 s), every [DIAG] tick, per leg i:
  lam_i  first-source placements /s ([C8CONV-S] sp= deltas, as maps.py)
  s_i    echo SRTT (rtt=, ms), w_i the scheduler's wire RTT (wpl_us), eps_i = pl= (loss_rate(), what placement reads)
  I_i    in flight (infl=)
Readouts per arm (median over rows of the per-row LATE median / mean):
  (1) Little per leg: O_i = lam_i * s_i; residual W - sum O_i (holes, batching, ack lag).
  (2) the leg-1 placement share, measured (lam_1 / sum lam) against the share placement's own law predicts
      from the logged inputs (place.rs place_costs, Bulk w_bw = 1, T = 0.15, the queue term (I/W)s dropped:
      the per-path window W_i is not logged in this era, store-coupling.md §2):
         cost_i = (1/2 + eps_i) * w_i / min_j s_j + w_bw * eps_i / (1 - eps_i)
         P(1)   = exp(-cost_1/T) / sum_j exp(-cost_j/T)              (mean over LATE ticks)
  (3) the forward-arrival gap the arrival-equalisation reading (store-law.md R3.3) uses:
         g_fwd = (w_1 - w_1,0/2) - (w_0 - w_0,0/2)   with w_i,0 the leg's floor-arm wire RTT (return half
         unloaded, symmetric shaping, R4.5); the arrival-equalised point has g_fwd = 0.
"""
import sys, os, re, glob, math, statistics as st

ROOT = sys.argv[1]
SETS = [("s56", "s56/run/rep56/diag-ld"), ("s60a", "s60a/diag-ld"), ("s54b", "s54/diag-ld"), ("s57b", "s57b/rep57b/diag-ld"),
        ("s61a", "s61a/diag-ld"), ("s61b", "s61b/diag-ld"), ("s61c", "s61c/diag-ld")]
CELLS = ("c8", "c1d", "c2", "c3")      # c1s is receiver-bound and out of this round
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+)")
LEG = re.compile(r"p(\d):infl=(\d+)/.*?pl=([\d.]+) .*?rtt=(\d+)/wrtt=(\d+)/rtp(\d+)ms.*?wpl_us=(\d+|-)")
CONV = re.compile(r"(p\d):sp=(\d+)")
T, WBW = 0.15, 1.0
W0 = {"c8-100": (13.0, 43.0), "c1d-400": (2.0, 2.0)}   # floor-arm wire RTT medians (maps.out G32 / P192)


def row(path):
    cell = os.path.basename(path).split("@")[0]
    late = 5.0 if cell.startswith("c1") else 15.0
    t = None
    conv, ticks = [], []
    for line in open(path, errors="replace"):
        m = DIAG.search(line)
        if m:
            t = float(m.group(1))
            if t >= late:
                legs = {}
                for i, infl, pl, r, w, rp, wpl in LEG.findall(line):
                    legs[int(i)] = dict(I=int(infl), eps=float(pl), s=float(r), wr=float(w),
                                        w=(float(wpl) / 1e3 if wpl != "-" else float(w)))
                if legs:
                    ticks.append((int(m.group(2)), legs))
            continue
        if "[C8CONV-S]" in line and t is not None and t >= late:
            conv.append((t, {p: int(v) for p, v in CONV.findall(line)}))
    if len(conv) < 8 or len(ticks) < 8:
        return None
    tot = [sum(c.values()) for _, c in conv]
    end = max(i for i in range(len(tot)) if tot[i] > tot[0]) if tot[-1] > tot[0] else 0
    end = max(1, end - 2)
    (t0, c0), (t1, c1) = conv[0], conv[end]
    if t1 - t0 < 2.0:
        return None
    npath = len(ticks[0][1])
    lam = [(c1.get(f"p{i}", 0) - c0.get(f"p{i}", 0)) / (t1 - t0) for i in range(npath)]
    drv = path[:-len("-c.log")] + "-drv.out"
    gp = None
    if os.path.exists(drv):
        m = re.search(r'"mean_mbps":([\d.]+)', open(drv, errors="replace").read())
        gp = float(m.group(1)) if m else None
    pred = []
    for _, L in ticks:
        if npath < 2 or len(L) < 2:
            continue
        ref = max(min(L[0]["s"], L[1]["s"]), 1.0)
        c = [(0.5 + L[i]["eps"]) * L[i]["w"] / ref + WBW * L[i]["eps"] / max(1e-9, 1 - L[i]["eps"]) for i in (0, 1)]
        m_ = min(c)
        e = [math.exp(-(x - m_) / T) for x in c]
        pred.append(e[1] / sum(e))
    med = lambda k, i: st.median([L[i][k] for _, L in ticks if i in L])
    return cell, lam, {k: tuple(med(k, i) for i in range(npath)) for k in ("s", "w", "wr", "eps", "I")},         (st.mean(pred) if pred else None), gp


arms = {}
for tag, sub in SETS:
    for f in sorted(glob.glob(os.path.join(ROOT, sub, "*-c.log"))):
        name = os.path.basename(f)
        if not name.startswith(CELLS):
            continue
        arm = name.split("@def-")[1].split("-s")[0]
        r = row(f)
        if r:
            arms.setdefault((tag, r[0], arm), []).append(r[1:])


def wtot(tag, cell, arm):
    n = int(re.sub(r"\D", "", arm))
    # s56 / s57b / s54b arms name the per-path pool; s60 / s61 arms name the total
    npath = 2 if cell.startswith(("c8", "c1d")) else 1
    return npath * n if tag in ("s56", "s57b", "s54b") else n


# goodput / control: control = the session's largest static arm (as holdtime.py)
ctl = {}
for (tag, cell, arm), v in arms.items():
    gps = [x[3] for x in v if x[3]]
    if gps and wtot(tag, cell, arm) >= ctl.get((tag, cell), (0, 0))[0]:
        ctl[(tag, cell)] = (wtot(tag, cell, arm), st.median(gps))

print("arm | W | gp/ctl | lam_i | s_i ms | w_i ms | eps_i | O_i = lam_i*s_i, resid = W - sum O_i | share1 meas / placement-law pred | g_fwd ms")
for (tag, cell, arm), v in sorted(arms.items(), key=lambda kv: (kv[0][1], wtot(*kv[0]), kv[0][0])):
    W = wtot(tag, cell, arm)
    N = len(v[0][0])
    lam = [st.median([x[0][i] for x in v]) for i in range(N)]
    g = {k: tuple(st.median([x[1][k][i] for x in v]) for i in range(N)) for k in v[0][1]}
    O = [lam[i] * g["s"][i] * 1e-3 for i in range(N)]
    gps = [x[3] for x in v if x[3]]
    gpc = st.median(gps) / ctl[(tag, cell)][1] if gps else float("nan")
    j = lambda xs, f: " ".join(f.format(x) for x in xs)
    tail = "- | -"
    if N == 2:
        pred = st.median([x[2] for x in v if x[2] is not None])
        w00, w10 = W0.get(cell, (0, 0))
        gf = (g["w"][1] - w10 / 2) - (g["w"][0] - w00 / 2)
        tail = f"{lam[1] / sum(lam):.3f} / {pred:.3f} | {gf:.1f}"
    print(f"{tag} {cell} {arm} n={len(v)} | W={W} | {gpc:.3f} | {j(lam, '{:.0f}')} | {j(g['s'], '{:.1f}')} | "
          f"{j(g['w'], '{:.1f}')} | {j(g['eps'], '{:.4f}')} | {j(O, '{:.0f}')} {W - sum(O):.0f} | {tail}")
