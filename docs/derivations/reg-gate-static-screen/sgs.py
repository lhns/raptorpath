"""Scorer of the gate static-store screen (reg-gate-static-screen.md §5-§8), applied literally.

Usage:
  python -I sgs.py topup <rows dir> [...]                  cells that need the top-up seeds (§5), from the void fields only
  python -I sgs.py score <rows dir> [...] --idm <new M W320 s42 -c.log> <round-1 fid -c.log>
  python -I sgs.py rows  <rows dir> [...]                  every row's fields, one line per row (the per-row table)

Reads the rows raptorpath/tests/sim_full_store.rs writes, arms M, R, G, G7 (names <arm>W<W>-s<seed>).
Each arm is scored against its OWN W 2048 control (§6.1); the reading at main's control is reported. DEC (§2.5) is the
gate arm that decides D1, D2 and D4; the other gate arm is reported beside it.
Field readers: sim-c8-honest-inputs/hi.py (share, goodput, echo and wire RTT, the static-store witness; LATE = t >= 15 s
to the drain) and st0.py beside this file (the gate and queue fields over 15 s <= t <= last tick - 2 s).
Void order (§5): NO_DATA; LOST-PATH; SOURCE-COLLAPSE; STALL by kind; the static-store witness; n per cell and field.
"""
import contextlib
import glob
import io
import os
import random
import re
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "sim-c8-honest-inputs"))
import hi  # noqa: E402
import stall2  # noqa: E402
import st0  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
ARMS = ("M", "R", "G", "G7")
DEC = "G7"                    # the deciding gate arm (§2.5): G7 passed its stage 0 on all five criteria (s0b.out)
OTHER = lambda: "G" if DEC == "G7" else "G7"
WS = (192, 224, 256, 288, 304, 320, 336, 352, 384, 448, 512, 640, 768)
CTL = 2048
NMIN = 8
CTL_MIN = 16
NB = 2000
DROP_MAX = 0.10
CAP_SHARE = 20 / 120          # the slow leg's capacity share: link rates 100 / 20 Mbit/s (SIM_LEG0 / SIM_LEG1)
S_SPILL = 0.9 * CAP_SHARE     # 0.150: the slow leg under-fed by more than 10 % (a declared line, §6.2)
S_SENS = (0.8 * CAP_SHARE, 0.95 * CAP_SHARE)   # registered sensitivity lines, 0.133 and 0.158
EXIT_B = 300 * 1248           # leg 1 still at bbr_rs's start-up window: quinn window above 300 datagrams (§2.6)
L_G7 = 7.2                    # RWM_TEST_HOFF_L_MS on G7
SPILL_WS = (256, 288, 320)
D2_WS = (256, 288, 304, 320, 336, 352, 384)   # D2's band, chosen after stage 0b (the gate-open small stores), §6.2    # main's spill regime (round 2: S_M 0.033 / 0.059 / 0.085)
FLOOR0 = 16.0                 # the fast leg's queue-free loop top, ms (2·(2 + 6), rounds 1-2)
FLOOR1 = 50.0
BASE = 272.8                  # the base law, main's (store-coupling.md §0); used only in a printed ratio
BASELINE_POOLED = 324.8       # round 2's W95(M), pooled control (reg7.out)
BASELINE_OWN = 320.6          # round 2's M rows against M's own W 2048 control (power0.out)
REP_BAND = (312.8, 331.7)     # power0.out (b), own control n = 10, static n = 12
R2_SHARE_M = {192: 0.0067, 224: 0.0147, 256: 0.0326, 288: 0.0591, 304: 0.0693, 320: 0.0846, 336: 0.0932, 384: 0.1155, 448: 0.1254}   # power0.out (d)
WIT = {  # (RWM_HOFF_GATE echo, [FSCC] quic_cc, [QCC] lines present, [HOFF] gate=on lines present)
    "M": ("0", "-", False, False),
    "R": ("0", "bbr_rs", True, False),
    "G": ("1", "bbr_rs", True, True),
    "G7": ("1", "bbr_rs", True, True),
}
NAME = re.compile(r"c8-100@def-(M|R|G7|G)W(\d+)-s(\d+)-r1-a1-all\.log$")
LEG1Q = re.compile(r" p1:infl=.*? qcwnd=(\d+) ")
QCC1 = re.compile(r"^\[QCC\] t=([\d.]+)s .*? p1:qm=(\w)")
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?src=(\d+)sym/s .*?cum=(\d+)/")


# ---------------------------------------------------------------- void classes on one row

