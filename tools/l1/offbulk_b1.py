#!/usr/bin/env python3
"""Batch-1 readers of the off-Bulk guard (docs/derivations/batch1-vm-guard-registration.md section 11): what the in-flight count member (E15) and its bounds read off a client [DIAG] log.

Everything here is a pure function of a log's lines. The data-sender ticks are the [DIAG] t= lines that carry a per-path block (`p<i>:infl=`), minus the reply sender's `cum=1/0/1` lines.
Per path block (inflight-count.md section 8): `infl=<I_i>`, `sout=`, `scw=` (Copa's cwnd), `ifd=<n_i - E_i>` (SIGNED, one value), `rwz=<binds>/<calls>/m<mass>` (the release floor),
`swp=<floor binds>/<sweeps>/m<mass>` (the expiry sweep's 250 ms horizon floor); rwz and swp are cumulative.

  tick_series(lines)                         the data-sender ticks as dicts
  row_stat(lines, token, stat, boot_s)       `infl=`: the post-boot median / max over ticks; any other token: the last tick (row statistic of the registration's `stat`)
  charge_witness(lines)                      member 1's "ran" witness: retransmits fired (`retx=`) and the margin repair half, which no token isolates (None = unread)
  cum_bind(lines, name, boot_s)              rwz= / swp=: per path and combined, delta binds / delta calls plus delta mass over the post-boot ticks
  cell_bind_class(rows_bindx)                the combination rule into a cell class (below)
  swp_finding(...)                           the sweep-horizon floor as its own finding; the member-1 PIN only when swept mass >= SWEPT_OVER_RELEASED x released mass
  copa_cap(lines)                            the Copa cap's share of ticks (GUARD-BIND, reported, never a class)
  ifd_id(lines)                              the IFD-ID reader: infl_i - ifd_i == m_rwz,i - m_swp,i, exact, per tick and path; resets excluded; UNREAD floor
  tcount(lines)                              infl / sout on flat pairs, every arm (no ifd branch)"""
import re

BOOT_S = 5.0                      # post-boot ticks start here (offbulk_gauge.BOOT_S)
PIN_AT = 0.5                      # offbulk_gauge.PIN_AT: a bind fraction at or above it is a PIN
MIN_CALLS = 10                    # a path whose floor was called fewer times than this over the window reads no bind fraction (UNREAD for that path)
SWEPT_OVER_RELEASED = 0.5         # member 1's cell reads PIN on the sweep floor only when the swept mass reaches this fraction of the released mass (the rwz mass: what the release floor discarded)
COPA_CAP = 10000                  # K01's Copa cwnd cap per path (inflight-count.md section 9)
COPA_FROM_S = 1.0                 # the cap share is read over ticks from here (b1_rows.py)
IFD_MIN_TICKS = 10                # IFD-ID's UNREAD floor: a row with fewer scored path-ticks than this ...
IFD_MIN_SHARE = 0.5               # ... or a scored share of its post-boot path-ticks below this (path resets exclude the rest) reads UNREAD, never a pass
MIN_READ_ROWS = 10                # a cell with fewer read rows per arm than this is UNREAD (form 5.1, plan_offbulk's family floor)
FLAT_COUNT = 100                  # T-count's flat pair: the count (`infl`) above this at both ticks (inflight-count.md 4.2; b1_rows.py) ...
FLAT_SOUT = 20                    # ... and |d sout| at most this
RESET_RE = re.compile(r"path recovered|path timed out")
PATH_ID_RE = re.compile(r"path_id[=:]\s*(\d+)")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
T_RE = re.compile(r"\[DIAG\] t=([\d.]+)s")
BLOCK_RE = re.compile(r"(?:^|\s)p(\d+):infl=(\d+)/")
TOP_INFL_RE = re.compile(r"(?:^|\s)infl=(\d+)(?=\s)")
RETX_RE = re.compile(r"(?:^|\s)retx=(\d+)")
CUM_RE = re.compile(r"(?:^|\s)cum=(\d+)/(\d+)/(\d+)")
FIELDS = {"sout": re.compile(r"(?:^|\s)sout=(\d+)"), "scw": re.compile(r"(?:^|\s)scw=(\d+)"), "ifd": re.compile(r"(?:^|\s)ifd=(-?\d+)"),
          "rwz": re.compile(r"(?:^|\s)rwz=(\d+)/(\d+)/m(\d+)"), "swp": re.compile(r"(?:^|\s)swp=(\d+)/(\d+)/m(\d+)")}


