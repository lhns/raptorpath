#!/usr/bin/env python3
"""The leg-rejoin guard's outage stages: the row parser, the void rules, the absolute per-row clauses and the stage verdicts
(docs/derivations/leg-rejoin-owner-loop.md 7.2; leg-liveness.md 8.1 "Return time per side", 8.6 "Scoring"; tables and budget in plan_rejoin.py).

    s_rejoin.py row <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli-log> <srv-log> <cot> <sha>    the battery's row call: prints `RJROW <json>` and `RJTRACE ...` lines (LD_PLAN = rjO2 | rjO2s | rjO1s,
                                                                                                     LD_BLK = the injector's stamp file, LD_SHA_<seat> = the arm's pinned sha). The ledger is self-sufficient:
                                                                                                     the row line carries every clause input and the [RJ] trace follows it.
    s_rejoin.py smoke <plan> <smoke.log>      the rehearsal's check: every (arm, cell) has a VALID row, the S rows show `[RJ]` and the B rows none, the blackout executed. rc 0 / 1
    s_rejoin.py score <plan> <ledger>         REJOINREPORT / REJOINROW / REJOINVOIDS / REJOINTRACE / REJOINSTAGE lines (HOLDS | REFUTED | NOT SHOWN)
    s_rejoin.py stops <plan> <ledger>         STOPS-REJOIN: the markers that ended or marred the stage
    s_rejoin.py final <score.txt>...          REJOINFINAL: REFUTED if any stage is, else NOT SHOWN if any lacks its minimum of valid rows, else HOLDS

Time axes. The client and the server print their own `[DIAG] t=` (the injector stamps both: [DIAGSEEN] / [DIAGSEEN-S]); every time below is `rel` = seconds since TRANSFER START
(the client's warm-up line), through each end's offset = median(wall_seen - t_printed) (+-0.15 s).

Void rules (a void row is replaced under the stage's cap, never failed). One token each, first match wins, in this order:
    VOID-SHA         the row's binary sha is not its arm's seat pin
    VOID-HARNESS     harness faults only: driver rc 127 (could not exec), no / unreadable stamp file, an injector ABORT (not a TERM), no [BLACKOUT] start stamp, no client [DIAG],
                     too few [DIAGSEEN] stamps to map an end's axis. A driver rc != 0 or a missing summary is NOT a harness fault (see the clauses)
    VOID-SHORT       the transfer COMPLETED (summary, no dnf, rc 0) before onset + dur + 20 s: the return cannot be read
    VOID-STALL       a source stall (`src=0`) of >= 2 s starting before the onset (after the first second)
    VOID-NO-OUTAGE   a stamp missing or a tc call rc != 0; a TERM-forced restore on a row that completed; S: no `[RJ]` death on the leg within onset + H + 2 ticks at the end the direction names; both arms: fewer than 2 [DIAG] lines
                     with np_act < np at that end (or, noted, at the other end)
Clauses, S rows only (any VALID S row violating one is REFUTED for the stage; B rows and the rho 0.99 rows are REPORTED with the same numbers; a B row that died after the blackout is reported, never void for that):
    return    each end that saw the leg die (an end that never did is not asked, as sim_rejoin's assert_back_at) has it back (`[RJ]` gen or swaps above their value before the onset, and
              np_act = np again where it had dropped) within BACK_BOUND = T_a + 2 RTT_leg + 0.5 s of the restore, plus that end's own [RJ] sampling interval (measured)   [o2, o1s]
    repair    coded symbols (the second number of `cum=`) strictly increase on the client between its death verdict + 2 s and restore - 2 s                               [o2]
    cap       the client's store cap (`win=len/cap`) is >= 95 % of its pre-outage median within one tick + one tick of the client's return (reported at rho 0.99)       [o2, rho 1]
    bytes     client rejoin bytes of the episode <= 3600 * ceil(d / 2 s) + 6000 B (P8); the server's are reported                                                          [o2]
    dwell     the server's dwell (its death verdict to its return) in [H - 2 ticks, H + 3 ticks + 2 RTT], the client's <= T_a + 2 RTT + 2 ticks; reported next to
              H + delta_tick + 2 RTT                                                                                                                                        [o2s]
    complete  the session survives and the transfer completes: summary line present, no dnf, rc 0. A session that dies after (or inside, TERM-forced restore) a blackout that
              executed and whose named end(s) died as before (driver rc != 0 incl. 124, no summary, engine-ended, ended before onset + dur + 20 s without a completed summary)
              fails this clause, and `return` too when the leg never came back: the stage reads REFUTED with the trace, it is not void                                        [every stage]
    refused   `refused` stays 0 in every [RJ] line of both ends                                                                                                             [every S row]
"""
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
H_S, TICK_S, T_A_S = pr.H_S, pr.TICK_S, pr.T_A_MS / 1000.0
RAMP_S = 1.0           # a source stall is read from the first second on (the transfer's own start-up)
STALL_S = 2.0
SHORT_MARGIN_S = 20.0  # VOID-SHORT: the object must outlast onset + dur + this
NP_MIN_LINES = 2       # [DIAG] lines with np_act < np that count as the dead leg's saturation witness at an end
CAP_FRAC = 0.95
PRE_WINDOW_S = 10.0    # the pre-outage median of the store cap
AXIS_TOL_S = 0.15
TRACE_CAP = 150
LEG_FIELDS = ("gen", "deaths", "attempts", "abandoned", "rj_bytes", "swaps", "swap_live", "incomings", "drained", "unread_dropped")
VOIDS = ("VOID-SHA", "VOID-HARNESS", "VOID-SHORT", "VOID-STALL", "VOID-NO-OUTAGE")
MIN_VALID = {"o2": lambda: pr.MIN_VALID_O2, "o2s": lambda: pr.MIN_VALID_O2S, "o1s": lambda: pr.MIN_VALID_O1S}

