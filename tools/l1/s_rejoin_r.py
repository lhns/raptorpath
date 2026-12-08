#!/usr/bin/env python3
"""Stage R of the leg-rejoin guard: the Realtime goodput claim of the T-send candidate (docs/derivations/rejoin-vm-guard-registration-2.md; tables in plan_rejoin.py, the battery is loopdiag_battery.sh with LD_PLAN = rjR).
s_rejoin.py dispatches plan rjR here (row, smoke, score) and aggregates the session (final); the ledger lines are the outage stages' (`RJROW <json>`), so plan_rejoin.replace / check read them unchanged.

    s_rejoin_r.py score <ledger>     REJOINREPORT / REJOINROW / REJOINVOIDS / RRATIO / RMEDIAN / RSTAGE / REJOINSTAGE stage=r (HOLDS | REFUTED | NOT SHOWN)
    s_rejoin_r.py smoke <smoke.log>  the rehearsal's check: every arm has a VALID row (rc 0 / 1)

The cell: c2-100, Realtime, rho 1 (the harness default), 100 000 000 bytes, timeout 150 s, no pacing env, NO blackout (no RWM_BLACKOUT, no stamp file: nothing here reads one). Four arms per group (12 groups, randomised order and slots):
    BL = seat B + the legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0), the scored denominator     M = seat M (reported)     S = seat S (scored)     SL = seat S + the legacy override (reported: the registration's B')
Row readings: goodput (the summary's mean_mbps), dnf, the in-order delay (threadp1_parse.inorder_delay_stats over the client's [DIAG] ticks), client CPU per GB (the driver's CPUCLI over the row's bytes), the start-up cod/src (the
second over the first `cum=` number of the last client [DIAG] with t <= 2 s), fs_over (the [HOFF] lines), the first [SPAN] t with rsat < 1, the first [SPAN] t with tsend x > 0 and the number of [SPAN] lines.

Void rules (a void row is replaced under the stage's cap, never failed). One token each, first match wins:
    VOID-SHA         the row's binary sha is not its arm's seat pin
    VOID-HARNESS     driver rc 127, or no client [DIAG] line
    VOID-MACHINE-ROW the row did not run the machine its arm declares (ADR-0086): [GATES] RWM_HOFF_GATE and the controller echo are read at BOTH ends; BL and SL expect the legacy override (gate 0, stock BBR), M and S the shipped default (gate 1, bbr_rs).
                     Also set from the ledger line the battery's machine witness appends (s_rejoin.rows_of)
    VOID-WITNESS     no [GATES] line at an end; a gate-on arm (M, S) without an [HOFF] gate=on line at the client; S and SL: the first [SPAN] carrying tsend with x > 0 printed after 0.6 s or never, or the first [SPAN] with rsat < 1 after 1.1 s or
                     never (the T-send law was not live at start-up); M and BL: any ` tsend=` token on any line
A DNF or a died session is NOT a void: the row is VALID with goodput 0 (it counts against S).

Verdict (stage level, never per row). pairs = the groups in which both S and BL are VALID; the medians below are over those groups.
    HOLDS    median(S goodput) >= 0.98 x median(BL goodput) AND S_g >= 0.98 x BL_g in at least ceil(2/3 x pairs) of the groups
    REFUTED  pairs >= MIN_VALID_R (10) and either fails
    NOT SHOWN  pairs < MIN_VALID_R; or HOLDS with fs_over > 0 on any seat-S row (a STOP: HOLDS is withheld), or a battery cut at LD_HARD
Reported (never deciding): S/SL, S/M, M/BL, SL/BL (median ratio and paired count), the flag R-LEGACY-ONLY when the stage HOLDS but S/SL < 0.98, in-order delay / CPU per GB / start-up cod/src / first-rsat medians per arm.
`RSTAGE` lines are what the session's `final` reads (promotion legs L1-L4)."""
import json
import math
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402

