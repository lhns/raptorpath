"""The c8 delay law (c8-delay-law.md §2) evaluated on every stored c8-100 row, with residuals per arm.

usage (repo root): python3 -I docs/derivations/c8-delay-law/law.py [--rows]
Inputs per row come from reread.py's PLAT window (and SRC for comparison); nothing is fitted.

  r_h        = sum_x (r_x - on_x) * p_x                 hole birth rate: lost originals per s ([TRUTH] p_x per leg)
  h_x        = (r_x - on_x) * p_x / r_h                 share of holes born on leg x
  s_y        = on_y / (on_0 + on_1)                     share of repairs sent on leg y (fp/on counters)
  E_r, p_r   = sum_y s_y E_y,  sum_y s_y p_y            repair round trip and repair loss
  m          = retx / r_h                               repairs per hole (measured; 1/(1 - p_r) in the model)
  tau_x      = 9/8 E_x                                  the original's ripeness (mp_time_threshold_split)
  tau_r      = sum_y s_y max(E_max, 9/8 E_y)            retry spacing: pooled cooldown and the repair flight's threshold
  (A) store:  O - F = r_h*Lbar - r_h*Eo - retx*E_r      Little, pinned: F already counts each lost original's
                                                        and each repair's round trip once
  (B) lives:  L_{x,j} = max(V, tau_x) + j*tau_r + E_r,  rate lambda_{x,j} = r_h h_x (1 - p_r) p_r^j
  (C) frontier: D = integral_0^inf [1 - exp(-sum lambda_{x,j} (L_{x,j} - a)^+)] da
V solves (A) with Lbar from (B); if (A) asks less than V = 0 gives, V = 0 and the row is marked FLOOR.
"""
import math, os, statistics as st, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reread  # noqa: E402

JMAX = 6
GE_Q = {0: 0.50, 1: 0.40}  # c8's netem GE r (bad -> good, per skb): leg 0 = c2 "1.3 50", leg 1 = c3 "2 40" (tools/l1/lib.sh scenario_params)


def classes(o, w, V):
    E = {0: o[f"{w}.E0"], 1: o[f"{w}.E1"]}
    on = {y: max(o[f"{w}.on{y}"], 0.0) for y in (0, 1)}
    s = {y: on[y] / max(1e-9, sum(on.values())) for y in (0, 1)}
    p = {0: o["p0"], 1: o["p1"]}
    orig = {x: max(o[f"{w}.r{x}"] - on[x], 0.0) for x in (0, 1)}
    rh = sum(orig[x] * p[x] for x in (0, 1))
    h = {x: orig[x] * p[x] / rh for x in (0, 1)}
    Er = sum(s[y] * E[y] for y in (0, 1))
    pr = sum(s[y] * p[y] for y in (0, 1))
    Emax = o[f"{w}.Emax"]
    tr = sum(s[y] * max(Emax, 9 / 8 * E[y]) for y in (0, 1))
    tau = {x: 9 / 8 * E[x] for x in (0, 1)}
    # frontier classes: j = 0 at the loss-RUN rate (a netem bad period drops ~1/q consecutive skbs of one leg, so its
    # seqs are born together and live together); j >= 1 at the per-repair rate (a repair is a one-datagram send)
    run = {x: orig[x] * o.get(f"skb_drop_per_dgram{x}", p[x]) * GE_Q[x] for x in (0, 1)}
    cl = [((run[x] * (1 - pr)) if j == 0 else rh * h[x] * (1 - pr) * pr ** j, max(V, tau[x]) + j * tr + Er)
          for x in (0, 1) for j in range(JMAX)]
    return dict(run=run, E=E, s=s, h=h, rh=rh, Er=Er, pr=pr, tr=tr, tau=tau, Eo=sum(h[x] * E[x] for x in (0, 1)), cl=cl)


def lbar(c, V):
    return sum(c["h"][x] * max(V, c["tau"][x]) for x in (0, 1)) + c["Er"] + c["tr"] * c["pr"] / (1 - c["pr"])


def frontier(cl):
    """(C): E[max age] of independent Poisson classes with deterministic lives."""
    pts = sorted({0.0} | {L for _, L in cl})
    tot = 0.0
    for a0, a1 in zip(pts, pts[1:]):
        # on (a0, a1) the exponent is linear: sum over classes with L >= a1 of lam*(L - a)
        A = sum(l * L for l, L in cl if L >= a1)
        B = sum(l for l, L in cl if L >= a1)
        # integral of 1 - exp(-(A - B a)) da
        if B <= 0:
            continue
        tot += (a1 - a0) - (math.exp(-(A - B * a1)) - math.exp(-(A - B * a0))) / B
    return tot


