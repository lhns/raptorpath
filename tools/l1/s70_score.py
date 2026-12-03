#!/usr/bin/env python3
"""Status 70: row readouts and the scorer of plan 70a (docs/derivations/reg-c8-store-place.md): c8-100, store pool x controller. Tables and witnesses are plan70.py's.

    s70_score.py smoke70 <70a|70r> <smoke.log>        the smoke / rehearsal check: every row LIVE with its witnesses, every readout field non-null (REHEARSAL-PASS / FAIL on 70r)
    s70_score.py score70 70a <ld.log> [<repl.log>]    per-row readouts (one line per row), the per-arm tables, then the clauses, the re-derived predictions and the label

`row_metrics` runs at row time (place38_parse hook) and the result rides in the ledger row (`t70`); the scorer reads only the ledger. The in-order delay and hole-room readouts are
docs/derivations/bbrrs-c8-delay/waits.py's (loaded by path, as docs/derivations/full-store-holes/vm_read.py does). A reported readout never voids a row."""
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
MAX_CWND = 10000                              # PathState::MAX_CWND (raptorpath/src/scheduler/path.rs)

# ── clause constants (the registration's numbers) ──
MIN_ROWS = 4                                  # an arm with fewer scored rows is UNSCORED
A1_BAND, A2_BAND, A3_BAND, A4_BAND, A5_BAND = (0.9, 2.3), (2.6, 4.3), (1.3, 2.3), (0.7, 1.3), (0.8, 1.4)
KAPPA_BAND, ROOM_KAPPA_MIN = (1.05, 1.30), 300.0
ROOM_BAND_P1536 = (270.0, 620.0)
F4_MAX = 1.4
STORED = {"P2048 D": (3.7, 4.9), "P1024 D": (0.75, 1.0), "P1024/P2048 goodput": (1.05, 1.11), "RP2048 D": (6.0, 6.9)}
CONTROL_F_B, CONTROL_F_R4, CONTROL_F_REL = 2383.0, 1861.0, 0.15      # the F inputs the rooms rest on: P2048 (B) and RP2048 (R4)
F_INVARIANCE_REL = 0.15                       # A7
PIN_MIN = 0.7                                 # A8
REDERIVE_K = (1.10, 1.25)
REGISTERED_D = {"P2048": STORED["P2048 D"], "P1536": A1_BAND, "P1024": STORED["P1024 D"], "RP2048": STORED["RP2048 D"], "RP1536": A2_BAND, "RP1024": A4_BAND}
A_FIELDS = ("D", "Csrc", "F_rt", "room_rt", "kappa", "pin_src", "sack_atcap", "sp_p50", "r_src", "p_loss", "succ_open", "gp", "cpu_cli", "cpu_srv", "sumcap_pin",
            "rtp_min0", "rtp_min1", "rtp_med0", "rtp_med1", "reseed_t0", "reseed_t1", "t_src", "completion", "gp_src", "drain_s", "legdrop", "scw_max0", "scw_max1")
QAL_FIELDS = ("qal_stamps", "qal_bubbles", "qal_rej")      # the [QCC] block of the RP rows
ALL_FIELDS = A_FIELDS + QAL_FIELDS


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
_QAL = re.compile(r"\bqal=(\d+)/(\d+)/(\d+)")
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


def last_qal(cli):
    """The last client [QCC] line's qal=stamps/bubbles/rejected, or None."""
    for ln in reversed(cli):
        if _QCC_T.match(ln):
            q = _QAL.search(ln)
            if q:
                return tuple(int(x) for x in q.groups())
    return None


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
    qal = last_qal(cli)
    out["qal_stamps"], out["qal_bubbles"], out["qal_rej"] = qal if qal else (None, None, None)
    w = _waits()
    o = w.row_readout({"c": cli, "s": [ANSI.sub("", x) for x in srv], "drv": list(drv)})
    for k in ("Csrc", "F_rt", "room_rt", "kappa", "pin_src", "sack_atcap", "r_src", "p_loss", "sp_p50", "succ_open"):
        out[k] = o.get(k)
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
    return A_FIELDS + (QAL_FIELDS if plan70.arm_rs(arm) else ())