def _median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2]))


def tick_series(lines):
    """-> [{"t", "top_infl", "retx", "cum", "paths": {i: {"infl", "sout", "scw", "ifd", "rwz": (b, c, m), "swp": (b, c, m)}}, "reset": {path ids reset before this tick}}] in log order.
    `reset` is the set of paths a `path recovered` / `path timed out` line named before the tick (cumulative: the recovery writes the count to 0 and the gauge never rejoins n - E), `None` in it = every path."""
    out, reset = [], set()
    for raw in lines:
        ln = ANSI_RE.sub("", raw)
        if RESET_RE.search(ln) and "[DIAG]" not in ln:
            m = PATH_ID_RE.search(ln)
            reset.add(int(m.group(1)) if m else None)
            continue
        tm = T_RE.search(ln)
        if not tm or "cum=1/0/1" in ln:
            continue
        starts = [(m.start(), int(m.group(1)), int(m.group(2))) for m in BLOCK_RE.finditer(ln)]
        if not starts:
            continue
        paths = {}
        for k, (pos, pid, infl) in enumerate(starts):
            blk = ln[pos:starts[k + 1][0] if k + 1 < len(starts) else len(ln)]
            d = {"infl": infl}
            for name in ("sout", "scw", "ifd"):
                m = FIELDS[name].search(blk)
                d[name] = int(m.group(1)) if m else None
            for name in ("rwz", "swp"):
                m = FIELDS[name].search(blk)
                d[name] = tuple(int(m.group(i)) for i in (1, 2, 3)) if m else None
            paths[pid] = d
        top = TOP_INFL_RE.search(ln[:starts[0][0]])
        rx = RETX_RE.search(ln)
        cm = CUM_RE.search(ln)
        out.append({"t": float(tm.group(1)), "top_infl": int(top.group(1)) if top else None, "retx": int(rx.group(1)) if rx else None,
                    "cum": tuple(int(cm.group(i)) for i in (1, 2, 3)) if cm else None, "paths": paths, "reset": set(reset)})
    return out


def row_stat(lines, token, stat="last", boot_s=BOOT_S):
    """The row's value of a registered gauge. `stat` last: the last tick (cumulative tokens: `plc=`, `ld`); median / max: over the post-boot data-sender ticks (`infl=`, the top-level sum over paths).
    None when no tick carries the token."""
    ts = tick_series(lines)
    if token.rstrip("=") == "infl":
        v = [t["top_infl"] for t in ts if t["t"] >= boot_s and t["top_infl"] is not None]
        if stat == "median":
            return _median(v)
        if stat == "max":
            return max(v) if v else None
        return v[-1] if v else None
    if token.rstrip("=") == "scw":      # Copa's cwnd summed over the paths of a tick (the level the queue-target law moves), post-boot
        v = [sum(p["scw"] for p in t["paths"].values() if p.get("scw") is not None) for t in ts if t["t"] >= boot_s and any(p.get("scw") is not None for p in t["paths"].values())]
        if stat == "median":
            return _median(v)
        if stat == "max":
            return max(v) if v else None
        return v[-1] if v else None
    raise ValueError(f"row_stat reads infl= and scw= only (other tokens use offbulk_gauge.read_token / read_field): {token!r}")


def charge_witness(lines):
    """Member 1's "ran" witness (registration: the CHANGED charge paths executed on the row, not max infl > 0): the SACK-gap retransmit path (`retx=`, cumulative, last tick) and the NACK
    repair-margin path. No token isolates the margin path (checked on 0ab56178: its datagrams are counted in `cod` with the proactive and requested repair, inflight-count.md section 7), so
    the margin half is UNREAD and reported as such; it is never inferred from `cod`. The witness the row carries is the retx half alone.
    -> {"retx": last retx or None, "margin": None (unread), "ran": 1 if retx > 0, 0 if retx == 0, None if the token never printed}."""
    rx = [t["retx"] for t in tick_series(lines) if t["retx"] is not None]
    retx = rx[-1] if rx else None
    return {"retx": retx, "margin": None, "ran": None if retx is None else int(retx > 0)}