def predict(o, w):
    if o.get(f"{w}.D") is None:
        return None
    c0 = classes(o, w, 0.0)
    rh, Eo, Er = c0["rh"], c0["Eo"], c0["Er"]
    retx = o[f"{w}.retx"]
    room = o[f"{w}.room"]
    Lacc = room / rh + Eo + (retx / rh) * Er  # (A)
    lo = lbar(c0, 0.0)
    floor = Lacc < lo
    if floor:
        V = 0.0
    else:  # lbar is continuous, non-decreasing, piecewise linear in V: bisect
        a, b = 0.0, max(1.0, Lacc * 2)
        for _ in range(60):
            mid = (a + b) / 2
            a, b = (mid, b) if lbar(c0, mid) < Lacc else (a, mid)
        V = (a + b) / 2
    c = classes(o, w, V)
    D = frontier(c["cl"])
    rp = o[f"{w}.r"] * o["p"]
    # mean live-flight age at fire, as the model has it: first attempts at max(V, tau_x), retries at tau_r
    fa = (sum(c["h"][x] * max(V, c["tau"][x]) for x in (0, 1)) + c["tr"] * c["pr"] / (1 - c["pr"])) * (1 - c["pr"])
    # the same frontier fed the repair loop's own clock instead of the room: V solved from the measured fire age
    fam = o.get(f"{w}.fire_age")
    fa_of = lambda v: (sum(c0["h"][x] * max(v, c0["tau"][x]) for x in (0, 1)) + c0["tr"] * c0["pr"] / (1 - c0["pr"])) * (1 - c0["pr"])
    Vf = None
    if fam is not None:
        a, b = 0.0, max(1.0, fam * 3)
        if fa_of(0.0) >= fam:
            Vf = 0.0
        else:
            for _ in range(60):
                mid = (a + b) / 2
                a, b = (mid, b) if fa_of(mid) < fam else (a, mid)
            Vf = (a + b) / 2
    Dfire = frontier(classes(o, w, Vf)["cl"]) if Vf is not None else None
    # bracket: the same with no retry classes (j = 0 only), the frontier's least certain input
    Dfire0 = frontier([cc for k, cc in enumerate(classes(o, w, Vf)["cl"]) if k % JMAX == 0]) if Vf is not None else None
    dF = rh * (lbar(c0, V) - lbar(c0, Vf)) if Vf is not None else None  # seqs the room holds beyond the fire-age route
    return dict(Dfire0=Dfire0, Dfire=Dfire, Vf=Vf, dF=dF, dFrel=dF / o[f"{w}.F"] if dF is not None else None, D=o[f"{w}.D"], Dlaw=D, V=V, floor=floor, rh=rh, rp=rp, Eo=Eo, Er=Er, pr=c["pr"], tr=c["tr"], m=retx / rh,
                Lacc=Lacc, room=room, A=D - room / rh,
                # the reference forms, as they were stated (on the scorer's biased room_rt and F_rt)
                Dfit=1.05 * o[f"{w}.roomb"] / rp + 0.53,
                Drev=o[f"{w}.roomb"] / rp + 3 * o[f"{w}.Fb"] / o[f"{w}.r"],
                Dreg=1.175 * o[f"{w}.roomb"] / rp,
                plat=abs(o[f"{w}.dfrac"]) <= 0.15 if o.get(f"{w}.dfrac") is not None else None,
                fa=fa, fa_m=o.get(f"{w}.fire_age"),
                sack=o.get(f"{w}.sack_atcap"), hold=o.get("hold_age0"), hold1=o.get("hold_age1"), sp=o.get("sp_p50"))


def fmt(v, n=3):
    return "-" if v is None else (f"{v:.{n}f}" if abs(v) < 100 else f"{v:.0f}")