_NUM = r"([\d.]+)"
RE_T = re.compile(r"t=" + _NUM + r"s")
RE_WIN = re.compile(r"\bwin=(\d+)/(\d+)")
RE_SRC = re.compile(r"\bsrc=" + _NUM + r"sym/s")
RE_CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
RE_NP = re.compile(r"\bnp=(\d+)\b")
RE_NPA = re.compile(r"\bnp_act=(\d+)\b")
RE_LEG = re.compile(r"\bleg(\d+)=(\S+)")
RE_REFUSED = re.compile(r"\brefused=(\d+)")
RE_RFA = re.compile(r"\b(rep_n|fill_coded|src_n)=(\d+)")
RE_HAND_BIND = re.compile(r"\bhand_bind=([\d.]+)")
RE_FS_OVER = re.compile(r"\bfs_over=(\d+)")
RE_KV = re.compile(r"(RWM_\w+)=(\S+)")
BBR_RS_ECHO = "burst-robust BBR"


# ── log parsing ──
def _last_segment(items):
    """The last run of non-decreasing t: a process that prints one axis per transfer (warm-up, then the timed run) keeps the timed one."""
    if not items:
        return items
    start = 0
    for i in range(1, len(items)):
        if items[i]["t"] < items[i - 1]["t"] - 1e-9:
            start = i
    return items[start:]


def parse_log(text):
    """-> dict(diag, rj, rj_raw, rfa, gates, hoff, bbr_rs): the [DIAG] and [RJ] lines of one end's log, each segment's last run. `rfa` = the receiver's cumulative [RFA] counters (rep_n repair symbols
    that arrived, fill_coded seqs rebuilt from coded repair), each stamped with the t of the [DIAG] line printed before it (the line has no clock of its own); `gates` = the last [GATES] line's
    RWM_ tokens (None if none); `hoff` = the gate witnesses (any `gate=on`, max hand_bind, max fs_over); `bbr_rs` = the controller echo was printed."""
    diag, rj, raw, rfa, gates, bbr = [], [], [], [], None, False
    hoff = {"gate_on": False, "hand_bind": 0.0, "fs_over": 0, "lines": 0}
    last_t = None
    for ln in ANSI.sub("", text or "").splitlines():
        if "[RFA]" in ln:
            kv = {k: int(v) for k, v in RE_RFA.findall(ln)}
            if "rep_n" in kv and last_t is not None:
                rfa.append(dict(kv, t=last_t))
        elif "[GATES]" in ln:
            gates = dict(RE_KV.findall(ln))
        elif "[HOFF] t=" in ln:
            hoff["lines"] += 1
            hoff["gate_on"] |= " gate=on" in ln
            hoff["hand_bind"] = max([hoff["hand_bind"]] + [float(x) for x in RE_HAND_BIND.findall(ln)])
            hoff["fs_over"] = max([hoff["fs_over"]] + [int(x) for x in RE_FS_OVER.findall(ln)])
        elif BBR_RS_ECHO in ln:
            bbr = True
        if "[DIAG] t=" in ln:
            m = RE_T.search(ln)
            w, c, s, n, na = RE_WIN.search(ln), RE_CUM.search(ln), RE_SRC.search(ln), RE_NP.search(ln), RE_NPA.search(ln)
            if m and w and c and n and na:
                diag.append({"t": float(m.group(1)), "len": int(w.group(1)), "cap": int(w.group(2)), "src": float(s.group(1)) if s else None,
                             "cum_b": int(c.group(2)), "np": int(n.group(1)), "np_act": int(na.group(1))})
                last_t = float(m.group(1))
        elif "[RJ] t=" in ln:
            m = RE_T.search(ln)
            if not m:
                continue
            legs = {}
            for lm in RE_LEG.finditer(ln):
                kv = dict(x.split(":", 1) for x in lm.group(2).split(",") if ":" in x)
                legs[int(lm.group(1))] = {k: int(kv.get(k, 0)) for k in LEG_FIELDS}
            rf = RE_REFUSED.search(ln)
            rj.append({"t": float(m.group(1)), "legs": legs, "refused": int(rf.group(1)) if rf else 0})
            raw.append(ln.strip())
    seg = _last_segment(rj)
    return {"diag": _last_segment(diag), "rj": seg, "rj_raw": raw[len(rj) - len(seg):], "rfa": _last_segment(rfa), "gates": gates, "hoff": hoff, "bbr_rs": bbr}