def start_witness(lines):
    """The start-with-a-missing-leg change's "ran" witness (ADR-0089, `reg-rel-start-missing.md`): the client's `[START]` readouts. On an all-up row the engine's start line reads `joined=0,1[,..]
    unjoined=-` (no leg left behind) and every `[START] join side=c` line reads `attempts=1` (no release, no redial). BASE prints no such line (the readout is the change's own).
    -> {"joined": the id list of the start line or None, "attempts": {leg: n}, "ran": 1 if the start line is all-joined and every join took one attempt, 0 if a [START] line printed and either differs,
    None if the client printed none}."""
    start, attempts = None, {}
    for ln in lines:
        s = str(ln)
        m = re.match(r"\[START\] side=c t_ms=\d+ joined=(\S+) unjoined=(\S+)", s)
        if m:
            start = (m.group(1), m.group(2))
        j = re.match(r"\[START\] join side=c leg=(\d+) attempts=(\d+)", s)
        if j:
            attempts[int(j.group(1))] = int(j.group(2))
    if start is None and not attempts:
        return {"joined": None, "attempts": {}, "ran": None}
    ok = start is not None and start[1] == "-" and start[0] != "-" and bool(attempts) and all(n == 1 for n in attempts.values()) and len(attempts) == len(start[0].split(","))
    return {"joined": start[0] if start else None, "attempts": attempts, "ran": int(ok)}


def _post(ts, boot_s):
    return [t for t in ts if t["t"] >= boot_s]


def cum_bind(lines, name, boot_s=BOOT_S):
    """A cumulative bind gauge (`rwz` or `swp`: binds/calls/mass) over the post-boot data-sender ticks, per path: delta field 1 over delta field 2 and the mass delta (last minus first post-boot tick).
    -> {"paths": {i: {"binds", "calls", "mass", "frac"}}, "binds", "calls", "mass", "frac"} (frac None while the path / row has fewer than MIN_CALLS calls) or None when the token never printed.
    Counters are cumulative: a per-tick "value > 0" read classes every cell PIN after one bind (inflight-count.md section 8), and the first post-boot tick is the baseline (binds before it are boot)."""
    ts = tick_series(lines)
    if not any(p.get(name) for t in ts for p in t["paths"].values()):
        return None
    post = _post(ts, boot_s)
    paths = {}
    for pid in sorted({i for t in post for i in t["paths"]}):
        rows = [t["paths"][pid][name] for t in post if pid in t["paths"] and t["paths"][pid].get(name)]
        if len(rows) < 2:
            paths[pid] = {"binds": 0, "calls": 0, "mass": 0, "frac": None}
            continue
        b, c, m = (rows[-1][i] - rows[0][i] for i in range(3))
        paths[pid] = {"binds": b, "calls": c, "mass": m, "frac": (b / c) if c >= MIN_CALLS else None}
    tb, tc_, tm = (sum(p[k] for p in paths.values()) for k in ("binds", "calls", "mass"))
    return {"paths": paths, "binds": tb, "calls": tc_, "mass": tm, "frac": (tb / tc_) if tc_ >= MIN_CALLS else None}


def row_bind_class(b):
    """One row's class over its paths: PIN when every path with a fraction is >= PIN_AT, moving when every one is below, MIXED otherwise, UNREAD when none has one."""
    fr = [p["frac"] for p in (b or {}).get("paths", {}).values() if p["frac"] is not None]
    if not fr:
        return "UNREAD"
    if all(x >= PIN_AT for x in fr):
        return "PIN"
    return "moving" if all(x < PIN_AT for x in fr) else "MIXED"


def cell_bind_class(binds):
    """THE COMBINATION RULE (registered): per path, delta binds / delta calls over the post-boot ticks (a path with < MIN_CALLS calls reads nothing); a row's class from its read paths (PIN if all
    >= 0.5, moving if all below, else MIXED); a cell's class from the S rows (the arms the registration scores): PIN when every row is PIN, moving when every row is moving, MIXED when rows differ
    or any row is MIXED, BIND-UNREAD when any row is unread (a missing row is not a pass: offbulk_gauge.bind_class's rule). `binds` = the rows' cum_bind() dicts (None = token never printed)."""
    cl = [row_bind_class(b) if b is not None else "UNREAD" for b in binds]
    if not cl or "UNREAD" in cl:
        return "BIND-UNREAD"
    if all(c == "PIN" for c in cl):
        return "PIN"
    if all(c == "moving" for c in cl):
        return "moving"
    return "MIXED"


