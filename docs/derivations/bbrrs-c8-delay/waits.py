#!/usr/bin/env python3
"""Per-path wait readout for the c8 Bulk rows (roadmap node cc-defect-bbrrs-c8-delay).

usage (from the repo root): python3 docs/derivations/bbrrs-c8-delay/waits.py [<diag-ld.tgz | diag-ld dir> [cell]] [--series ARM]
With no source it reads plan 69b stage K and plan 68 rep68, the two stored c8 data sets.

Reads the stored per-row logs only. Per row, over the client [DIAG] ticks (250 ms, so tick means are time
means), the in-order delay D(t) = t - t_emit(ack(t)) exactly as the plan-69 score computes it, and per leg x:
  B_x   quinn send queue, datagrams      = dgq_x hand - tx            (staged to the owner minus sent by quinn)
  E_x   echo RTT, ms                     = p_x rtt                    (app echo, emit-to-ack: send queue + wire)
  W_x   wire RTT, ms                     = p_x wrtt                   (quinn packet-timed)
  Q_x   send-queue dwell, ms             = E_x - W_x
Decomposition, per tick, on the leg x* with the larger echo RTT (the leg the in-order frontier waits on when no
hole is open):  D = Q_x* + W_x* + H,  H = D - E_x*  (the hole wait: what the frontier waits beyond the slowest
leg's own round trip; the loss-hole resolution time of [SUCC] is its receiver-side reading).
Also per row: the SACK prefix cap's bind (mean ranges per WindowAck on the [SACKI] cadence, cap 64), the onset
(first tick with D > 1 s), the late-run backlog sent - ack, the paused share, and the receiver's [SUCC] / [LAT]
final readings (with the [LAT] arrival-record coverage, which is censored by its pending bound).
"""
import os
import re
import statistics as stx
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
NAME = re.compile(r"(c\d+-\d+)@def-(\w+)-s(\d+)-r(\d+)-a(\d+)-(c|s|drv)\.(?:log|out)$")
T = re.compile(r"\[DIAG\] t=([\d.]+)s")
CUM = re.compile(r"\bcum=(\d+)/\d+/(\d+)")
PAUSED = re.compile(r"\bpaused=(\d+)%")
WIN = re.compile(r"\bwin=(\d+)/(\d+)")
GINFL = re.compile(r"\binfl=(\d+) np=")
TRUTH = re.compile(r"\[TRUTH\] leg=(\d) .*?egress_dgrams=(\d+) .*? lost=(\d+)")
DGQ = re.compile(r"\bdgq(\d)\[hand=(\d+) tx=(\d+)")
PP = re.compile(r" p(\d):infl=\d+/sinfl=\d+/\S+ sout=\d+ .*? rtt=(\d+)/wrtt=(\d+)/rtp")
FPON = re.compile(r" fp/on((?: p\d:\d+/\d+)+)\]")
SACKI = re.compile(r"^\[SACKI\] reports=(\d+) ranges=(\d+)")
KV = re.compile(r"(\w+)=([-\d.]+)")
MAX_SACK_RANGES = 64


def load(src, cell):
    """-> {(arm, seed, rep): {'c': lines, 's': lines}} for the cell."""
    rows = {}

    def put(name, text):
        m = NAME.search(name)
        if m and m[1] == cell:
            rows.setdefault((m[2], m[3], int(m[4])), {})[m[6]] = [ANSI.sub("", x) for x in text.splitlines()]

    if os.path.isdir(src):
        for n in os.listdir(src):
            put(n, open(os.path.join(src, n), encoding="utf-8", errors="replace").read())
    else:
        with tarfile.open(src) as tf:
            for mem in tf.getmembers():
                if mem.isfile() and NAME.search(mem.name):
                    put(mem.name, tf.extractfile(mem).read().decode("utf-8", "replace"))
    return rows