ANSI = re.compile(r"\x1b\[[0-9;]*m")
RE_SPAN_T = re.compile(r"\[SPAN\] t=([\d.]+)s")
RE_RSAT = re.compile(r"\brsat=([\d.]+)")
RE_TSEND = re.compile(r"\btsend=x(\d+)/h\d+/s\d+")
RE_CPU = re.compile(r"CPUSRV=([\d.]+)s CPUCLI=([\d.]+)s")
RE_MBPS = re.compile(r'"mean_mbps":\s*([\d.]+)')
RE_DIAG_T = re.compile(r"\[DIAG\] t=([\d.]+)s")
RE_CUM3 = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
WITNESS_TSEND_S = 0.6      # the first [SPAN] with tsend x > 0 has printed by the 0.5 s tick plus the 0.1 s print resolution
WITNESS_RSAT_S = 1.1       # the first [SPAN] with rsat < 1 has printed by this time
RATIO = 0.98               # the goodput clause: S against BL, medians and per group
PAIR_FRAC = 2.0 / 3.0      # the share of the groups that must meet RATIO
STARTUP_S = 2.0            # the start-up window of the cod/src reading
CPU_BOUND = 1.12           # reported next to L1 (final reads it from s_rejoin.py)
COLLAPSE_FRAC = 0.5        # L4: a valid S row below this fraction of BL's median goodput is a collapse
ARMS = pr.STAGE_ARMS["r"]


def _sj():
    import s_rejoin as sj      # lazily: s_rejoin imports this module
    return sj


def _last_segment(items):
    """The last run of non-decreasing t (a process that prints one axis per transfer keeps the timed one)."""
    start = 0
    for i in range(1, len(items)):
        if items[i][0] < items[i - 1][0] - 1e-9:
            start = i
    return items[start:]


def span_readings(cli):
    """-> dict(n, first_rsat, first_tsend, tsend_lines): over the client's [SPAN] lines (the data sender's): the count, the t of the first line with rsat < 1, the t of the first with tsend x > 0, the lines carrying a tsend token."""
    sp = []
    for ln in ANSI.sub("", cli or "").splitlines():
        m = RE_SPAN_T.search(ln)
        if not m or "[SPAN]" not in ln:
            continue
        r, ts = RE_RSAT.search(ln), RE_TSEND.search(ln)
        sp.append((float(m.group(1)), float(r.group(1)) if r else None, int(ts.group(1)) if ts else None))
    sp = _last_segment(sp)
    return {"n": len(sp), "first_rsat": next((t for t, r, _ in sp if r is not None and r < 1.0), None), "first_tsend": next((t for t, _, x in sp if x is not None and x > 0), None),
            "tsend_lines": sum(1 for _, _, x in sp if x is not None)}


def startup_ratio(cli):
    """cod / src at the last client [DIAG] with t <= STARTUP_S (the `cum=` totals: the first number is the source symbols sent, the second the coded symbols); None if there is none or src is 0."""
    ds = []
    for ln in ANSI.sub("", cli or "").splitlines():
        if "[DIAG] t=" not in ln:
            continue
        mt, mc = RE_DIAG_T.search(ln), RE_CUM3.search(ln)
        if mt and mc:
            ds.append((float(mt.group(1)), int(mc.group(1)), int(mc.group(2))))
    ds = [d for d in _last_segment(ds) if d[0] <= STARTUP_S]
    if not ds or ds[-1][1] <= 0:
        return None
    return round(ds[-1][2] / ds[-1][1], 4)


def inorder_ms(cli):
    try:
        from threadp1_parse import inorder_delay_stats
    except ImportError:
        return None
    lines = [x for x in ANSI.sub("", cli or "").splitlines()]
    st = inorder_delay_stats(lines)
    return round(st["mean"] * 1e3, 2) if st else None


