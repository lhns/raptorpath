"""Host re-read of the stored c8-100 Bulk rows for c8-delay-law.md (54b, 56, 69c1 G3, 70a).

usage (repo root): python3 -I docs/derivations/c8-delay-law/reread.py [--rows]
Reads the committed archives only (diag-ld members; the smoke rows are skipped). Per row, two windows of client
[DIAG] ticks (250 ms, so tick means are time means), both inside the source phase (sent < the row's final sent):
  SRC   every source-phase tick (the scorer's window, waits.row_readout).
  PLAT  the plateau statistic, fixed before any number was computed: source-phase ticks with t >= 25 s and
        t <= (last source tick - 2 s). Drift gauge: dfrac = (mean D over PLAT's second half - first half) / mean D.
        A row is "on plateau" if |dfrac| <= 0.15. Rows with fewer than 20 PLAT ticks have no PLAT values.
Per window: D (in-order delay, s), C (cap), pin, r (source seqs/s), F = sum_x r_x*E_x and its wire part
FW = sum_x r_x*W_x and send-queue part FQ = F - FW (r_x: quinn tx datagrams/s; E_x echo RTT; W_x wire RTT),
room = C - F, E0/E1/W0/W1 (s), the repair counters (fp/on, retx) as deltas, and sack_atcap over the window's
[SACKI] intervals (each [SACKI] line is stamped with the preceding [DIAG] tick's t).
p is the row's [TRUTH] wire loss (lost / egress, both legs); lost0/lost1 the per-leg [TRUTH] lost counts.
"""
import os, re, statistics as st, sys, tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bbrrs-c8-delay"))
import waits  # noqa: E402

RAW = os.path.join(HERE, "..", "..", "l1-raw")
SETS = [  # (label, archive, member must contain, arm rename)
    ("54b", "s54/rep54b-diag-ld.tgz", "diag-ld/", {}),
    ("56", "s56/rep56-diag-ld.tgz", "diag-ld/", {}),
    ("69c1", "bbrrs69c/69c1/g3/diag-ld.tgz", "diag-ld/", {"BASE": "B69", "CAND": "R69", "Z": "Z69"}),
    ("70a", "s70/run70a.tgz", "rep70a/diag-ld/", {}),
]
FPON = re.compile(r" fp/on((?: p\d:\d+/\d+)+)\]")
RETX = re.compile(r"\bretx=(\d+)")
MPR = re.compile(r"mpr\[rep=(\d+) seqs=(\d+) fired=(\d+) .*? age=(\d+)ms")
QCW = re.compile(r" p(\d):infl=.*? qcwnd=(\d+)")
HOLD = re.compile(r"^\[HOLD\] site=sender path=(\d) .*?age_n=(\d+) .*?age_p50_us=(\d+)")
TRUTH = re.compile(r"\[TRUTH\] leg=(\d) .*?egress_dgrams=(\d+) .*? lost=(\d+)")
SKB = re.compile(r"\[TRUTH\] leg=(\d) .*?egress_dgrams=(\d+) .*?netem_dropped_skbs=(\d+)")
SACKI = re.compile(r"^\[SACKI\] reports=(\d+) ranges=(\d+)")


def load(path, must):
    rows = {}
    with tarfile.open(path) as tf:
        for mem in tf.getmembers():
            if not (mem.isfile() and must in mem.name):
                continue
            m = waits.NAME.search(mem.name)
            if m and m[1] == "c8-100":
                txt = tf.extractfile(mem).read().decode("utf-8", "replace")
                rows.setdefault((m[2], m[3], int(m[4])), {})[m[6]] = [waits.ANSI.sub("", x) for x in txt.splitlines()]
    return rows


def extras(cli):
    """Per [DIAG] tick: fp/on counters and retx; [SACKI] (t, reports, ranges) stamped with the last tick's t."""
    ex, sk, t = [], [], None
    for ln in cli:
        if ln.startswith("[DIAG]"):
            mt, mc = waits.T.search(ln), waits.CUM.search(ln)
            if not (mt and mc):
                continue
            t = float(mt[1])
            f = FPON.search(ln)
            fp = {int(a): (int(b), int(c)) for a, b, c in re.findall(r"p(\d):(\d+)/(\d+)", f[1])} if f else {}
            rx, mp = RETX.search(ln), MPR.search(ln)
            qc = {}
            for seg in re.split(r" (?=p\d:infl=)", ln)[1:]:
                m = re.match(r"p(\d):infl=.*?qcwnd=(\d+)", seg)
                if m:
                    qc[int(m[1])] = int(m[2])
            ex.append({"fp": fp, "retx": int(rx[1]) if rx else None, "mpr": tuple(map(int, mp.groups())) if mp else None, "qc": qc})
        elif t is not None:
            m = SACKI.match(ln)
            if m:
                sk.append((t, int(m[1]), int(m[2])))
    return ex, sk


