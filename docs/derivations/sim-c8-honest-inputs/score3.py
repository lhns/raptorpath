"""Round-2 scorer, redesigned (sim-c8-honest-inputs.md §5), applied literally. Supersedes score2.py.

Usage:
  python -I score3.py topup <rows dir> [...]            the cells that need top-up seeds (§5.3), from the void fields only
  python -I score3.py score <rows dir> [...] --idm <new M W320 s42 -c.log> <round-1 fid -c.log>
                                             --idfw <new FW W320 s101 -all.log> <round-1 FW W320 s101 -all.log (slim)>
Witness R is read from r2-identity.log and r2b-identity.log beside this script.

Order (§5.3): NO_DATA; STALL by kind (stall2.py: "late" voids the row, "pre" voids its goodput fields only); the
static-store witness; n per cell and field; arm witnesses; then W95 against the pooled control, r, per-arm verdicts,
the decision lines, and the predictions.
"""
import contextlib
import io
import os
import random
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hi  # noqa: E402
import stall2  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
BASE_ARMS = ("M", "MW", "F", "FW", "FWX")
T_ARMS = ("MWT30", "MWT60", "FWXT30", "FWXT60")
ARMS = BASE_ARMS + T_ARMS
TEMP = {"M": 0.15, "MW": 0.15, "F": 0.15, "FW": 0.15, "FWX": 0.15, "MWT30": 0.30, "MWT60": 0.60, "FWXT30": 0.30, "FWXT60": 0.60}
WIN_ON = {"MW", "FW", "FWX", "MWT30", "MWT60", "FWXT30", "FWXT60"}
X_ON = {"FWX", "FWXT30", "FWXT60"}
FIXED = {"F", "FW", "FWX", "FWXT30", "FWXT60"}
WS = (192, 224, 256, 272, 288, 304, 320, 336, 384, 448)
CTL = 2048
NMIN = 8
POOL_MIN = 30
POOL_ARMS = ("M", "MW", "F", "FW")   # the control pool, locked (§5.11); FWX-included is printed as a sensitivity
DROP_MAX = 0.10   # more off-grid bootstrap resamples than this: r's interval is not trusted (NEEDS-MORE-grid)
BASE = 272.8
B = 313.7
NB = 2000
MAIN_SHA = "803667165f5c064c7b9f1d706dc38629fa419bb3fc3ef891d5afa2a2407eac77"
R1_WS = (192, 224, 256, 288, 320, 384, 448)
R1 = {
    "M": (0.007, 0.014, 0.032, 0.059, 0.084, 0.116, 0.125),
    "MW": (0.043, 0.064, 0.086, 0.107, 0.127, 0.147, 0.151),
    "F": (0.008, 0.021, 0.045, 0.069, 0.096, 0.123, 0.127),
    "FW": (0.042, 0.052, 0.062, 0.078, 0.093, 0.122, 0.140),
}
R1_W95 = {"M": (309.0, 347.5), "MW": (278.0, 303.1), "F": (307.6, 379.0), "FW": (283.8, 330.3)}   # power2.out (post hoc)
FWX_MODEL = {256: 0.061, 272: 0.084, 288: 0.107, 304: 0.130, 320: 0.151}                        # fluid3.out central
W95_PRED = {"FWX": (273.7, 304.4), "MWT30": (244.1, 270.9), "FWXT30": (249.0, 281.7)}
V_PRED = {"MW": {"PARTIAL"}, "F": {"LEAVES"}, "FW": {"LEAVES"}, "FWX": {"PARTIAL", "REMOVES"},
          "MWT30": {"REMOVES"}, "FWXT30": {"REMOVES"}}
SCOREABLE_V = {"REMOVES", "PARTIAL", "LEAVES", "OUTSIDE-SET"}


# ---------------------------------------------------------------- voids