def parse_blk(text):
    """The injector's stamp file -> dict(start, on[], off[], done, abort, terminated, seen[], seen_s[])."""
    e = {"start": None, "on": [], "off": [], "done": False, "abort": None, "seen": [], "seen_s": [], "forced": False}
    for ln in (text or "").splitlines():
        kv = dict(re.findall(r"(\w+)=(\S+)", ln))
        try:
            if ln.startswith("[BLACKOUT] start"):
                e["start"] = float(kv["wall"])
            elif ln.startswith("[BLACKOUT] on ") or ln.startswith("[BLACKOUT] off "):
                d = {"dir": kv["dir"], "before": float(kv["wall_before"]), "after": float(kv["wall_after"]), "rc": int(kv["rc"])}
                e["forced"] |= "forced" in kv
                e["on" if ln.startswith("[BLACKOUT] on ") else "off"].append(d)
            elif ln.startswith("[BLACKOUT] done"):
                e["done"] = True
            elif ln.startswith("[BLACKOUT] ABORT"):
                e["abort"] = ln[len("[BLACKOUT] ABORT"):].strip()
            elif ln.startswith("[DIAGSEEN-S]"):
                e["seen_s"].append((float(kv["t"]), float(kv["wall"])))
            elif ln.startswith("[DIAGSEEN]"):
                e["seen"].append((float(kv["t"]), float(kv["wall"])))
        except (KeyError, ValueError):
            e["abort"] = e["abort"] or "unreadable-stamp"
    return e


def offset(stamps):
    return statistics.median(w - t for t, w in stamps) if len(stamps) >= 3 else None


def _spacing(items):
    d = [b["t"] - a["t"] for a, b in zip(items, items[1:]) if b["t"] > a["t"]]
    return statistics.median(d) if d else 0.0


def _before(items, t):
    """The last item with t < the given rel time (None if none)."""
    last = None
    for it in items:
        if it["rel"] < t:
            last = it
    return last


def stalled(diag, onset):
    """-> the start (rel) of a src=0 run of >= STALL_S that starts after RAMP_S and before the onset, else None."""
    run = None
    for i, d in enumerate(diag):
        if d["src"] is None or d["rel"] < RAMP_S:
            continue
        if d["src"] == 0:
            if run is None:
                run = d["rel"]
            if d["rel"] - run >= STALL_S and run < onset:
                return run
        else:
            run = None
    return None


# ── one row ──
def named_ends(direction):
    return {"c2s": ("s",), "s2c": ("c",), "both": ("c", "s")}[direction]


def _end_view(parsed, off, start, leg, onset):
    """One end's series on the rel axis and the leg's episode: death / back verdict times (rel), bytes, np_act drops."""
    diag = [dict(d, rel=d["t"] + off - start) for d in parsed["diag"]] if off is not None else []
    rj = [dict(r, rel=r["t"] + off - start) for r in parsed["rj"]] if off is not None else []
    v = {"diag": diag, "rj": rj, "gap": _spacing(parsed["rj"]) or _spacing(parsed["diag"])}
    pre = _before(rj, onset)
    base = pre["legs"].get(leg, dict.fromkeys(LEG_FIELDS, 0)) if pre else dict.fromkeys(LEG_FIELDS, 0)
    v["base"] = base
    died = backed = None
    for r in rj:
        lg = r["legs"].get(leg)
        if lg is None or r["rel"] < onset - AXIS_TOL_S:
            continue
        if died is None and lg["deaths"] > base["deaths"]:
            died = r
        if died is not None and backed is None and r["rel"] >= died["rel"] and (lg["gen"] > base["gen"] or lg["swaps"] > base["swaps"]):
            backed = r
    v["died"], v["backed"] = died, backed
    v["np_drop"] = [d for d in diag if d["rel"] >= onset - AXIS_TOL_S and d["np_act"] < d["np"]]
    if backed is not None:
        later = [d for d in diag if d["rel"] >= backed["rel"] and d["np_act"] >= d["np"]]
        v["np_back"] = later[0]["rel"] if later else None
    else:
        v["np_back"] = None
    v["refused"] = max([r["refused"] for r in rj] or [0])
    return v