def null_fields(t70, arm, cell):
    """The readout fields of a row that are None (qal counts on the RP rows, which print a [QCC] block)."""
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
    flds = " ".join(f"{k}={f(t.get(k))}" for k in ALL_FIELDS)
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


def rederived(rows, tabs, fmed):
    """The registered rooms and delays re-derived from the session's own inputs (REPORTED, no verdict): r*p = P2048's median r_src x median p_loss; room' of a P arm = its median Csrc - F(P2048);
    room' of an RP arm = Csrc - min(F(RP2048), F(P at the same pool)); D' = [1.10, 1.25] x room' / (r*p) s; step' = [1.10, 1.25] x (F(P2048) - F(RP2048)) / (r*p) s."""
    st_ = arm_stats(rows, ["P2048"], "r_src")["P2048"], arm_stats(rows, ["P2048"], "p_loss")["P2048"]
    rp_ = st_[0]["med"] * st_[1]["med"] if st_[0]["n"] >= MIN_ROWS and st_[1]["n"] >= MIN_ROWS and st_[0]["med"] is not None and st_[1]["med"] is not None else None
    cs = {a: ok_med(tabs["Csrc"], a) for a in plan70.ARMS_A}
    out = [f"REDERIVED70 r*p = P2048 median r_src x median p_loss = {'-' if rp_ is None else format(rp_, '.6g')} (F(P2048)={f(fmed['P2048'], 0)} F(RP2048)={f(fmed['RP2048'], 0)})"]

    def band(room):
        return None if rp_ is None or room is None or rp_ <= 0 else tuple(k * room / rp_ for k in REDERIVE_K)
    for a in plan70.ARMS_A:
        kind, n = plan70.arm_parse(a)
        if cs[a] is None or fmed["P2048"] is None:
            room = None
        elif kind == "P":
            room = cs[a] - fmed["P2048"]
        else:
            fs = [x for x in (fmed["RP2048"], fmed["P%d" % n]) if x is not None]
            room = cs[a] - min(fs) if fs else None
        b = band(room)
        out.append(f"REDERIVED70 {a} room'={f(room, 0)} D' in [{f(b[0]) if b else '-'}, {f(b[1]) if b else '-'}] s (registered band {REGISTERED_D[a][0]}-{REGISTERED_D[a][1]} s)")
    d = fmed["P2048"] - fmed["RP2048"] if fmed["P2048"] is not None and fmed["RP2048"] is not None else None
    b = band(d)
    out.append(f"REDERIVED70 step' = F(P2048) - F(RP2048) = {f(d, 0)}: step' in [{f(b[0]) if b else '-'}, {f(b[1]) if b else '-'}] s (registered RP1536 - P1536 band {A3_BAND[0]}-{A3_BAND[1]} s)")
    return out


