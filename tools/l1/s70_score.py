#!/usr/bin/env python3
"""Status 70: row readouts and the scorer of plan 70a (docs/derivations/reg-c8-store-place.md): stage A (c8-100, store pool x controller) and stage C (c2-100, bbr_rs under a binding static store).
Tables and witnesses are plan70.py's.

    s70_score.py smoke70 <70a|70r> <smoke.log>        the smoke / rehearsal check: every row LIVE with its witnesses, every readout field non-null (REHEARSAL-PASS / FAIL on 70r)
    s70_score.py score70 70a <ld.log> [<repl.log>]    per-row readouts (one line per row), the per-arm tables, then the clauses and the labels

`row_metrics` runs at row time (place38_parse hook) and the result rides in the ledger row (`t70`); the scorer reads only the ledger. Stage A's in-order delay and hole-room readouts are
docs/derivations/bbrrs-c8-delay/waits.py's (loaded by path, as docs/derivations/full-store-holes/vm_read.py does). Stage C's pin share is read directly off the client [DIAG] ticks (waits.py's
pin_src needs a loss rate and two paths; it does not apply at c2). A reported readout never voids a row."""
import importlib.util
import os
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan70  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ANSI = re.compile(r"\x1b\[[0-9;]*m")
WARM_S = 2.0                                  # bind-gauge readings start here
LINK_BPS = 12.5e6                             # the c2 link rate, B/s (store-holding-time/bind.py)
MAX_CWND = 10000                              # PathState::MAX_CWND (raptorpath/src/scheduler/path.rs)

# ── stage A clause constants (the registration's numbers) ──
MIN_ROWS = 4                                  # an arm with fewer scored rows is UNSCORED
A1_BAND, A2_BAND, A3_BAND, A4_BAND, A5_BAND = (0.9, 2.3), (2.6, 4.3), (1.3, 2.3), (0.7, 1.3), (0.8, 1.4)
KAPPA_BAND, ROOM_KAPPA_MIN = (1.05, 1.30), 300.0
ROOM_BAND_P1536 = (270.0, 620.0)
F4_MAX = 1.4
STORED = {"P2048 D": (3.7, 4.9), "P1024 D": (0.75, 1.0), "P1024/P2048 goodput": (1.05, 1.11), "RP2048 D": (6.0, 6.9)}
CONTROL_F_RT, CONTROL_F_REL = 2383.0, 0.15
# ── stage C clause constants ──
C_REF_N, C_BIND_NS, C_REPORT_ONLY = 512, (64, 96, 128), (160,)
C_REF_Q = (0.95, 1.10)
C_BIND_GP_MAX = 0.90      # a test arm binds iff its LATE goodput is <= 0.90 x the reference arm's (the store throttles delivery); the pin share does not separate at c2 (§27 rows: 0.50-0.79 at every n)
C_HONEST_Q, C_CIRC_Q64_MAX, C_CIRC_RATIO = (0.90, 1.10), 0.90, (0.90, 1.10)
C_MIN_BINDING = 2
C_PREDICTED = {64: (0.35, 0.53), 96: (0.53, 0.79), 128: (0.70, 1.06)}

A_FIELDS = ("D", "Csrc", "F_rt", "room_rt", "kappa", "pin_src", "sack_atcap", "sp_p50", "r_src", "p_loss", "gp", "cpu_cli", "cpu_srv", "sumcap_pin",
            "rtp_min0", "rtp_min1", "rtp_med0", "rtp_med1", "reseed_t0", "reseed_t1", "t_src", "completion", "gp_src", "drain_s", "legdrop", "scw_max0", "scw_max1")
C_FIELDS = ("gp", "gp_late", "pin_src", "cpu_cli", "cpu_srv", "scw_max0")
QCC_FIELDS = ("Q", "qal_stamps", "qal_bubbles", "qal_rej")
ALL_FIELDS = A_FIELDS + QCC_FIELDS + ("gp_late", "pin_src_by")