def _trace(parsed, side, arm, seed, rep):
    """The [RJ] lines at which any leg's counters changed (+ the first and last), as ledger lines."""
    out, prev = [], None
    for raw, r in zip(parsed["rj_raw"], parsed["rj"]):
        key = json.dumps(r["legs"], sort_keys=True) + str(r["refused"])
        if key != prev:
            out.append(raw)
        prev = key
    if parsed["rj_raw"] and (not out or out[-1] != parsed["rj_raw"][-1]):
        out.append(parsed["rj_raw"][-1])
    if len(out) > TRACE_CAP:
        out = out[:TRACE_CAP // 2] + out[-TRACE_CAP // 2:]
    return [f"RJTRACE {arm} s{seed} r{rep} side={side} {x}" for x in out]


def complete_of(drv, cli, rc):
    """-> (completed, dnf, seconds): the summary line (dnf 0) and rc 0; seconds = the run line's `seconds` or the summary's mean_s."""
    txt = ANSI.sub("", (drv or "") + "\n" + (cli or ""))
    dnf = '"dnf":true' in txt or bool(re.search(r'"dnf":\s*[1-9]', txt))
    summ = '"summary"' in txt
    secs = None
    m = re.search(r'"seconds":' + _NUM + r'[,}]', txt[txt.find('"run":'):] if '"run":' in txt else "")
    if m:
        secs = float(m.group(1))
    else:
        m = re.search(r'"mean_s":' + _NUM, txt)
        secs = float(m.group(1)) if m else None
    return (summ and not dnf and rc == 0), dnf, secs


def analyse(stage, arm, seed, rep, rc, drv, cli, srv, blk, sha=None, want_sha=None):
    """-> (row dict, [trace lines]). Never raises on a defective log: a log that cannot be read is a void with its reason."""
    seat = pr.arm_seat(arm)
    leg, direction, onset_p, dur_p, rho, rtt = pr.spec_of(stage, arm)
    row = {"stage": stage, "arm": arm, "seat": seat, "seed": str(seed), "rep": str(rep), "cell": pr.STAGE_CELL[stage], "rho": rho, "dir": direction, "leg": leg,
           "onset_p": onset_p, "dur_p": dur_p, "rc": rc, "bin_sha": (sha or "")[:16], "status": "VALID", "void_why": "", "scored": seat == "S" and rho == "1",
           "verdict": "REPORT", "fails": [], "clauses": {}, "rep_vals": {}}
    parsed_c, parsed_s = parse_log(cli), parse_log(srv)
    b = parse_blk(blk)
    completed, dnf, secs = complete_of(drv, cli, rc)
    row["completed"], row["dnf"] = bool(completed), bool(dnf)
    row["rj_lines"] = {"c": len(parsed_c["rj"]), "s": len(parsed_s["rj"])}
    trace = _trace(parsed_c, "c", arm, seed, rep) + _trace(parsed_s, "s", arm, seed, rep) if seat == "S" else []

    def void(tok, why):
        row["status"], row["void_why"], row["verdict"] = tok, why, "VOID"
        return row, trace

    if want_sha and sha and sha != want_sha:
        return void("VOID-SHA", f"row binary {sha[:16]} is not the {seat} seat's pin {want_sha[:16]}")
    if rc == 127:
        return void("VOID-HARNESS", "driver rc 127 (could not exec)")
    if not blk.strip():
        return void("VOID-HARNESS", "no blackout stamp file")
    if b["abort"] is not None and not b["abort"].startswith("terminated"):
        return void("VOID-HARNESS", f"injector ABORT {b['abort']}")
    if b["start"] is None:
        return void("VOID-HARNESS", "no [BLACKOUT] start stamp")
    if not parsed_c["diag"]:
        return void("VOID-HARNESS", "no [DIAG] line in the client log")
    off_c, off_s = offset(b["seen"]), offset(b["seen_s"])
    if off_c is None or off_s is None:
        return void("VOID-HARNESS", f"too few [DIAG] stamps to map an end's axis (client {len(b['seen'])}, server {len(b['seen_s'])})")
    start = b["start"]
    ends_n = named_ends(direction)
    mid = lambda d: (d["before"] + d["after"]) / 2 - start  # noqa: E731
    calls_want = 2 if direction == "both" else 1
    t_on = statistics.mean(mid(d) for d in b["on"]) if b["on"] else None
    t_off = statistics.mean(mid(d) for d in b["off"]) if b["off"] else None
    c_last = parsed_c["diag"][-1]["t"] + off_c - start
    row_end = secs if (secs is not None and not dnf) else c_last
    row["row_end"] = round(row_end, 2)
    row["t_on"], row["t_off"] = (round(t_on, 2) if t_on is not None else None), (round(t_off, 2) if t_off is not None else None)
    onset, restore = onset_p, onset_p + dur_p       # the planned times; the measured ones are reported (the injector's own clock)
    if t_on is not None and t_off is not None:
        onset, restore = t_on, t_off
    if completed and row_end < onset_p + dur_p + SHORT_MARGIN_S:
        return void("VOID-SHORT", f"the transfer ended at {row_end:.1f} s, before onset + dur + {SHORT_MARGIN_S:.0f} s = {onset_p + dur_p + SHORT_MARGIN_S:.0f} s")
    cv = _end_view(parsed_c, off_c, start, leg, onset)
    sv = _end_view(parsed_s, off_s, start, leg, onset)
    ends = {"c": cv, "s": sv}
    st = stalled(cv["diag"], onset)
    if st is not None:
        return void("VOID-STALL", f"source stall src=0 from {st:.1f} s (before the {onset:.1f} s onset)")
    # VOID-NO-OUTAGE
    if len(b["on"]) != calls_want or len(b["off"]) != calls_want or any(d["rc"] != 0 for d in b["on"] + b["off"]):
        return void("VOID-NO-OUTAGE", f"blackout stamps: on {len(b['on'])} off {len(b['off'])} of {calls_want}, rcs {[d['rc'] for d in b['on'] + b['off']]}")
    if b["forced"] and completed:
        return void("VOID-NO-OUTAGE", "the restore was forced by a TERM on a row that completed: the transfer ended inside the blackout")
    row["died_in_blackout"] = bool(b["forced"] and not completed)
    horizon = onset + H_S + 2 * TICK_S
    row["np_end"] = {}
    for e in ends_n:
        if seat == "S":
            d = ends[e]["died"]
            if d is None or d["rel"] > horizon + AXIS_TOL_S:
                return void("VOID-NO-OUTAGE", f"no [RJ] death on leg {leg} at the {e} end within onset + H + 2 ticks = {horizon:.1f} s" + (f" (first at {d['rel']:.1f} s)" if d else ""))
        other = "c" if e == "s" else "s"
        if len(ends[e]["np_drop"]) >= NP_MIN_LINES:
            row["np_end"][e] = e
        elif len(ends[other]["np_drop"]) >= NP_MIN_LINES:
            row["np_end"][e] = other
        else:
            return void("VOID-NO-OUTAGE", f"np_act < np on fewer than {NP_MIN_LINES} [DIAG] lines at either end (the {e} end: {len(ends[e]['np_drop'])})")
    # ── VALID: readings (every arm), then the clauses (S) ──
    rv = row["rep_vals"]
    for e in "cs":
        v = ends[e]
        rv[e] = {"died": round(v["died"]["rel"], 2) if v["died"] else None, "back": round(v["backed"]["rel"], 2) if v["backed"] else None,
                 "np_drop_lines": len(v["np_drop"]), "np_back": round(v["np_back"], 2) if v["np_back"] else None, "gap": round(v["gap"], 2),
                 "back_lag": round(v["backed"]["rel"] - restore, 2) if v["backed"] else None,
                 "dwell": round(v["backed"]["rel"] - v["died"]["rel"], 2) if (v["backed"] and v["died"]) else None}
        rb = v["backed"]["legs"][leg]["rj_bytes"] if v["backed"] else (v["rj"][-1]["legs"].get(leg, {}).get("rj_bytes") if v["rj"] else None)
        rv[e]["rj_bytes"] = rb
    if seat != "S":
        return row, trace
    cl = row["clauses"]
    bound = (pr.T_A_MS + 2 * rtt + 500) / 1000.0
    row["back_bound"] = round(bound, 3)

    def put(name, ok, detail):
        cl[name] = {"ok": bool(ok), "detail": detail}

    asked = [e for e in "cs" if ends[e]["died"] is not None]
    if stage in ("o2", "o1s"):
        why, ok = [], True
        for e in asked:
            v = ends[e]
            lim = bound + v["gap"]
            if v["backed"] is None:
                ok = False
                why.append(f"{e}: leg {leg} never came back (died {v['died']['rel']:.1f} s)")
                continue
            lag = v["backed"]["rel"] - restore
            if lag > lim:
                ok = False
                why.append(f"{e}: back {lag:.2f} s after the restore, bound {bound:.2f} + sampling {v['gap']:.2f}")
            if len(v["np_drop"]) >= NP_MIN_LINES:
                if v["np_back"] is None or v["np_back"] - restore > lim:
                    ok = False
                    why.append(f"{e}: np_act not back to np within the bound (np_back {v['np_back']})")
        put("return", ok, "; ".join(why) or f"asked {''.join(asked)}, back within {bound:.2f} s (+ sampling) of the restore " + ", ".join(f"{e} {rv[e]['back_lag']:.2f}" for e in asked))
    if stage == "o2":
        cd = ends["c"]["died"]
        if cd is None:
            put("repair", False, "no client death verdict: the window cannot be read")
        else:
            lo, hi = cd["rel"] + 2.0, restore - 2.0
            win = [d for d in ends["c"]["diag"] if lo <= d["rel"] <= hi]
            ok = len(win) >= 2 and win[-1]["cum_b"] > win[0]["cum_b"]
            put("repair", ok, f"coded symbols {win[0]['cum_b'] if win else '-'} -> {win[-1]['cum_b'] if win else '-'} over {lo:.1f}..{hi:.1f} s ({len(win)} lines)")
        pre = [d["cap"] for d in ends["c"]["diag"] if onset - PRE_WINDOW_S <= d["rel"] < onset]
        cb = ends["c"]["backed"]
        if pre and cb is not None:
            med = statistics.median(pre)
            post = [d for d in ends["c"]["diag"] if cb["rel"] <= d["rel"] <= cb["rel"] + 2 * TICK_S]
            best = max([d["cap"] for d in post], default=0)
            row["rep_vals"]["cap_ratio"] = round(best / med, 3) if med else None
            if rho == "1":
                put("cap", bool(post) and med > 0 and best >= CAP_FRAC * med, f"cap {best} vs pre-outage median {med:g}: {best / med:.2f} (>= {CAP_FRAC}) within {2 * TICK_S:.0f} s of the return" if med else "pre-outage median 0")
        elif rho == "1":
            put("cap", False, "no pre-outage cap or no client return to read the cap against")
        cdw = ends["c"]
        d_c = (cdw["backed"]["rel"] if cdw["backed"] else (cdw["diag"][-1]["rel"] if cdw["diag"] else 0)) - cd["rel"] if cd else 0
        cap_b = 3600 * math.ceil(max(d_c, 0) / T_A_S) + 6000
        crj = ends["c"]["rj"]
        pre_r = _before(crj, cd["rel"] if cd else onset)
        b0 = pre_r["legs"].get(leg, {}).get("rj_bytes", 0) if pre_r else 0
        got = (rv["c"]["rj_bytes"] or 0) - b0
        put("bytes", got <= cap_b, f"client rejoin bytes {got} <= {cap_b} (dwell {d_c:.1f} s); server {rv['s']['rj_bytes']} reported")
    if stage == "o2s":
        why, ok = [], True
        for e in asked:
            dw = rv[e]["dwell"]
            if dw is None:
                ok = False
                why.append(f"{e}: no return after the death")
                continue
            if e == "s":
                lo_b, hi_b = H_S - 2 * TICK_S, H_S + 3 * TICK_S + rtt / 1000.0 * 2
                if not lo_b <= dw <= hi_b:
                    ok = False
                    why.append(f"s: dwell {dw:.2f} s outside [{lo_b:.2f}, {hi_b:.2f}]")
            else:
                hi_b = T_A_S + 2 * rtt / 1000.0 + 2 * TICK_S
                if dw > hi_b:
                    ok = False
                    why.append(f"c: dwell {dw:.2f} s above {hi_b:.2f}")
        put("dwell", ok, "; ".join(why) or "dwells " + ", ".join(f"{e} {rv[e]['dwell']:.2f}" for e in asked) + f" s (formula H + delta_tick + 2 RTT = {H_S + 2 * rtt / 1000.0:.2f} + delta_tick, 0 <= delta_tick < {TICK_S:.0f})")
    has_summ = '"summary"' in ANSI.sub("", (drv or "") + " " + (cli or ""))
    put("complete", completed, "summary present, no dnf, rc 0" if completed else
        f"the transfer did not complete (rc {rc}, dnf={dnf}, summary {'yes' if has_summ else 'no'}, ended at {row_end:.1f} s" + (", inside the blackout (TERM-forced restore)" if row["died_in_blackout"] else "") + ")")
    mx = max(ends["c"]["refused"], ends["s"]["refused"])
    put("refused", mx == 0, f"refused={mx} over both ends' [RJ] lines")
    row["fails"] = [k for k, v in cl.items() if not v["ok"]]
    row["verdict"] = ("REFUTED" if row["fails"] else "PASS") if row["scored"] else "REPORT"
    return row, trace


# ── the ledger ──
def rows_of(path):
    """The ledger's RJROW dicts, each with its RJTRACE lines attached ('trace')."""
    rows, cur = [], None
    with open(path, errors="replace") as fh:
        for ln in fh:
            ln = ln.rstrip("\n")
            if ln.startswith("RJROW "):
                try:
                    cur = json.loads(ln[6:])
                except ValueError:
                    cur = None
                    continue
                cur["trace"] = []
                rows.append(cur)
            elif ln.startswith("RJTRACE ") and cur is not None:
                cur["trace"].append(ln)
            elif ln.startswith("==="):
                cur = None
    return rows


def final_rows(rows):
    return rows


def _arm_groups(stage, rows):
    return {a: [r for r in rows if r["arm"] == a] for a in pr.STAGE_ARMS[stage]}


def stage_label(stage, rows):
    """-> (label, reasons). The 4.4 order inside the stage: REFUTED if any valid scored S row violates a clause, NOT SHOWN if a scored arm lacks its minimum of valid rows, else HOLDS."""
    scored_arms = {"o2": ("SR1",), "o2s": ("S",), "o1s": ("S-c2s", "S-s2c")}[stage]
    g = _arm_groups(stage, rows)
    ref = [f"{a} s{r['seed']} r{r['rep']}: {','.join(r['fails'])}" for a in scored_arms for r in g[a] if r["status"] == "VALID" and r["verdict"] == "REFUTED"]
    if ref:
        return "REFUTED", ref
    short = [f"{a} {sum(1 for r in g[a] if r['status'] == 'VALID')} valid of {len(g[a])} (minimum {MIN_VALID[stage]()})" for a in scored_arms if sum(1 for r in g[a] if r["status"] == "VALID") < MIN_VALID[stage]()]
    if short:
        return "NOT SHOWN", short
    return "HOLDS", []


def _fmt(r):
    v = r["rep_vals"]
    parts = []
    for e in "cs":
        x = v.get(e)
        if x:
            parts.append(f"{e}[died={x['died']} back={x['back']} lag={x['back_lag']} dwell={x['dwell']} np_drop={x['np_drop_lines']} rj_bytes={x['rj_bytes']}]")
    return " ".join(parts)


def score(plan_id, ledger, out=sys.stdout):
    stage = pr.PLAN_STAGE[plan_id]
    t = open(ledger, errors="replace").read()
    rows = rows_of(ledger)
    w = lambda s: print(s, file=out)  # noqa: E731
    cut = "LD-BATTERY-TRUNCATED" in t
    w(f"REJOINREPORT stage={stage} plan={plan_id} rows={len(rows)} truncated={int(cut)}")
    g = _arm_groups(stage, rows)
    for a, rs in g.items():
        val = [r for r in rs if r["status"] == "VALID"]
        w(f"REJOINREPORT stage={stage} arm={a} rho={pr.arm_rho(a)} scored={int(pr.arm_seat(a) == 'S' and pr.arm_rho(a) == '1')} rows={len(rs)} valid={len(val)} void={len(rs) - len(val)} "
          f"pass={sum(1 for r in val if r['verdict'] == 'PASS')} refuted={sum(1 for r in val if r['verdict'] == 'REFUTED')} completed={sum(1 for r in val if r.get('completed'))}")
    for r in rows:
        w(f"REJOINROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} status={r['status']} verdict={r['verdict']} fails={','.join(r['fails']) or '-'} "
          f"{('why=' + r['void_why']) if r['void_why'] else _fmt(r)}")
        for k, c in r["clauses"].items():
            w(f"REJOINCLAUSE stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {k}={'ok' if c['ok'] else 'FAIL'} {c['detail']}")
    cnt = {k: sum(1 for r in rows if r["status"] == k) for k in VOIDS}
    w("REJOINVOIDS stage=%s %s slots_replaced=%d" % (stage, " ".join(f"{k}={v}" for k, v in cnt.items()), sum(1 for v in plan_slots(rows).values() if len(v) > 1)))
    for r in rows:
        if r["status"] != "VALID":
            w(f"REJOINVOID stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {r['status']} {r['void_why']}")
    for r in rows:
        if r["verdict"] == "REFUTED":
            w(f"REJOINTRACE stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} fails={','.join(r['fails'])} ({len(r['trace'])} lines)")
            for ln in r["trace"]:
                w(ln)
    label, why = stage_label(stage, rows)
    if cut and label == "HOLDS":
        label, why = "NOT SHOWN", ["TRUNCATED at LD_HARD"]
    w(f"REJOINSTAGE stage={stage} {label}" + (" -- " + "; ".join(why) if why else ""))
    return 0


def plan_slots(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], r["seed"], r["rep"]), []).append(r)
    return d