def main():
    res = reread.all_rows()
    for w in ("PLAT", "SRC"):
        arms = {}
        for k, o in res.items():
            pr = predict(o, w)
            if pr:
                arms.setdefault((k[0], k[1]), []).append((k, pr))
        print(f"\n== {w}: arm medians of per-row values (residual = measured - law, s); FLOOR = rows where (A) asks V < 0")
        hdr = ["n", "D", "Dlaw", "res", "res/D", "V", "Eo", "Er", "tr", "pr", "m", "A=Dlaw-room/rh", "res_fit", "res_rev", "res_reg",
               "sack", "plat", "floor", "res_on_plat", "fire_m", "fire_law", "Dfire", "res_fire", "dF/F", "res_fire0"]
        print(f"{'set':<5}{'arm':<7}" + " ".join(f"{h:>8}" for h in hdr))
        for (lab, arm), lst in arms.items():
            ps = [p for _, p in lst]
            med = lambda f: st.median([f(p) for p in ps if f(p) is not None]) if any(f(p) is not None for p in ps) else None
            onp = [p["D"] - p["Dlaw"] for p in ps if p["plat"]]
            vals = [len(ps), med(lambda p: p["D"]), med(lambda p: p["Dlaw"]), med(lambda p: p["D"] - p["Dlaw"]),
                    med(lambda p: (p["D"] - p["Dlaw"]) / p["D"]), med(lambda p: p["V"]), med(lambda p: p["Eo"]), med(lambda p: p["Er"]),
                    med(lambda p: p["tr"]), med(lambda p: p["pr"]), med(lambda p: p["m"]), med(lambda p: p["A"]),
                    med(lambda p: p["D"] - p["Dfit"]), med(lambda p: p["D"] - p["Drev"]), med(lambda p: p["D"] - p["Dreg"]),
                    med(lambda p: p["sack"]), sum(1 for p in ps if p["plat"]), sum(1 for p in ps if p["floor"]),
                    st.median(onp) if onp else None, med(lambda p: p["fa_m"]), med(lambda p: p["fa"]),
                    med(lambda p: p["Dfire"]), med(lambda p: p["D"] - p["Dfire"] if p["Dfire"] is not None else None), med(lambda p: p["dFrel"]), med(lambda p: p["D"] - p["Dfire0"] if p["Dfire0"] is not None else None)]
            print(f"{lab:<5}{arm:<7}" + " ".join(f"{(str(v) if isinstance(v, int) else fmt(v)):>8}" for v in vals))
        if "--rows" in sys.argv and w == "PLAT":
            print("\n-- rows (PLAT): D Dlaw res V sack plat floor | hold_age p0/p1, sp_p50 (whole row)")
            for (lab, arm), lst in arms.items():
                for k, p in lst:
                    print(" ".join(map(str, k)), *(fmt(p[c]) for c in ("D", "Dlaw")), fmt(p["D"] - p["Dlaw"]), fmt(p["V"]),
                          fmt(p["sack"]), p["plat"], p["floor"], "|", fmt(p["hold"]), fmt(p["hold1"]), fmt(p["sp"]), "|", fmt(p["Dfire"]),
                          fmt(p["D"] - p["Dfire"]) if p["Dfire"] is not None else "-")


if __name__ == "__main__":
    main()


def f_composition(res):
    """F's parts per arm (PLAT medians): which bound holds each leg's wire part, quinn's queue against FQ, and the
    fast leg's echo loop against placement's share condition in its reduced form (store-coupling.md §1.4, eps = r = 0):
    E0* = (W1 - W0) / (2 T ln(r0 / r1)), T = 0.15 (place.rs PLACE_TEMPERATURE)."""
    arms = {}
    for k, o in res.items():
        if o.get("PLAT.D") is not None:
            arms.setdefault((k[0], k[1]), []).append(o)
    print("\n== F composition (PLAT, arm medians of per-row values)")
    print(f"{'set':<5}{'arm':<7}" + "".join(f"{h:>10}" for h in ("F", "FW0/qcw0", "FW1/qcw1", "FQ0/B0", "FQ1/B1", "E0", "E0*", "E0*/E0", "Fb/F")))
    for (lab, arm), os_ in arms.items():
        def med(f):
            v = [f(o) for o in os_]
            v = [x for x in v if x is not None]
            return st.median(v) if v else None
        e0s = lambda o: (o["PLAT.W1"] - o["PLAT.W0"]) / (2 * 0.15 * math.log(o["PLAT.r0"] / o["PLAT.r1"])) if o["PLAT.r1"] > 0 else None
        vals = [med(lambda o: o["PLAT.F"]), med(lambda o: o["PLAT.FW0"] / o["PLAT.qcw0"] if o.get("PLAT.qcw0") else None),
                med(lambda o: o["PLAT.FW1"] / o["PLAT.qcw1"] if o.get("PLAT.qcw1") else None),
                med(lambda o: o["PLAT.FQ0"] / o["PLAT.B0"] if o["PLAT.B0"] else None), med(lambda o: o["PLAT.FQ1"] / o["PLAT.B1"] if o["PLAT.B1"] else None),
                med(lambda o: o["PLAT.E0"]), med(e0s), med(lambda o: e0s(o) / o["PLAT.E0"] if e0s(o) else None), med(lambda o: o["PLAT.Fb"] / o["PLAT.F"])]
        print(f"{lab:<5}{arm:<7}" + "".join(f"{fmt(v):>10}" for v in vals))


def sack_split(res):
    """Residuals pooled over every row, binned by the window's share of SACK intervals at the 64-range cap."""
    print("\n== residual by sack_atcap bin (PLAT, every row; median and n)")
    bins = {"<0.2": [], "0.2-0.8": [], ">0.8": []}
    for k, o in res.items():
        p = predict(o, "PLAT")
        if not p or p["sack"] is None or p["Dfire"] is None:
            continue
        b = "<0.2" if p["sack"] < 0.2 else (">0.8" if p["sack"] > 0.8 else "0.2-0.8")
        bins[b].append((p["D"] - p["Dlaw"], p["D"] - p["Dfire"], (p["D"] - p["Dfire"]) / p["Er"]))
    for b, v in bins.items():
        if v:
            print(f"{b:>8} n={len(v):3d} res_room={st.median(x[0] for x in v):+.3f} res_fire={st.median(x[1] for x in v):+.3f}"
                  f" res_fire/Er={st.median(x[2] for x in v):+.2f}")


if __name__ == "__main__" and "--extra" in sys.argv:
    _r = reread.all_rows()
    f_composition(_r)
    sack_split(_r)
