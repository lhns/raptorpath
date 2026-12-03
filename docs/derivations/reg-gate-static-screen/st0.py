"""Stage 0 (fidelity, reported, not scored): per-arm medians of the gate-machine fields over sim_full_store rows,
for comparison with plan 69's stored c8 rows (place-target-machine.md §1.2). Field definitions follow
place-target-machine/review/simread.py (the reviewer's read of the same log format); the window is plan 69's
(5 s <= t <= last tick - 2 s, the client sender's ticks only).

usage: python -I st0.py <rows dir> <bytes> <arm> [<arm> ...]   (rows named c8-100@def-<arm>Wdyn-s<seed>-r1-a1-*)
"""
import glob, re, statistics as st, sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
T_RE = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*? cum=(\d+)/")
DGQ = re.compile(r" dgq(\d+)\[hand=(\d+) tx=(\d+) full=(\d+) err=\d+ sp=(\d+)\]")
LEG = re.compile(r" p(\d+):infl=(\d+)/sinfl=\d+/bdp\S+ sout=(\d+) .*? rtt=(\d+)/wrtt=(\d+)/rtp\d+ms .*? qcwnd=(\d+) .*? wpl_us=(\d+) scw=(\d+) ")
HT = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+).*? tau_floor_bind=([\d.]+)")
HL = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=(\d+) dgq=(\d+) F=(\d+) win=(\d+) R=(\d+) tau_o=(\S+)ms\((\w+)\) tau_p=(\S+)ms l_o=(\S+)ms l_p=(\S+)ms L=(\S+)ms beta=([\w.-]+) hand_bind=([\w.-]+) spare_i=\S+ spare_bind=([\w.-]+) .*? starve=([\d.]+) ")
C8 = re.compile(r"^\[C8CONV-S\] p0:sp=(\d+) .*? p1:sp=(\d+) ")
TRUTH = re.compile(r"\[TRUTH\] leg=(\d) .*?egress_dgrams=(\d+)")
WIRE = 1200 + 28 + 20  # bytes per wire datagram used only to express qcwnd in datagrams (approximate; reported as such)