def smoke(plan_id, path, out=sys.stdout):
    stage = pr.PLAN_STAGE[plan_id]
    rows = rows_of(path)
    bad = []
    for cell, _, arm, seed, _rep in pr.smoke_table(stage):
        rs = [r for r in rows if r["arm"] == arm and r["cell"] == cell]
        if not rs:
            bad.append(f"{arm}: no row at {cell}")
            continue
        r = rs[-1]
        if r["status"] != "VALID":
            bad.append(f"{arm}: {r['status']} ({r['void_why']})")
            continue
        if r["seat"] == "S":
            ends = named_ends(r["dir"])
            if any(r["rj_lines"][e] == 0 for e in ends):
                bad.append(f"{arm}: no [RJ] line at the {''.join(ends)} end (the candidate's readout did not execute)")
        elif r["rj_lines"]["c"] or r["rj_lines"]["s"]:
            bad.append(f"{arm}: B printed [RJ] lines ({r['rj_lines']}): it is not main's build")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {plan_id}: {len(pr.smoke_table(stage))} rows valid, the blackout executed on each, [RJ] on the S rows and none on the B rows", file=out)
    return 0


def stops(plan_id, ledger, out=sys.stdout):
    t = open(ledger, errors="replace").read() if os.path.exists(ledger) else ""
    marks = []
    for pat in ("ABORT-RC", "ABORT-SHA", "ABORT-BIN", "ABORT-SEAT", "LDROW-PARSE-FAIL", "UNKNOWN-ARM", "LD-BATTERY-TRUNCATED", "REPLACE-RJ"):
        n = len(re.findall(r"^" + pat, t, re.M))
        if n:
            marks.append(f"{pat}={n}")
    if "LD-BATTERY-DONE" not in t:
        marks.append("no-LD-BATTERY-DONE")
    rows = rows_of(ledger) if os.path.exists(ledger) else []
    capped = [f"{a} s{s} r{rp}" for (c, a, s, rp), v in plan_slots(rows).items() if all(x["status"] != "VALID" for x in v)]
    if capped:
        marks.append("slots-without-a-valid-row=" + ",".join(capped))
    print("STOPS-REJOIN " + (" ".join(marks) if marks else "none"), file=out)
    return 0


