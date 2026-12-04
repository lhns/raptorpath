"""c8: placement's share law with and without its queue term, plus the LATE inputs the doc quotes (host, post hoc).

Usage: python -I queueterm.py <extracted-root> [T] > queueterm.out      (T defaults to place.rs PLACE_TEMPERATURE 0.15)

place.rs place_costs prices  E_i = (I_i/W_i)·s_i + (½ + ε_i)·ŵ_i  over ref = min_j s_j, plus w_bw·r_i (Bulk w_bw = 1).
W_i is PathState.cwnd, Copa's window (path.rs update_cwnd); this era logs only its sum over legs ([DIAG] cwnd=).
Three evaluations of the slow-leg share, mean over LATE [DIAG] ticks, median over rows:
  P_noQ   queue term dropped (legs.py's column)
  P_lb    W_i = Σ_j cwnd_j, a lower bound on the queue term as placement read it (W_i ≤ Σ cwnd)
  P_hon   W_i = L_i·R̂_i, an honest window (oracle BDP: 9 538 × 16 ms = 152.6, 1 908 × 50 ms = 95.4): COUNTERFACTUAL,
          the share placement would give at the same state if its window input were honest
Also per arm (LATE, median over rows of the row mean): ε_i = pl= (loss_rate() EWMA, what placement reads),
plc_i (cumulative fed loss), I_i (infl=), Σ cwnd, and [SLAWC] gaptrunc_frac (share of gap reports cut at 20).
"""
import sys, os, re, glob, math, statistics as st
sys.stdout.reconfigure(encoding="utf-8")

ROOT = sys.argv[1]
T = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15
SETS = [("s56", "s56/run/rep56/diag-ld"), ("s60a", "s60a/diag-ld"), ("s54b", "s54/diag-ld")]
DIAG = re.compile(r"\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+).*? cwnd=(\d+) infl=(\d+)")
LEG = re.compile(r"p(\d):infl=(\d+)/.*?pl=([\d.]+) .*?rtt=(\d+)/wrtt=(\d+)/rtp(\d+)ms.*?plc=([\d.]+) wpl_us=(\d+|-)")
CONV = re.compile(r"(p\d):sp=(\d+)")
SLAWC = re.compile(r"\[SLAWC\] t=([\d.]+) .*?gaptrunc_frac=([\d.]+)")
BDP = [9843 / 1.032 * 0.016, 1969 / 1.032 * 0.050]


def share(L, W):
    ref = max(min(L[0]["s"], L[1]["s"]), 1.0)
    c = []
    for i in (0, 1):
        q = (L[i]["I"] / W[i]) * L[i]["s"] if W else 0.0
        c.append((q + (0.5 + L[i]["eps"]) * L[i]["w"]) / ref + L[i]["eps"] / max(1e-9, 1 - L[i]["eps"]))
    m = min(c)
    e = [math.exp(-(x - m) / T) for x in c]
    return e[1] / sum(e)


def row(path):
    t, conv, ticks, gt = None, [], [], []
    for line in open(path, errors="replace"):
        m = DIAG.search(line)
        if m:
            t = float(m.group(1))
            if t >= 15.0:
                L = {}
                for i, infl, pl, r, w, rp, plc, wpl in LEG.findall(line):
                    L[int(i)] = dict(I=int(infl), eps=float(pl), plc=float(plc), s=float(r),
                                     w=(float(wpl) / 1e3 if wpl != "-" else float(w)))
                if len(L) == 2:
                    ticks.append((int(m.group(4)), L))
            continue
        m = SLAWC.search(line)
        if m and float(m.group(1)) >= 15.0:
            gt.append(float(m.group(2)))
        if "[C8CONV-S]" in line and t is not None and t >= 15.0:
            conv.append((t, {p: int(v) for p, v in CONV.findall(line)}))
    if len(conv) < 8 or len(ticks) < 8:
        return None
    tot = [sum(c.values()) for _, c in conv]
    end = max(1, (max(i for i in range(len(tot)) if tot[i] > tot[0]) if tot[-1] > tot[0] else 0) - 2)
    (t0, c0), (t1, c1) = conv[0], conv[end]
    lam = [(c1.get(f"p{i}", 0) - c0.get(f"p{i}", 0)) / (t1 - t0) for i in (0, 1)]
    out = dict(meas=lam[1] / sum(lam),
               noQ=st.mean(share(L, None) for _, L in ticks),
               lb=st.mean(share(L, [max(cw, 1)] * 2) for cw, L in ticks),
               hon=st.mean(share(L, BDP) for _, L in ticks),
               cw=st.mean(cw for cw, _ in ticks),
               gt=st.mean(gt) if gt else float("nan"))
    for i in (0, 1):
        for k in ("eps", "plc", "I"):
            out[f"{k}{i}"] = st.mean(L[i][k] for _, L in ticks)
    return out


arms = {}
for tag, sub in SETS:
    for f in sorted(glob.glob(os.path.join(ROOT, sub, "c8-100@*-c.log"))):
        arm = os.path.basename(f).split("@def-")[1].split("-s")[0]
        r = row(f)
        if r:
            W = int(re.sub(r"\D", "", arm)) * (2 if tag in ("s56", "s54b") else 1)
            arms.setdefault((W, tag, arm), []).append(r)

print(f"T = {T}")
print("arm W | slow share: meas | P_noQ (ratio) | P_lb (ratio) | P_hon (ratio) | eps0 eps1 (EWMA mean) | plc0 plc1 | I0 I1 | Σcwnd | gaptrunc")
for (W, tag, arm), v in sorted(arms.items()):
    md = {k: st.median(x[k] for x in v) for k in v[0]}
    rr = lambda k: f"{md[k]:.4f} ({md[k] / md['meas']:.2f})"
    print(f"{tag} {arm} W={W} n={len(v)} | {md['meas']:.4f} | {rr('noQ')} | {rr('lb')} | {rr('hon')} | "
          f"{md['eps0']:.4f} {md['eps1']:.4f} | {md['plc0']:.4f} {md['plc1']:.4f} | {md['I0']:.0f} {md['I1']:.0f} | "
          f"{md['cw']:.0f} | {md['gt']:.3f}")