def load(dirs):
    kinds = {(v[0], v[1] if v[1] == "dyn" else int(v[1]), v[2]): v[4] for v in stall2.scan(dirs).values()}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        raw = hi.load(dirs)
    nodata = [l.split(" ", 1)[1] for l in buf.getvalue().splitlines() if l.startswith("NO_DATA")]
    cells, cell_void = {}, set()
    for a in ARMS:
        for w in WS + (CTL, "dyn"):
            v = [r for r in raw.get(a, {}).get(w, [])]
            for r in v:
                r["stall"] = kinds.get((a, w, r["seed"]))
            v = [r for r in v if r["stall"] != "late"]
            if w != "dyn" and w <= 448:
                bad = [r for r in v if r["capw"] < 0.95]
                if len(bad) > 1:
                    cell_void.add((a, w))
                    v = []
                v = [r for r in v if r["capw"] >= 0.95]
            cells[(a, w)] = {"sh": v, "gp": [r for r in v if r["stall"] is None]}
    return raw, kinds, nodata, cells, cell_void


def n(cells, a, w, f):
    return len(cells.get((a, w), {}).get(f, []))


def topup(dirs):
    _, kinds, nodata, cells, cell_void = load(dirs)
    need = sorted({w for a in ARMS for w in WS + (CTL,) if n(cells, a, w, "gp") < NMIN or n(cells, a, w, "sh") < NMIN})
    print(f"NO_DATA rows: {len(nodata)}; STALL rows: late {sum(k == 'late' for k in kinds.values())}, pre {sum(k == 'pre' for k in kinds.values())}; VOID cells {sorted(cell_void) or 'none'}")
    for a in ARMS:
        print(f"  {a}: n(goodput) " + " ".join(f"{w}:{n(cells, a, w, 'gp')}" for w in WS + (CTL,)))
    print("TOPUP cells (seeds 221-224, every arm): " + (" ".join(str(w) for w in need) if need else "none"))


# ---------------------------------------------------------------- statistics

def med(v, k, i=None):
    return st.median([(r[k][i] if i is not None else r[k]) for r in v])


def w95_of(gpcells, ctl):
    if any(len(gpcells[w]) == 0 for w in WS):
        return float("nan")
    pts = [(w, st.median(r["gp"] for r in gpcells[w]) / ctl) for w in WS] + [(CTL, 1.0)]
    x = hi.interp_point(pts, 0.95)
    return float("inf") if WS[-1] < x < float("inf") else x   # a crossing between 448 and 2048 is off the grid


def bracket(gpcells, ctl):
    pts = [(w, st.median(r["gp"] for r in gpcells[w]) / ctl) for w in WS if gpcells[w]] + [(CTL, 1.0)]
    for (w0, g0), (w1, g1) in zip(pts, pts[1:]):
        if g0 < 0.95 <= g1:
            return [w for w in (w0, w1) if w != CTL]
    return []


def diff_ci(a, b, k="share", i=None, seed=11):
    rnd = random.Random(seed)
    get = (lambda r: r[k][i]) if i is not None else (lambda r: r[k])
    xs = sorted(st.median(get(rnd.choice(a)) for _ in a) - st.median(get(rnd.choice(b)) for _ in b) for _ in range(NB))
    return xs[int(0.05 * NB)], xs[int(0.95 * NB) - 1]


def ci(xs):
    xs = sorted(x for x in xs if x == x)
    if not xs:
        return float("nan"), float("nan")
    return xs[int(0.05 * len(xs))], xs[int(0.95 * len(xs)) - 1]


def classify(r, rlo, rhi, mech, w95):
    """Rules 3-7 of §5.5 (after the UNSCOREABLE and grid rules): (verdict, why)."""
    if r <= 0.3 and rhi < 0.7:
        return "LEAVES", ""
    if r > 0.3 and not mech:
        return "OUTSIDE-SET", "the store moved without the split (S_X > S_M not shown at 288 and 320)"
    if r >= 0.7 and rlo > 0.3 and w95 <= B:
        return "REMOVES", ""
    if r >= 0.7 and rlo <= 0.3:
        return "NEEDS-MORE-power", "r >= 0.7 but its lower bound <= 0.3"
    if r > 0.3 and rlo > 0 and rhi < 1:
        return "PARTIAL", ""
    return "NEEDS-MORE-power", ""