def analyse(arm, seed, rep, rc, drv, cli, srv, sha=None, want_sha=None):
    """-> (row dict, []). Never raises on a defective log: a log that cannot be read is a void with its reason."""
    sj = _sj()
    seat = pr.arm_seat(arm)
    nbytes = int(os.environ["LD_ROW_BYTES"]) if os.environ.get("LD_TEST_SEAMS") == "1" and os.environ.get("LD_ROW_BYTES") else pr.R_BYTES
    row = {"stage": "r", "arm": arm, "seat": seat, "seed": str(seed), "rep": str(rep), "cell": pr.STAGE_CELL["r"], "rho": pr.arm_rho(arm), "rc": rc, "bin_sha": (sha or "")[:16], "status": "VALID", "void_why": "",
           "scored": pr.arm_scored("r", arm), "verdict": "REPORT", "fails": [], "unknown": [], "clauses": {}, "rep_vals": {}, "bytes": nbytes}
    parsed_c, parsed_s = sj.parse_log(cli), sj.parse_log(srv)
    row["gate_w"] = {"fs_over": max(parsed_c["hoff"]["fs_over"], parsed_s["hoff"]["fs_over"]), "hand_bind": max(parsed_c["hoff"]["hand_bind"], parsed_s["hoff"]["hand_bind"])}
    completed, dnf, secs = sj.complete_of(drv, cli, rc)
    txt = ANSI.sub("", (drv or "") + "\n" + (cli or ""))
    mb = RE_MBPS.findall(txt)
    raw = float(mb[-1]) if (mb and completed) else None
    row["completed"], row["dnf"] = bool(completed), bool(dnf or not completed)
    row["goodput"] = raw if raw is not None else 0.0      # a DNF / died / timed-out row counts 0 against S
    cpu = RE_CPU.findall(txt)
    row["cpu_gb"] = round(float(cpu[-1][1]) / (nbytes / 1e9), 3) if cpu else None
    sp = span_readings(cli)
    row["spans"], row["first_rsat"], row["first_tsend"] = sp["n"], sp["first_rsat"], sp["first_tsend"]
    row["tsend"] = "tsend=x" in ANSI.sub("", (cli or "") + "\n" + (srv or ""))
    row["tsend_any"] = " tsend=" in ANSI.sub("", (cli or "") + "\n" + (srv or ""))
    row["cod_src"] = startup_ratio(cli)
    row["inorder_ms"] = inorder_ms(cli)
    row["rj_lines"] = {"c": len(parsed_c["rj"]), "s": len(parsed_s["rj"])}

    def void(tok, why):
        row["status"], row["void_why"], row["verdict"] = tok, why, "VOID"
        return row, []

    if want_sha and sha and sha != want_sha:
        return void("VOID-SHA", f"row binary {sha[:16]} is not the {seat} seat's pin {want_sha[:16]}")
    if rc == 127:
        return void("VOID-HARNESS", "driver rc 127 (could not exec)")
    if not parsed_c["diag"]:
        return void("VOID-HARNESS", "no [DIAG] line in the client log")
    legacy = pr.arm_gate(arm)
    want_gate, want_cc = (pr.GATE_ARM, pr.CC_ARM) if legacy else (pr.GATE_DEFAULT, pr.CC_DEFAULT)
    miss = []
    for e, pl in (("client", parsed_c), ("server", parsed_s)):
        if pl["gates"] is None:
            return void("VOID-WITNESS", f"no [GATES] line in the {e} log")
        if pl["gates"].get("RWM_HOFF_GATE") != want_gate:
            miss.append(f"[GATES] RWM_HOFF_GATE={pl['gates'].get('RWM_HOFF_GATE')} at the {e} end on {arm} (want {want_gate})")
        cc = "bbr_rs" if (pl["bbr_rs"] and not pl["stock"]) else ("bbr" if (pl["stock"] and not pl["bbr_rs"]) else "none/both")
        if cc != want_cc:
            miss.append(f"controller echo {cc} at the {e} end on {arm} (want {want_cc})")
    if miss:
        return void("VOID-MACHINE-ROW", "; ".join(miss))
    if not legacy and (not parsed_c["hoff"]["lines"] or not parsed_c["hoff"]["gate_on"]):
        return void("VOID-WITNESS", f"no [HOFF] gate=on line at the sending (client) end on {arm}: the gate witnesses (hand_bind, fs_over) are unreadable")
    if seat == "S":      # S and SL: the T-send law is live from the start-up (the gauge prints, rsat leaves 1 within the first ticks)
        if sp["first_tsend"] is None or sp["first_tsend"] > WITNESS_TSEND_S + 1e-9:
            return void("VOID-WITNESS", f"no [SPAN] with tsend x > 0 by {WITNESS_TSEND_S} s on {arm} (first {sp['first_tsend']}, {sp['tsend_lines']} of {sp['n']} [SPAN] lines carry the gauge): the T-send law was not live at start-up")
        if sp["first_rsat"] is None or sp["first_rsat"] > WITNESS_RSAT_S + 1e-9:
            return void("VOID-WITNESS", f"no [SPAN] with rsat < 1 by {WITNESS_RSAT_S} s on {arm} (first {sp['first_rsat']}): the rate law did not leave saturation at start-up")
    elif row["tsend_any"]:
        return void("VOID-WITNESS", f"a tsend= token on a {arm} row ({sp['tsend_lines']} [SPAN] lines): the seat's build is not the registered one (no T-send gauge expected)")
    return row, []