def _waits():
    p = os.path.join(ROOT, "docs", "derivations", "bbrrs-c8-delay", "waits.py")
    spec = importlib.util.spec_from_file_location("waits_by_path", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def med(v):
    v = [x for x in v if x is not None]
    return st.median(v) if v else None


# ── per-row parsing ──
_T = re.compile(r"\[DIAG\] t=([\d.]+)s")
_WIN = re.compile(r"\bwin=(\d+)/(\d+)")
_LEGSEG = re.compile(r"^p(\d):infl=")
_RTT = re.compile(r" rtt=(\d+)/wrtt=(\d+)/rtp(\d+)ms")
_SCW = re.compile(r" scw=(\d+)")
_SUMCAP_PIN = re.compile(r"^\[SUMCAP\].*? pin=([\d.]+)")
_QCC_T = re.compile(r"^\[QCC\] t=([\d.]+)s")
_QBW = re.compile(r"\bp(\d):qm=\w+ qrt_us=\d+ qsr_us=\d+ qbw=(\d+)")
_QAL = re.compile(r"\bqal=(\d+)/(\d+)/(\d+)")
_GOOD = re.compile(r"\[DIAG\] t=([\d.]+)s .*? good=([\d.]+)Mbit")
_MBPS = re.compile(r'"mean_mbps":\s*([\d.]+)')


def diag_ticks(cli):
    """[{t, win, cap, legs: {i: {rtp, scw}}}] of the client [DIAG] lines."""
    out = []
    for ln in cli:
        if not ln.startswith("[DIAG]"):
            continue
        mt = _T.search(ln)
        if not mt:
            continue
        mw = _WIN.search(ln)
        d = {"t": float(mt.group(1)), "win": int(mw.group(1)) if mw else None, "cap": int(mw.group(2)) if mw else None, "legs": {}}
        for seg in re.split(r" (?=p\d:infl=)", ln)[1:]:
            ms = _LEGSEG.match(seg)
            if not ms:
                continue
            m, s = _RTT.search(seg), _SCW.search(seg)
            d["legs"][int(ms.group(1))] = {"rtp": float(m.group(3)) if m else None, "scw": int(s.group(1)) if s else None}
        out.append(d)
    return out


def qcc_series(cli):
    """[(t, {leg: qbw B/s}, (stamps, bubbles, rejected) | None)] of the client [QCC] lines."""
    out = []
    for ln in cli:
        m = _QCC_T.match(ln)
        if m:
            q = _QAL.search(ln)
            out.append((float(m.group(1)), {int(i): int(b) for i, b in _QBW.findall(ln)}, tuple(int(x) for x in q.groups()) if q else None))
    return out


def reseed(tk, leg):
    """The t of the largest upward step of rtp between consecutive ticks of one leg."""
    pts = [(d["t"], d["legs"][leg]["rtp"]) for d in tk if leg in d["legs"] and d["legs"][leg]["rtp"] is not None]
    best, bt = None, None
    for (t0, a), (t1, b) in zip(pts, pts[1:]):
        if b - a > 0 and (best is None or b - a > best):
            best, bt = b - a, t1
    return bt


def row_metrics(cli, srv, drv, nbytes=None, cell="c8-100", arm=None, mbps=None, cpu_cli=None, cpu_srv=None, seconds=None):
    """One row's readouts (the module docstring's list). Never raises on a missing field: missing = None."""
    cli = [ANSI.sub("", x) for x in cli]
    out = {k: None for k in ALL_FIELDS}
    m = _MBPS.search(" ".join(drv))
    out["gp"] = float(m.group(1)) if m else mbps
    out["cpu_cli"], out["cpu_srv"] = cpu_cli, cpu_srv
    tk = diag_ticks(cli)
    late = [d for d in tk if d["t"] >= WARM_S]
    for i in (0, 1):
        v = [d["legs"][i]["scw"] for d in late if i in d["legs"] and d["legs"][i]["scw"] is not None]
        out[f"scw_max{i}"] = (sum(1 for x in v if x == MAX_CWND) / len(v)) if v else None
    gl = [float(m.group(2)) for ln in cli for m in [_GOOD.match(ln)] if m and float(m.group(1)) >= 5.0]
    out["gp_late"] = med(gl)      # LATE goodput: the [DIAG] good= median over t >= 5 s, the same window as Q
    qs = qcc_series(cli)
    q0 = [b[0] for t, b, _ in qs if t >= 5.0 and 0 in b]
    out["Q"] = med(q0) / LINK_BPS if q0 else None
    last = next((a for t, b, a in reversed(qs) if a), None)
    out["qal_stamps"], out["qal_bubbles"], out["qal_rej"] = last if last else (None, None, None)
    if cell == plan70.C2:
        pin = [1.0 if d["win"] >= d["cap"] else 0.0 for d in late if d["win"] is not None and d["cap"]]
        out["pin_src"], out["pin_src_by"] = (st.fmean(pin) if pin else None), "diag-win>=cap"
        return out
    w = _waits()
    o = w.row_readout({"c": cli, "s": [ANSI.sub("", x) for x in srv], "drv": list(drv)})
    for k in ("Csrc", "F_rt", "room_rt", "kappa", "pin_src", "sack_atcap", "r_src", "p_loss", "sp_p50"):
        out[k] = o.get(k)
    out["pin_src_by"] = "waits"
    out["D"] = o["D"] / 1e3 if o.get("D") is not None else None
    pins = [float(m.group(1)) for ln in cli for m in [_SUMCAP_PIN.match(ln)] if m]
    out["sumcap_pin"] = pins[-1] if pins else None
    for i in (0, 1):
        rp = [d["legs"][i]["rtp"] for d in tk if i in d["legs"] and d["legs"][i]["rtp"] is not None]
        out[f"rtp_min{i}"], out[f"rtp_med{i}"], out[f"reseed_t{i}"] = (min(rp) if rp else None), med(rp), reseed(tk, i)
    wt = w.ticks(cli)
    if wt:
        top = max(x["sent"] for x in wt)
        t_src = next(x["t"] for x in wt if x["sent"] == top)
        comp = seconds if seconds else wt[-1]["t"]
        out["t_src"], out["completion"] = t_src, comp
        out["gp_src"] = (nbytes * 8 / t_src / 1e6) if (nbytes and t_src) else None
        out["drain_s"] = comp - t_src
    else:
        out["completion"] = seconds
    out["legdrop"] = plan70.legdrop_ticks(cli)
    return out


def needed_fields(arm, cell):
    if cell == plan70.C2:
        return C_FIELDS + QCC_FIELDS
    return A_FIELDS + (QCC_FIELDS if plan70.arm_rs(arm) else ())


def null_fields(t70, arm, cell):
    """The readout fields of a row that are None (Q / qal count on controller rows with a [QCC] block)."""
    return [k for k in needed_fields(arm, cell) if not t70 or t70.get(k) is None]


# ── ledger side ──
def f(v, nd=3):
    if v is None:
        return "-"
    return f"{v:.{nd}f}" if abs(v) < 100 else f"{v:.0f}"


def load_rows(paths):
    import place38_parse as pp
    return pp.rows_of(paths)


def scored(rows):
    """The rows the arms are scored on: LIVE and not a DNF (a replaced VOID row stays in the ledger and is skipped here)."""
    return [r for r in rows if r.get("status") == "LIVE" and not r.get("dnf") and r.get("t70")]


def row_line(r):
    t = r.get("t70") or {}
    flds = " ".join(f"{k}={f(t.get(k)) if k != 'pin_src_by' else (t.get(k) or '-')}" for k in ALL_FIELDS)
    return f"ROW70 {r['cell']} {r['arm']} s{r['seed']} r{r['rep']} status={r.get('status')} dnf={int(bool(r.get('dnf')))} problems={','.join(r.get('problems') or []) or '-'} {flds}"


def arm_stats(rows, arms, key):
    """{arm: {n, med, per_seed, vals}} of t70[key] (a field name or a function of the row) over the scored rows."""
    get = key if callable(key) else (lambda r: r["t70"].get(key))
    out = {}
    for a in arms:
        rs = [r for r in scored(rows) if r["arm"] == a and get(r) is not None]
        seeds = sorted({r["seed"] for r in rs})
        out[a] = {"n": len(rs), "med": med([get(r) for r in rs]), "per_seed": {s: med([get(r) for r in rs if r["seed"] == s]) for s in seeds},
                  "vals": [(r["seed"], r["rep"], get(r)) for r in sorted(rs, key=lambda x: (int(x["rep"]), x["seed"]))]}
    return out


def arm_table(rows, arms, key, title, nd=3):
    out = [f"ARMTABLE70 {title}"]
    stt = arm_stats(rows, arms, key)
    for a in arms:
        s = stt[a]
        ps = " ".join(f"s{k}={f(v, nd)}" for k, v in s["per_seed"].items()) or "-"
        vs = " ".join(f"s{sd}r{rp}={f(v, nd)}" for sd, rp, v in s["vals"]) or "-"
        out.append(f"  {a:<8} n={s['n']} median={f(s['med'], nd)} per-seed [{ps}] per-rep [{vs}]")
    return out, stt


def inband(v, band):
    return v is not None and band[0] <= v <= band[1]


def verdict(v, band):
    return "UNSCORED" if v is None else ("PASS" if inband(v, band) else "FAIL")


def edge(vals, band):
    """EDGE iff two or more per-seed values fall on opposite sides of a band edge (the verdict stays the pooled median's)."""
    v = [x for x in vals if x is not None]
    return len(v) >= 2 and any(x < band[0] or x > band[1] for x in v) and any(band[0] <= x <= band[1] for x in v)


def ok_med(stt, a):
    return stt[a]["med"] if stt[a]["n"] >= MIN_ROWS else None


# ── stage A ──
def score_a(rows):
    arms = list(plan70.ARMS_A)
    out = []
    tabs = {}
    for k, ttl, nd in (("D", "D (s), in-order delay mean", 3), ("gp", "goodput (Mbit/s)", 1), ("room_rt", "room_rt", 0), ("kappa", "kappa", 3), ("F_rt", "F_rt", 0),
                       ("pin_src", "BIND pin_src (share of source ticks with the store at its cap)", 3), ("sumcap_pin", "BIND [SUMCAP] pin= (cap-clamp bind fraction)", 3),
                       ("scw_max0", "BIND MAX_CWND share, path 0 (scw == 10000, ticks t >= 2 s)", 3), ("scw_max1", "BIND MAX_CWND share, path 1", 3),
                       ("gp_src", "goodput over the source phase (Mbit/s)", 1), ("drain_s", "drain seconds after the source phase", 1), ("cpu_cli", "CPU client", 1), ("cpu_srv", "CPU server", 1),
                       ("rtp_min0", "G-RTT min rtp leg 0 (ms)", 1), ("rtp_min1", "G-RTT min rtp leg 1 (ms)", 1), ("reseed_t0", "G-RTT reseed t leg 0 (s)", 1), ("reseed_t1", "G-RTT reseed t leg 1 (s)", 1)):
        lines, tabs[k] = arm_table(rows, arms, k, ttl, nd)
        out += lines
    dm = {a: ok_med(tabs["D"], a) for a in arms}
    rm = {a: ok_med(tabs["room_rt"], a) for a in arms}
    cl = {"A1": verdict(dm["P1536"], A1_BAND), "A2": verdict(dm["RP1536"], A2_BAND)}
    diff = dm["RP1536"] - dm["P1536"] if dm["RP1536"] is not None and dm["P1536"] is not None else None
    cl["A3"] = verdict(diff, A3_BAND)
    cl["A4"] = verdict(dm["RP1024"], A4_BAND)
    ratio = dm["RP1024"] / dm["P1024"] if dm["RP1024"] is not None and dm["P1024"] else None
    cl["A5"] = verdict(ratio, A5_BAND)
    kap, kap_fail = [], []
    for a in arms:
        if rm[a] is not None and rm[a] > ROOM_KAPPA_MIN:
            km = med([r["t70"]["kappa"] for r in scored(rows) if r["arm"] == a and r["t70"].get("kappa") is not None and (r["t70"].get("room_rt") or 0) > ROOM_KAPPA_MIN])
            kap.append((a, km))
            if km is None or not inband(km, KAPPA_BAND):
                kap_fail.append((a, km))
    cl["A6"] = "UNSCORED" if not kap else ("FAIL" if kap_fail else "PASS")
    fal = {"F1": bool(dm["P1536"] is not None and not inband(dm["P1536"], A1_BAND) and inband(rm["P1536"], ROOM_BAND_P1536)),
           "F2": bool(kap_fail), "F3": bool(diff is not None and (diff < 0 or not inband(diff, A3_BAND))), "F4": bool(ratio is not None and ratio > F4_MAX)}
    out.append("CLAUSES70A (arm medians over scored rows; an arm under %d scored rows is UNSCORED)" % MIN_ROWS)
    ps = {a: tabs["D"][a]["per_seed"] for a in arms}

    def per_seed(a, b, fn):
        return [fn(ps[a][s_], ps[b][s_]) for s_ in ps[a] if s_ in ps[b] and ps[a][s_] is not None and ps[b][s_]]

    pin = ok_med(tabs["sumcap_pin"], "P1536")
    prem = "" if pin is None or pin >= 0.7 else f" PREMISE-PIN-FAILED ([SUMCAP] pin={f(pin)} < 0.7 on P1536)"
    ed = {"A1": edge(list(ps["P1536"].values()), A1_BAND), "A2": edge(list(ps["RP1536"].values()), A2_BAND), "A4": edge(list(ps["RP1024"].values()), A4_BAND),
          "A3": edge(per_seed("RP1536", "P1536", lambda x, y: x - y if y is not None else None), A3_BAND), "A5": edge(per_seed("RP1024", "P1024", lambda x, y: x / y), A5_BAND)}
    out.append(f"  A1 P1536 D in {A1_BAND}: D={f(dm['P1536'])} {cl['A1']}{' EDGE' if ed['A1'] else ''}{prem}")
    out.append(f"  A2 RP1536 D in {A2_BAND}: D={f(dm['RP1536'])} {cl['A2']}{' EDGE' if ed['A2'] else ''}")
    out.append(f"  A3 RP1536 - P1536 in {A3_BAND}: {f(diff)} {cl['A3']}{' EDGE' if ed['A3'] else ''}")
    out.append(f"  A4 RP1024 D in {A4_BAND}: D={f(dm['RP1024'])} {cl['A4']}{' EDGE' if ed['A4'] else ''}")
    out.append(f"  A5 RP1024 / P1024 D in {A5_BAND}: {f(ratio)} {cl['A5']}{' EDGE' if ed['A5'] else ''}")
    out.append(f"  A6 kappa in {KAPPA_BAND} where median room_rt > {ROOM_KAPPA_MIN:g}: " + (" ".join(f"{a}={f(k)}" for a, k in kap) or "no arm qualifies") + f" {cl['A6']}")
    for k, txt in (("F1", f"P1536 D outside {A1_BAND} with median room_rt in {ROOM_BAND_P1536}"), ("F2", "an arm with room > 300 has kappa outside the band"),
                   ("F3", f"RP1536 - P1536 outside {A3_BAND} or negative"), ("F4", f"RP1024/P1024 D above {F4_MAX}")):
        out.append(f"  FALSIFIER {k} {txt}: {'FIRED' if fal[k] else 'NOT'}")
    if dm["P1536"] is None or dm["RP1536"] is None:
        label = "UNSCOREABLE"
    elif any(fal.values()):
        label = "ROOM-REFUTED"
    elif all(v == "PASS" for v in cl.values()):
        label = "ROOM-CONFIRMED"
    elif not inband(rm["P1536"], ROOM_BAND_P1536):
        label = "NEEDS-MORE-ROOM"
    else:
        label = "ROOM-PARTIAL (" + ",".join(k for k, v in cl.items() if v != "PASS") + ")"
    out.append(f"LABEL70A {label}")
    g = {a: ok_med(tabs["gp"], a) for a in arms}

    def ratio_(a, b):
        return g[a] / g[b] if g[a] is not None and g[b] else None
    out.append("REPORTED70A goodput ratios: " + " ".join(f"{a}/{b}={f(ratio_(a, b))}" for a, b in (("P1536", "P2048"), ("P1024", "P2048"), ("RP2048", "P2048"), ("RP1536", "P1536"), ("RP1024", "P1024"))))
    out.append("REPORTED70A controls vs stored: " + " ".join(
        f"{k}: {f(v)} in {STORED[k]}={'yes' if inband(v, STORED[k]) else ('-' if v is None else 'NO')}" for k, v in
        (("P2048 D", dm["P2048"]), ("P1024 D", dm["P1024"]), ("P1024/P2048 goodput", ratio_("P1024", "P2048")), ("RP2048 D", dm["RP2048"]))))
    fm = ok_med(tabs["F_rt"], "P2048")
    ok = fm is not None and abs(fm / CONTROL_F_RT - 1) <= CONTROL_F_REL
    out.append(f"CONTROL-INPUT P2048 median F_rt={f(fm)} vs stored {CONTROL_F_RT:g} (+-{CONTROL_F_REL:.0%}): {'WITHIN' if ok else ('UNSCORED' if fm is None else 'CONTROL-INPUT-MOVED')}"
               + ("" if ok or fm is None else " (each test arm's predicted D is to be re-derived from the session's own F and r*p; the clauses scored literally)"))
    return out, label


# ── stage C ──
def score_c(rows):
    arms = ["BRS%d" % n for n in plan70.NS_C]
    out = []
    lines, qt = arm_table(rows, arms, "Q", "Q = median client [QCC] p0 qbw (t >= 5 s) / 12.5e6 B/s", 3)
    out += lines
    lines, _ = arm_table(rows, arms, "gp", "goodput, whole row (Mbit/s, reported)", 1)
    out += lines
    lines, gt = arm_table(rows, arms, "gp_late", "LATE goodput g: [DIAG] good= median, t >= 5 s (Mbit/s)", 1)
    out += lines
    lines, pt = arm_table(rows, arms, "pin_src", "BIND pin_src (share of client [DIAG] ticks t >= 2 s with win numerator >= denominator)", 3)
    out += lines
    lines, bt = arm_table(rows, arms, "qal_bubbles", "qal bubbles (2nd field of the last [QCC] qal=stamps/bubbles/rejected)", 0)
    out += lines
    lines, _ = arm_table(rows, arms, "qal_stamps", "qal stamps", 0)
    out += lines
    lines, _ = arm_table(rows, arms, "qal_rej", "qal rejected", 0)
    out += lines
    lines, _ = arm_table(rows, arms, "scw_max0", "BIND MAX_CWND share, path 0 (scw == 10000, ticks t >= 2 s)", 3)
    out += lines
    lines, _ = arm_table(rows, arms, "cpu_cli", "CPU client", 1)
    out += lines
    ref = "BRS%d" % C_REF_N
    q = {a: ok_med(qt, a) for a in arms}
    g = {a: ok_med(gt, a) for a in arms}
    pn = {a: ok_med(pt, a) for a in arms}
    k = q[ref] / (g[ref] / 100) if q[ref] is not None and g[ref] else None

    def qk(r):
        gg = r["t70"].get("gp_late")
        return r["t70"]["Q"] / (k * gg / 100) if k and gg and r["t70"].get("Q") is not None else None
    lines, rt = arm_table(rows, arms, qk, "Q / (k * g / 100), k = Q(512) / (g(512) / 100), g = LATE goodput", 3)
    out += lines
    r_ = {a: ok_med(rt, a) for a in arms}
    out.append("CLAUSES70C (arm medians over scored rows; an arm under %d scored rows is UNSCORED)" % MIN_ROWS)
    ref_ok = q[ref] is not None and inband(q[ref], C_REF_Q) and g[ref] is not None
    out.append(f"  REF {ref}: median Q={f(q[ref])} in {C_REF_Q}, g={f(g[ref], 1)} (pin_src {f(pn[ref])}, reported): {'PASS' if ref_ok else ('UNSCORED' if q[ref] is None or g[ref] is None else 'FAIL')}; k={f(k)}")
    binding = []
    for n in C_BIND_NS:
        a = "BRS%d" % n
        rel = g[a] / g[ref] if g[a] is not None and g[ref] else None
        if g[a] is None or q[a] is None:
            out.append(f"  {a}: UNSCORED")
        elif rel is not None and rel <= C_BIND_GP_MAX:
            binding.append(a)
            out.append(f"  {a}: binding (g/g(512) {f(rel)}; pin_src {f(pn[a])}) Q={f(q[a])} Q/(k*g)={f(r_[a])} predicted Q {C_PREDICTED[n]}")
        else:
            out.append(f"  {a}: NOT-BINDING (g/g(512) {f(rel)} > {C_BIND_GP_MAX}), excluded")
    for n in C_REPORT_ONLY:
        a = "BRS%d" % n
        out.append(f"  {a}: reported only: Q={f(q[a])} pin_src={f(pn[a])} goodput={f(g[a], 1)}")
    honest = bool(binding) and all(inband(q[a], C_HONEST_Q) for a in binding)
    circ = bool(binding) and q["BRS64"] is not None and q["BRS64"] < C_CIRC_Q64_MAX and "BRS64" in binding and all(inband(r_[a], C_CIRC_RATIO) for a in binding)
    bub = [r["t70"].get("qal_bubbles") for r in scored(rows) if r["arm"] in binding]
    no_bub = bool(bub) and all(b == 0 for b in bub)
    out.append(f"  HONEST (median Q in {C_HONEST_Q} at every binding arm): {'YES' if honest else 'NO'}")
    out.append(f"  CIRCULAR (Q(64) < {C_CIRC_Q64_MAX} and Q/(k*g) in {C_CIRC_RATIO} at every binding arm): {'YES' if circ else 'NO'}")
    out.append(f"  FIX-WITNESS qal bubbles = 0 on every binding row: {'YES' if no_bub else 'NO'} ({len(bub)} rows)")
    out.append("  PREDICTED CIRCULAR, Q(64) 0.35-0.53, Q(96) 0.53-0.79, Q(128) 0.70-1.06")
    if q[ref] is None or g[ref] is None:
        label = "UNSCOREABLE"
    elif not ref_ok:
        label = "CONTROL-MOVED"
    elif len(binding) < C_MIN_BINDING:
        label = "UNSCOREABLE"
    elif no_bub:
        label = "NEEDS-MORE-APPLIMITED-WITNESS"
    else:
        label = "HONEST" if honest else ("CIRCULAR" if circ else "NEITHER")
    out.append(f"LABEL70C {label}")
    return out, label


def score70(plan, paths):
    rows, tokens = load_rows(paths)
    rows = [r for r in rows if plan70.valid_slot(r.get("cell"), r.get("arm"))]
    live = scored(rows)
    head = [f"SCORE70 plan={plan} rows={len(rows)} scored={len(live)} voided={len(rows) - len(live)} tokens={tokens or '-'}"]
    head += [row_line(r) for r in rows]
    for r in rows:
        if r not in live:
            head.append(f"VOID70 {r['arm']} s{r['seed']} r{r['rep']} status={r.get('status')} problems={','.join(r.get('problems') or []) or '-'}")
    a_out, a_label = score_a([r for r in rows if r["cell"] == plan70.C8])
    c_out, c_label = score_c([r for r in rows if r["cell"] == plan70.C2])
    return head + ["== STAGE A (c8-100)"] + a_out + ["== STAGE C (c2-100)"] + c_out, (a_label, c_label)


def smoke70(plan, path):
    """The smoke / rehearsal check. rc 0 iff every row of the table ran LIVE with its witnesses and no readout field is null."""
    rows, _ = load_rows([path])
    want = plan70.plan("70a", rehearsal=True) if plan == "70r" else plan70.plan("70a", smoke=True)
    out, bad = [], []
    for c, _, a, sd, rp in want:
        mine = [r for r in rows if (r.get("arm"), str(r.get("seed")), int(r.get("rep"))) == (a, sd, rp)]
        if len(mine) != 1:
            bad.append(f"{a}: {len(mine)} rows")
            continue
        r = mine[0]
        out.append(row_line(r))
        if r.get("status") != "LIVE" or r.get("dnf") or r.get("problems"):
            bad.append(f"{a}: status={r.get('status')} dnf={r.get('dnf')} problems={r.get('problems')}")
        nf = null_fields(r.get("t70"), a, c)
        if nf:
            bad.append(f"{a}: null readouts {','.join(nf)}")
    out.append(f"WITNESSES70 rows={len(want)} every witness holds and every readout is non-null: {'yes' if not bad else 'NO'}")
    for b in bad:
        out.append(f"SMOKE70-FAIL {b}")
    if plan == "70r":
        out.append("REHEARSAL-PASS" if not bad else "REHEARSAL-FAIL")
    print("\n".join(out))
    return 0 if not bad else 1


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "smoke70":
        return smoke70(a[0], a[1])
    if cmd == "score70":
        lines, (la, lc_) = score70(a[0], [p for p in a[1:] if os.path.exists(p)] or a[1:2])
        print("\n".join(lines))
        print(f"VERDICT70 A={la} C={lc_}")
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