def ticks(cli):
    out = []
    for ln in cli:
        if not ln.startswith("[DIAG]"):
            continue
        mt, mc, mp = T.search(ln), CUM.search(ln), PAUSED.search(ln)
        if not (mt and mc):
            continue
        mw, mi = WIN.search(ln), GINFL.search(ln)
        d = {"t": float(mt[1]), "sent": int(mc[1]), "ack": int(mc[2]), "paused": int(mp[1]) if mp else 0, "leg": {},
             "store": int(mw[1]) if mw else None, "cap": int(mw[2]) if mw else None, "infl": int(mi[1]) if mi else None}
        for m in DGQ.finditer(ln):
            d["leg"].setdefault(int(m[1]), {}).update(B=int(m[2]) - int(m[3]), tx=int(m[3]))
        for m in PP.finditer(ln):
            d["leg"].setdefault(int(m[1]), {}).update(E=int(m[2]), W=int(m[3]))
        out.append(d)
    return out


def inorder(tk):
    """D(t) in ms per tick (None where the score skips the tick): threadp1_parse.inorder_delay, same interpolation."""
    import bisect
    S = [x["sent"] for x in tk]
    res = []
    for x in tk:
        a = x["ack"]
        i = bisect.bisect_left(S, a)
        if a <= 0 or i >= len(S):
            res.append(None)
            continue
        if i == 0:
            ts = tk[0]["t"]
        else:
            s0, s1 = S[i - 1], S[i]
            ts = tk[i - 1]["t"] + (tk[i]["t"] - tk[i - 1]["t"]) * ((a - s0) / (s1 - s0) if s1 > s0 else 0)
        res.append(max(0.0, x["t"] - ts) * 1e3)
    return res


def last(lines, tag):
    hit = [ln for ln in lines if ln.startswith(tag)]
    return hit[-1] if hit else ""


def lat_legs(srv):
    """[LAT] final line -> coverage and per-leg A_x / cross-path reorder-wait means (ms)."""
    ln = max((x for x in srv if x.startswith("[LAT] site=receiver")), key=lambda x: int(re.search(r" n=(\d+)", x)[1]), default="")
    if not ln:
        return {}
    n = int(re.search(r" n=(\d+)", ln)[1])
    out = {"lat_n": n, "lat_over": int(re.search(r"over=(\d+)", ln)[1])}
    cov = 0
    for seg in re.split(r" (?=p\d:n=)", ln)[1:]:
        i = int(seg[1])
        kv = dict(KV.findall(seg[3:]))
        cov += int(kv["n"])
        axn = int(kv["ax_n"])
        out[f"ax{i}"] = int(kv["ax_sum"]) / axn / 1e3 if axn else None
        out[f"rwxp{i}"] = int(kv["rwxp_sum"]) / int(kv["n"]) / 1e3 if int(kv["n"]) else None
    out["lat_cov"] = cov / n if n else None
    return out