def mass_of(binds):
    return sum((b or {}).get("mass", 0) for b in binds)


def swp_finding(swp_rows, rwz_rows):
    """The sweep-horizon floor as its OWN finding (reported whatever the cell's role: the 250 ms constant has no provenance, inflight-count.md section 5), and the member-1 consequence.
    -> {"class": cell class of the floor's bind fraction, "finding": None | "SWEEP-HORIZON-FLOOR-PINNED" | "SWEEP-HORIZON-FLOOR-PINNED-ACTING", "swept": mass, "released": rwz mass, "pins_member1": bool}.
    The floor binding alone is the finding (the horizon is a constant); it ACTS only when the sweep released mass (swept > 0); the cell reads PIN for member 1 (no ACTS from it) only when swept mass is at
    least SWEPT_OVER_RELEASED x the released mass: a floor that binds while the sweep releases nothing leaves the count as the formula has it. Released mass = the rwz mass (what the release floor discarded),
    the only released-mass reading the print offers; swept > 0 is required, so two zero masses never PIN."""
    cls = cell_bind_class(swp_rows)
    swept, released = mass_of(swp_rows), mass_of(rwz_rows)
    finding = None
    if cls == "PIN":
        finding = "SWEEP-HORIZON-FLOOR-PINNED-ACTING" if swept > 0 else "SWEEP-HORIZON-FLOOR-PINNED"
    return {"class": cls, "finding": finding, "swept": swept, "released": released, "pins_member1": cls == "PIN" and swept > 0 and swept >= SWEPT_OVER_RELEASED * released}


def copa_cap(lines, boot_s=COPA_FROM_S):
    """The Copa cwnd cap's bind: the share of ticks (t >= 1 s) on which a path's `scw=` sits at COPA_CAP, per path and over the row. Reported (GUARD-BIND copa-cap), never a class and never a pin:
    a cap on a reader's input does not make the count constant (registration 5.3). None when no tick prints scw."""
    ts = [t for t in tick_series(lines) if t["t"] >= boot_s]
    n = hit = 0
    per = {}
    for t in ts:
        for pid, p in t["paths"].items():
            if p.get("scw") is None:
                continue
            n += 1
            h = int(p["scw"] >= COPA_CAP)
            hit += h
            a = per.setdefault(pid, [0, 0])
            a[0] += h
            a[1] += 1
    return None if not n else {"frac": hit / n, "paths": {i: v[0] / v[1] for i, v in sorted(per.items())}}


def ifd_id(lines, boot_s=BOOT_S):
    """IFD-ID: on every post-boot data-sender tick and path, infl_i - ifd_i == m_rwz,i - m_swp,i (the count above n - E by what the release floor discarded, below it by what the sweep released), EXACT.
    Ticks after a path recovery on that path are not scored (the reset writes the count to 0, the gauge never rejoins n - E: the exclusion runs to the row's end on that path).
    -> {"scored", "excluded", "violations", "first": (t, path, lhs, rhs) | None, "unread": bool, "why"}. UNREAD (never a pass) when fewer than IFD_MIN_TICKS path-ticks are scored, when the scored
    share of the post-boot path-ticks falls below IFD_MIN_SHARE, or when a tick prints no ifd= / rwz= / swp= (the build does not carry the gauge)."""
    scored = excluded = viol = missing = 0
    first = None
    for t in _post(tick_series(lines), boot_s):
        for pid, p in t["paths"].items():
            if None in t["reset"] or pid in t["reset"]:
                excluded += 1
                continue
            if p["ifd"] is None or p["rwz"] is None or p["swp"] is None:
                missing += 1
                continue
            lhs, rhs = p["infl"] - p["ifd"], p["rwz"][2] - p["swp"][2]
            scored += 1
            if lhs != rhs:
                viol += 1
                first = first or (t["t"], pid, lhs, rhs)
    total = scored + excluded
    unread, why = False, ""
    if missing:
        unread, why = True, f"{missing} path-ticks print no ifd= / rwz= / swp="
    elif scored < IFD_MIN_TICKS:
        unread, why = True, f"{scored} scored path-ticks (< {IFD_MIN_TICKS})"
    elif total and scored / total < IFD_MIN_SHARE:
        unread, why = True, f"{excluded} of {total} post-boot path-ticks excluded by path resets (scored share < {IFD_MIN_SHARE})"
    return {"scored": scored, "excluded": excluded, "violations": viol, "first": first, "unread": unread, "why": why}