def window(tk, D, ex, sk, idx):
    if len(idx) < 20:
        return None
    o = {}
    o["D"] = st.fmean(D[k] for k in idx) / 1e3
    o["C"] = st.fmean(tk[k]["cap"] for k in idx)
    o["pin"] = st.fmean(1.0 if tk[k]["store"] >= tk[k]["cap"] else 0.0 for k in idx)
    a, b = idx[0], idx[-1]
    dt = tk[b]["t"] - tk[a]["t"]
    o["r"] = (tk[b]["sent"] - tk[a]["sent"]) / dt
    acc = {k: [] for k in ("Fb", "E0", "E1", "W0", "W1", "B0", "B1", "Emax")}
    sums = {k: 0.0 for k in ("F0", "F1", "FW0", "FW1", "n0", "n1")}
    for k in idx:
        if k == 0:
            continue
        x, y = tk[k], tk[k - 1]
        d = x["t"] - y["t"]
        if d <= 0:
            continue
        fb = 0.0
        for i in (0, 1):
            v, u = x["leg"].get(i, {}), y["leg"].get(i, {})
            if "tx" in v and "tx" in u and "E" in v:
                n = v["tx"] - u["tx"]
                fb += n / d * v["E"] / 1e3  # waits.py's per-tick rate: biased, t= is printed to 0.1 s on 250 ms ticks
                sums[f"F{i}"] += n * v["E"] / 1e3
                sums[f"FW{i}"] += n * v["W"] / 1e3
                sums[f"n{i}"] += n
                acc[f"E{i}"].append(v["E"] / 1e3)
                acc[f"W{i}"].append(v["W"] / 1e3)
                acc[f"B{i}"].append(v.get("B", 0))
        acc["Fb"].append(fb)
        es = [x["leg"][i]["E"] / 1e3 for i in (0, 1) if "E" in x["leg"].get(i, {})]
        if es:
            acc["Emax"].append(max(es))
    for k, v in acc.items():
        o[k] = st.fmean(v) if v else None
    T = tk[b]["t"] - tk[idx[0] - 1 if idx[0] > 0 else idx[0]]["t"]
    for i in (0, 1):
        o[f"F{i}"], o[f"FW{i}"], o[f"r{i}"] = sums[f"F{i}"] / T, sums[f"FW{i}"] / T, sums[f"n{i}"] / T
        o[f"FQ{i}"] = o[f"F{i}"] - o[f"FW{i}"]
    o["F"], o["FW"] = o["F0"] + o["F1"], o["FW0"] + o["FW1"]
    o["FQ"] = o["F"] - o["FW"]
    o["O"] = st.fmean(tk[k]["store"] for k in idx)
    for i in (0, 1):  # quinn's congestion window in datagrams (1 200 B), against the leg's wire occupancy r_x*W_x
        q = [ex[k]["qc"][i] for k in idx if i in ex[k]["qc"]]
        o[f"qcw{i}"] = st.fmean(q) / 1200 if q else None
    o["room"] = o["O"] - o["F"]          # the identity reads the logged outstanding (win= numerator)
    o["roomC"] = o["C"] - o["F"]
    o["roomb"] = o["C"] - o["Fb"]        # the scorer's room_rt (cap minus the biased F)
    ea, eb = ex[a], ex[b]
    o["retx"] = (eb["retx"] - ea["retx"]) / dt if eb["retx"] is not None and ea["retx"] is not None else None
    for i in (0, 1):
        o[f"lostrep{i}"] = (eb["fp"].get(i, (0, 0))[0] - ea["fp"].get(i, (0, 0))[0]) / dt
        o[f"on{i}"] = (eb["fp"].get(i, (0, 0))[1] - ea["fp"].get(i, (0, 0))[1]) / dt
    if ea["mpr"] and eb["mpr"] and eb["mpr"][0] > ea["mpr"][0]:
        nrep = eb["mpr"][0] - ea["mpr"][0]
        o["seqs_per_rep"] = (eb["mpr"][1] - ea["mpr"][1]) / nrep
        o["fired_per_rep"] = (eb["mpr"][2] - ea["mpr"][2]) / nrep
        o["gap_rep_rate"] = nrep / dt
        df = eb["mpr"][2] - ea["mpr"][2]
        # mpr age= is the cumulative mean live-flight age at fire (ms, integer); window mean from the sums
        o["fire_age"] = (eb["mpr"][3] * eb["mpr"][2] - ea["mpr"][3] * ea["mpr"][2]) / df / 1e3 if df > 0 else None
    t0, t1 = tk[a]["t"], tk[b]["t"]
    s = [z for z in sk if t0 <= z[0] <= t1]
    per = [(g2 - g1) / (r2 - r1) for (_, r1, g1), (_, r2, g2) in zip(s, s[1:]) if r2 > r1]
    o["sack_atcap"] = sum(1 for q in per if q >= waits.MAX_SACK_RANGES - 1) / len(per) if per else None
    o["rep_rate"] = (s[-1][1] - s[0][1]) / (s[-1][0] - s[0][0]) if len(s) > 1 and s[-1][0] > s[0][0] else None
    h = len(idx) // 2
    d1, d2 = st.fmean(D[k] for k in idx[:h]), st.fmean(D[k] for k in idx[h:])
    o["dfrac"] = (d2 - d1) / (o["D"] * 1e3) if o["D"] > 0 else None
    o["t0"], o["t1"] = t0, t1
    return o