def row_readout(r):
    tk = ticks(r["c"])
    D = inorder(tk)
    legs = sorted({i for x in tk for i in x["leg"]})
    acc = {k: [] for k in ["D", "Q", "W", "H"] + [f"{a}{i}" for i in legs for a in "BEWQ"] + ["slow1"]}
    onset = None
    for x, d in zip(tk, D):
        if d is None:
            continue
        acc["D"].append(d)
        if onset is None and d > 1000:
            onset = x["t"]
        L = x["leg"]
        for i in legs:
            v = L.get(i, {})
            if "E" in v:
                acc[f"B{i}"].append(v.get("B", 0))
                acc[f"E{i}"].append(v["E"])
                acc[f"W{i}"].append(v["W"])
                acc[f"Q{i}"].append(v["E"] - v["W"])
        have = [i for i in legs if "E" in L.get(i, {})]
        if not have:
            continue
        xs = max(have, key=lambda i: L[i]["E"])
        acc["slow1"].append(1.0 if xs == 1 else 0.0)
        acc["Q"].append(L[xs]["E"] - L[xs]["W"])
        acc["W"].append(L[xs]["W"])
        acc["H"].append(d - L[xs]["E"])
    out = {k: (stx.fmean(v) if v else None) for k, v in acc.items()}
    for i in legs:
        bs = sorted(acc[f"B{i}"])
        out[f"B{i}p90"] = bs[int(0.9 * (len(bs) - 1))] if bs else None
    out["onset"] = onset
    caps = [x["cap"] for x in tk if x["cap"]]
    cmax = max(caps) if caps else None
    full = [x["t"] for x in tk if cmax and x["cap"] and x["cap"] >= cmax]
    out["t_cap"] = full[0] if full else None
    for tt in (5, 10, 20, 30, 40):
        near = [d for x, d in zip(tk, D) if d is not None and abs(x["t"] - tt) < 0.13]
        out[f"D@{tt}"] = near[0] if near else None
    fp = [FPON.search(ln) for ln in r["c"] if ln.startswith("[DIAG]")]
    fp = [m for m in fp if m]
    if fp:
        on = {int(a): int(c) for a, b, c in re.findall(r"p(\d):(\d+)/(\d+)", fp[-1][1])}
        fl = {int(a): int(b) for a, b, c in re.findall(r"p(\d):(\d+)/(\d+)", fp[-1][1])}
        out["rtx_on1"] = on.get(1, 0) / max(1, sum(on.values()))
        out["rtx_lost1"] = fl.get(1, 0) / max(1, sum(fl.values()))
    src_tk = [x for x in tk if x["sent"] < tk[-1]["sent"]] or tk
    q = src_tk[int(0.75 * len(src_tk)):]
    out["backlog"] = stx.fmean(x["sent"] - x["ack"] for x in q) if q else None
    out["paused"] = stx.fmean(x["paused"] for x in src_tk)
    # The pinned-store model (plateau phase: t >= 15 s while source is still being sent). With the store's
    # outstanding count pinned at its cap C (outstanding = retained - released, released ~ what the receiver
    # holds), the seqs the receiver lacks are bounded by C: open holes + engine in flight + quinn's queues <= C.
    # Holes are born at r*p per second and close only when the frontier reaches them (life ~ D), so
    # r*p*D + infl + sum B ~ C, i.e.  D_pin = (C - infl - sum_x B_x) / (r * p).
    truth = {int(a): (int(b), int(c)) for a, b, c in TRUTH.findall(" ".join(r.get("drv", [])))}
    p_loss = sum(v[1] for v in truth.values()) / max(1, sum(v[0] for v in truth.values())) if truth else None
    out["p_loss"] = p_loss
    out["share1"] = truth[1][0] / (truth[0][0] + truth[1][0]) if 0 in truth and 1 in truth else None
    pl = [(x, d) for x, d in zip(tk, D) if d is not None and x["t"] >= 15 and x["sent"] < tk[-1]["sent"]]
    if len(pl) > 8 and p_loss:
        rate = (pl[-1][0]["sent"] - pl[0][0]["sent"]) / (pl[-1][0]["t"] - pl[0][0]["t"])
        out["r_src"] = rate
        out["D_pl"] = stx.fmean(d for _, d in pl)
        out["D_bl"] = stx.fmean((x["sent"] - x["ack"]) / rate * 1e3 for x, _ in pl)
        out["pin"] = stx.fmean(1.0 if x["store"] is not None and x["store"] >= x["cap"] else 0.0 for x, _ in pl)
        out["C"] = stx.fmean(x["cap"] for x, _ in pl if x["cap"])
        out["infl"] = stx.fmean(x["infl"] for x, _ in pl if x["infl"] is not None)
        out["Bsum"] = stx.fmean(sum(v.get("B", 0) for v in x["leg"].values()) for x, _ in pl)
        out["D_pin"] = (out["C"] - out["infl"] - out["Bsum"]) / (rate * p_loss) * 1e3
    # The same model tick by tick over the whole source phase, read against the score's D: the hole room the
    # store cap leaves, C(t) - infl(t) - sum B(t), over the hole birth rate r*p.
    if p_loss:
        src = [(x, d) for x, d in zip(tk, D) if d is not None and x["sent"] < tk[-1]["sent"] and x["cap"] and x["infl"] is not None]
        if len(src) > 8:
            rate = (src[-1][0]["sent"] - src[0][0]["sent"]) / (src[-1][0]["t"] - src[0][0]["t"])
            out["room"] = stx.fmean(x["cap"] - x["infl"] - sum(v.get("B", 0) for v in x["leg"].values()) for x, _ in src)
            out["Csrc"] = stx.fmean(x["cap"] for x, _ in src)
            out["D_src"] = stx.fmean(d for _, d in src)
            out["D_pin_src"] = out["room"] / (rate * p_loss) * 1e3
            out["pin_src"] = stx.fmean(1.0 if x["store"] >= x["cap"] else 0.0 for x, _ in src)
            # The model with the round-trip term measured instead of read off `infl`: a seq stays outstanding from
            # placement until the sender learns the receiver has it, i.e. for its leg's echo RTT E_x (send queue +
            # wire + report), so by Little's law the non-hole part of the store is F = sum_x r_x * E_x, with r_x the
            # leg's datagram rate (quinn's tx counter, per tick). Hole room = C - F; D_rt = (C - F) / (r * p).
            idx = {id(x): k for k, x in enumerate(tk)}
            Fs, FWs = [], []
            for x, _ in src:
                k = idx[id(x)]
                if k == 0:
                    continue
                y, dt = tk[k - 1], x["t"] - tk[k - 1]["t"]
                if dt <= 0:
                    continue
                fl, fw = {0: 0.0, 1: 0.0}, {0: 0.0, 1: 0.0}
                for i, v in x["leg"].items():
                    u = y["leg"].get(i, {})
                    if "tx" in v and "tx" in u and "E" in v:
                        rx = (v["tx"] - u["tx"]) / dt
                        fl[i] = fl.get(i, 0.0) + rx * v["E"] / 1e3
                        fw[i] = fw.get(i, 0.0) + rx * v["W"] / 1e3
                Fs.append((x["cap"], fl))
                FWs.append(fw)
            if Fs:
                out["F0"] = stx.fmean(f[0] for _, f in Fs)
                out["F1"] = stx.fmean(f[1] for _, f in Fs)
                out["F_rt"] = stx.fmean(sum(f.values()) for _, f in Fs)
                out["room_rt"] = stx.fmean(c - sum(f.values()) for c, f in Fs)
                out["D_rt"] = out["room_rt"] / (rate * p_loss) * 1e3
                out["kappa"] = out["D_src"] / out["D_rt"] if out["D_rt"] > 0 else None
                # Wire occupancy r_x*W_x per leg: set beside B_x it says whether quinn's queue absorbed a wire cut.
                out["FW0"] = stx.fmean(f[0] for f in FWs)
                out["FW1"] = stx.fmean(f[1] for f in FWs)
                out["src_s"] = src[-1][0]["t"] - src[0][0]["t"]
    sk = [tuple(map(int, SACKI.match(ln).groups())) for ln in r["c"] if SACKI.match(ln)]
    per = [(r2 - r1) and (g2 - g1) / (r2 - r1) for (r1, g1), (r2, g2) in zip(sk, sk[1:]) if r2 > r1]
    out["sack_rpr"] = sk[-1][1] / sk[-1][0] if sk and sk[-1][0] else None
    out["sack_atcap"] = sum(1 for p in per if p >= MAX_SACK_RANGES - 1) / len(per) if per else None
    srv = r.get("s", [])
    su = dict(KV.findall(last(srv, "[SUCC]")))
    f = lambda k: float(su[k]) / 1e3 if k in su and su[k] != "-" else None
    out.update(orig_mean=f("orig_mean_us"), rep_mean=f("rep_mean_us"), sp_p50=f("sp_p50_us"), xp_p50=f("xp_p50_us"),
               xp_p90=f("xp_p90_us"), rtx_n=int(su["rtx_n"]) if "rtx_n" in su else None)
    # An independent count of the open holes, at the receiver: [SUCC] hole-seconds over the transfer time
    # (Little's law on detection-to-close; every class, cross-path gaps included, creation-to-detection excluded).
    try:
        hs = int(su["orig_n"]) * float(su["orig_mean_us"]) + int(su["rep_n"]) * float(su["rep_mean_us"])
        out["succ_open"] = hs / 1e6 / out["src_s"] if out.get("src_s") else None
    except (KeyError, ValueError):
        out["succ_open"] = None
    out.update(lat_legs(srv))
    out["series"] = (tk, D)
    return out