# ── the ledger ──
def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _valid_by(rows):
    """{(arm, rep): row}: the VALID row of each slot (a replaced slot has one valid row; the last wins)."""
    out = {}
    for r in rows:
        if r["status"] == "VALID":
            out[(r["arm"], r["rep"])] = r
    return out


def pair_stats(by, a, b):
    """-> dict(pairs, med_a, med_b, ratio, ge, reps): the groups where both arms are VALID; goodput medians over them, the median ratio (None if the denominator median is 0), and the groups with a_g >= RATIO x b_g."""
    reps = sorted({rep for (arm, rep) in by if arm == a} & {rep for (arm, rep) in by if arm == b}, key=int)
    ga = [by[(a, rep)]["goodput"] for rep in reps]
    gb = [by[(b, rep)]["goodput"] for rep in reps]
    ma, mb = (statistics.median(ga) if ga else None), (statistics.median(gb) if gb else None)
    return {"pairs": len(reps), "med_a": ma, "med_b": mb, "ratio": (ma / mb) if (ma is not None and mb) else None, "ge": sum(1 for x, y in zip(ga, gb) if x >= RATIO * y), "reps": reps}


def verdict(rows, truncated=False):
    """-> (label, reasons, stats): the stage's label from the S / BL pairs (see the module doc)."""
    by = _valid_by(rows)
    st = pair_stats(by, "S", "BL")
    n = st["pairs"]
    need = math.ceil(PAIR_FRAC * n - 1e-9)
    ok_med = n > 0 and st["med_a"] >= RATIO * st["med_b"]
    ok_pair = n > 0 and st["ge"] >= need
    st.update(need=need, ok_med=ok_med, ok_pair=ok_pair)
    why = []
    if n < pr.MIN_VALID_R:
        return "NOT SHOWN", [f"{n} valid (S, BL) pairs of {pr.N_R} groups (minimum {pr.MIN_VALID_R})"], st
    if not ok_med:
        why.append(f"median S {st['med_a']:.3f} < {RATIO} x median BL {st['med_b']:.3f} Mbit/s over {n} pairs")
    if not ok_pair:
        why.append(f"S >= {RATIO} x BL in {st['ge']} of {n} groups (need {need})")
    if why:
        return "REFUTED", why, st
    sj = _sj()
    stop = sj.fs_over_rows(rows)
    if stop:
        return "NOT SHOWN", ["STOP: fs_over > 0 on " + ", ".join(stop) + " (the gate leaked past its cap): HOLDS is withheld"], st
    if truncated:
        return "NOT SHOWN", ["TRUNCATED at LD_HARD"], st
    return "HOLDS", [], st