def fnum(x):
    try:
        v = float(x)
    except ValueError:
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def row(path_all, nbytes, t_lo=5.0):
    L = [ANSI.sub("", x) for x in open(path_all, encoding="utf-8", errors="replace").read().splitlines()]
    drv = open(path_all.replace("-all.log", "-drv.out"), encoding="utf-8").read()
    out = {"outcome": re.search(r"outcome=(\S+)", drv)[1], "virt": float(re.search(r"virt_s=([\d.]+)", drv)[1])}
    out["gp"] = nbytes * 8 / out["virt"] / 1e6
    eg = {int(m[1]): int(m[2]) for m in TRUTH.finditer(drv)}
    out["wire_share"] = eg[1] / (eg[0] + eg[1]) if len(eg) == 2 else None
    gates = [l for l in L if l.startswith("[GATES]")]
    gw = lambda k: (re.search(k + r"=(\S+)", gates[-1]) or [None, "?"])[1] if gates else "?"
    out["gate_echo"], out["pool_echo"], out["store_echo"] = gw("RWM_HOFF_GATE"), gw("RWM_STORE_PATH_POOL"), gw("RWM_STORE")
    cc = [l for l in L if l.startswith("[FSCC]")]
    out["fscc"] = cc[-1].split("quic_cc=")[1].strip() if cc else "absent"
    out["qcc_lines"] = sum(l.startswith("[QCC]") for l in L)
    ticks, hoff, cur = [], [], None
    for l in L:
        m = T_RE.match(l)
        if m and int(m[4]) > 100:
            cur = {"t": float(m[1]), "win": int(m[2]), "cap": int(m[3]), "dgq": {}, "leg": {}, "sp": None}
            for d in DGQ.finditer(l):
                cur["dgq"][int(d[1])] = (int(d[2]), int(d[3]))
            for g in LEG.finditer(l):
                cur["leg"][int(g[1])] = dict(infl=int(g[2]), rtt=int(g[4]), qcwnd=int(g[6]), wpl=int(g[7]) / 1e3)
            ticks.append(cur)
            continue
        m = C8.match(l)
        if m and cur is not None and cur["sp"] is None and int(m[1]) > 100:
            cur["sp"] = (int(m[1]), int(m[2]))
            continue
        m = HT.match(l)
        if m:
            h = {"t": float(m[1]), "gate": m[2], "leg": {}, "n": 0, "tfb": float(m[3])}
            for g in HL.finditer(l):
                h["n"] += int(g[5])
                h["leg"][int(g[1])] = dict(B=int(g[3]), L=fnum(g[15]), beta=fnum(g[16]), hb=fnum(g[17]), starve=fnum(g[19]),
                                           tau_o=fnum(g[10]), tau_p=fnum(g[12]), l_o=fnum(g[13]), l_p=fnum(g[14]))
            hoff.append(h)
    # Both endpoints print [HOFF]; the client sender is the line with the most producer turns (n) at each t
    # (the server's reply sender reads a handful), and a line with fewer than 20 turns is not read.
    byt = {}
    for h in hoff:
        if h["t"] not in byt or h["n"] > byt[h["t"]]["n"]:
            byt[h["t"]] = h
    hoff = [h for h in byt.values() if h["n"] >= 20]
    out["gate_on_lines"] = sum(h["gate"] == "on" for h in hoff)
    out["gate_off_lines"] = sum(h["gate"] == "off" for h in hoff)
    if not ticks:
        return out
    last = ticks[-1]["t"]
    late = [t for t in ticks if t_lo <= t["t"] <= last - 2.0 and len(t["leg"]) == 2 and len(t["dgq"]) == 2 and t["sp"]]
    if len(late) < 10:
        return out
    a, b = late[0], late[-1]
    dsp = [b["sp"][i] - a["sp"][i] for i in (0, 1)]
    dh = [b["dgq"][i][0] - a["dgq"][i][0] for i in (0, 1)]
    dtx = [b["dgq"][i][1] - a["dgq"][i][1] for i in (0, 1)]
    out.update(late_n=len(late), occ=med(t["win"] for t in late), cap=med(t["cap"] for t in late),
               free=med(t["cap"] - t["win"] for t in late), at_cap=sum(t["win"] >= t["cap"] for t in late) / len(late),
               s_src=dsp[1] / sum(dsp), s_hand=dh[1] / sum(dh), s_tx=dtx[1] / sum(dtx))
    hk = [h for h in hoff if t_lo <= h["t"] <= last - 2.0]
    out["tfb"] = med(h["tfb"] for h in hk) if hk else None
    for i in (0, 1):
        dt_rate, bx, poles = [], [], 0
        for p, q in zip(late, late[1:]):
            dt = q["t"] - p["t"]
            x = (q["dgq"][i][1] - p["dgq"][i][1]) / dt if dt > 0 else 0.0
            B = q["dgq"][i][0] - q["dgq"][i][1]
            if x <= 0:
                poles += B > 0
            else:
                bx.append(B / x * 1e3)
            dt_rate.append(x)
        out[f"x{i}"] = dtx[i] / (b["t"] - a["t"])
        out[f"wpl{i}"] = med(t["leg"][i]["wpl"] for t in late)
        out[f"echo{i}"] = med(t["leg"][i]["rtt"] for t in late)
        out[f"swait{i}"] = med(t["leg"][i]["rtt"] - t["leg"][i]["wpl"] for t in late)
        out[f"B{i}"] = med(t["dgq"][i][0] - t["dgq"][i][1] for t in late)
        out[f"Bx{i}"] = med(bx)
        out[f"pole{i}"] = poles
        out[f"qcwnd{i}"] = med(t["leg"][i]["qcwnd"] / WIRE for t in late)
        out[f"infl{i}"] = med(t["leg"][i]["infl"] for t in late)
        hl = [h["leg"][i] for h in hoff if t_lo <= h["t"] <= last - 2.0 and i in h["leg"]]
        for k in ("L", "beta", "hb", "starve", "tau_o", "tau_p", "l_o", "l_p"):
            out[f"h_{k}{i}"] = med(x[k] for x in hl) if hl else None
        out[f"h_B{i}"] = med(x["B"] for x in hl) if hl else None
    return out