GROUPS = [
    ("1. per-leg waits and the decomposition D = Q* + W* + H (ms; B in datagrams)",
     [("D", "D"), ("Q", "Q*"), ("W", "W*"), ("H", "H"), ("slow1", "x*=1"), ("B0", "B0"), ("B1", "B1"), ("B1p90", "B1p90"),
      ("E0", "E0"), ("W0", "W0"), ("E1", "E1"), ("W1", "W1")]),
    ("2. the receiver's holes and the two clamps",
     [("orig_mean", "hole_mean"), ("sp_p50", "sp_p50"), ("xp_p50", "xp_p50"), ("xp_p90", "xp_p90"), ("rtx_lost1", "lost_on1"),
      ("rtx_on1", "resent_on1"), ("sack_rpr", "rng/rpt"), ("sack_atcap", "sack_atcap"), ("pin_src", "store_pin"),
      ("paused", "paused%"), ("lat_cov", "LAT_cov"), ("ax0", "A0"), ("ax1", "A1")]),
    ("3. the in-order delay as a standing backlog, and the pinned-store model",
     [("onset", "onset_s"), ("D@10", "D@10"), ("D@20", "D@20"), ("D@40", "D@40"), ("p_loss", "p"), ("r_src", "r"),
      ("Csrc", "C"), ("infl", "infl"), ("Bsum", "sumB"), ("room", "room"), ("D_src", "D_src"), ("D_pin_src", "D_pin_src"), ("F0", "F0"), ("F1", "F1"), ("F_rt", "F_rt"),
      ("room_rt", "room_rt"), ("succ_open", "succ_open"), ("D_rt", "D_rt"), ("kappa", "D/D_rt"),
      ("FW0", "rW0"), ("FW1", "rW1"),
      ("D_pl", "D_t>=15"), ("D_bl", "backlog/r"), ("D_pin", "D_pin_t>=15")]),
]
DEFAULT = ["docs/l1-raw/hoff69/69b/k/diag-ld.tgz", "docs/l1-raw/hoff68/rep68/diag-ld"]
PAIRS = (("R4", "B"), ("RK8", "BK8"), ("G", "R4"), ("GK8", "RK8"), ("CAND", "BASE"), ("Z", "BASE"))  # the model line reads only where both arms pin