def row(r):
    tk = waits.ticks(r["c"])
    D = waits.inorder(tk)
    ex, sk = extras(r["c"])
    assert len(ex) == len(tk)
    last = tk[-1]["sent"]
    src = [k for k, x in enumerate(tk) if D[k] is not None and x["sent"] < last and x["cap"] and x["infl"] is not None]
    tend = tk[src[-1]]["t"] if src else 0
    plat = [k for k in src if tk[k]["t"] >= 25.0 and tk[k]["t"] <= tend - 2.0]
    truth = {int(a): (int(b), int(c)) for a, b, c in TRUTH.findall(" ".join(r.get("drv", [])))}
    p = sum(v[1] for v in truth.values()) / max(1, sum(v[0] for v in truth.values())) if truth else None
    out = {"p": p, "lost0": truth.get(0, (0, 0))[1], "lost1": truth.get(1, (0, 0))[1],
           "p0": truth[0][1] / truth[0][0] if 0 in truth else None, "p1": truth[1][1] / truth[1][0] if 1 in truth else None,
           "tend": tend}
    for a, e, d in SKB.findall(" ".join(r.get("drv", []))):
        out[f"skb_drop_per_dgram{a}"] = int(d) / int(e)  # netem drops skbs: loss EVENTS per egress datagram
    su = dict(waits.KV.findall(waits.last(r.get("s", []), "[SUCC]")))
    out["sp_p50"] = float(su["sp_p50_us"]) / 1e6 if su.get("sp_p50_us", "-") != "-" else None
    for m in (HOLD.match(x) for x in r["c"]):
        if m:
            out[f"hold_age{m[1]}"] = int(m[3]) / 1e6
    for name, idx in (("SRC", src), ("PLAT", plat)):
        w = window(tk, D, ex, sk, idx)
        if w:
            out.update({f"{name}.{k}": v for k, v in w.items()})
    return out


def all_rows():
    res = {}
    for lab, arc, must, ren in SETS:
        rows = load(os.path.join(RAW, arc), must)
        for (arm, seed, rep), v in sorted(rows.items()):
            if "c" in v:
                res[(lab, ren.get(arm, arm), seed, rep)] = row(v)
    return res


COLS = ["D", "C", "O", "F", "Fb", "FW", "FQ", "FQ0", "FQ1", "B0", "B1", "room", "roomC", "roomb", "r", "r0", "r1", "FW0", "FW1", "qcw0", "qcw1", "E0", "E1", "W0", "W1",
        "retx", "on0", "on1", "fire_age", "seqs_per_rep", "fired_per_rep", "gap_rep_rate", "sack_atcap", "pin", "dfrac"]


def fmt(v):
    return "-" if v is None else (f"{v:.3f}" if abs(v) < 10 else f"{v:.0f}")


def main():
    res = all_rows()
    arms = {}
    for k, o in res.items():
        arms.setdefault((k[0], k[1]), []).append((k, o))
    for win in ("SRC", "PLAT"):
        print(f"\n== {win}: arm medians (n = rows with the window); D, E, W in s; F, room in seqs; rates per s")
        print(f"{'set':<5}{'arm':<8}{'n':>3}" + "".join(f"{c:>10}" for c in COLS) + f"{'p':>8}{'plat_ok':>8}")
        for (lab, arm), lst in arms.items():
            os_ = [o for _, o in lst if o.get(f"{win}.D") is not None]
            if not os_:
                print(f"{lab:<5}{arm:<8}{0:>3}")
                continue
            med = lambda c: (lambda v: st.median(v) if v else None)([o[f"{win}.{c}"] for o in os_ if o.get(f"{win}.{c}") is not None])
            ok = sum(1 for o in os_ if o.get(f"{win}.dfrac") is not None and abs(o[f"{win}.dfrac"]) <= 0.15)
            print(f"{lab:<5}{arm:<8}{len(os_):>3}" + "".join(f"{fmt(med(c)):>10}" for c in COLS)
                  + f"{st.median(o['p'] for o in os_):>8.4f}{ok:>5}/{len(os_)}")
    if "--rows" in sys.argv:
        print("\n== rows (PLAT)")
        for k, o in sorted(res.items()):
            print(" ".join(map(str, k)), " ".join(f"{c}={fmt(o.get('PLAT.' + c))}" for c in COLS))


if __name__ == "__main__":
    main()