def tcount(lines, boot_s=0.0):
    """T-count (form 5.1): the median of infl / sout over FLAT PAIRS, on every arm (p0, the single-path cells). A pair is flat when the count `infl` is above FLAT_COUNT at both ticks and
    |d sout| <= FLAT_SOUT (one definition; sout must be > 0 for the ratio). The later tick's ratio is read. -> {"ratio": median or None, "pairs": n}. Reported only: no band is registered."""
    prev, ratios = None, []
    for t in tick_series(lines):
        p = t["paths"].get(0)
        if p is None or p["sout"] is None or t["t"] < boot_s:
            continue
        cur = (p["infl"], p["sout"])
        if prev and prev[0] > FLAT_COUNT and cur[0] > FLAT_COUNT and abs(cur[1] - prev[1]) <= FLAT_SOUT and cur[1] > 0:
            ratios.append(cur[0] / cur[1])
        prev = cur
    return {"ratio": _median(ratios), "pairs": len(ratios)}


def score_r2(rows, ref="BT", test="CT", min_twin=None):
    """Stage E as the form's R2 (guard-offbulk.md 2.2): the twins' account readings, S's twin against B's, two exact one-sided rank-sum reads (S worse): (i) U = O_serv + O_strand, (ii) oldest_unchanged_max,
    plan 67's R2-HOLD statistic (s67_score.exact_mw_p, ALL relabellings) at p <= 0.05. UNSCOREABLE (never read as `did not fire`) with fewer than `min_twin` (plan67.MIN_TWIN) live twin rows on a seat or a counted row
    missing a field. Mixed final=1 / ACCT-LAST labels: U is read on the final=1 rows only, as plan 67 does. -> {"verdict": FIRED | CLEAR | UNSCOREABLE, "p": {name: p}, "n": {arm: rows}, "why": str}."""
    import plan67
    import s67_score
    mt = plan67.MIN_TWIN if min_twin is None else min_twin
    tw = {a: [r for r in rows if r["arm"] == a and r.get("status") == "LIVE" and (r.get("w69") or {}).get("acct")] for a in (ref, test)}
    n = {a: len(v) for a, v in tw.items()}
    if min(n.values()) < mt:
        return {"verdict": "UNSCOREABLE", "p": {}, "n": n, "why": "live twin rows %s (minimum %d per seat)" % (n, mt)}
    w = lambda r: r["w69"]      # noqa: E731
    miss = [nm for nm, get in (("U", lambda r: w(r).get("acct_U")), ("oldest_unchanged_max", lambda r: w(r)["acct"].get("oldest_unchanged_max"))) if any(get(r) is None for v in tw.values() for r in v)]
    if miss:
        return {"verdict": "UNSCOREABLE", "p": {}, "n": n, "why": "a counted twin row lacks " + ", ".join(miss)}
    counted = tw[ref] + tw[test]
    mixed = len({w(r).get("acct_label") for r in counted}) > 1
    fin = {a: [r for r in tw[a] if w(r).get("acct_label") == "final"] for a in tw}
    ps, why = {}, ""
    for nm, get, sets in (("U", lambda r: w(r)["acct_U"], fin if mixed else tw), ("oldest_unchanged_max", lambda r: w(r)["acct"]["oldest_unchanged_max"], tw)):
        if nm == "U" and mixed and min(len(fin[ref]), len(fin[test])) < mt:
            why = "mixed account labels leave fewer than %d final=1 twin rows per seat for U" % mt
            continue
        ps[nm] = s67_score.exact_mw_p([get(r) for r in sets[ref]], [get(r) for r in sets[test]])[0]
    if any(p <= 0.05 for p in ps.values()):
        return {"verdict": "FIRED", "p": ps, "n": n, "why": why}
    return {"verdict": "UNSCOREABLE" if why else "CLEAR", "p": ps, "n": n, "why": why}