def fmt(v):
    return "-" if v is None else (f"{v:.3f}" if abs(v) < 10 else f"{v:.0f}")


def table(head, cols, res, arms):
    w = [max(9, len(h) + 1) for _, h in cols]
    print(f"\n{head}\n" + f"{'row':<10}" + "".join(f"{h:>{n}}" for (_, h), n in zip(cols, w)))
    for k, o in res.items():
        print(f"{k[0] + '/s' + k[1] + 'r' + str(k[2]):<10}" + "".join(f"{fmt(o.get(c)):>{n}}" for (c, _), n in zip(cols, w)))
    for a, os_ in arms.items():
        vals = [stx.median([o[c] for o in os_ if o.get(c) is not None]) if any(o.get(c) is not None for o in os_) else None for c, _ in cols]
        print(f"{'med_' + a:<10}" + "".join(f"{fmt(v):>{n}}" for v, n in zip(vals, w)))


def report(src, cell):
    rows = load(src, cell)
    res = {k: row_readout(v) for k, v in sorted(rows.items()) if "c" in v}
    arms = {}
    for k, o in res.items():
        arms.setdefault(k[0], []).append(o)
    print(f"=== {src} cell {cell}: rows " + " ".join(f"{a}={len(v)}" for a, v in arms.items()))
    for head, cols in GROUPS:
        table(head, cols, res, arms)
    # The difference, split into its parts on the arm MEANS (additive by construction, per tick D = Q* + W* + H;
    # the few ticks without a leg reading enter D only, printed as the residual).
    print()
    for x, y in PAIRS:
        if x not in arms or y not in arms:
            continue
        m = {a: {c: stx.fmean(o[c] for o in arms[a]) for c in ("D", "Q", "W", "H")} for a in (x, y)}
        d = {c: m[x][c] - m[y][c] for c in m[x]}
        tot = d["D"] or 1.0
        cm = {a: {c: stx.fmean(o[c] for o in arms[a]) for c in ("Csrc", "F0", "F1", "room_rt", "D_rt", "D_src", "pin_src", "FW0", "FW1", "B0", "B1")} for a in (x, y)}
        dc = {c: cm[x][c] - cm[y][c] for c in cm[x]}
        print(f"{x} - {y}: per leg, wire occupancy r_x*W_x against quinn queue B_x (arm means): leg 0 {dc['FW0']:+.0f} wire / {dc['B0']:+.0f} queue,"
              f" leg 1 {dc['FW1']:+.0f} wire / {dc['B1']:+.0f} queue")
        if min(cm[x]["pin_src"], cm[y]["pin_src"]) >= 0.5:
            print(f"{x} - {y}: pinned-store accounting (both arms pinned): room C - F0 - F1 {cm[y]['room_rt']:.0f} -> {cm[x]['room_rt']:.0f} "
                  f"({cm[x]['room_rt'] / cm[y]['room_rt']:.3f}x) = dC {dc['Csrc']:+.0f} - dF0 {dc['F0']:+.0f} - dF1 {dc['F1']:+.0f};"
                  f" D_rt ratio {cm[x]['D_rt'] / cm[y]['D_rt']:.3f} against measured D_src ratio {cm[x]['D_src'] / cm[y]['D_src']:.3f}")
        print(f"{x} - {y}: dD = {d['D']:+.0f} ms ({m[x]['D'] / m[y]['D']:.3f}x of means) = dQ* {d['Q']:+.0f} ({d['Q'] / tot:+.1%})"
              f" + dW* {d['W']:+.0f} ({d['W'] / tot:+.1%}) + dH {d['H']:+.0f} ({d['H'] / tot:+.1%})"
              f"  [ticks without legs {d['D'] - d['Q'] - d['W'] - d['H']:+.0f}]")
    return res


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    srcs = args[:1] or DEFAULT
    cell = args[1] if len(args) > 1 else "c8-100"
    for src in srcs:
        res = report(src, cell)
        if "--series" in sys.argv:
            arm = sys.argv[sys.argv.index("--series") + 1]
            for k, o in res.items():
                if k[0] != arm:
                    continue
                tk, D = o["series"]
                print(f"# series {k}")
                for x, d in list(zip(tk, D))[::8]:
                    print(f"{x['t']:5.1f} D={fmt(d)} backlog={x['sent'] - x['ack']} store={x['store']}/{x['cap']} " + " ".join(
                        f"p{i}:B={v.get('B')} E={v.get('E')} W={v.get('W')}" for i, v in sorted(x["leg"].items())))
        print()


if __name__ == "__main__":
    main()