# ---------------------------------------------------------------- witnesses R and I

def witness_r():
    shas = {}
    for f in ("r2-identity.log", "r2b-identity.log"):
        p = os.path.join(HERE, f)
        if not os.path.exists(p):
            return False, f"{f} missing"
        lab = None
        for line in open(p, encoding="utf-8", errors="replace"):
            m = re.match(r"== (\S+) \(ref: (\S+)\)", line)
            if m:
                lab = m.group(2)
            m = re.match(r"([0-9a-f]{64})\s+/target/release/raptorpath\s*$", line)
            if m and lab:
                shas[lab] = m.group(1)
    need = ("02cf9213", "3a94ad8e", "b87dedbc")
    ok = all(shas.get(r) == MAIN_SHA for r in need)
    return ok, " ".join(f"{r}:{shas.get(r, 'missing')[:12]}" for r in need)


def client_diag(path):
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        m = re.match(r"^\[DIAG\] t=.*? cum=(\d+)/", line)
        if m and int(m.group(1)) > 100:
            out.append(line)
    return out


def witness_i(args):
    res = []
    if "--idm" in args:
        i = args.index("--idm")
        new, ref = args[i + 1], args[i + 2]
        res.append(("M W320 s42 -c.log", os.path.exists(new) and os.path.exists(ref) and open(new, "rb").read() == open(ref, "rb").read()))
    else:
        res.append(("M W320 s42", False))
    if "--idfw" in args:
        i = args.index("--idfw")
        new, ref = args[i + 1], args[i + 2]
        ok = os.path.exists(new) and os.path.exists(ref)
        a, b = (client_diag(new), client_diag(ref)) if ok else ([], [])
        res.append(("FW W320 s101 client [DIAG]", ok and len(a) > 100 and a == b))
    else:
        res.append(("FW W320 s101", False))
    return all(ok for _, ok in res), res


# ---------------------------------------------------------------- score