def _f(x, nd=3):
    return "NA" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def score(ledger, out=sys.stdout):
    sj = _sj()
    t = open(ledger, errors="replace").read()
    rows = sj.rows_of(ledger)
    w = lambda s: print(s, file=out)  # noqa: E731
    cut = "LD-BATTERY-TRUNCATED" in t
    w(f"REJOINREPORT stage=r plan={pr.R_PLAN} rows={len(rows)} truncated={int(cut)}")
    for a in ARMS:
        rs = [r for r in rows if r["arm"] == a]
        val = [r for r in rs if r["status"] == "VALID"]
        w(f"REJOINREPORT stage=r arm={a} rho=1 scored={int(pr.arm_scored('r', a))} rows={len(rs)} valid={len(val)} void={len(rs) - len(val)} completed={sum(1 for r in val if r.get('completed'))} dnf={sum(1 for r in val if r.get('dnf'))}")
    for r in rows:
        gw = r.get("gate_w") or {}
        body = ("why=" + r["void_why"]) if r["void_why"] else (f"goodput={_f(r.get('goodput'))} dnf={int(bool(r.get('dnf')))} cpu_gb={_f(r.get('cpu_gb'), 2)} inorder_ms={_f(r.get('inorder_ms'), 2)} "
                                                             f"cod_src={_f(r.get('cod_src'), 4)} first_rsat={_f(r.get('first_rsat'), 1)} first_tsend={_f(r.get('first_tsend'), 1)} spans={r.get('spans')}")
        w(f"REJOINROW stage=r arm={r['arm']} s{r['seed']} r{r['rep']} status={r['status']} verdict={r['verdict']} hand_bind={gw.get('hand_bind', '-')} fs_over={gw.get('fs_over', '-')} {body}")
    cnt = {k: sum(1 for r in rows if r["status"] == k) for k in sj.VOIDS}
    w("REJOINVOIDS stage=r %s slots_replaced=%d" % (" ".join(f"{k}={v}" for k, v in cnt.items()), sum(1 for v in sj.plan_slots(rows).values() if len(v) > 1)))
    for r in rows:
        if r["status"] != "VALID":
            w(f"REJOINVOID stage=r arm={r['arm']} s{r['seed']} r{r['rep']} {r['status']} {r['void_why']}")
    label, why, st = verdict(rows, cut)
    by = _valid_by(rows)
    n = st["pairs"]
    w(f"REJOINCLAUSE stage=r goodput_median={('UNREAD' if n < pr.MIN_VALID_R else ('ok' if st['ok_med'] else 'FAIL'))} median S {_f(st['med_a'])} vs BL {_f(st['med_b'])} Mbit/s over {n} pairs (ratio {_f(st['ratio'], 4)}, bound {RATIO})")
    w(f"REJOINCLAUSE stage=r goodput_paired={('UNREAD' if n < pr.MIN_VALID_R else ('ok' if st['ok_pair'] else 'FAIL'))} S >= {RATIO} x BL in {st['ge']} of {n} groups (need {st['need']} = ceil({PAIR_FRAC:.4f} x pairs))")
    # reported ratios: same statistic, never deciding
    ratios = {}
    for a, b in (("S", "SL"), ("S", "M"), ("M", "BL"), ("SL", "BL")):
        p = pair_stats(by, a, b)
        ratios[(a, b)] = p
        w(f"RRATIO stage=r {a}/{b} reported=1 pairs={p['pairs']} median_ratio={_f(p['ratio'], 4)} paired_ge_{RATIO}={p['ge']}")
    if label == "HOLDS" and ratios[("S", "SL")]["ratio"] is not None and ratios[("S", "SL")]["ratio"] < RATIO:
        w("RRATIO stage=r R-LEGACY-ONLY: the stage HOLDS (S against BL) but S / SL < %s: the candidate's goodput is held up by the legacy controller, not by the default machine" % RATIO)
    for metric, key, nd in (("inorder_ms", "inorder_ms", 2), ("cpu_gb", "cpu_gb", 2), ("cod_src", "cod_src", 4), ("first_rsat", "first_rsat", 1), ("goodput", "goodput", 3)):
        meds = {a: _med([r.get(key) for r in by.values() if r["arm"] == a and (key != "first_rsat" or r.get(key) is not None)]) for a in ARMS}
        w(f"RMEDIAN stage=r metric={metric} reported=1 " + " ".join(f"{a}={_f(meds[a], nd)}" for a in ARMS))
    # machine-readable (s_rejoin.final): L1 CPU, L2 goodput, L3 completion, L4 collapse
    cm = {a: _med([r.get("cpu_gb") for r in by.values() if r["arm"] == a]) for a in ARMS}
    som = (cm["S"] / cm["M"]) if (cm["S"] is not None and cm["M"]) else None
    sbl = (cm["S"] / cm["BL"]) if (cm["S"] is not None and cm["BL"]) else None
    mbl = (cm["M"] / cm["BL"]) if (cm["M"] is not None and cm["BL"]) else None
    pm = pair_stats(by, "M", "BL")
    w(f"RSTAGE goodput med_s={_f(st['med_a'])} med_bl={_f(st['med_b'])} ratio={_f(st['ratio'], 4)} pairs={n} ge={st['ge']} need={st['need']}")
    w(f"RSTAGE cpu med_s={_f(cm['S'], 2)} med_m={_f(cm['M'], 2)} med_bl={_f(cm['BL'], 2)} med_sl={_f(cm['SL'], 2)} s_over_m={_f(som, 4)} s_over_bl={_f(sbl, 4)} m_over_bl={_f(mbl, 4)}")
    sv = [r for r in by.values() if r["arm"] == "S"]
    w(f"RSTAGE goodput_m med_m={_f(pm['med_a'])} med_bl={_f(pm['med_b'])} ratio={_f(pm['ratio'], 4)} pairs={pm['pairs']}")
    mv = [r for r in by.values() if r["arm"] == "M"]
    w(f"RSTAGE l3 s_valid={len(sv)} s_incomplete={sum(1 for r in sv if not r.get('completed'))} m_valid={len(mv)} m_incomplete={sum(1 for r in mv if not r.get('completed'))}")
    blm = _med([r["goodput"] for r in by.values() if r["arm"] == "BL"])
    floor = COLLAPSE_FRAC * blm if blm is not None else None
    w(f"RSTAGE l4 collapse={'NA' if floor is None else sum(1 for r in sv if r['goodput'] < floor)} m_collapse={'NA' if floor is None else sum(1 for r in mv if r['goodput'] < floor)} floor={_f(floor)}")
    w(sj.fsover_report("r", rows))
    w(f"REJOINSTAGE stage=r {label}" + (" -- " + "; ".join(why) if why else ""))
    return 0