FIELDS = [("gp", "goodput Mbit/s (bytes / virtual time)", 1), ("s_src", "slow share: source", 3), ("s_hand", "slow share: hand-off", 3),
          ("s_tx", "slow share: quinn tx", 3), ("wire_share", "slow share: wire ([TRUTH], whole row)", 3),
          ("x0", "rate x leg 0, dgr/s", 0), ("x1", "rate x leg 1, dgr/s", 0), ("wpl0", "wire RTT leg 0, ms", 1), ("wpl1", "wire RTT leg 1, ms", 1),
          ("echo0", "echo srtt leg 0, ms", 0), ("echo1", "echo srtt leg 1, ms", 0), ("swait0", "sender wait leg 0 (echo - wpl), ms", 1),
          ("swait1", "sender wait leg 1, ms", 1), ("B0", "quinn queue B (hand - tx) leg 0", 0), ("B1", "quinn queue B leg 1", 0),
          ("Bx0", "B/x-hat leg 0, ms (x-hat = per-tick tx rate)", 2), ("Bx1", "B/x-hat leg 1, ms", 2), ("pole0", "ticks with x-hat = 0 and B > 0, leg 0", 0),
          ("pole1", "ticks with x-hat = 0 and B > 0, leg 1", 0), ("occ", "store occupancy", 0), ("cap", "store cap", 0), ("free", "free store (cap - occ)", 0),
          ("at_cap", "late ticks at cap", 2), ("qcwnd0", "quinn cwnd leg 0, dgr (bytes/1248)", 0), ("qcwnd1", "quinn cwnd leg 1, dgr", 0),
          ("infl0", "engine infl leg 0", 0), ("infl1", "engine infl leg 1", 0),
          ("h_L0", "[HOFF] reserve L leg 0, ms", 2), ("h_L1", "[HOFF] reserve L leg 1, ms", 2), ("h_tau_o0", "  tau_o, ms", 2), ("h_tau_p0", "  tau_p, ms", 2),
          ("h_l_o0", "  l_o leg 0, ms", 2), ("h_l_p0", "  l_p, ms", 2), ("h_beta0", "[HOFF] beta leg 0", 1), ("h_beta1", "[HOFF] beta leg 1", 1),
          ("h_B0", "[HOFF] B p50 leg 0", 0), ("h_B1", "[HOFF] B p50 leg 1", 0), ("h_hb0", "[HOFF] hand_bind leg 0", 2), ("h_hb1", "[HOFF] hand_bind leg 1", 2),
          ("h_starve0", "[HOFF] starve leg 0", 3), ("h_starve1", "[HOFF] starve leg 1", 3)]


def fmt(v, d):
    return "-" if v is None else f"{v:.{d}f}"


def main():
    rows_dir, nbytes, arms = sys.argv[1], float(sys.argv[2]), sys.argv[3:]
    per = {}
    for arm in arms:
        fs = sorted(glob.glob(f"{rows_dir}/c8-100@def-{arm}Wdyn-s*-r1-a1-all.log"))
        per[arm] = [(re.search(r"-s(\d+)-r1", f)[1], row(f, nbytes)) for f in fs]
    print("## witnesses per row (seed: outcome, [GATES] RWM_HOFF_GATE / RWM_STORE_PATH_POOL / RWM_STORE, [FSCC] quic_cc, [QCC] lines, [HOFF] gate=on / gate=off lines)")
    for arm in arms:
        for s, r in per[arm]:
            print(f"{arm} s{s}: {r['outcome']} virt {r['virt']:.1f}s gate={r['gate_echo']} pool={r['pool_echo']} store={r['store_echo']} cc={r['fscc']} qcc={r['qcc_lines']} hoff_on={r['gate_on_lines']} hoff_off={r['gate_off_lines']}")
    print("\n## per-arm median [min, max] over completed rows (late window 5 s <= t <= last - 2 s)")
    print("| field | " + " | ".join(f"{a} (n = {sum(r['outcome'] == 'client_ok' for _, r in per[a])})" for a in arms) + " |")
    print("|---|" + "---|" * len(arms))
    for k, name, d in FIELDS:
        cells = []
        for a in arms:
            v = [r.get(k) for _, r in per[a] if r["outcome"] == "client_ok" and r.get(k) is not None]
            cells.append("-" if not v else f"{fmt(st.median(v), d)} [{fmt(min(v), d)}, {fmt(max(v), d)}]")
        print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