def score(args):
    dirs = [d for d in args if not d.startswith("--")]
    for flag in ("--idm", "--idfw"):
        if flag in args:
            i = args.index(flag)
            dirs = [d for d in dirs if d not in args[i + 1:i + 3]]
    raw, kinds, nodata, cells, cell_void = load(dirs)
    print(f"== voids: NO_DATA {len(nodata)}; STALL late {sum(k == 'late' for k in kinds.values())}, "
          f"pre {sum(k == 'pre' for k in kinds.values())} (goodput fields only); VOID cells {sorted(cell_void) or 'none'}")
    for a in ARMS:
        print(f"  {a}: n goodput/share " + " ".join(f"{w}:{n(cells, a, w, 'gp')}/{n(cells, a, w, 'sh')}" for w in WS + (CTL, "dyn")))

    okR, rtxt = witness_r()
    okI, itxt = witness_i(args)
    print(f"== witness R (release identity): {'PASS' if okR else 'FAIL'} ({rtxt})")
    print(f"== witness I (identity rows): {'PASS' if okI else 'FAIL'} {itxt}")

    # arm witnesses
    wit = {}
    for a in ARMS:
        rows = [r for w in WS + (CTL, "dyn") for r in cells[(a, w)]["sh"]]
        if not rows:
            wit[a] = (False, "no rows")
            continue
        okw = all(r["pw"] and ((r["pw"][0] == r["pw"][1] > 0 and r["pw"][2] == r["pw"][3] > 0) if a in WIN_ON else (r["pw"][0] == 0 and r["pw"][2] == 0)) for r in rows)
        okx = all(r["px"] and ((r["px"][0] == 1 and r["px"][2] > 0 and r["px"][4] > 0) if a in X_ON else (r["px"][0] == 0 and r["px"][2] == 0 and r["px"][4] == 0)) for r in rows)
        if a in X_ON:
            fr = [r["px"][1] / r["px"][2] for w in WS if w >= 288 for r in cells[(a, w)]["sh"] if r["px"] and r["px"][2]]
            okx = okx and bool(fr) and min(fr) >= 0.05
        okt = all(r["pt"] is not None and abs(r["pt"] - TEMP[a]) < 1e-9 for r in rows)
        okg = all(r["hoff"] == "0" for r in rows)
        okc = True
        if a in FIXED:
            for w in WS:
                v, vm = cells[(a, w)]["sh"], cells[("M", w)]["sh"]
                if v and vm:
                    io_a, io_m = med(v, "io", 0), med(vm, "io", 0)
                    okc &= io_a >= 0.6 and io_a >= 1.5 * io_m and 0.9 <= med(v, "k", 0) <= 1.3
        ok = okw and okx and okt and okg and okc
        wit[a] = (ok, f"seamW {okw} seamX {okx} T-echo {okt} gate-off {okg} count {okc}")
        print(f"  arm witness {a}: {'PASS' if ok else 'FAIL'} ({wit[a][1]})")

    # pooled control and W95
    pool = [r for a in POOL_ARMS for r in cells[(a, CTL)]["gp"]]
    ctl = st.median(r["gp"] for r in pool) if pool else float("nan")
    print(f"== pooled W {CTL} control (arms {'/'.join(POOL_ARMS)}): {ctl:.2f} Mbit/s, n = {len(pool)} (needs >= {POOL_MIN})")
    pool5 = pool + list(cells[("FWX", CTL)]["gp"])
    if pool5:
        c5 = st.median(r["gp"] for r in pool5)
        print(f"   sensitivity, FWX included: {c5:.2f} Mbit/s, n = {len(pool5)}; W95 at that control: "
              + " ".join(f"{a}:{w95_of({w: cells[(a, w)]['gp'] for w in WS}, c5):.1f}" for a in ARMS))
    gpc = {a: {w: cells[(a, w)]["gp"] for w in WS} for a in ARMS}
    W95 = {a: w95_of(gpc[a], ctl) for a in ARMS}
    rnd = random.Random(7)
    boots = []
    for _ in range(NB):
        pl = [rnd.choice(pool) for _ in pool] if pool else []
        c = st.median(r["gp"] for r in pl) if pl else float("nan")
        boots.append({a: w95_of({w: [rnd.choice(v) for _ in v] for w, v in gpc[a].items()}, c) for a in ARMS})
    for a in ARMS:
        pts = " ".join(f"{w}:{st.median(r['gp'] for r in gpc[a][w]) / ctl:.3f}" if gpc[a][w] else f"{w}:-" for w in WS)
        lo, hi_ = ci([b[a] for b in boots])
        print(f"  {a}: gp/ctl {pts}  W95 = {W95[a]:.1f} [{lo:.1f}, {hi_:.1f}]")

    # global preconditions
    glob_fail = []
    if not okR:
        glob_fail.append("witness R")
    if not okI:
        glob_fail.append("witness I")
    if not wit["M"][0]:
        glob_fail.append("M's arm witness")
    if len(pool) < POOL_MIN:
        glob_fail.append(f"pooled control n {len(pool)} < {POOL_MIN}")
    if not (W95["M"] > 290 and W95["M"] <= WS[-1]):
        glob_fail.append(f"W95(M) = {W95['M']:.1f} not in (290, grid]")
    mcells = bracket(gpc["M"], ctl) if pool else []
    if any(n(cells, "M", w, "gp") < NMIN for w in mcells) or not mcells:
        glob_fail.append(f"M's deciding cells {mcells}")
    for w in (288, 320):
        if n(cells, "M", w, "sh") < NMIN:
            glob_fail.append(f"M share cell {w}")

    # shares
    S = {a: {w: (med(cells[(a, w)]["sh"], "share") if n(cells, a, w, "sh") >= NMIN else float("nan")) for w in WS} for a in ARMS}
    s0 = {a: {w: (med(cells[(a, w)]["sh"], "s", 0) if n(cells, a, w, "sh") >= NMIN else float("nan")) for w in WS} for a in ARMS}
    print("== share curves S(W) (s0 ms)")
    for a in ARMS:
        print(f"  {a} | " + " | ".join(f"{S[a][w]:.4f} ({s0[a][w]:.1f})" for w in WS))
    ok = lambda a, w: n(cells, a, w, "sh") >= NMIN
    gt = lambda a, b_, w: diff_ci(cells[(a, w)]["sh"], cells[(b_, w)]["sh"])[0] > 0
    lt = lambda a, b_, w: diff_ci(cells[(a, w)]["sh"], cells[(b_, w)]["sh"])[1] < 0

    # per-arm verdicts
    print("== per-arm verdicts (§5.4)")
    V, R, NOTE = {}, {}, {}
    for a in ARMS:
        if a == "M":
            continue
        rb = [(b["M"] - b[a]) / (b["M"] - BASE) for b in boots if b["M"] - BASE > 1 and abs(b[a]) < float("inf") and abs(b["M"]) < float("inf")]
        drop = 1 - len(rb) / NB   # resamples with an off-grid or empty W95 (M's or X's), excluded from r's interval
        r = (W95["M"] - W95[a]) / (W95["M"] - BASE) if W95["M"] - BASE > 1 else float("nan")
        rlo, rhi = ci(rb)
        R[a] = (r, rlo, rhi)
        xc = bracket(gpc[a], ctl) if pool else []
        dec = xc + [288, 320]
        why = ""
        if glob_fail:
            v, why = "UNSCOREABLE", "global: " + "; ".join(glob_fail)
        elif not wit[a][0]:
            v, why = "UNSCOREABLE", "arm witness"
        elif W95[a] != W95[a]:
            v, why = "UNSCOREABLE", "a static cell is empty or void (W95 undefined)"
        elif not (abs(W95[a]) < float("inf")) or not xc:
            v, why = "NEEDS-MORE-grid", f"W95 {W95[a]}"
        elif drop > DROP_MAX:
            v, why = "NEEDS-MORE-grid", f"{drop:.0%} of bootstrap resamples off the grid (> {DROP_MAX:.0%})"
        elif any(n(cells, a, w, "gp") < NMIN for w in xc) or any(not ok(a, w) for w in (288, 320)):
            v, why = "UNSCOREABLE", f"deciding cells {dec}"
        else:
            v, why = classify(r, rlo, rhi, all(gt(a, "M", w) for w in (288, 320)), W95[a])
        V[a] = v
        strad = [x for x in (0.3, 0.7) if rlo < x < rhi]
        note = f"; r's interval straddles {' and '.join(str(x) for x in strad)}" if strad and v in SCOREABLE_V else ""
        NOTE[a] = note
        print(f"  {a}: W95 {W95[a]:.1f}  r = {r:.2f} [{rlo:.2f}, {rhi:.2f}] (dropped resamples {drop:.1%})  -> {v}{(' (' + why + ')') if why else ''}{note}")

    # decision lines
    print("== decision lines (§5.5); each reads only the arms it names")

    def gate(*arms):
        bad = [f"{x} {V[x]}" for x in arms if V[x] not in SCOREABLE_V]
        return ("NOT DECIDED (" + ", ".join(bad) + ")") if bad else None

    word = {"REMOVES": "removes", "PARTIAL": "partly removes", "LEAVES": "leaves", "OUTSIDE-SET": "moves the store outside the registered set; it does not decide"}
    print("  D1 count fix alone (F): " + (gate("F") or f"the count fix alone {word[V['F']]} the spill queue"))
    print("  D2 window alone, count still main's undercount (MW): " + (gate("MW") or f"the honest window {word[V['MW']]} the spill queue while placement reads main's count; not an inputs-suffice outcome"))
    print("  D3 both inputs honest (FW): " + (gate("FW") or ("INPUTS SUFFICE: with both inputs honest, placement removes the spill queue" if V["FW"] == "REMOVES" else f"with both inputs honest, placement {word[V['FW']]} the spill queue")))
    g = gate("FW", "FWX")
    if g:
        d4 = g
    elif V["FW"] == "REMOVES":
        d4 = "moot: the inputs suffice (D3)"
    elif V["FW"] == "LEAVES" and V["FWX"] in ("REMOVES", "PARTIAL"):
        lo, hi_ = ci([b["FWX"] - b["FW"] for b in boots])
        dtxt = f"W95(FWX) - W95(FW) = {W95['FWX'] - W95['FW']:.1f} [{lo:.1f}, {hi_:.1f}]"
        if hi_ < 0:
            d4 = f"LOAD-TERM FORM: charging pipe occupancy as queue holds {'all' if V['FWX'] == 'REMOVES' else 'part'} of the queue under honest inputs; {dtxt} (a reading of the law, not a fix candidate){NOTE['FWX']}"
        else:
            d4 = f"FORM NOT SHOWN: {dtxt} is not wholly below 0"
    elif V["FW"] == "LEAVES" and V["FWX"] == "LEAVES":
        d4 = "NOT THE FORM: the excess form leaves the queue too; the load term's form is not what holds it"
    elif V["FW"] == "PARTIAL" and V["FWX"] in ("REMOVES", "PARTIAL"):
        lo, hi_ = ci([b["FWX"] - b["FW"] for b in boots])
        if hi_ < 0:
            d4 = (f"LOAD-TERM FORM (beyond the inputs): honest inputs remove part, the excess form {'the rest' if V['FWX'] == 'REMOVES' else 'more'}; "
                  f"W95(FWX) - W95(FW) = {W95['FWX'] - W95['FW']:.1f} [{lo:.1f}, {hi_:.1f}] (a reading, not a fix candidate)")
        else:
            d4 = f"FORM NOT SHOWN beyond the inputs: W95(FWX) - W95(FW) = {W95['FWX'] - W95['FW']:.1f} [{lo:.1f}, {hi_:.1f}] is not below 0"
    else:
        d4 = f"OUTSIDE THE REGISTERED SET (FW {V['FW']}, FWX {V['FWX']})"
    print("  D4 load-term form (FWX against FW): " + d4)
    g = gate("MW", "FWX")
    if g:
        d5 = g
    else:
        lo, hi_ = ci([b["FWX"] - b["MW"] for b in boots])
        d5 = f"W95(FWX) - W95(MW) = {W95['FWX'] - W95['MW']:.1f} [{lo:.1f}, {hi_:.1f}]: " + (
            "FWX needs less store than MW" if hi_ < 0 else "FWX needs more store than MW" if lo > 0 else "not separated")
    print("  D5 FWX against MW: " + d5)
    for base, hot in (("FWX", ("FWXT30", "FWXT60")), ("MW", ("MWT30", "MWT60"))):
        g = gate(base) or (gate("FW") if base == "FWX" else None)
        hot_rm = [h for h in hot if V[h] == "REMOVES"]
        hot_sep = []
        for h in hot_rm:
            lo, hi_ = ci([b[h] - b[base] for b in boots])
            if hi_ < 0:
                hot_sep.append(f"{h}: W95({h}) - W95({base}) = {W95[h] - W95[base]:.1f} [{lo:.1f}, {hi_:.1f}]")
        if g:
            d6 = g
        elif base == "FWX" and V["FW"] == "REMOVES":
            d6 = "moot: the inputs suffice (D3); T arms reported"
        elif V[base] == "REMOVES":
            d6 = f"moot at T 0.15: {base} already removes it; T arms reported"
        elif V[base] == "OUTSIDE-SET":
            d6 = f"OUTSIDE THE REGISTERED SET ({base} OUTSIDE-SET)"
        elif hot_sep:
            hh = "; ".join(hot_sep)
            if base == "FWX":
                d6 = (f"LAW BEYOND THE LOAD TERM, positive control met: with honest inputs and the excess form, a hotter T removes what FWX ({V[base]}) does not ({hh}); "
                      f"T (against the propagation price) holds the rest. Hotter is against K06's colder derivation: an owner ruling, not a fix{NOTE[base]}")
            else:
                d6 = (f"T ON THE WINDOW-ONLY MACHINE: with the honest window and main's count, a hotter T removes what MW ({V[base]}) does not ({hh}). "
                      f"It says nothing about the load term's form (MW does not test it); against K06's direction: an owner ruling, not a fix{NOTE[base]}")
        elif hot_rm:
            d6 = f"HOTTER T NOT SEPARATED from {base}: " + ", ".join(hot_rm) + " REMOVES, but W95(hot) - W95(" + base + ") is not wholly below 0"
        elif any(V[h] not in SCOREABLE_V for h in hot):
            d6 = "NOT DECIDED (" + ", ".join(f"{h} {V[h]}" for h in hot if V[h] not in SCOREABLE_V) + "; no scoreable hotter arm removes it)"
        elif all(V[h] in ("LEAVES", "PARTIAL") for h in hot):
            d6 = (f"NOT T EITHER (to 0.60): neither the excess form nor a hotter T removes it; the cause is outside this experiment" if base == "FWX"
                  else "T DOES NOT REMOVE IT on the window-only machine (to 0.60)")
        else:
            d6 = f"OUTSIDE THE REGISTERED SET ({base} {V[base]}, " + ", ".join(f"{h} {V[h]}" for h in hot) + ")"
        print(f"  D6 temperature on the {base} machine{' (positive control)' if base == 'FWX' else ''}: " + d6)

    # predictions
    print("== predictions (§5.6)")
    tol = lambda p: max(0.008, 0.15 * p)
    for a in ("M", "MW", "F", "FW"):
        sc = [w for w in R1_WS if ok(a, w)]
        out = [w for i, w in enumerate(R1_WS) if ok(a, w) and abs(S[a][w] - R1[a][i]) > tol(R1[a][i])]
        res = "REFUTED" if len(out) >= 3 else "HOLDS" if len(sc) - len(out) >= 5 else "UNSCORED"
        print(f"  R1 {a}: outside at {out} of {len(sc)} scoreable -> {res}")
    ws = [w for w in WS if w <= 320]
    bad = [w for w in ws if ok("MW", w) and ok("M", w) and diff_ci(cells[("MW", w)]["sh"], cells[("M", w)]["sh"])[1] <= 0]
    allg = all(ok("MW", w) and ok("M", w) and gt("MW", "M", w) for w in ws)
    print(f"  R2 MW > M at W <= 320: {'REFUTED' if bad else 'HOLDS' if allg else 'NOT SHOWN'} (MW <= M at {bad})")
    r3 = (224, 256, 288, 320)
    if all(ok("F", w) and ok("M", w) for w in r3):
        ng = [w for w in r3 if not gt("F", "M", w)]
        ratio = st.median(S["F"][w] / S["M"][w] for w in r3)
        res = "REFUTED" if (len(ng) >= 2 or ratio > 2) else "HOLDS" if (not ng and 1.05 <= ratio <= 1.6) else "NOT SHOWN"
        print(f"  R3 F > M at 224-320, ratio 1.05-1.6: not shown at {ng}, ratio {ratio:.2f} -> {res}")
    else:
        print("  R3: UNSCORED")
    r4 = (224, 256, 272, 288, 304, 320, 336, 384)
    ge = [w for w in r4 if ok("FW", w) and ok("MW", w) and diff_ci(cells[("FW", w)]["sh"], cells[("MW", w)]["sh"])[0] >= 0]
    alll = all(ok("FW", w) and ok("MW", w) and lt("FW", "MW", w) for w in r4)
    print(f"  R4 FW < MW at 224-384: {'REFUTED' if ge else 'HOLDS' if alll else 'NOT SHOWN'} (FW >= MW at {ge})")
    for a, (lo_, hi_) in list(R1_W95.items()) + list(W95_PRED.items()):
        blo, bhi = ci([b[a] for b in boots])
        res = "HOLDS" if lo_ <= W95[a] <= hi_ else "REFUTED" if (bhi < lo_ or blo > hi_) else "NOT SHOWN"
        print(f"  W95 {a} in {lo_}-{hi_}: {W95[a]:.1f} [{blo:.1f}, {bhi:.1f}] -> {res}")
    for a, pv in V_PRED.items():
        res = "UNSCORED" if V.get(a) not in SCOREABLE_V else "HOLDS" if V[a] in pv else "REFUTED"
        print(f"  V {a} predicted {sorted(pv)}: {V.get(a)} -> {res}")
    if all(ok("FWX", w) and ok("FW", w) for w in (192, 224, 288, 304, 320, 336)):
        lo_ok = all(lt("FWX", "FW", w) for w in (192, 224))
        hi_ok = all(gt("FWX", "FW", w) for w in (288, 304, 320, 336))
        ref = gt("FWX", "FW", 192) or lt("FWX", "FW", 304) or lt("FWX", "FW", 320)
        print(f"  X1 crossover: FWX < FW at 192, 224 ({lo_ok}); FWX > FW at 288-336 ({hi_ok}) -> {'REFUTED' if ref else 'HOLDS' if lo_ok and hi_ok else 'NOT SHOWN'}")
    else:
        print("  X1: UNSCORED")
    if ok("FWX", 320) and ok("FW", 320):
        v = s0["FWX"][320]
        lo, hi_ = diff_ci(cells[("FWX", 320)]["sh"], cells[("FW", 320)]["sh"], k="s", i=0)
        res = "REFUTED" if (lo >= 0 or v <= 19) else "HOLDS" if (hi_ < 0 and 20 <= v <= 23.5) else "NOT SHOWN"
        print(f"  X2 s0,FWX(320) = {v:.1f} ms (20-23.5), below FW's {s0['FW'][320]:.1f}: difference [{lo:.1f}, {hi_:.1f}] -> {res}")
    else:
        print("  X2: UNSCORED")
    xs = [w for w in FWX_MODEL if ok("FWX", w)]
    outx = [w for w in xs if not (0.8 <= S["FWX"][w] / FWX_MODEL[w] <= 1.25)]
    print(f"  X3 S_FWX/model in 0.8-1.25 at 256-320: outside at {outx} of {len(xs)} -> {'REFUTED' if len(outx) >= 3 else 'HOLDS' if len(xs) - len(outx) >= 4 else 'NOT SHOWN'}")
    if ok("MWT60", 192) and ok("FWXT60", 192):
        a_, b_ = S["MWT60"][192], S["FWXT60"][192]
        print(f"  T1 S(192) >= 0.15 at T 0.60: MWT60 {a_:.3f}, FWXT60 {b_:.3f} -> {'HOLDS' if min(a_, b_) >= 0.15 else 'REFUTED' if min(a_, b_) <= 0.12 else 'NOT SHOWN'}")
    else:
        print("  T1: UNSCORED")

    # readouts
    print("== readouts")
    for a in ARMS:
        ks = " ".join(f"{w}:{med(cells[(a, w)]['sh'], 'k', 0):.2f}/{med(cells[(a, w)]['sh'], 'k', 1):.2f}/{med(cells[(a, w)]['sh'], 'a1'):.0f}" for w in WS if cells[(a, w)]["sh"])
        print(f"  count witness k0/k1/a1 {a}: {ks}")
    for a in sorted(X_ON):
        print(f"  leg-1 LATE share of ticks with I1 > W1 = 95.4, {a}: " + " ".join(f"{w}:{med(cells[(a, w)]['sh'], 'x1'):.2f}" for w in WS if cells[(a, w)]["sh"]))
    for a in sorted(X_ON):
        v = cells[(a, 192)]["sh"]
        if v:
            print(f"  {a} at W 192: I0/W0 = {med(v, 'I', 0) / 152.6:.3f}; excess non-zero share on leg 0 = {st.median(r['px'][1] / max(1, r['px'][2]) for r in v):.3f}")
    print("== stall readout (§5.7)")
    old = sys.argv
    sys.argv = ["stall2.py"] + dirs
    try:
        stall2.main()
    finally:
        sys.argv = old


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("topup", "score"):
        print(__doc__)
        sys.exit(2)
    (topup if sys.argv[1] == "topup" else score)(sys.argv[2:])