def late_ticks(path):
    """Client-sender LATE ticks (t >= 15 s) as (t, O, C, src). Matches full logs and the slim extract alike."""
    out = []
    for line in open(path, errors="replace"):
        m = DIAG.match(line)
        if m and int(m.group(5)) > 100 and float(m.group(1)) >= 15.0:
            out.append((float(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    return out


def leg1_exit(path):
    """(exit_s, qS, post-exit source rate): exit_s = the last client [DIAG] tick whose leg-1 quinn window is above 300
    datagrams (bbr_rs's start-up window held; 0.0 if none; meaningless on M, whose quinn BBR window is larger); qS =
    the share of [QCC] reads at 15 s <= t <= last tick - 2 s with leg 1 in start-up (None without [QCC]); the
    post-exit rate = the mean [DIAG] src over client ticks t >= max(15, exit + 1) without the last four, None if
    fewer than 20 such ticks (5 s) remain (§2.6)."""
    ex, qr, tk = 0.0, [], []
    for line in open(path, errors="replace"):
        m = DIAG.match(line)
        if m and int(m.group(5)) > 100:
            t = float(m.group(1))
            q = LEG1Q.search(line)
            if q and int(q.group(1)) > EXIT_B:
                ex = t
            tk.append((t, int(m.group(4))))
            continue
        q = QCC1.match(line)
        if q:
            qr.append((float(q.group(1)), q.group(2) == "S"))
    last = tk[-1][0] if tk else 0.0
    ql = [s_ for t, s_ in qr if 15.0 <= t <= last - 2.0]
    post = [v for t, v in tk[:-4] if t >= max(15.0, ex + 1.0)]
    return ex, (sum(ql) / len(ql) if ql else None), (sum(post) / len(post) if len(post) >= 20 else None)


def lost_path_s(tk, W):
    """Longest run of consecutive LATE ticks with C = W/2 (one live path in the pooled cap), seconds."""
    run, best = None, 0.0
    for t, _, c, _ in tk:
        if c == W // 2:
            run = t if run is None else run
            best = max(best, t - run)
        else:
            run = None
    return best


def collapse_s(tk, W):
    """Longest LATE source collapse, seconds: src below half the row's LATE median on consecutive 0.25 s ticks with the
    cap still at W (C = W on every tick of the run; place-load-law.md §5.3 read occupancy = cap, which the gate machine
    fails by design, §5.3 here), the run neither starting on the first LATE tick nor touching the last four."""
    if len(tk) < 24:
        return 0.0
    tk = tk[:-4]
    med = st.median(x[3] for x in tk)
    best, i = 0, 0
    while i < len(tk):
        if tk[i][3] < 0.5 * med:
            j = i
            while j < len(tk) and tk[j][3] < 0.5 * med:
                j += 1
            if i > 0 and j < len(tk) and all(x[2] == W for x in tk[i:j]):
                best = max(best, j - i)
            i = j
        else:
            i += 1
    return best * 0.25


# ---------------------------------------------------------------- load and voids

def load(dirs):
    """cells[(arm, W)] = {"gp": rows valid for goodput, "sh": rows valid for share}; plus the void ledger."""
    files = []
    for d in dirs:
        files += sorted(glob.glob(os.path.join(d, "**", "*-all.log"), recursive=True))
    ledger = []          # (arm, W, seed, class, detail)
    cells, cell_void = {}, set()
    by = {}
    for f in files:
        m = NAME.search(os.path.basename(f))
        if not m:
            continue
        a, W, seed = m.group(1), int(m.group(2)), int(m.group(3))
        with contextlib.redirect_stdout(io.StringIO()):
            r = hi.row(f)
        if r is None:
            ledger.append((a, W, seed, "NO_DATA", ""))
            continue
        r["seed"], r["W"], r["arm"], r["path"] = seed, W, a, f
        r["rate"] = sum(r["lam"])   # LATE source placements per s (the start-up-free rate, §6.1)
        r["capw"] = sum(c == W for c in r["caps"]) / len(r["caps"])
        r["x"] = st0.row(f, hi.BYTES, t_lo=15.0)
        r["exit"], r["qS"], r["post"] = leg1_exit(f)
        tk = late_ticks(f)
        lp = lost_path_s(tk, W)
        if W != CTL and lp >= 2.0:
            ledger.append((a, W, seed, "LOST-PATH", f"C = W/2 for {lp:.1f} s"))
            continue
        cs = collapse_s(tk, W) if W != CTL else 0.0
        if cs >= 2.0:
            ledger.append((a, W, seed, "SOURCE-COLLAPSE", f"{cs:.2f} s"))
            continue
        r["stall"] = stall2.stall_kind(f)
        if r["stall"] == "late":
            ledger.append((a, W, seed, "STALL-late", ""))
            continue
        if r["stall"] == "pre":
            ledger.append((a, W, seed, "STALL-pre", "goodput fields void"))
        by.setdefault((a, W), []).append(r)
    for a in ARMS:
        for W in WS + (CTL,):
            v = by.get((a, W), [])
            if W != CTL:
                bad = [r for r in v if r["capw"] < 0.95]
                for r in bad:
                    ledger.append((a, W, r["seed"], "STATIC-WITNESS", f"capw {r['capw']:.2f}"))
                if len(bad) > 1:
                    cell_void.add((a, W))
                    v = []
                v = [r for r in v if r["capw"] >= 0.95]
            cells[(a, W)] = {"sh": v, "gp": [r for r in v if r["stall"] is None]}
    return cells, cell_void, ledger


def n(cells, a, w, f):
    return len(cells.get((a, w), {}).get(f, []))


def topup(dirs):
    cells, cell_void, ledger = load(dirs)
    for cls in ("NO_DATA", "LOST-PATH", "SOURCE-COLLAPSE", "STALL-late", "STALL-pre", "STATIC-WITNESS"):
        print(f"{cls}: {sum(x[3] == cls for x in ledger)}")
    print(f"VOID cells: {sorted(cell_void) or 'none'}")
    need = sorted({w for a in ARMS for w in WS + (CTL,) if n(cells, a, w, "gp") < (CTL_MIN if w == CTL else NMIN) or n(cells, a, w, "sh") < NMIN})
    for a in ARMS:
        print(f"  {a}: n goodput/share " + " ".join(f"{w}:{n(cells, a, w, 'gp')}/{n(cells, a, w, 'sh')}" for w in WS + (CTL,)))
    print("TOPUP cells (seeds 421-424, every arm): " + (" ".join(str(w) for w in need) if need else "none"))


# ---------------------------------------------------------------- statistics

def gp_curve(gpcells, ctl, key="gp"):
    return [(w, st.median(r[key] for r in gpcells[w] if r.get(key) is not None) / ctl) for w in WS] + [(CTL, 1.0)]


def w95(gpcells, ctl, key="gp"):
    """(last, first) upward crossings of 0.95 of the control by linear interpolation over the static cells, the
    control as the last point. last = the store above which every cell stays at >= 0.95 (the scored W95).
    nan if a static cell is empty; -inf below the grid; inf if the crossing lies above W 768 (off the grid)."""
    if ctl != ctl or any(not [r for r in gpcells[w] if r.get(key) is not None] for w in WS):
        return float("nan"), float("nan")
    pts = gp_curve(gpcells, ctl, key)
    ups = [w0 + (0.95 - g0) * (w1 - w0) / (g1 - g0) for (w0, g0), (w1, g1) in zip(pts, pts[1:]) if g0 < 0.95 <= g1]
    if not ups:
        return (float("-inf"), float("-inf")) if pts[0][1] >= 0.95 else (float("inf"), float("inf"))
    last, first = ups[-1], ups[0]
    if all(g >= 0.95 for _, g in pts) and pts[0][1] >= 0.95:
        return float("-inf"), float("-inf")
    fix = lambda x: float("inf") if x > WS[-1] else x
    return fix(last), fix(first)


def redips(gpcells, ctl):
    """Static cells above the first crossing whose median reads below 0.95 (a non-monotone curve)."""
    pts = gp_curve(gpcells, ctl)
    seen, out = False, []
    for w, g in pts:
        if g >= 0.95:
            seen = True
        elif seen:
            out.append(w)
    return out


def ci(xs):
    xs = sorted(x for x in xs if x == x and abs(x) < float("inf"))
    if not xs:
        return float("nan"), float("nan")
    return xs[int(0.05 * len(xs))], xs[int(0.95 * len(xs)) - 1]


def med_ci(v, get, seed):
    rnd = random.Random(seed)
    xs = sorted(st.median(get(rnd.choice(v)) for _ in v) for _ in range(NB))
    return xs[int(0.05 * NB)], xs[int(0.95 * NB) - 1]


def pairs_of(a, b, get):
    """Per-seed differences x - y over the seeds both cells hold (arms share seeds, §4)."""
    pb = {r["seed"]: r for r in b}
    return [get(r) - get(pb[r["seed"]]) for r in a if r["seed"] in pb and get(r) is not None and get(pb[r["seed"]]) is not None]


def diff_point(a, b, get):
    """The difference estimate diff_ci bounds: the median of per-seed differences where the cells share >= NMIN seeds,
    else the difference of medians."""
    d = pairs_of(a, b, get)
    return st.median(d) if len(d) >= NMIN else st.median(get(r) for r in a) - st.median(get(r) for r in b)


def diff_ci(a, b, get, seed=11):
    """90 % interval of x - y. Paired where the two cells share >= NMIN seeds (seeds resampled, the median of per-seed
    differences: seed 501 runs 8-10 Mbit/s low on every arm, so pairing removes the shared seed effect, §6.1); else the
    unpaired difference of medians."""
    rnd = random.Random(seed)
    d = pairs_of(a, b, get)
    if len(d) >= NMIN:
        xs = sorted(st.median(rnd.choice(d) for _ in d) for _ in range(NB))
    else:
        xs = sorted(st.median(get(rnd.choice(a)) for _ in a) - st.median(get(rnd.choice(b)) for _ in b) for _ in range(NB))
    return xs[int(0.05 * NB)], xs[int(0.95 * NB) - 1]


share = lambda r: r["share"]


# ---------------------------------------------------------------- the decision (pure: cells in, lines out)

def rows_with(v, key):
    return [r for r in v if r.get(key) is not None]


def ctl_of(cells, a, key, f, own):
    v = rows_with(cells[(a if own else "M", CTL)][f], key)
    return st.median(r[key] for r in v) if v else float("nan")


def floor_cells(cells, a, key, f, nmin):
    """{W: rows with the field} for arm a; a cell with fewer than nmin such rows is emptied (the reading is then not
    computable rather than computed on a selected subsample, §6.1)."""
    out = {}
    for w in WS + (CTL,):
        v = rows_with(cells[(a, w)][f], key)
        out[w] = v if len(v) >= (nmin if w != CTL else max(nmin, 1)) else []
    return out


def boots_of(cells, seed=7, key="gp", f="gp", own=True, nmin=0):
    """Joint bootstrap: per resample, the controls (each arm's own W 2048 rows, or M's) and every arm's static cells."""
    fc = {a: floor_cells(cells, a, key, f, nmin) for a in ARMS}
    cr = {a: fc[a if own else "M"][CTL] for a in ARMS}
    gpc = {a: {w: fc[a][w] for w in WS} for a in ARMS}
    rnd = random.Random(seed)
    out = []
    for _ in range(NB):
        cm = {}
        for a in ARMS:
            k = a if own else "M"
            if k not in cm:
                v = cr[a]
                cm[k] = st.median(r[key] for r in [rnd.choice(v) for _ in v]) if v else float("nan")
        out.append({a: w95({w: [rnd.choice(v) for _ in v] if v else [] for w, v in gpc[a].items()}, cm[a if own else "M"], key)[0] for a in ARMS})
    return out


def decide(cells, wit, glob_fail, boots=None):
    """Returns (W95 by arm, verdict notes, decision lines). wit: {arm: (ok, text)}; glob_fail: list of reasons."""
    lines = []
    gpc = {a: {w: cells[(a, w)]["gp"] for w in WS} for a in ARMS}
    W = {a: w95(gpc[a], ctl_of(cells, a, "gp", "gp", True)) for a in ARMS}
    boots = boots if boots is not None else boots_of(cells)
    # Readings printed beside D1-D3 (§6.1); they never change a statement, only flag a disagreement:
    # main's control (goodput), the LATE source rate and the post-exit source rate (each against the arm's own control).
    alt = {}
    for nm, key, f, own, sd, nmin in (("main's-control", "gp", "gp", False, 8, 0), ("LATE-rate", "rate", "sh", True, 9, 0),
                                      ("post-exit-rate", "post", "sh", True, 10, NMIN)):
        fc = {a: floor_cells(cells, a, key, f, nmin) for a in ARMS}
        WA = {}
        for a in ARMS:
            cv = fc[a if own else "M"][CTL]
            c = st.median(r[key] for r in cv) if cv else float("nan")
            WA[a] = w95({w: fc[a][w] for w in WS}, c, key)[0]
        alt[nm] = (WA, boots_of(cells, seed=sd, key=key, f=f, own=own, nmin=nmin))
    status = {}
    for a in ARMS:
        last = W[a][0]
        drop = sum(1 for b in boots if not (abs(b[a]) < float("inf"))) / len(boots)
        if glob_fail:
            status[a] = "UNSCOREABLE (global: " + "; ".join(glob_fail) + ")"
        elif n(cells, a, CTL, "gp") < CTL_MIN:
            status[a] = f"UNSCOREABLE (own control n {n(cells, a, CTL, 'gp')} < {CTL_MIN})"
        elif not wit[a][0]:
            status[a] = "UNSCOREABLE (arm witness)"
        elif last != last:
            status[a] = "UNSCOREABLE (a static cell is empty or void)"
        elif not abs(last) < float("inf"):
            status[a] = f"NEEDS-MORE-grid (W95 {last})"
        elif drop > DROP_MAX:
            status[a] = f"NEEDS-MORE-grid ({drop:.0%} of resamples off the grid)"
        else:
            cv = gp_curve(gpc[a], ctl_of(cells, a, "gp", "gp", True))
            br = [w for (w0, g0), (w1, g1) in zip(cv, cv[1:]) if g0 < 0.95 <= g1 for w in (w0, w1) if w != CTL]
            low = [w for w in br if n(cells, a, w, "gp") < NMIN]
            status[a] = f"UNSCOREABLE (deciding cells {low} have n < {NMIN})" if low else "OK"
    ok = {a: status[a] == "OK" for a in ARMS}

    def wline(x, y, tag, less, more, report_only=False):
        if report_only and not (wit[x][0] and wit[y][0]) or glob_fail:
            return f"{tag}: NOT DECIDED (" + ", ".join(f"{z} {status[z]}" for z in (x, y) if not ok[z]) + ")"
        if report_only and not (ok[x] and ok[y]):
            return f"{tag}: REPORTED (" + ", ".join(f"{z} {status[z]}" for z in (x, y) if not ok[z]) + ")"
        if not (ok[x] and ok[y]):
            return f"{tag}: NOT DECIDED (" + ", ".join(f"{z} {status[z]}" for z in (x, y) if not ok[z]) + ")"
        lo, hi_ = ci([b[x] - b[y] for b in boots])
        d = W[x][0] - W[y][0]
        txt = f"W95({x}) - W95({y}) = {d:.1f} [{lo:.1f}, {hi_:.1f}]"
        side = (-1 if hi_ < 0 else 1 if lo > 0 else 0)
        rtxt = ""
        for nm, (WA, bb) in alt.items():
            rlo, rhi = ci([b[x] - b[y] for b in bb])
            rside = (-1 if rhi < 0 else 1 if rlo > 0 else 0) if rlo == rlo else None
            rtxt += f"; {nm} reading {WA[x] - WA[y]:.1f} [{rlo:.1f}, {rhi:.1f}]"
            if rside is None:
                rtxt += " (not computable)"
            elif rside != side:
                rtxt += f" -- {nm.upper()} DISAGREES"
        # The absolute check (§6.1): between the two crossings, the per-cell goodput difference x - y must not contradict
        # the statement (LESS: x carries no less there; MORE: x carries no more). Shown the other way at some cell and
        # the statement's way at none -> the statement is a plateau difference, flagged.
        if side != 0:
            lo_w, hi_w = sorted((W[x][0], W[y][0]))
            ws_ = [w for w in WS if lo_w <= w <= hi_w and n(cells, x, w, "gp") >= NMIN and n(cells, y, w, "gp") >= NMIN]
            d_ = {w: diff_ci(cells[(x, w)]["gp"], cells[(y, w)]["gp"], lambda r: r["gp"], seed=w) for w in ws_}
            pos = [w for w in ws_ if d_[w][0] > 0]
            neg = [w for w in ws_ if d_[w][1] < 0]
            against, for_ = (neg, pos) if side < 0 else (pos, neg)
            if against and not for_:
                rtxt += f" -- PER-CELL GOODPUT CONTRADICTS at {against}: a plateau difference, not a store difference"
        if report_only:
            return f"{tag}: REPORTED, NO STATEMENT ({txt}{rtxt})"
        out = f"{less} ({txt}{rtxt})" if side < 0 else f"{more} ({txt}{rtxt})" if side > 0 else f"NOT SEPARATED ({txt}{rtxt})"
        return f"{tag}: " + out

    # D2, scored on the per-cell paired goodput difference over D2_WS (§6.2): per cell the median of per-seed x - y
    # with a seed bootstrap (n >= NMIN pairs). A statement needs the interval on one side at two adjacent band cells
    # and on the other side at none; it prints the size. W95(x) - W95(y) and its readings print beside it.
    def d2_line(x, y, tag):
        if glob_fail or not (wit[x][0] and wit[y][0]):
            return f"{tag}: NOT DECIDED (" + ", ".join(f"{z} {status[z]}" for z in (x, y) if not wit[z][0] or glob_fail) + ")"
        rd, pos, neg, low = {}, [], [], []
        for w in D2_WS:
            a_, b_ = cells[(x, w)]["gp"], cells[(y, w)]["gp"]
            d = pairs_of(a_, b_, lambda r: r["gp"])
            if len(d) < NMIN:
                low.append(w)
                continue
            lo, hi_ = diff_ci(a_, b_, lambda r: r["gp"], seed=w)
            rd[w] = (st.median(d), lo, hi_, len(d))
            if lo > 0:
                pos.append(w)
            elif hi_ < 0:
                neg.append(w)
        if len(rd) < 2:
            return f"{tag}: NOT DECIDED (fewer than two band cells with n >= {NMIN} pairs; short: {low})"
        adj = lambda ws: any(D2_WS.index(u) + 1 == D2_WS.index(v) for u, v in zip(ws, ws[1:]) if u in D2_WS and v in D2_WS)
        cellt = " ".join(f"{w}:{m:+.2f}[{lo:+.2f},{hi_:+.2f}]n{k}" for w, (m, lo, hi_, k) in rd.items())
        size = lambda ws: f"{min(rd[w][0] for w in ws):+.2f} to {max(rd[w][0] for w in ws):+.2f} Mbit/s at {ws}"
        wt = (f"; W95({x}) - W95({y}) reported: {W[x][0] - W[y][0]:.1f} [{ci([b[x] - b[y] for b in boots])[0]:.1f}, "
              f"{ci([b[x] - b[y] for b in boots])[1]:.1f}] ({status[x]}; {status[y]})")
        tail = f" (per cell {cellt}{'; short of pairs: ' + str(low) if low else ''}{wt})"
        if adj(pos) and not neg:
            return f"{tag}: THE GATE ({x}) CARRIES MORE THAN bbr_rs ALONE AT THE SAME STORE, {size(pos)}" + tail
        if adj(neg) and not pos:
            return f"{tag}: THE GATE ({x}) CARRIES LESS THAN bbr_rs ALONE AT THE SAME STORE, {size(neg)}" + tail
        why = "shown both ways" if pos and neg else "no two adjacent cells on one side"
        return f"{tag}: NOT SEPARATED ({why})" + tail

    for g, tag in ((DEC, ""), (OTHER(), " [reported]")):
        lines.append(wline(g, "M", f"D1{tag} {g} against the simulator's main (reported; M carries quinn's b-hat artefact)", "", "", report_only=True))
        lines.append(d2_line(g, "R", f"D2{tag} {g} against bbr_rs alone (paired goodput at the same store, W {D2_WS[0]}-{D2_WS[-1]})"))
    lines.append(wline("R", "M", "D3 bbr_rs alone against the simulator's main (reported; M carries quinn's b-hat artefact)", "", "", report_only=True))

    # D4: does the gate machine keep a spill (the slow leg under-fed) at small static stores?
    def spill_line(a, line=S_SPILL):
        if glob_fail or not wit[a][0]:
            return f"NOT DECIDED ({a} {status[a] if not ok[a] else 'arm witness'})"
        if any(n(cells, a, w, "sh") < NMIN or n(cells, "M", w, "sh") < NMIN for w in SPILL_WS):
            return f"NOT DECIDED (a share cell at {SPILL_WS} has n < {NMIN})"
        kept, gone, above, below = [], [], [], []
        for w in SPILL_WS:
            lo, hi_ = med_ci(cells[(a, w)]["sh"], share, seed=w)
            if hi_ < line:
                kept.append(w)
            elif lo >= line:
                gone.append(w)
            if a != "M":
                lo2, hi2 = diff_ci(cells[(a, w)]["sh"], cells[("M", w)]["sh"], share, seed=w)
                if lo2 > 0:
                    above.append(w)
                elif hi2 < 0:
                    below.append(w)
        if len(gone) == len(SPILL_WS):
            return f"{a} REMOVES THE SPILL: S >= {line:.3f} shown at every W in {SPILL_WS}"
        if kept:
            if a == "M":
                return f"M KEEPS ITS SPILL (S < {line:.3f} shown at {kept})"
            if len(above) == len(SPILL_WS):
                return f"{a} KEEPS A SPILL, REDUCED: S < {line:.3f} shown at {kept}; S_{a} > S_M shown at every W in {SPILL_WS}"
            if not above:
                sign = f"S_{a} < S_M shown at {below}" if below else f"S_{a} - S_M not shown either way"
                return f"{a} KEEPS MAIN'S SPILL: S < {line:.3f} shown at {kept}; S_{a} > S_M shown at none of {SPILL_WS}; {sign}"
            return f"{a} KEEPS A SPILL, PARTLY REDUCED: S < {line:.3f} shown at {kept}; S_{a} > S_M shown at {above} only"
        return f"{a}: SPILL NOT RESOLVED at {SPILL_WS} (no cell's interval wholly on either side of {line:.3f})"

    def spill_full(a):
        main = spill_line(a)
        stem = lambda t: t.split(":")[0].split(" (")[0]
        alts = [(x, spill_line(a, x)) for x in S_SENS]
        flag = [f"{x:.3f}: {stem(t)}" for x, t in alts if stem(t) != stem(main)]
        return main + (f" -- SENSITIVE TO THE LINE ({'; '.join(flag)})" if flag else f" (same statement at {S_SENS[0]:.3f} and {S_SENS[1]:.3f})")

    lines.append(f"D4 the spill on the gate machine {DEC} (share deficit at W 256-320): " + spill_full(DEC))
    lines.append(f"D4 [reported] the same on {OTHER()}: " + spill_full(OTHER()))
    lines.append("D4' the same reading on bbr_rs alone: " + spill_full("R"))
    lines.append("D4'' the same reading on main (premise check): " + spill_full("M"))
    return W, status, lines, boots, alt


# ---------------------------------------------------------------- witnesses

def arm_witness(cells, a):
    rows = [r for w in WS + (CTL,) for r in cells[(a, w)]["sh"]]
    if not rows:
        return False, "no rows"
    g, cc, qcc, on = WIT[a]
    bad = []
    for r in rows:
        x = r["x"]
        ok = (x["gate_echo"] == g and x["fscc"] == cc and (x["qcc_lines"] > 0) == qcc and (x["gate_on_lines"] > 0) == on
              and x["pool_echo"] == str(r["W"] // 2) and x["store_echo"] == "unset")
        if on:
            ok = ok and x["gate_off_lines"] == 0
            L = x.get("h_L0")
            # the reserve executes as labelled: G7 pinned at 7.2 ms, G at the sim's measured value (seam off)
            ok = ok and L is not None and (abs(L - L_G7) <= 0.05 if a == "G7" else L < 3.0)
        if not ok:
            bad.append(f"W{r['W']}s{r['seed']}")
    txt = f"{len(rows) - len(bad)}/{len(rows)} rows pass (gate={g}, quic_cc={cc}, [QCC] {'>0' if qcc else '=0'}, gate=on {'>0' if on else '=0'}, pool = W/2, RWM_STORE unset"
    txt += (", L = 7.20 ms)" if a == "G7" else ", L < 3 ms)" if on else ")")
    if on:
        hb = [r["x"].get("h_hb0") for r in cells[(a, CTL)]["sh"] if r["x"].get("h_hb0") is not None]
        acts = bool(hb) and st.median(hb) >= 0.3
        txt += f"; the gate acts: hand_bind leg 0 at W {CTL} median {st.median(hb) if hb else float('nan'):.2f} (needs >= 0.3)"
        return not bad and acts, txt + (f"; failing: {bad[:8]}" if bad else "")
    return not bad, txt + (f"; failing: {bad[:8]}" if bad else "")


def witness_i(args):
    if "--idm" not in args:
        return False, "no identity row given"
    i = args.index("--idm")
    new, ref = args[i + 1], args[i + 2]
    ok = os.path.exists(new) and os.path.exists(ref) and open(new, "rb").read() == open(ref, "rb").read()
    return ok, f"M W320 s42 -c.log byte-equal to round 1's fidelity row: {ok}"


def witness_r():
    p = os.path.join(HERE, "identity-r.txt")
    if not os.path.exists(p):
        return False, "identity-r.txt missing"
    t = open(p, encoding="utf-8").read()
    return "RESULT PASS" in t, t.strip().splitlines()[-1]


# ---------------------------------------------------------------- score

def medn(xs):
    xs = list(xs)
    return st.median(xs) if xs else float("nan")


def fm(v, d=3):
    return "-" if v is None or v != v else f"{v:.{d}f}"


def score(args):
    assert DEC in ("G", "G7"), "DEC must be fixed (§2.5) before scoring"
    dirs = [d for d in args if not d.startswith("--")]
    if "--idm" in args:
        i = args.index("--idm")
        dirs = [d for d in dirs if d not in args[i + 1:i + 3]]
    cells, cell_void, ledger = load(dirs)
    print(f"== deciding gate arm (§2.5): {DEC}; reported: {OTHER()}")
    print("== voids (§5, in order)")
    for cls in ("NO_DATA", "LOST-PATH", "SOURCE-COLLAPSE", "STALL-late", "STALL-pre", "STATIC-WITNESS"):
        hits = [x for x in ledger if x[3] == cls]
        print(f"  {cls}: {len(hits)}  " + " ".join(f"{a}W{w}s{s}{('(' + d + ')') if d else ''}" for a, w, s, _, d in hits))
        for a in ARMS:
            k = sum(1 for x in hits if x[0] == a)
            if k:
                print(f"    {a}: {k}")
    print(f"  VOID cells: {sorted(cell_void) or 'none'}")
    for a in ARMS:
        print(f"  {a}: n goodput/share " + " ".join(f"{w}:{n(cells, a, w, 'gp')}/{n(cells, a, w, 'sh')}" for w in WS + (CTL,)))

    okR, rtxt = witness_r()
    okI, itxt = witness_i(args)
    print(f"== witness R (release identity): {'PASS' if okR else 'FAIL'} ({rtxt})")
    print(f"== witness I (identity row): {'PASS' if okI else 'FAIL'} ({itxt})")
    wit = {a: arm_witness(cells, a) for a in ARMS}
    for a in ARMS:
        print(f"  arm witness {a}: {'PASS' if wit[a][0] else 'FAIL'} ({wit[a][1]})")

    glob_fail = []
    if not okR:
        glob_fail.append("witness R")
    if not okI:
        glob_fail.append("witness I")
    if not wit["M"][0]:
        glob_fail.append("M's arm witness")

    W, status, lines, boots, alt = decide(cells, wit, glob_fail)
    print(f"== controls: each arm's W {CTL} goodput (scored: own control; needs n >= {CTL_MIN})")
    own = {}
    for a in ARMS:
        v = [r["gp"] for r in cells[(a, CTL)]["gp"]]
        own[a] = st.median(v) if v else float("nan")
        lo, hi_ = med_ci(cells[(a, CTL)]["gp"], lambda r: r["gp"], seed=3) if v else (float("nan"),) * 2
        print(f"   {a} W {CTL}: median {own[a]:.2f} [{lo:.2f}, {hi_:.2f}] n = {len(v)}")
    print("== plateau gauge (reported): max over static W of the cell median goodput / the arm's own control; above 1.0 the"
          " own control is not the arm's plateau")
    for a in ARMS:
        v = [(st.median(r["gp"] for r in cells[(a, w)]["gp"]) / own[a], w) for w in WS if cells[(a, w)]["gp"] and own[a] == own[a]]
        print(f"   {a}: " + (f"{max(v)[0]:.3f} at W {max(v)[1]}" if v else "-"))
    print("== W95 at the arm's own control (scored: the last upward crossing); main's-control, LATE-rate and post-exit readings reported")
    gpc = {a: {w: cells[(a, w)]["gp"] for w in WS} for a in ARMS}
    for a in ARMS:
        lo, hi_ = ci([b[a] for b in boots])
        drop = sum(1 for b in boots if not (abs(b[a]) < float("inf"))) / len(boots)
        ctl = own[a]
        pts = " ".join(f"{w}:{st.median(r['gp'] for r in gpc[a][w]) / ctl:.3f}" if gpc[a][w] and ctl == ctl else f"{w}:-" for w in WS)
        rd = redips(gpc[a], ctl) if all(gpc[a][w] for w in WS) and ctl == ctl else []
        print(f"  {a}: gp/own ctl {pts}")
        print(f"     W95 {W[a][0]:.1f} [{lo:.1f}, {hi_:.1f}] (off-grid resamples {drop:.1%}); first crossing {W[a][1]:.1f}"
              f"{'; RE-DIPS below 0.95 at ' + str(rd) if rd else ''} -> {status[a]}")
        print("     reported: " + "; ".join(f"{nm} W95 {WA[a]:.1f}" for nm, (WA, _) in alt.items()))

    print("== decision lines (§6); each reads only the arms it names")
    for l in lines:
        print("  " + l)

    print("== absolute readings (reported): per-cell goodput difference, Mbit/s (median of per-seed differences where paired), with its 90 % interval")
    for x, y in ((DEC, "R"), (DEC, "M"), ("G7", "G"), ("R", "M")):
        out = []
        for w in WS + (CTL,):
            if n(cells, x, w, "gp") >= NMIN and n(cells, y, w, "gp") >= NMIN:
                d = diff_point(cells[(x, w)]["gp"], cells[(y, w)]["gp"], lambda r: r["gp"])
                lo, hi_ = diff_ci(cells[(x, w)]["gp"], cells[(y, w)]["gp"], lambda r: r["gp"], seed=w)
                out.append(f"{w}:{d:+.2f}[{lo:+.2f},{hi_:+.2f}]")
        print(f"  {x} - {y}: " + " ".join(out))
    print(f"== the spill deficit c - S (c = {CAP_SHARE:.4f}; the main number of D4), median [90 % interval]")
    for a in ARMS:
        out = []
        for w in SPILL_WS + (384, 448):
            if n(cells, a, w, "sh") >= NMIN:
                v = cells[(a, w)]["sh"]
                lo, hi_ = med_ci(v, share, seed=w)
                out.append(f"{w}:{CAP_SHARE - st.median(r['share'] for r in v):.4f}[{CAP_SHARE - hi_:.4f},{CAP_SHARE - lo:.4f}]")
        print(f"  {a}: " + " ".join(out))

    print("== per-cell readout (medians over valid rows; share cells n >= 8 only)")
    flds = [("share", lambda r: r["share"], 4), ("hand-off share", lambda r: r["x"].get("s_hand"), 3),
            ("q0 = w0 - 16 ms", lambda r: r["w"][0] - FLOOR0, 1), ("q1 = w1 - 50 ms", lambda r: r["w"][1] - FLOOR1, 1),
            ("echo s0 ms", lambda r: r["s"][0], 1), ("hand_bind 0", lambda r: r["x"].get("h_hb0"), 2), ("hand_bind 1", lambda r: r["x"].get("h_hb1"), 2),
            ("starve 0", lambda r: r["x"].get("h_starve0"), 3), ("starve 1", lambda r: r["x"].get("h_starve1"), 3),
            ("L 0 ms", lambda r: r["x"].get("h_L0"), 2), ("beta 0", lambda r: r["x"].get("h_beta0"), 1), ("beta 1", lambda r: r["x"].get("h_beta1"), 1),
            ("B 0", lambda r: r["x"].get("B0"), 0), ("B 1", lambda r: r["x"].get("B1"), 0),
            ("B/x 0 ms", lambda r: r["x"].get("Bx0"), 2), ("B/x 1 ms", lambda r: r["x"].get("Bx1"), 2),
            ("x=0 & B>0 ticks 0", lambda r: r["x"].get("pole0"), 0), ("x=0 & B>0 ticks 1", lambda r: r["x"].get("pole1"), 0),
            ("store at cap (O = C)", lambda r: r["x"].get("at_cap"), 2), ("tau_floor_bind", lambda r: r["x"].get("tfb"), 2),
            ("qcwnd 0 dgr", lambda r: r["x"].get("qcwnd0"), 0), ("qcwnd 1 dgr", lambda r: r["x"].get("qcwnd1"), 0), ("leg-1 start-up exit s", lambda r: r["exit"], 1), ("leg-1 qm=S share (LATE)", lambda r: r["qS"], 2),
            ("rows still in start-up after 15 s", lambda r: float(r["exit"] >= 15.0), 2), ("post-exit src/s", lambda r: r["post"], 0)]
    for a in ARMS:
        print(f"-- {a}  (W: " + " ".join(str(w) for w in WS + (CTL,)) + ")")
        for name, get, d in flds:
            vals = []
            for w in WS + (CTL,):
                v = [get(r) for r in cells[(a, w)]["sh"] if get(r) is not None]
                if name.startswith("rows still"):
                    vals.append(fm(sum(v) / len(v), d) if v else "-")
                else:
                    vals.append(fm(st.median(v), d) if len(v) >= NMIN else "-")
            print(f"   {name}: " + " ".join(vals))
        sp = []
        for w in WS:
            if n(cells, a, w, "sh") >= NMIN:
                lo, hi_ = med_ci(cells[(a, w)]["sh"], share, seed=w)
                sp.append(f"{w}:[{lo:.3f},{hi_:.3f}]")
        print("   share 90 % interval of the median: " + " ".join(sp))
        edge = [w for w in WS if n(cells, a, w, "sh") >= NMIN and med_ci(cells[(a, w)]["sh"], share, seed=w)[0] >= S_SPILL]
        print(f"   spill edge (smallest W with S >= {S_SPILL:.3f} shown): {edge[0] if edge else 'none on the grid'}")
        print("   gp per seed at each W (Mbit/s): " + "; ".join(
            f"{w}: " + " ".join(f"{r['gp']:.1f}" for r in sorted(cells[(a, w)]["gp"], key=lambda r: r["seed"])) for w in WS + (CTL,)))

    predictions(cells, W, boots, status, lines)


def predictions(cells, W, boots, status, lines):
    """Registered in reg-gate-static-screen.md §7 (re-registered for own controls before the grid)."""
    print("== predictions (§7), three-way")
    ok = lambda a, w: n(cells, a, w, "sh") >= NMIN
    tol = lambda p: max(0.008, 0.15 * p)
    rng = lambda a: ci([b[a] for b in boots])
    # P1a: main's W95 at its own control replicates round 2 (power0: 320.6, band 312.8-331.7)
    lo, hi_ = rng("M")
    res = ("UNSCORED" if status["M"] != "OK" else "HOLDS" if REP_BAND[0] <= W["M"][0] <= REP_BAND[1]
           else "REFUTED" if (hi_ < REP_BAND[0] or lo > REP_BAND[1]) else "NOT SHOWN")
    print(f"  P1a W95(M) in {REP_BAND}: {W['M'][0]:.1f} [{lo:.1f}, {hi_:.1f}] -> {res}")
    sc = [w for w in R2_SHARE_M if ok("M", w)]
    out = [w for w in sc if abs(st.median(r["share"] for r in cells[("M", w)]["sh"]) - R2_SHARE_M[w]) > tol(R2_SHARE_M[w])]
    print(f"  P1b S_M within max(0.008, 15 %) of round 2 at {len(sc)} cells: outside at {out} -> "
          f"{'REFUTED' if len(out) >= 3 else 'HOLDS' if sc and len(sc) - len(out) >= 7 else 'NOT SHOWN'}")
    ws = (256, 288, 320)
    if all(ok("R", w) and ok("M", w) for w in ws):
        dif = {w: diff_ci(cells[("R", w)]["sh"], cells[("M", w)]["sh"], share, seed=w) for w in ws}
        far = [w for w in ws if dif[w][0] > 0.02 or dif[w][1] < -0.02]
        near = [w for w in ws if -0.02 <= dif[w][0] and dif[w][1] <= 0.02]
        print(f"  P2 |S_R - S_M| <= 0.02 at 256-320: intervals {dict((w, tuple(round(x, 4) for x in dif[w])) for w in ws)} -> "
              f"{'REFUTED' if far else 'HOLDS' if len(near) == len(ws) else 'NOT SHOWN'}")
    else:
        print("  P2: UNSCORED")
    if all(ok("G", w) and ok("M", w) for w in (288, 320)):
        gt = [w for w in (288, 320) if diff_ci(cells[("G", w)]["sh"], cells[("M", w)]["sh"], share, seed=w)[0] > 0]
        le = [w for w in (288, 320) if diff_ci(cells[("G", w)]["sh"], cells[("M", w)]["sh"], share, seed=w)[1] <= 0]
        print(f"  P3a S_G > S_M at 288 and 320: shown at {gt} -> {'REFUTED' if le else 'HOLDS' if len(gt) == 2 else 'NOT SHOWN'}")
    else:
        print("  P3a: UNSCORED")
    # P3c: at the VM's reserve the gate does not bind at small stores and splits like main (stage 0b: S_G7(320) 0.0845)
    if all(ok("G7", w) and ok("M", w) for w in ws):
        dif = {w: diff_ci(cells[("G7", w)]["sh"], cells[("M", w)]["sh"], share, seed=w) for w in ws}
        far = [w for w in ws if dif[w][0] > 0.02 or dif[w][1] < -0.02]
        near = [w for w in ws if -0.02 <= dif[w][0] and dif[w][1] <= 0.02]
        print(f"  P3c |S_G7 - S_M| <= 0.02 at 256-320: intervals {dict((w, tuple(round(x, 4) for x in dif[w])) for w in ws)} -> "
              f"{'REFUTED' if far else 'HOLDS' if len(near) == len(ws) else 'NOT SHOWN'}")
    else:
        print("  P3c: UNSCORED")
    if ok("G", 320):
        s = st.median(r["share"] for r in cells[("G", 320)]["sh"])
        lo, hi_ = med_ci(cells[("G", 320)]["sh"], share, seed=320)
        print(f"  P3b S_G(320) in 0.105-0.143: {s:.4f} [{lo:.4f}, {hi_:.4f}] -> "
              f"{'HOLDS' if 0.105 <= s <= 0.143 else 'REFUTED' if (hi_ < 0.105 or lo > 0.143) else 'NOT SHOWN'}")
    else:
        print("  P3b: UNSCORED")
    # P4: W95(G) at its own control in 290-350 (n = 1: the crossing at ~320 of G's own plateau)
    if status["G"] == "OK":
        lo, hi_ = rng("G")
        res = "HOLDS" if 290 <= W["G"][0] <= 350 else "REFUTED" if (hi_ < 290 or lo > 350) else "NOT SHOWN"
        print(f"  P4 W95(G) in 290-350: {W['G'][0]:.1f} [{lo:.1f}, {hi_:.1f}] -> {res}")
    else:
        print(f"  P4: UNSCORED ({status['G']})")
    # P5 (re-registered at the final review): D2 on the paired per-cell goodput reads NOT SEPARATED (stage 0b: G7 - R per
    # seed at W 320 -0.4..+0.4, median 0.0)
    l2 = next(x for x in lines if x.startswith("D2 "))
    print(f"  P5 D2 ({DEC} against R, paired per cell) reads NOT SEPARATED: "
          + ("UNSCORED" if "NOT DECIDED" in l2 else "HOLDS" if ": NOT SEPARATED" in l2 else "REFUTED"))
    # P6: the gate opens as the store shrinks
    hbm = lambda a, w: medn([r["x"]["h_hb0"] for r in cells[(a, w)]["sh"] if r["x"].get("h_hb0") is not None])
    if ok("G", 320) and ok("G", 768) and hbm("G", 320) == hbm("G", 320) and hbm("G", 768) == hbm("G", 768):
        h320, h768 = hbm("G", 320), hbm("G", 768)
        res = "HOLDS" if (h320 <= 0.25 and h768 >= 0.5) else "REFUTED" if (h320 > 0.4 or h768 < 0.3) else "NOT SHOWN"
        print(f"  P6 hand_bind leg 0 on G: W 320 {h320:.2f} (<= 0.25), W 768 {h768:.2f} (>= 0.5) -> {res}")
    else:
        print("  P6: UNSCORED")
    if ok("G7", 320) and hbm("G7", 320) == hbm("G7", 320):
        h = hbm("G7", 320)
        print(f"  P6' hand_bind leg 0 on G7 at W 320 <= 0.05 (stage 0b 0.00): {h:.2f} -> {'HOLDS' if h <= 0.05 else 'REFUTED' if h > 0.15 else 'NOT SHOWN'}")
    else:
        print("  P6': UNSCORED")
    # P7: the predicted statements, read off the decision lines
    print("  P7 D1, D3: reported lines, no statement (final review); their former predictions are not scored")
    want = {"D4 the spill": f"{DEC} KEEPS MAIN'S SPILL"}
    for k, txt in want.items():
        l = next(x for x in lines if x.startswith(k))
        res = "UNSCORED" if "NOT DECIDED" in l else "HOLDS" if (": " + txt) in l else "REFUTED"
        print(f"  P7 {k.strip()} reads '{txt}': {res}")
    # P8: W95(G7) - W95(G) in 0-55 (the reserve shifts the closing threshold by ~25-55 symbols, §2.3)
    if status["G"] == "OK" and status["G7"] == "OK":
        lo, hi_ = ci([b["G7"] - b["G"] for b in boots])
        d = W["G7"][0] - W["G"][0]
        print(f"  P8 W95(G7) - W95(G) in 0-55: {d:.1f} [{lo:.1f}, {hi_:.1f}] -> "
              f"{'HOLDS' if 0 <= d <= 55 else 'REFUTED' if (hi_ < 0 or lo > 55) else 'NOT SHOWN'}")
    else:
        print("  P8: UNSCORED")


def rows_table(dirs):
    cells, cell_void, ledger = load(dirs)
    print("arm W seed | gp | share | hand-off share | w0 w1 ms | s0 s1 ms | hand_bind 0 1 | starve 0 1 | L0 | beta 0 1 | B 0 1 | B/x 0 1 ms | poles 0 1 | at_cap | capw | stall | qcwnd 0 1 dgr | exit s | leg-1 qm=S share | post-exit src/s")
    for a in ARMS:
        for w in WS + (CTL,):
            for r in sorted(cells[(a, w)]["sh"], key=lambda r: r["seed"]):
                x = r["x"]
                print(f"{a} {w} {r['seed']} | {r['gp']:.1f} | {r['share']:.4f} | {fm(x.get('s_hand'))} | {r['w'][0]:.1f} {r['w'][1]:.1f} | "
                      f"{r['s'][0]:.0f} {r['s'][1]:.0f} | {fm(x.get('h_hb0'), 2)} {fm(x.get('h_hb1'), 2)} | {fm(x.get('h_starve0'))} {fm(x.get('h_starve1'))} | "
                      f"{fm(x.get('h_L0'), 2)} | {fm(x.get('h_beta0'), 1)} {fm(x.get('h_beta1'), 1)} | {fm(x.get('B0'), 0)} {fm(x.get('B1'), 0)} | {fm(x.get('Bx0'), 2)} {fm(x.get('Bx1'), 2)} | "
                      f"{fm(x.get('pole0'), 0)} {fm(x.get('pole1'), 0)} | {fm(x.get('at_cap'), 2)} | {r['capw']:.2f} | {r['stall'] or '-'} | {fm(x.get('qcwnd0'), 0)} {fm(x.get('qcwnd1'), 0)} | "
                      f"{r['exit']:.1f} | {fm(r['qS'], 2)} | {fm(r['post'], 0)}")
    for x in ledger:
        print("VOID " + " ".join(str(y) for y in x))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("topup", "score", "rows"):
        print(__doc__)
        sys.exit(2)
    {"topup": topup, "score": score, "rows": rows_table}[sys.argv[1]](sys.argv[2:])