# ── stage A ──
def score_a(rows):
    arms = list(plan70.ARMS_A)
    out = []
    tabs = {}
    for k, ttl, nd in (("D", "D (s), in-order delay mean", 3), ("gp", "goodput (Mbit/s)", 1), ("room_rt", "room_rt", 0), ("kappa", "kappa", 3), ("F_rt", "F_rt", 0), ("Csrc", "Csrc (the store cap, mean over the source phase)", 0),
                       ("succ_open", "succ_open (receiver-side open holes, [SUCC] hole-seconds / transfer seconds)", 1), ("pin_src", "BIND pin_src (share of source ticks with the store at its cap)", 3), ("sumcap_pin", "BIND [SUMCAP] pin= (cap-clamp bind fraction)", 3),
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

    fmed = {a: ok_med(tabs["F_rt"], a) for a in arms}

    def rel(x, ref):
        return None if x is None or not ref else x / ref - 1
    f_p, f_r = rel(fmed["P1536"], fmed["P2048"]), rel(fmed["RP1536"], fmed["RP2048"])
    cl["A7"] = "UNSCORED" if f_p is None or f_r is None else ("PASS" if abs(f_p) <= F_INVARIANCE_REL and abs(f_r) <= F_INVARIANCE_REL else "FAIL")
    pin = ok_med(tabs["sumcap_pin"], "P1536")
    cl["A8"] = "UNSCORED" if pin is None else ("PASS" if pin >= PIN_MIN else "FAIL")
    ed = {"A1": edge(list(ps["P1536"].values()), A1_BAND), "A2": edge(list(ps["RP1536"].values()), A2_BAND), "A4": edge(list(ps["RP1024"].values()), A4_BAND),
          "A3": edge(per_seed("RP1536", "P1536", lambda x, y: x - y if y is not None else None), A3_BAND), "A5": edge(per_seed("RP1024", "P1024", lambda x, y: x / y), A5_BAND)}
    out.append(f"  A1 P1536 D in {A1_BAND}: D={f(dm['P1536'])} {cl['A1']}{' EDGE' if ed['A1'] else ''}")
    out.append(f"  A2 RP1536 D in {A2_BAND}: D={f(dm['RP1536'])} {cl['A2']}{' EDGE' if ed['A2'] else ''}")
    out.append(f"  A3 RP1536 - P1536 in {A3_BAND}: {f(diff)} {cl['A3']}{' EDGE' if ed['A3'] else ''}")
    out.append(f"  A4 RP1024 D in {A4_BAND}: D={f(dm['RP1024'])} {cl['A4']}{' EDGE' if ed['A4'] else ''}")
    out.append(f"  A5 RP1024 / P1024 D in {A5_BAND}: {f(ratio)} {cl['A5']}{' EDGE' if ed['A5'] else ''}")
    out.append(f"  A6 kappa in {KAPPA_BAND} where median room_rt > {ROOM_KAPPA_MIN:g}: " + (" ".join(f"{a}={f(k)}" for a, k in kap) or "no arm qualifies") + f" {cl['A6']}")
    out.append(f"  A7 F invariance: median F_rt P1536 vs P2048 {f(f_p)} and RP1536 vs RP2048 {f(f_r)} (relative, within +-{F_INVARIANCE_REL:.0%}): {cl['A7']}")
    out.append(f"  A8 P1536 median [SUMCAP] pin= >= {PIN_MIN}: pin={f(pin)} {cl['A8']}")
    for k, txt in (("F1", f"P1536 D outside {A1_BAND} with median room_rt in {ROOM_BAND_P1536}"), ("F2", "an arm with room > 300 has kappa outside the band"),
                   ("F3", f"RP1536 - P1536 outside {A3_BAND} or negative"), ("F4", f"RP1024/P1024 D above {F4_MAX}")):
        out.append(f"  FALSIFIER {k} {txt}: {'FIRED' if fal[k] else 'NOT'}")
    if dm["P1536"] is None or dm["RP1536"] is None:
        label = "UNSCOREABLE"
    elif any(fal.values()):
        label = "ROOM-REFUTED"
    elif not inband(rm["P1536"], ROOM_BAND_P1536):
        label = "NEEDS-MORE-ROOM"
    elif all(v == "PASS" for v in cl.values()):
        label = "ROOM-CONFIRMED"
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
    for nm, key, ref in (("B", "P2048", CONTROL_F_B), ("R4", "RP2048", CONTROL_F_R4)):
        v = fmed[key]
        held = v is not None and abs(v / ref - 1) <= CONTROL_F_REL
        out.append(f"CONTROL-INPUT-{nm} {key} median F_rt={f(v)} vs registered {ref:g} (+-{CONTROL_F_REL:.0%}): {'HELD' if held else ('UNSCORED' if v is None else 'MOVED')}")
    out += rederived(rows, tabs, fmed)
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
    a_out, label = score_a([r for r in rows if r["cell"] == plan70.C8])
    return head + a_out, label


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
        lines, label = score70(a[0], [p for p in a[1:] if os.path.exists(p)] or a[1:2])
        print("\n".join(lines))
        print(f"VERDICT70 {label}")
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