def final(paths, out=sys.stdout):
    labels = {}
    for p in paths:
        for ln in _read(p).splitlines():      # a stage that never started (ABORT-BUDGET) has no score file: it reads UNREAD, never HOLDS
            m = re.match(r"REJOINSTAGE stage=(\S+) (REFUTED|NOT SHOWN|HOLDS)", ln)
            if m:
                labels[m.group(1)] = m.group(2)
    want = set(pr.STAGES)
    lab = "REFUTED" if "REFUTED" in labels.values() else ("NOT SHOWN" if (set(labels) != want or "NOT SHOWN" in labels.values()) else "HOLDS")
    print(f"REJOINFINAL {lab} " + " ".join(f"{s}={labels.get(s, 'UNREAD')}" for s in pr.STAGES), file=out)
    return 0


def _read(p):
    try:
        return open(p, errors="replace").read()
    except OSError:
        return ""


def row_cmd(a):
    cell, arm, seed, rep, rc, wall, drv, cli, srv, cot, sha = a[:11]
    plan_id = os.environ.get("LD_PLAN", "")
    stage = pr.PLAN_STAGE[plan_id]
    seat = pr.arm_seat(arm)
    want = os.environ.get(f"LD_SHA_{seat}", "")
    row, trace = analyse(stage, arm, seed, rep, int(rc), _read(drv), _read(cli), _read(srv), _read(os.environ.get("LD_BLK", "")), sha, want or None)
    row["wall"], row["cotenant"] = int(float(wall)), int(float(cot or 0))
    print("RJROW " + json.dumps(row, sort_keys=True))
    for ln in trace:
        print(ln)
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        return row_cmd(a)
    if cmd == "smoke":
        return smoke(a[0], a[1])
    if cmd == "score":
        return score(a[0], a[1])
    if cmd == "stops":
        return stops(a[0], a[1])
    if cmd == "final":
        return final(a)
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