def smoke(path, out=sys.stdout):
    sj = _sj()
    rows = sj.rows_of(path)
    bad = []
    for cell, _, arm, seed, _rep in pr.smoke_table("r"):
        rs = [r for r in rows if r["arm"] == arm and r["cell"] == cell]
        if not rs:
            bad.append(f"{arm}: no row at {cell}")
        elif rs[-1]["status"] != "VALID":
            bad.append(f"{arm}: {rs[-1]['status']} ({rs[-1]['void_why']})")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {pr.R_PLAN}: {len(pr.smoke_table('r'))} rows valid (machine echo, [HOFF] on the default arms, the T-send gauge live on S and SL and absent on M and BL)", file=out)
    return 0


def row_cmd(a):
    cell, arm, seed, rep, rc, wall, drv, cli, srv, cot, sha = a[:11]
    sj = _sj()
    seat = pr.arm_seat(arm)
    want = os.environ.get(f"LD_SHA_{seat}", "")
    row, trace = analyse(arm, seed, rep, int(rc), sj._read(drv), sj._read(cli), sj._read(srv), sha, want or None)
    row["wall"], row["cotenant"] = int(float(wall)), int(float(cot or 0))
    print("RJROW " + json.dumps(row, sort_keys=True))
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ("score", "smoke"):
        print(__doc__)
        return 2
    try:
        return score(argv[1]) if argv[0] == "score" else smoke(argv[1])
    except Exception as e:      # a scorer fault is its own abort, never a label
        print(f"ABORT-SCORE stage=r plan={pr.R_PLAN} {type(e).__name__}: {e}")
        return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
