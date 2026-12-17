#!/usr/bin/env python3
"""The leg-rejoin guard's outage stages: the row parser, the void rules, the absolute per-row clauses and the stage verdicts
(docs/derivations/leg-rejoin-owner-loop.md 7.2; leg-liveness.md 8.1 "Return time per side", 8.6 "Scoring"; tables and budget in plan_rejoin.py). Stage R (Realtime goodput) is s_rejoin_r.py and stage T s_rejoin_t.py;
this module dispatches plans rjR / rjT to them (row, smoke, score, stops) and aggregates the session (final).

    s_rejoin.py row <cell> <arm> <seed> <rep> <rc> <wall> <drv> <cli-log> <srv-log> <cot> <sha>    the battery's row call: prints `RJROW <json>` and `RJTRACE ...` lines (LD_PLAN = rjR | rjO2 | rjO2s | rjO1s | rjO1v,
                                                                                                     LD_BLK = the injector's stamp file, LD_SHA_<seat> = the arm's pinned sha). The ledger is self-sufficient:
                                                                                                     the row line carries every clause input and the [RJ] trace follows it.
    s_rejoin.py smoke <plan> <smoke.log>      the rehearsal's check: every (arm, cell) has a VALID row, the M and S rows show `[RJ]` and the B rows none, the blackout executed, every clause of the scored S row reads HOLDS (a clause UNKNOWN or failing is REHEARSAL-FAIL naming it). rc 0 / 1
    s_rejoin.py score <plan> <ledger>         REJOINREPORT / REJOINROW / REJOINVOIDS / REJOINTRACE / REJOINSTAGE lines (HOLDS | REFUTED | NOT SHOWN), RJFIX / FSOVER-REPORT / TSEND-ECHO (reported, never a label)
    s_rejoin.py stops <plan> <ledger>         STOPS-REJOIN: the markers that ended or marred the stage
    s_rejoin.py final <session> <score.txt>...  REJOINFINAL (the five rejoin stages), TSENDFINAL (stage R), RJFIX-SUMMARY, the PROMOTION lines L1-L4 and MERGE-RULE

Time axes. The client and the server print their own `[DIAG] t=` (the injector stamps both: [DIAGSEEN] / [DIAGSEEN-S]); every time below is `rel` = seconds since TRANSFER START
(the client's warm-up line), through each end's offset = median(wall_seen - t_printed) (+-0.15 s).

Jitter. The row's onset and duration are plan_rejoin.jitter(stage, arm, rep) (seeded, deterministic in the row's slot: the replacement of a slot runs the same ones); the REJOINROW line prints onset=, dur= and phase= (the restore
minus the client's [RJ] death verdict, modulo the server's 2 s report tick; `-` where the client did not die).

Void rules (a void row is replaced under the stage's cap, never failed). One token each, first match wins, in this order:
    VOID-SHA         the row's binary sha is not its arm's seat pin
    VOID-HARNESS     harness faults only: driver rc 127 (could not exec), no / unreadable stamp file, an injector ABORT (not a TERM), no [BLACKOUT] start stamp, no client [DIAG],
                     too few [DIAGSEEN] stamps to map an end's axis. A driver rc != 0 or a missing summary is NOT a harness fault (see the clauses)
    VOID-MACHINE-ROW the row did not run the machine its arm declares (ADR-0086): [GATES] RWM_HOFF_GATE and the controller echo (`burst-robust BBR` / `quinn congestion controller: BBR`) are read at BOTH ends; every arm
                     expects the shipped default (gate 1, bbr_rs); only stage R's BL / SL arms run the legacy override (gate 0, stock BBR; s_rejoin_r.py). Also set from the ledger line the battery's machine witness appends
                     (`VOID-MACHINE-ROW <name> s<seed> rep=<n>`, machine_witness.py), so a row the battery voided is replaced under the cap like any other void
    VOID-WITNESS     no [GATES] line at an end; post hoc, [GATES] tokens (other than the arm's own) that differ from the stage's other rows
    VOID-SHORT       the transfer COMPLETED (summary, no dnf, rc 0) before onset + dur + 20 s: the return cannot be read
    VOID-STALL       a source stall (`src=0`) of >= 2 s starting before the onset (after the first second)
    VOID-NO-OUTAGE   a stamp missing or a tc call rc != 0; a TERM-forced restore on a row that completed; S: no `[RJ]` death on the leg within onset + H + 2 ticks at the end the direction names; both arms: fewer than 2 [DIAG] lines
                     with np_act < np at that end (or, noted, at the other end), EXCEPT at O1s c2s (D = 8 s, one server tick of dead window): there the S rows' `[RJ]` death alone witnesses the outage and
                     the B rows are `unwitnessed` (reported, never void: B prints no [RJ] and the np line is at most one)
Clauses, scored M and S rows alike (any VALID scored row violating one is REFUTED for ITS SEAT's label: each outage stage prints `REJOINSTAGE stage=<s> arm=M <label>` (the rejoin decision) and `arm=S <label>` (T-send's outage reading); B rows are REPORTED with the same numbers; a B row that died after the blackout is reported, never void for that):
    return    each end that saw the leg die (an end that never did is not asked, as sim_rejoin's assert_back_at) has it back: THAT END'S [DIAG] np_act (read at the end itself, from the onset on) is
              back to its pre-outage value (the sim's [LIVE] active), at or after the restore, within BACK_BOUND = T_a + 2 RTT_leg + 0.5 s of the restore, plus that end's own [RJ] sampling interval (measured)   [o2, o1s, o1v]
              At O1s c2s the dead window is one server tick, so the server's np_act may read below its pre-outage value on one line or none: there `return` = the first server [DIAG] at or after the restore that
              reads np_act at its pre-outage value, within H + BACK_BOUND (8.52 s; amendment 1: the old connection returns on a PTO rung, else the client dials after its own H of heartbeat silence; one bound,
              no branch on the route) plus the server's cadence (2 s). An end that died AFTER the restore (the O1s c2s client) is read from its own death verdict: back within BACK_BOUND + sampling of it
    swap      gen and swaps >= 1 at the ends whose own dial or incoming gives them a rejoin (O2, O2s, O1v: both ends; O1s s2c: the client; O1s c2s: the client, ONLY if it died, amendment 1). The O1s c2s server
              needs none. An end also holds by REVIVAL (gen 0, deaths 1, its `return` holding) wherever the old generation can outlive the outage (REVIVAL_ENDS: O1v and O2s both ends, the O1s client);
              the row reports `via=swap|revival` per end, and at O1s c2s `route=revival|client-swap` (ROUTE line per seat: more than half by client swap reads ASK)                                                                    [o2, o2s, o1s, o1v]
    deaths    the end(s) the direction names have [RJ] deaths == 1 on the leg (two is a REFUTED clause); an end not expected to die has deaths 0 or no [RJ] line at all (absence is normal); O1s s2c
              server <= 1; O1s c2s client <= 1, and a client death only later than t_e + 2 s (amendment 1: earlier, the server's heartbeats still reached it)
    repair    coded symbols (the second number of `cum=`) strictly increase on the client between its death verdict + 2 s and restore - 2 s                               [o2]
    bytes     client rejoin bytes of the episode <= 3600 * ceil(d / 2 s) + 6000 B (P8); the server's are reported                                                          [o2]
    dwell     the server's dwell (its death verdict to its return) in [H - 2 ticks, H + 3 ticks + 2 RTT], the client's <= T_a + 2 RTT + 2 ticks; reported next to
              H + delta_tick + 2 RTT                                                                                                                                        [o2s]
    complete  the session survives and the transfer completes: summary line present, no dnf, rc 0. A session that dies after (or inside, TERM-forced restore) a blackout that
              executed and whose named end(s) died as before (driver rc != 0 incl. 124, no summary, engine-ended, ended before onset + dur + 20 s without a completed summary)
              fails this clause, and `return` too when the leg never came back: the stage reads REFUTED with the trace, it is not void                                        [every stage]
    refused   `refused` stays 0 in every [RJ] line of both ends                                                                                                             [every S row]
Readings of the client's store cap, REPORTED on every S row of O2 and never a clause (Amendment 2; the R2 rehearsal's `cap` clause read 0.82 against >= 0.95 because leg 1's windowed-max anchor, which is never blacked out,
swings 0.79-1.53 across rows, while the cap law holds: the cap never binds, paused 0 %). They print in the REJOINROW line, never enter a verdict, never block a stage label or the rehearsal smoke:
    cap=<ratio> (reported)   best cap within 2 ticks of the client's return over its pre-outage median, `cap_min` the minimum between the onset and the return over the same median (UNREAD if no pre-outage cap or no return)
    cap_struct[...]          the structural identity per [DIAG] line, cap = 1.05 * (sum of the live legs' `bdp<a_i>` terms) within +-3: `live` = lines before the client's death verdict, `dead` = from the verdict to the
                             return, `post` = from the return; per phase `ok/checked`. Live legs = every leg except the outage leg in `dead`
    est_return[...]          the outage leg's `est=Y` within 4 s of the return: `yes <delay> s` / `no` / UNREAD (no per-leg term on the lines)
Session rejoin-7 (rel-oneway-gap, plan_rejoin.OW_SESSION + OWNER_LINES): the same per-row and per-stage owner lines on the LOGGED return (ow_row / _owner_lines), plus `dead_close` on M, the lost-close cap (1 per stage), the light-load cost bound
on the median of C - B logged returns at O1s (OW_COST_BOUND_S); the goodput recovery is reported only; the merge rule is merge unless REFUTED.
Session rejoin-4 (registration 3, plan_rejoin.OWNER_LINES; O1v alone, seat M scored): the owner's rejoin lines of 2026-12-08 decide. Per run, HARD: `complete`; `deaths` <= 1 at each end;
`lost`: no reconnect attempt lost or displaced after the restore (the client's attempts started after the restore are at most one, the one that swaps: attempts at the end minus those started by the
restore, read on the client's attempt grid = its death-verdict log line + k T_a; and `displaced` does not rise after the restore at either end). Per stage: the MEDIAN over the valid M rows of the row's return
(the later end's first `path recovered` log line after the restore, minus the injector's restore stamp; a row without one counts as infinitely late) is within BACK_BOUND (2.52 s); single rows above it are
reported (RETURN-MEDIAN over=). The other clauses (return per end from np_act, swap or revival, refused) are computed and REPORTED (REJOINREPORTED), never a verdict input. Each row also reports the c2s seed's
netem drops among the first NETEM_EARLY_K skbs after the restore (`burst=`) and the handshake time (`hs=`: the client's recovery minus the later of the restore and the swapping attempt's start).
O1v (the flip's N = 1 outage-survival stage, c2s, D = 27 s): S rows read complete, return, swap (both ends), deaths (both exactly 1), refused. A B row that dies is the stage's EXPECTED reading, never a clause and never a void: the
row prints `BASE-DEATH: died` (with the time of the session's end) or `BASE-DEATH: completed` (REJOINBASE lines, both only reported). The void rules read a B session that dies as they read any session death (VOID-SHORT needs a completed
transfer, VOID-STALL a stall before the onset, the TERM-forced restore is valid unless the row completed).
"""
import json
import math
import os
import re
import datetime
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin_t as srt  # noqa: E402
import s_rejoin_r as srr  # noqa: E402

ANSI = re.compile(r"\x1b\[[0-9;]*m")
H_S, TICK_S, T_A_S = pr.H_S, pr.TICK_S, pr.T_A_MS / 1000.0
RAMP_S = 1.0           # a source stall is read from the first second on (the transfer's own start-up)
STALL_S = 2.0
SHORT_MARGIN_S = 20.0  # VOID-SHORT: the object must outlast onset + dur + this
NP_MIN_LINES = 2       # [DIAG] lines with np_act < np that count as the dead leg's saturation witness at an end
CAP_FRAC = 0.95        # the cap reading's moved-witness fraction (reported only)
CAP_GAIN = 1.05        # the store cap's (1 + q(delta)) at Realtime: cap = CAP_GAIN * sum of the live legs' bdp terms
CAP_ID_TOL = 3         # the identity's tolerance, symbols (rounding and a clamp step)
EST_WITHIN_S = 4.0     # the outage leg's estimate is back (est=Y) within this long of the return
PRE_WINDOW_S = 10.0    # the pre-outage median of the store cap
AXIS_TOL_S = 0.15
TRACE_CAP = 150
HS_FIELDS = ("hs_rtt0", "hs_us", "hs_max_us", "rtt0_lo", "rtt0_hi", "rtt0_cold", "hs_tx")      # the rejoin-handshake candidate's gauges (session rejoin-5; transport/quic.rs rejoin_readout): absent on BASE's token
LEG_FIELDS = ("gen", "deaths", "attempts", "abandoned", "rj_bytes", "swaps", "swap_live", "incomings", "drained", "unread_dropped", "cands", "displaced", "dead_tx", "dead_rx") + HS_FIELDS
OPT_LEG_FIELDS = ("cands", "displaced") + HS_FIELDS      # the rejoin-fix gauges: absent on a seat that does not print them (B has no [RJ] at all; a build before rejoin-fix2 lacks them), read as None, never 0
RJ_SEATS_BASE = ("M", "S")                      # the seats that print `[RJ]`: every [RJ]-based reading (death witness, voids, clauses) treats M like S; only S's scored arms decide a label
# (stage, end) where `swap` also passes by revival (gen 0, deaths 1, the end's return holding): wherever the old generation can outlive the outage, because the dialler starts attempts only while the leg is dead
# (io_owner.rs:1885) and the old connection may recover before an attempt lands. O1v both ends, O2s both ends, the O1s s2c client (the only end O1s asks a swap of; O1s c2s asks none).
O1S_C2S_SERVER_EXTRA_S = H_S      # amendment 1: the O1s c2s server's return bound is H + T_back_bound (the client may need its own H of heartbeat silence before it dials)
O1S_C2S_CLIENT_DEATH_AFTER_S = 2.0      # amendment 1: at O1s c2s the client hears the server's last heartbeat at the server's verdict - TICK, so its own verdict falls in (t_e + 2 s, t_e + 6 s] at D = 8


def rj_seats():
    """The seats whose logs carry `[RJ]`: M and S; in session rejoin-5 also B (main rejoins), whose rows are then read like M's and only reported."""
    return RJ_SEATS_BASE + (("B",) if (pr.HS_SESSION or pr.FO_SESSION or pr.OW_SESSION) else ())


REVIVAL_ENDS = {("o1v", "c"), ("o1v", "s"), ("o2s", "c"), ("o2s", "s"), ("o1s", "c")}
S2C_SERVER_DEATHS_MAX = 1                    # O1s s2c: the server may die once (registration 2, 6.4: on the VM the server's death falls near onset + 10-12 s and the client's near onset + 8 s, so no D keeps the client dying and the server alive; a server that dies must still return in the bound)
SECOND_TICK_S = 2.0                          # the server's report tick: the `phase=` reading's modulus
VOIDS = ("VOID-SHA", "VOID-HARNESS", "VOID-MACHINE-ROW", "VOID-SHORT", "VOID-STALL", "VOID-NO-OUTAGE", "VOID-WITNESS")
LABELS = ("REFUTED", "GUARD-BLIND", "NOT SHOWN", "HOLDS")      # the stage labels this scorer prints; any other name on a REJOINSTAGE line is UNKNOWN to the aggregator, never HOLDS
ARM_GATE_KEYS = ("RWM_HOFF_GATE", "RWM_QUIC_CC")                  # the [GATES] tokens an arm's own env sets (SG: the legacy override): compared against the arm's expectation, left out of the cross-arm comparison
MIN_RFA_SAMPLES = 2                                               # distinct [RFA] samples at the receiver that make the receiver-side repair witness live
MIN_VALID = {"o2": lambda: pr.MIN_VALID_O2, "o2s": lambda: pr.MIN_VALID_O2S, "o1s": lambda: pr.MIN_VALID_O1S, "o1h": lambda: pr.MIN_VALID_O1H, "o1v": lambda: pr.MIN_VALID_O1V}

_NUM = r"([\d.]+)"
RE_T = re.compile(r"t=" + _NUM + r"s")
RE_WIN = re.compile(r"\bwin=(\d+)/(\d+)")
RE_SRC = re.compile(r"\bsrc=" + _NUM + r"sym/s")
RE_CUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
RE_NP = re.compile(r"\bnp=(\d+)\b")
RE_NPA = re.compile(r"\bnp_act=(\d+)\b")
RE_WRTT = re.compile(r"\bwrtt=(\d+)")      # the [DIAG] line's published wire RTT, ms (`PathView::rtt`: what the rejoin latches at the death verdict)
RE_LEG = re.compile(r"\bleg(\d+)=(\S+)")
RE_REFUSED = re.compile(r"\brefused=(\d+)")
RE_RFA = re.compile(r"\b(rep_n|fill_coded|src_n)=(\d+)")
RE_HAND_BIND = re.compile(r"\bhand_bind=([\d.]+)")
RE_FS_OVER = re.compile(r"\bfs_over=(\d+)")
RE_KV = re.compile(r"(RWM_\w+)=(\S+)")
RE_PLEG = re.compile(r"\bp(\d+):infl=\d+/sinfl=\d+/bdp(\d+)\(cap\d+\)")      # a [DIAG] line's per-leg term `p<i>:infl=../sinfl=../bdp<a_i>(cap..)`; `est=Y|n` follows in the leg's own segment
RE_EST = re.compile(r"\best=(\w)")
BBR_RS_ECHO = "burst-robust BBR"
STOCK_ECHO = "quinn congestion controller: BBR"      # transport/quic.rs, QuicCcMode::Bbr (machine_witness.STOCK)
FREE_RETURN_SERVER = ("o1s", "s2c")      # (stage, direction): the server end alone is read with the free return when it dies (witnessed by its own [RJ] death)
FREE_RETURN_CELL = ("o1s", "c2s")      # (stage, direction): the cell whose dead window is one server tick (D - H = 2 s): the [RJ] death witnesses the outage, np_act is read for the return only
LOST_GRID_EPS_S = 0.1      # registration 3, 5.1: a restore this close after an attempt-grid tick leaves the attempt's start (it lags its tick by the owner's wake latency) on either side of the restore
OWNER_HARD = ("complete", "deaths", "lost", "return")
RETURN_CAP_S = 4.5      # registration 3: the coordinator's reading of the owner's "about 3 s" (s534's 3.2 s plus one more handshake loss round): a row's logged return above it refutes `return`      # registration 3 (rejoin-4): the owner's per-run lines; every other clause is reported
WINDOW_PH = (0.05, 0.50)      # rejoin-5: the rows where the two ladders differ most (the restore's phase on the client's attempt grid, s)
E_BAND = (-0.05, 0.15)        # the CAND rows' median e_cand = ret_c - W_cand must lie in it (the wait on CAND's own ladder, plus the handshake's time, s)
SEP_MIN = 0.25                # the ladders must separate: median(W_base - W_cand) over the window rows at least this, else the inputs cannot tell them apart (NOT SHOWN)
MIN_WINDOW = 6                # window rows needed to read HSPRED
HS_RTT0_US = (1000, 333000)   # the witness's range of hs_rtt0: 1 ms (the clamp's floor) up to the 333 ms ceiling; a reading at the ceiling is a clamp bind, never a FAIL (HS_CEIL_US)
HS_CEIL_US = 333000           # the clamp's ceiling (BASE's initial_rtt): rtt0_hi > 0 or hs_rtt0 = this at an end that started something is a bind: NOT SHOWN `CEILING-BIND`, with the bind fraction per end
RE_HS_INFO = re.compile(r"rejoin QUIC handshake\b.*?\bhs_us=(\d+).*?\brtt0_us=(\d+)")
RECOVERED = "path recovered"                     # the engine's own recovery line (scheduler: `path recovered — marking active`), at both ends, by swap or by revival
CARRIED_PROMOTION = (("L1", "client CPU per GB median M/BL=0.9105 (bound 1.12)"), ("L2", "Realtime goodput median M/BL=0.9643 (bound 0.95) over 12 pairs"),
                     ("L3", "every valid M row completed (T's S transfers, R without dnf, outage `complete`)"), ("L4", "valid M rows of stage R below 0.5 x BL's median goodput: 0"))      # session rj3 (registration 2), seat M = the same VM sha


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
    RWM_ tokens (None if none); `hoff` = the gate witnesses (any `gate=on`, max hand_bind, max fs_over); `bbr_rs` / `stock` = the controller echo (burst-robust / quinn's BBR) was printed."""
    diag, rj, raw, rfa, gates, bbr, stock = [], [], [], [], None, False, False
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
        elif STOCK_ECHO in ln:
            stock = True
        if "[DIAG] t=" in ln:
            m = RE_T.search(ln)
            w, c, s, n, na = RE_WIN.search(ln), RE_CUM.search(ln), RE_SRC.search(ln), RE_NP.search(ln), RE_NPA.search(ln)
            if m and w and c and n and na:
                d = {"t": float(m.group(1)), "len": int(w.group(1)), "cap": int(w.group(2)), "src": float(s.group(1)) if s else None,
                     "cum_b": int(c.group(2)), "cum_s": int(c.group(1)), "cum_a": int(c.group(3)), "np": int(n.group(1)), "np_act": int(na.group(1))}
                pl = list(RE_PLEG.finditer(ln))
                if pl:      # the per-leg anchor terms and estimate flags (absent on a line without them: the readings then read UNREAD)
                    d["bdp"], d["est"] = {}, {}
                    for i, lm in enumerate(pl):
                        d["bdp"][int(lm.group(1))] = int(lm.group(2))
                        e = RE_EST.search(ln[lm.end(): pl[i + 1].start() if i + 1 < len(pl) else len(ln)])
                        if e:
                            d["est"][int(lm.group(1))] = e.group(1)
                wr = RE_WRTT.search(ln)
                if wr:
                    d["wrtt"] = int(wr.group(1))
                diag.append(d)
                last_t = float(m.group(1))
        elif "[RJ] t=" in ln:
            m = RE_T.search(ln)
            if not m:
                continue
            legs = {}
            for lm in RE_LEG.finditer(ln):
                kv = dict(x.split(":", 1) for x in lm.group(2).split(",") if ":" in x)
                legs[int(lm.group(1))] = {k: (int(kv[k]) if k in kv else (None if k in OPT_LEG_FIELDS else 0)) for k in LEG_FIELDS}
            rf = RE_REFUSED.search(ln)
            rj.append({"t": float(m.group(1)), "legs": legs, "refused": int(rf.group(1)) if rf else 0})
            raw.append(ln.strip())
    seg = _last_segment(rj)
    if gates is not None and "RWM_HOFF_GATE" not in gates and bbr and not stock:
        # A build whose hand-off gate is the only sender (ADR-0091) prints no token; its controller echo says gate 1
        # (keyed on the echo alone, as machine_witness.py is: [HOFF] is a periodic gauge line).
        gates["RWM_HOFF_GATE"] = "1"
    return {"diag": _last_segment(diag), "rj": seg, "rj_raw": raw[len(rj) - len(seg):], "rfa": _last_segment(rfa), "gates": gates, "hoff": hoff, "bbr_rs": bbr, "stock": stock}


def neigh_problems(b):
    """-> why (str) or "": the rejoin-5 neighbour witness at the restore. Both namespaces must have printed a `[NEIGH]` line and every one must read PERMANENT (netem's 100 % loss drops ARP, so an entry that is not pinned
    could hold blackout-era packets and release them after the restore: the row would not be the QUIC ladder's alone)."""
    n = b["neigh"]
    if not n:
        return "no [NEIGH] line in the stamp file (the neighbour pin's witness did not run)"
    miss = [x for x in ("cli", "srv") if x not in {y["ns"] for y in n}]
    if miss:
        return f"no [NEIGH] line for the {'/'.join(miss)} namespace"
    bad = [f"{y['ns']} {y['state']}" for y in n if y["state"] != "PERMANENT"]
    return f"the neighbour entry was not PERMANENT at the restore: {', '.join(bad)}" if bad else ""


def parse_blk(text):
    """The injector's stamp file -> dict(start, on[], off[], done, abort, terminated, seen[], seen_s[])."""
    e = {"start": None, "on": [], "off": [], "done": False, "abort": None, "seen": [], "seen_s": [], "forced": False, "neigh": []}
    for ln in (text or "").splitlines():
        kv = dict(re.findall(r"(\w+)=(\S+)", ln))
        try:
            if ln.startswith("[BLACKOUT] start"):
                e["start"] = float(kv["wall"])
            elif ln.startswith("[BLACKOUT] on ") or ln.startswith("[BLACKOUT] off "):
                d = {"dir": kv["dir"], "before": float(kv["wall_before"]), "after": float(kv["wall_after"]), "rc": int(kv["rc"])}
                e["forced"] |= "forced" in kv
                e["on" if ln.startswith("[BLACKOUT] on ") else "off"].append(d)
            elif ln.startswith("[NEIGH] "):      # session rejoin-5: the leg's neighbour entry for the peer at the restore, per namespace (blackout_inject.py --neigh-pin)
                e["neigh"].append({"ns": kv["ns"], "state": kv["state"]})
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


RE_LOGT = re.compile(r"(\d{4}-\d\d-\d\dT[\d:.]+)Z\s+(\w+) (\S+): (.*)")      # an engine log line: `<UTC time>Z  LEVEL target: message`


def _log_wall(s):
    """The wall clock (epoch seconds) of an engine log timestamp (UTC, 6 fractional digits)."""
    d, _, f = s.partition(".")
    return datetime.datetime.strptime(d, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp() + (float("0." + f) if f else 0.0)


def client_timeout_wall(cli, after_wall):
    """The wall time of the first `path timed out` line (the engine's own death verdict) in the client log at or after `after_wall`, else None. Store-cap lines are not verdicts."""
    for ln in ANSI.sub("", cli or "").splitlines():
        m = RE_LOGT.match(ln.strip())
        if m and "timed out" in m.group(4) and "store-cap" not in m.group(4):
            w = _log_wall(m.group(1))
            if w >= after_wall:
                return w
    return None


def recovery_wall(text, after_wall):
    """The wall time of the first `path recovered` engine log line at or after `after_wall` (the leg's return as the engine logs it: no sampling lag), else None."""
    for ln in ANSI.sub("", text or "").splitlines():
        m = RE_LOGT.match(ln.strip())
        if m and RECOVERED in m.group(4):
            w = _log_wall(m.group(1))
            if w >= after_wall:
                return w
    return None


SWAPPED = "rejoin: the leg is on a new connection"      # the engine's line when a leg swaps onto a new generation (io_owner swap_generation), at either end


def swap_wall(text, after_wall):
    """The wall time of the first `the leg is on a new connection` line at or after `after_wall`, else None. Session rejoin-7: the dialling end of a one-way outage hears the acceptor throughout, never marks its path
    inactive and so never logs `path recovered`; its return is its swap onto the new generation (the acceptor's DEAD close, then the dial)."""
    for ln in ANSI.sub("", text or "").splitlines():
        m = RE_LOGT.match(ln.strip())
        if m and SWAPPED in m.group(4):
            w = _log_wall(m.group(1))
            if w >= after_wall:
                return w
    return None


def phase_from_stamps(cli, b):
    """Where the restore falls on the client's attempt grid: (the injector's restore wall - the engine's own death-verdict wall) mod T_a, the time from the last attempt start before the restore (rvB/tl.py's
    `phase(te-last_start)`). It reads the engine's log line and the injector's stamp, not the lagging [RJ] print (up to 0.2 s late on the client, a whole 2 s tick on the server). None where either is missing."""
    if not b["on"] or not b["off"]:
        return None
    d = client_timeout_wall(cli, b["on"][0]["before"] - 1.0)
    return None if d is None else round((b["off"][0]["after"] - d) % T_A_S, 3)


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



# ── session rejoin-6 (rel-failover, the stalled-leg term; docs/derivations/reg-rel-failover.md): O2 at Auto, leg 0 c2s dark 27 s, goodput recovery from the client's acked series ──
FO_BOUND_S = 1.0       # the registered clause: recovery <= FO_BOUND_S + one [DIAG] interval (the host test's DARK_BOUND_S, raptorpath/tests/sim_rejoin.rs)
FO_LEG1_SYM = 20e6 / 8 / 1250      # leg 1 (c3, 20 Mbit/s) in symbols per second, 1 250 B per symbol on the wire: the surviving leg's rate, the ceiling of the reachable rate
RE_STALL = re.compile(r"\[ETA\] site=sender [^\n]*?\bstall=" + _NUM + r" stall_mean_us=" + _NUM)


def fo_series(parsed_c, off_c, start):
    """[(t rel, cumulative acked symbols)] of the data sender's [DIAG] lines (the third field of `cum=<source>/<coded>/<acked>`; source > 1 skips the warm-up object), cut where the count falls (the engine's exit)."""
    s = [(d["t"] + off_c - start, d["cum_a"]) for d in parsed_c["diag"] if d.get("cum_s", 0) > 1]
    for k in range(1, len(s)):
        if s[k][1] < s[k - 1][1]:
            return s[:k]
    return s


def fo_recovery(series, t_b, from_s, ceiling):
    """-> (recovery s from `from_s` or inf, threshold sym/s, pre-outage rate sym/s, interval s): the first [DIAG] instant t >= from_s from which every interval in [t, t + 3 s] carries an acked rate of at least half of
    min(pre-outage rate, ceiling) (the pre-outage rate: mean over the 5 s before t_b); the sim's recovery_s (raptorpath/tests/sim_rejoin.rs). inf if it never recovers; pre rate None if the series has < 2 points before t_b."""
    pre = [x for x in series if t_b - 5.0 <= x[0] < t_b]
    iv = [(a[0], b[0], (b[1] - a[1]) / (b[0] - a[0])) for a, b in zip(series, series[1:]) if b[0] > a[0]]
    spacing = statistics.median([b - a for a, b, _ in iv]) if iv else 0.0
    if len(pre) < 2 or pre[-1][0] <= pre[0][0]:
        return None, None, None, spacing
    pre_rate = (pre[-1][1] - pre[0][1]) / (pre[-1][0] - pre[0][0])
    thr = 0.5 * min(pre_rate, ceiling)
    for i, (t0, t1, _) in enumerate(iv):
        if t1 <= from_s:
            continue
        start = max(t0, from_s)
        ahead = [x for x in iv[i:] if x[0] < start + 3.0]
        if ahead and ahead[-1][1] >= start + 2.5 and all(q >= thr for _, _, q in ahead):
            return start - from_s, thr, pre_rate, spacing
    return float("inf"), thr, pre_rate, spacing


def fo_row(row, parsed_c, cli, off_c, start, onset, restore, seat):
    """One rejoin-6 O2 row. Readings on every row (B reported): the recovery time, its threshold, the pre-outage rate, the client's [DIAG] spacing, the `[ETA]` stall gauge (share, mean us). Clauses on the scored seat
    (M = CAND): `recovery` (<= FO_BOUND_S + one interval; UNKNOWN when the series cannot be read) and `stall` (the stalled-leg term bound on the row: share > 0; UNKNOWN when the token never printed or reads 0, a row where
    the mechanism did not execute)."""
    series = fo_series(parsed_c, off_c, start)
    rec, thr, pre, sp = fo_recovery(series, onset, onset, FO_LEG1_SYM)
    last = None
    for ln in ANSI.sub("", cli or "").splitlines():
        m = RE_STALL.search(ln)
        if m:
            last = (float(m.group(1)), float(m.group(2)))
    row["fo"] = {"recovery": None if rec is None else (None if rec == float("inf") else round(rec, 2)), "never": rec == float("inf"), "thr": None if thr is None else round(thr, 1),
                 "pre": None if pre is None else round(pre, 1), "interval": round(sp, 3), "stall": None if last is None else last[0], "stall_mean_us": None if last is None else last[1]}
    row["rep_vals"] = {"fo": row["fo"]}
    if seat == "M":
        if rec is None:
            row["clauses"]["recovery"] = {"ok": None, "detail": f"no pre-outage rate (fewer than 2 acked-series points in the 5 s before the onset {onset:.1f} s)"}
        else:
            bound = FO_BOUND_S + sp
            row["clauses"]["recovery"] = {"ok": rec <= bound, "detail": f"recovery {'never' if rec == float('inf') else f'{rec:.2f} s'} after the onset {onset:.1f} s (threshold {thr:.0f} sym/s, pre-outage {pre:.0f} sym/s), bound {FO_BOUND_S:.1f} s + interval {sp:.2f} s = {bound:.2f} s"}
        row["clauses"]["stall"] = {"ok": (True if (last is not None and last[0] > 0) else None), "detail": "[ETA] stall=" + ("never printed" if last is None else f"{last[0]} stall_mean_us={last[1]:.0f}")}
        row["fails"] = [k for k, c in row["clauses"].items() if c["ok"] is False]
        row["unknown"] = [k for k, c in row["clauses"].items() if c["ok"] is None]
        row["verdict"] = "REFUTED" if row["fails"] else ("UNKNOWN" if row["unknown"] else "PASS")
    return row


# ── session rejoin-7 (rel-oneway-gap; docs/derivations/reg-rel-oneway-gap.md section 3): O1s and O1h, c2s 8 s, the acceptor's DEAD close; recovery from the client's acked series ──
OW_INF = float("inf")


def ow_end(parsed, leg):
    """The last [RJ] line of one end on `leg` -> {found, deaths, gen, swaps, dead_tx, dead_rx}; a build or an end without the fields (or without any [RJ] line) reads 0."""
    last = parsed["rj"][-1]["legs"].get(leg) if parsed["rj"] else None
    g = lambda k: int((last or {}).get(k) or 0)  # noqa: E731
    return {"found": last is not None, "deaths": g("deaths"), "gen": g("gen"), "swaps": g("swaps"), "dead_tx": g("dead_tx"), "dead_rx": g("dead_rx")}


OW_COST_BOUND_S = 1.5      # reg-rel-oneway-gap section 5: the light-load cost, the median of (C - B) logged returns over the O1s pairs (the owner was told 0.06-1.06 s)
OW_COST_MIN_PAIRS = 6      # fewer paired reps with both returns read: the cost clause reads UNKNOWN
OW_COST_STAGES = ("o1s",)      # the light-load stage; o1h's pairs are reported, not bounded
# No count cap on lost-close rows (dropped before the freeze, rehearsals rj7r1 / rj7r2: one of two real rows lost its one-packet close and the dialler still swapped within about 1.6 s through the acceptor's stateless
# Reset): a lost-close row is judged by the owner's per-row lines like any other, and the stage median logged return (all rows) carries the bound. The class counts and returns are reported (OWSUM, OWCLASS).


def ow_pre4s(parsed_c, off_c, start, restore):
    """The client's coded symbols sent (the second field of `cum=<source>/<coded>/<acked>`, about one c>s datagram each) in the 4 s before the restore, from its [DIAG] series; None without a line at or before each end of the window."""
    ser = [(d["t"] + off_c - start, d["cum_b"]) for d in parsed_c["diag"] if d.get("cum_s", 0) > 1 and d.get("cum_b") is not None]
    at = lambda t: next((v for tt, v in reversed(ser) if tt <= t + 1e-9), None)  # noqa: E731
    lo, hi = at(restore - 4.0), at(restore)
    return None if (lo is None or hi is None) else hi - lo


def ow_row(row, parsed_c, parsed_s, cli, off_c, start, onset, restore, seat, leg, bound_s, owner=None):
    """One rejoin-7 O1s / O1h row (replaces the rejoin-3 O1s clauses). `owner(put)` writes the owner's rejoin lines (complete, deaths, lost, return: registration 3, s_rejoin._owner_lines) into the row's clauses on M (scratch on B,
    whose readings it still sets). The scored metric is the LOGGED return (row["ret"]). Readings on every row: the goodput recovery from the restore on the client's acked series (fo_recovery, REPORTED only), the interval,
    both ends' last [RJ] (deaths, DEAD closes sent / read), the pre-restore c>s symbol count, the class and the route. Clause on M: `dead_close` (server dead_tx >= 1 and client dead_rx >= 1; UNKNOWN on `no-death`,
    `lost-close` (the QUIC close is one packet and is not resent) and `unread` (the client printed no [RJ] line)). Classes: base (B), unread, no-death, lost-close, ok. The route (client gen >= 1 and swaps >= 1) is reported."""
    series = fo_series(parsed_c, off_c, start)
    rec, thr, pre, sp = fo_recovery(series, onset, restore, OW_INF)
    c, sv = ow_end(parsed_c, leg), ow_end(parsed_s, leg)
    if seat == "B":
        cls = "base"
    elif not c["found"]:
        cls = "unread"
    elif sv["dead_tx"] == 0:
        cls = "no-death"
    elif c["dead_rx"] == 0:
        cls = "lost-close"
    else:
        cls = "ok"
    ow = {"recovery": None if (rec is None or rec == OW_INF) else round(rec, 2), "never": rec == OW_INF, "thr": None if thr is None else round(thr, 1), "pre": None if pre is None else round(pre, 1),
          "interval": round(sp, 3), "bound": round(bound_s, 3), "dead_tx": sv["dead_tx"], "dead_rx": c["dead_rx"], "dead_tx_c": c["dead_tx"], "dead_rx_s": sv["dead_rx"], "deaths_c": c["deaths"], "deaths_s": sv["deaths"],
          "gen_c": c["gen"], "swaps_c": c["swaps"], "route": "client-swap" if (c["gen"] >= 1 and c["swaps"] >= 1) else "none", "class": cls, "pre4s": ow_pre4s(parsed_c, off_c, start, restore)}
    ow["path_loss"] = None
    row["ow"] = ow
    row["rep_vals"]["ow"] = ow
    if owner is not None:
        sink = row["clauses"] if seat == "M" else {}

        def put(name, ok, detail):
            sink[name] = {"ok": None if ok is None else bool(ok), "detail": detail}
        owner(put)
    if seat == "M":
        cl = row["clauses"]
        if cls == "unread":
            cl["dead_close"] = {"ok": None, "detail": "the client printed no [RJ] line: the DEAD close is unread"}
        elif cls == "no-death":
            cl["dead_close"] = {"ok": None, "detail": f"the server sent no DEAD close (dead_tx 0; client dead_rx {c['dead_rx']}): the mechanism did not execute"}
        elif cls == "lost-close":
            cl["dead_close"] = {"ok": None, "detail": f"lost-close: server dead_tx {sv['dead_tx']}, client dead_rx 0 (judged by the owner's per-run lines; no count cap, reported by class)"}
        else:
            cl["dead_close"] = {"ok": True, "detail": f"server dead_tx {sv['dead_tx']}, client dead_rx {c['dead_rx']}"}
        row["fails"] = [k for k, x in cl.items() if x["ok"] is False]
        row["unknown"] = [k for k, x in cl.items() if x["ok"] is None]
        row["verdict"] = "REFUTED" if row["fails"] else ("UNKNOWN" if row["unknown"] else "PASS")
    return row


# ── one row ──
def named_ends(direction):
    return {"c2s": ("s",), "s2c": ("c",), "both": ("c", "s")}[direction]


def _end_view(parsed, off, start, leg, onset, restore, free=False):
    """One end's series on the rel axis and the leg's episode. DEATH = the end's `[RJ]` deaths on the leg above their pre-onset value. RETURN (`backed`, the [DIAG] line) = that end's [DIAG] `np_act`
    back to its pre-outage value (the mode over PRE_WINDOW_S before the onset) at or after the restore, after it had dropped below it (the quantity the sim reads as [LIVE] active; np_act also reads
    saturation, so it is scoped to this end's own series and the window after the onset). SWAP (`swap`, the [RJ] line) = gen / swaps above their pre-onset value after the death: reported, and a clause
    only where the cell gives the end its own dial or an incoming (plan_rejoin.swap_ends). `free` (O1s c2s, one server tick of dead window): the return is the first [DIAG] at or after the restore that reads np_act at the
    pre-outage value, whether or not a lower line was printed."""
    diag = [dict(d, rel=d["t"] + off - start) for d in parsed["diag"]] if off is not None else []
    rj = [dict(r, rel=r["t"] + off - start) for r in parsed["rj"]] if off is not None else []
    v = {"diag": diag, "rj": rj, "gap": _spacing(parsed["diag"]) or _spacing(parsed["rj"])}
    pre = _before(rj, onset)
    base = pre["legs"].get(leg, dict.fromkeys(LEG_FIELDS, 0)) if pre else dict.fromkeys(LEG_FIELDS, 0)
    v["base"] = base
    died = swap = None
    for r in rj:
        lg = r["legs"].get(leg)
        if lg is None or r["rel"] < onset - AXIS_TOL_S:
            continue
        if died is None and lg["deaths"] > base["deaths"]:
            died = r
        if died is not None and swap is None and r["rel"] >= died["rel"] and (lg["gen"] > base["gen"] or lg["swaps"] > base["swaps"]):
            swap = r
    v["died"], v["swap"] = died, swap
    v["np_drop"] = [d for d in diag if d["rel"] >= onset - AXIS_TOL_S and d["np_act"] < d["np"]]
    pre_act = [d["np_act"] for d in diag if onset - PRE_WINDOW_S <= d["rel"] < onset]
    base_act = max(statistics.multimode(pre_act)) if pre_act else None
    v["base_act"] = base_act
    drops = [d for d in diag if base_act is not None and d["rel"] >= onset - AXIS_TOL_S and d["np_act"] < base_act]
    v["act_drops"] = len(drops)
    back = None
    if free and base_act is not None:      # from the later of the restore and the end's own death verdict (an end that died AFTER the restore is read from its death, never from a [DIAG] line before it)
        from_t = max(restore, died["rel"]) if died is not None else restore
        back = next((d for d in diag if d["rel"] >= from_t and d["np_act"] >= base_act), None)
    elif drops:
        back = next((d for d in diag if d["rel"] >= max(restore, drops[0]["rel"]) and d["rel"] > drops[0]["rel"] and d["np_act"] >= base_act), None)
    v["backed"] = back
    v["np_back"] = back["rel"] if back else None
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


def _cap_readings(cend, onset, leg):
    """The client's store-cap readings of an O2 S row, REPORTED only (Amendment 2): never a clause, never a verdict input, never UNKNOWN-blocking.
    -> dict(ratio, min_ratio, why, struct{live, dead, post: [ok, checked]}, est{yes, delay} | None). Everything is None / empty where the lines cannot say (UNREAD)."""
    diag = cend["diag"]
    cd, cb = cend["died"], cend["backed"]
    out = {"ratio": None, "min_ratio": None, "why": "no pre-outage cap or no client return to read the cap against", "struct": {}, "est": None}
    pre = [d["cap"] for d in diag if onset - PRE_WINDOW_S <= d["rel"] < onset]
    if pre and cb is not None:
        med = statistics.median(pre)
        post = [d for d in diag if cb["rel"] <= d["rel"] <= cb["rel"] + 2 * TICK_S]
        best = max([d["cap"] for d in post], default=0)
        during = [d["cap"] for d in diag if onset <= d["rel"] <= cb["rel"]]
        low = min(during) if during else None
        out["ratio"] = round(best / med, 3) if (med and post) else None
        out["min_ratio"] = round(low / med, 3) if (low is not None and med) else None
        if not (post and med > 0):
            out["why"] = "pre-outage median 0" if not med else "no cap line within 2 ticks of the client's return"
        else:
            out["why"] = (f"cap {best} vs pre-outage median {med:g}: {best / med:.2f} within {2 * TICK_S:.0f} s of the return; minimum {low} ({low / med:.2f}) from the onset to the return"
                          + (f" (the cap never fell below {CAP_FRAC} x the median: a pinned cap)" if low is not None and low >= CAP_FRAC * med else ""))
    # the structural identity per [DIAG] line: cap = CAP_GAIN * sum(bdp of the live legs) +- CAP_ID_TOL. The store counts a leg as live until the death verdict (np_act already drops at the onset, the cap
    # does not follow it), so: `live` = every leg before the client's death verdict, `dead` = every leg but the outage leg from the verdict to the return, `post` = every leg from the return on
    ph = {"live": [0, 0], "dead": [0, 0], "post": [0, 0]}
    for d in diag:
        if "bdp" not in d or len(d["bdp"]) < d["np"]:
            continue
        k = "post" if (cb is not None and d["rel"] >= cb["rel"]) else ("dead" if (cd is not None and d["rel"] >= cd["rel"]) else "live")
        legs = [i for i in d["bdp"] if not (k == "dead" and i == leg)]
        ph[k][1] += 1
        ph[k][0] += abs(d["cap"] - CAP_GAIN * sum(d["bdp"][i] for i in legs)) <= CAP_ID_TOL
    out["struct"] = ph
    # the outage leg's estimate back (est=Y) within EST_WITHIN_S of the client's return
    if cb is not None:
        seen = [d for d in diag if d["rel"] >= cb["rel"] and leg in d.get("est", {})]
        if seen:
            y = next((d for d in seen if d["est"][leg] == "Y"), None)
            out["est"] = {"yes": bool(y is not None and y["rel"] - cb["rel"] <= EST_WITHIN_S), "delay": round(y["rel"] - cb["rel"], 2) if y is not None else None}
    return out


def analyse(stage, arm, seed, rep, rc, drv, cli, srv, blk, sha=None, want_sha=None, neigh=None):
    """-> (row dict, [trace lines]). Never raises on a defective log: a log that cannot be read is a void with its reason. `neigh`: read the rejoin-5 neighbour witness (default: on in session rejoin-5; the replay of
    rows stored before the pin existed passes False)."""
    seat = pr.arm_seat(arm)
    leg, direction, onset_p, dur_p, rho, rtt = pr.spec_of(stage, arm, rep)
    row = {"session": pr.SESSION_NAME, "stage": stage, "arm": arm, "seat": seat, "seed": str(seed), "rep": str(rep), "cell": pr.STAGE_CELL[stage], "rho": rho, "dir": direction, "leg": leg,
           "onset_p": onset_p, "dur_p": dur_p, "rc": rc, "bin_sha": (sha or "")[:16], "status": "VALID", "void_why": "", "scored": pr.arm_scored(stage, arm),
           "verdict": "REPORT", "fails": [], "unknown": [], "clauses": {}, "rep_vals": {}}
    parsed_c, parsed_s = parse_log(cli), parse_log(srv)
    # the gate's readings on EVERY row, a void included (a STOP counts on any row run, as the stack's): hand_bind is printed on every row, fs_over > 0 is a stop on every row of every outage stage (SR99 too)
    row["gate_w"] = {"fs_over": max(parsed_c["hoff"]["fs_over"], parsed_s["hoff"]["fs_over"]), "hand_bind": max(parsed_c["hoff"]["hand_bind"], parsed_s["hoff"]["hand_bind"])}
    b = parse_blk(blk)
    completed, dnf, secs = complete_of(drv, cli, rc)
    row["completed"], row["dnf"] = bool(completed), bool(dnf)
    row["rj_lines"] = {"c": len(parsed_c["rj"]), "s": len(parsed_s["rj"])}
    row["tsend"] = "tsend=x" in ANSI.sub("", (cli or "") + chr(10) + (srv or ""))      # the T-send gauge token on any line of either log (the S seat prints it on the client's [SPAN] lines; M and B never)
    trace = _trace(parsed_c, "c", arm, seed, rep) + _trace(parsed_s, "s", arm, seed, rep) if seat in rj_seats() else []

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
    # the machine witness (ADR-0086): both ends echo the declared machine, read here from the row's own logs: [GATES] RWM_HOFF_GATE and the controller echo. Every arm runs the shipped default (gate 1, bbr_rs) except SG,
    # the legacy override (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0: gate 0, stock BBR): a leaked shell env or a drifted default is a void naming the end. A missing [GATES] line is VOID-WITNESS (nothing to read).
    want_gate, want_cc = (pr.GATE_ARM, pr.CC_ARM) if pr.arm_gate(arm) else (pr.GATE_DEFAULT, pr.CC_DEFAULT)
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
    # the gate witness at the sending end (the client sends the data): on every arm that runs the gate (all but SG) the [HOFF] lines must exist and read gate=on, else the fs_over / hand_bind stop would hide behind a
    # missing line (registration section 6: unreadable voids the row)
    if not pr.arm_gate(arm) and (not parsed_c["hoff"]["lines"] or not parsed_c["hoff"]["gate_on"]):
        return void("VOID-WITNESS", f"no [HOFF] gate=on line at the sending (client) end on {arm}: the gate witnesses (hand_bind, fs_over) are unreadable")
    row["gates"] = {e: {k: v for k, v in pl["gates"].items() if k not in ARM_GATE_KEYS} for e, pl in (("c", parsed_c), ("s", parsed_s))}
    off_c, off_s = offset(b["seen"]), offset(b["seen_s"])
    if off_c is None:
        return void("VOID-HARNESS", f"too few [DIAG] stamps to map the client's axis ({len(b['seen'])})")
    start = b["start"]
    # a session the engine ended before the death verdict window (the client's log stops before onset + H + 2 ticks, no completed summary) has no server axis to read: its verdict is the session's, below
    horizon_p = onset_p + H_S + 2 * TICK_S + AXIS_TOL_S
    early = (not complete_of(drv, cli, rc)[0]) and parsed_c["diag"][-1]["t"] + off_c - start < horizon_p
    if off_s is None and not early:
        return void("VOID-HARNESS", f"too few [DIAG] stamps to map an end's axis (client {len(b['seen'])}, server {len(b['seen_s'])})")
    ends_n = named_ends(direction)
    mid = lambda d: (d["before"] + d["after"]) / 2 - start  # noqa: E731
    calls_want = 2 if direction == "both" else 1
    t_on = statistics.mean(mid(d) for d in b["on"]) if b["on"] else None
    t_off = statistics.mean(mid(d) for d in b["off"]) if b["off"] else None
    c_last = parsed_c["diag"][-1]["t"] + off_c - start
    row_end = secs if (secs is not None and not dnf) else c_last
    row["row_end"] = round(row_end, 2)
    if stage == "o1v" and seat == "B":
        # the BASE (no rejoin) session at N = 1 is EXPECTED to die about 20-30 s after the outage starts (the peer's idle timeout): a reading, printed per row, never a clause, a void or a verdict input
        # kind: completed | died (the session ended on its own: rc != 0 or no summary) | timeout (driver rc 124: the row hung to the row timeout). t = the client's last [DIAG] on the transfer axis (the end of the session as the
        # client's log saw it; the engine's `peer lost` line is not read), after_onset = t - the planned onset.
        kind = "completed" if completed else ("timeout" if rc == 124 else "died")
        row["base_death"] = {"kind": kind, "died": not completed, "t": None if completed else round(row_end, 2), "after_onset": None if completed else round(row_end - onset_p, 2), "rc": rc, "dnf": bool(dnf), "in_blackout": bool(b["forced"] and not completed)}
    row["t_on"], row["t_off"] = (round(t_on, 2) if t_on is not None else None), (round(t_off, 2) if t_off is not None else None)
    onset, restore = onset_p, onset_p + dur_p       # the planned times; the measured ones are reported (the injector's own clock)
    if t_on is not None and t_off is not None:
        onset, restore = t_on, t_off
    if completed and row_end < onset_p + dur_p + SHORT_MARGIN_S:
        return void("VOID-SHORT", f"the transfer ended at {row_end:.1f} s, before onset + dur + {SHORT_MARGIN_S:.0f} s = {onset_p + dur_p + SHORT_MARGIN_S:.0f} s")
    free = (stage, direction) == FREE_RETURN_CELL
    free_s = free or (stage, direction) == FREE_RETURN_SERVER      # the O1s s2c server: its own [RJ] death witnesses its outage, its return is read on the server's 2 s cadence (the cell-wide `free` flag stays off: the client is read normally)
    cv = _end_view(parsed_c, off_c, start, leg, onset, restore, free)
    sv = _end_view(parsed_s, off_s, start, leg, onset, restore, free_s)
    ends = {"c": cv, "s": sv}
    st = stalled(cv["diag"], onset)
    if st is not None:
        return void("VOID-STALL", f"source stall src=0 from {st:.1f} s (before the {onset:.1f} s onset)")
    if early:
        # The engine ended the session before the death verdict window with a harness-valid injector (stamped start, no injector ABORT, a mapped client axis): that is the engine's doing, not a missing outage.
        # S: REFUTED through `complete` (the registration's died-session rule, here before the onset or before onset + H); M and B: reported, never a void or a verdict.
        row["early_end"] = True
        if seat in rj_seats():
            row["clauses"]["complete"] = {"ok": False, "detail": f"the engine ended the session at {row_end:.1f} s (rc {rc}, dnf={dnf}, no completed summary), before the death verdict window onset + H + 2 ticks = "
                                          f"{onset + H_S + 2 * TICK_S:.1f} s: the outage's effect was never read"}
            row["fails"] = ["complete"]
            row["verdict"] = "REFUTED" if row["scored"] else "REPORT"
        return row, trace
    # VOID-NO-OUTAGE
    if len(b["on"]) != calls_want or len(b["off"]) != calls_want or any(d["rc"] != 0 for d in b["on"] + b["off"]):
        return void("VOID-NO-OUTAGE", f"blackout stamps: on {len(b['on'])} off {len(b['off'])} of {calls_want}, rcs {[d['rc'] for d in b['on'] + b['off']]}")
    if b["forced"] and completed:
        return void("VOID-NO-OUTAGE", "the restore was forced by a TERM on a row that completed: the transfer ended inside the blackout")
    if (pr.HS_SESSION if neigh is None else neigh):
        why_n = neigh_problems(b)
        if why_n:
            return void("VOID-WITNESS", why_n)
    if pr.FO_SESSION and stage == "o2":      # rejoin-6: the stalled-leg term's own reading, not the rejoin clauses (those are rejoin-3's)
        return fo_row(row, parsed_c, cli, off_c, start, onset, restore, seat), trace
    if pr.OW_SESSION and stage in pr.O1_STAGES:      # rejoin-7: the DEAD close's own reading, not rejoin-3's O1s clauses (those assume the client does not die early and the server returns by revival)
        if seat == "B" and any(ow_end(p_, leg)[k] for p_ in (parsed_c, parsed_s) for k in ("dead_tx", "dead_rx")):
            return void("VOID-WITNESS", "B printed a DEAD close (dead_tx / dead_rx > 0 in an [RJ] line): it is not main's build")
        row["died_in_blackout"] = bool(b["forced"] and not completed)

        def owner(put):      # the owner's rejoin lines, per row, as rejoin-4 / 5 read them
            _complete_clause(put, row, completed, dnf, rc, drv, cli, row_end)
            _owner_lines(row, put, ends, cli, srv, b, leg, start, seed)
        res_ow = ow_row(row, parsed_c, parsed_s, cli, off_c, start, onset, restore, seat, leg, (pr.T_A_MS + 2 * rtt + 500) / 1000.0, owner)
        tl_ = [float(m.group(1)) for m in re.finditer(r"\[TRUTH\] leg=%s\b[^\n]*?\bloss=([\d.]+)" % re.escape(str(leg)), ANSI.sub("", (drv if isinstance(drv, str) else "\n".join(drv or [])) + "\n" + (cli or "")))]
        if res_ow.get("ow") is not None:
            res_ow["ow"]["path_loss"] = tl_[-1] if tl_ else None      # the row's own [TRUTH] datagram loss on the leg (the driver output): the lost-close rate is read against it
        return res_ow, trace
    row["died_in_blackout"] = bool(b["forced"] and not completed)
    horizon = onset + H_S + 2 * TICK_S
    row["np_end"] = {}
    for e in ends_n:
        if seat in rj_seats():
            d = ends[e]["died"]
            if d is None or d["rel"] > horizon + AXIS_TOL_S:
                return void("VOID-NO-OUTAGE", f"no [RJ] death on leg {leg} at the {e} end within onset + H + 2 ticks = {horizon:.1f} s" + (f" (first at {d['rel']:.1f} s)" if d else ""))
        if free:      # O1s c2s: the S rows' [RJ] death (checked above) is the outage's witness; the B rows have no [RJ] and are reported `unwitnessed` below
            continue
        other = "c" if e == "s" else "s"
        if len(ends[e]["np_drop"]) >= NP_MIN_LINES:
            row["np_end"][e] = e
        elif len(ends[other]["np_drop"]) >= NP_MIN_LINES:
            row["np_end"][e] = other
        else:
            return void("VOID-NO-OUTAGE", f"np_act < np on fewer than {NP_MIN_LINES} [DIAG] lines at either end (the {e} end: {len(ends[e]['np_drop'])})")
    # ── VALID: readings (every arm), then the clauses (S) ──
    row["unwitnessed"] = bool(free and seat == "B")      # O1s c2s B: nothing witnesses the outage on the row (no [RJ], at most one np line): reported as such, not void
    if row["unwitnessed"]:
        cv["backed"] = sv["backed"] = None
        cv["np_back"] = sv["np_back"] = None
    rv = row["rep_vals"]
    for e in "cs":
        v = ends[e]
        rv[e] = {"died": round(v["died"]["rel"], 2) if v["died"] else None, "back": round(v["backed"]["rel"], 2) if v["backed"] else None,
                 "np_drop_lines": len(v["np_drop"]), "np_back": round(v["np_back"], 2) if v["np_back"] else None, "gap": round(v["gap"], 2),
                 "act_drops": v["act_drops"], "base_act": v["base_act"],
                 "swap": round(v["swap"]["rel"], 2) if v["swap"] else None,
                 "back_lag": round(v["backed"]["rel"] - restore, 2) if v["backed"] else None,
                 "dwell": round(v["backed"]["rel"] - v["died"]["rel"], 2) if (v["backed"] and v["died"]) else None}
        upto = [r for r in v["rj"] if v["backed"] is None or r["rel"] <= v["backed"]["rel"] + v["gap"]] or v["rj"]
        rv[e]["rj_bytes"] = upto[-1]["legs"].get(leg, {}).get("rj_bytes") if upto else None
        rv[e]["gen"] = upto[-1]["legs"].get(leg, {}).get("gen") if upto else None
        rv[e]["swaps"] = upto[-1]["legs"].get(leg, {}).get("swaps") if upto else None
        cs = [r["legs"][leg].get("cands") for r in v["rj"] if leg in r["legs"] and r["legs"][leg].get("cands") is not None]
        ds = [r["legs"][leg].get("displaced") for r in v["rj"] if leg in r["legs"] and r["legs"][leg].get("displaced") is not None]
        rv[e]["cands"], rv[e]["displaced"] = (max(cs) if cs else None), (ds[-1] if ds else None)      # the most candidates held at once / the candidates given up: None where the build prints neither
    cdied = ends["c"]["died"]
    row["phase"] = phase_from_stamps(cli, b)      # where the restore falls on the client's attempt grid: the injector's restore stamp minus the engine's own death-verdict line, modulo T_a (not the lagging [RJ] print)
    # the rejoin fix's race witness: the first [RJ] line (either end, leg 0) that shows two candidates at once counts ONLY if it comes at or after the restore (a second candidate during the blackout is the blackout's own incomings)
    c2 = [x for x in (next((r["rel"] for r in ends[e]["rj"] if (r["legs"].get(leg, {}).get("cands") or 0) >= 2), None) for e in "cs") if x is not None]
    row["cands2_at"] = round(min(c2), 2) if c2 else None
    row["cands2_post"] = bool(c2) and min(c2) >= restore
    # the store-cap fix's reading (N = 1: the client's last live path dies): the client's [DIAG] cap on the last line before and the first line after its death verdict (S / M: the [RJ] verdict; B: the first np_act < np line)
    if stage == "o1v" or (stage, direction) == ("o1s", "s2c"):
        mk = ends["c"]["died"]["rel"] if ends["c"]["died"] else (ends["c"]["np_drop"][0]["rel"] if ends["c"]["np_drop"] else None)
        if mk is not None:
            bef = [d for d in ends["c"]["diag"] if d["rel"] < mk]
            aft = [d for d in ends["c"]["diag"] if d["rel"] >= mk]
            rv["capfix"] = {"at": round(mk, 2), "cap_before": bef[-1]["cap"] if bef else None, "cap_after": aft[0]["cap"] if aft else None}
    # the gate witnesses (REPORT only; the stack's gate rows read the same fields) on EVERY row: the gate is the flipped default, so [HOFF] gate=on, hand_bind, fs_over (a STOP on the stack) and the bbr_rs echo are read
    # on each arm; the legacy gate-off arm SG reads gate_on False and no [HOFF] lines
    hs = [parsed_c["hoff"], parsed_s["hoff"]]
    rv["gate"] = {"gate_on": any(h["gate_on"] for h in hs), "hand_bind": max(h["hand_bind"] for h in hs), "fs_over": max(h["fs_over"] for h in hs), "hoff_lines": sum(h["lines"] for h in hs),
                  "bbr_rs_echo": parsed_c["bbr_rs"] or parsed_s["bbr_rs"], "gates_tok": [parsed_c["gates"].get("RWM_HOFF_GATE"), parsed_s["gates"].get("RWM_HOFF_GATE")]}
    if seat not in rj_seats():
        return row, trace
    cl = row["clauses"]
    ret_end = {}      # per asked end: True where its `return` reading holds (the O1v revival reads it)
    bound = (pr.T_A_MS + 2 * rtt + 500) / 1000.0
    row["back_bound"] = round(bound, 3)

    def put(name, ok, detail):
        """ok True / False; None = the clause's witness was not live (the row cannot say): UNKNOWN, never a pass, and it makes a stage GUARD-BLIND when too few rows read it live."""
        cl[name] = {"ok": None if ok is None else bool(ok), "detail": detail}

    asked = [e for e in "cs" if ends[e]["died"] is not None]
    if stage in ("o2", "o1s", "o1v", "o2s"):
        # the return is the end's own np_act back to its pre-outage value: an end whose np_act never read the drop (fewer than NP_MIN_LINES lines below it) cannot say (UNKNOWN). At o2s it is read only for the
        # server's revival (no `return` clause is put there)
        why, ok, blind, okd = [], True, [], []
        for e in asked:
            v = ends[e]
            lim = bound + v["gap"]
            if free or (e == "s" and free_s):      # the one-tick dead window: no np_act line count is asked (the [RJ] death is the witness); the pre-outage value must be known
                if v["base_act"] is None:
                    blind.append(f"{e}: no pre-outage [DIAG] line to read np_act's pre-outage value from: the return cannot be read")
                    continue
            elif v["act_drops"] < NP_MIN_LINES:
                blind.append(f"{e}: np_act read below its pre-outage value {v['base_act']} on {v['act_drops']} line(s), fewer than {NP_MIN_LINES}: the return cannot be read")
                continue
            if v["backed"] is None:
                ok = False
                why.append(f"{e}: np_act never back to {v['base_act']} (died {v['died']['rel']:.1f} s)")
                continue
            ref, ref_name, b_e = restore, "the restore", bound
            if free and e == "s":      # O1s c2s server (amendment 1): back within H + T_back_bound of the restore, by revival or by a client swap: one bound, no branch on the route
                b_e = O1S_C2S_SERVER_EXTRA_S + bound
            elif v["died"] is not None and v["died"]["rel"] > restore:      # an end that died after the restore (the O1s c2s client): read from its own death verdict
                ref, ref_name = v["died"]["rel"], "its own death verdict"
            lim = b_e + v["gap"]
            lag = v["backed"]["rel"] - ref
            if lag > lim:
                ok = False
                why.append(f"{e}: np_act back {lag:.2f} s after {ref_name}, bound {b_e:.2f} + sampling {v['gap']:.2f}")
            else:
                ret_end[e] = True
                okd.append(f"{e} {lag:.2f} s after {ref_name} (bound {b_e:.2f} + {v['gap']:.2f})")
        if stage != "o2s":
            put("return", False if not ok else (None if blind else True), "; ".join(why) or "; ".join(blind) or f"asked {''.join(asked)}, np_act back: " + ", ".join(okd))
    if stage == "o2":
        cd = ends["c"]["died"]
        if cd is None:
            put("repair", False, "no client death verdict: the window cannot be read")
        else:
            lo, hi = cd["rel"] + 2.0, restore - 2.0
            win = [d for d in ends["c"]["diag"] if lo <= d["rel"] <= hi]
            ok = len(win) >= 2 and win[-1]["cum_b"] > win[0]["cum_b"]
            put("repair", ok, f"coded symbols {win[0]['cum_b'] if win else '-'} -> {win[-1]['cum_b'] if win else '-'} over {lo:.1f}..{hi:.1f} s ({len(win)} lines)")
            # the receiver-side witness (measurement-discipline rule 6): the sender's coded symbols say repair was EMITTED; the receiving end's [RFA] rep_n (repair symbols that arrived) must rise over the
            # same window, else the clause measured wire load only. fill_coded (seqs rebuilt from coded repair) is read beside it, reported. Fewer than MIN_RFA_SAMPLES [RFA] samples: not live (UNKNOWN).
            rx = "s" if direction == "c2s" else "c"
            offx = off_s if rx == "s" else off_c
            smp = [dict(r, rel=r["t"] + offx - start) for r in (parsed_s if rx == "s" else parsed_c)["rfa"]] if offx is not None else []
            before = [r for r in smp if r["rel"] <= lo]
            a0 = before[-1] if before else (smp[0] if smp else None)
            a1 = [r for r in smp if r["rel"] <= hi][-1:] or [None]
            a1 = a1[0]
            if a0 is None or a1 is None or a1["rel"] <= a0["rel"]:
                put("repair_rx", None, f"no receiver-side witness: {len(smp)} [RFA] sample(s) at the {rx} end, fewer than {MIN_RFA_SAMPLES} distinct ones over {lo:.1f}..{hi:.1f} s")
            else:
                d_rep, d_fill = a1["rep_n"] - a0["rep_n"], a1.get("fill_coded", 0) - a0.get("fill_coded", 0)
                row["rep_vals"]["rx"] = {"end": rx, "rep_n": d_rep, "fill_coded": d_fill, "samples": len(smp)}
                put("repair_rx", d_rep > 0, f"receiver ({rx} end) repair symbols arrived {a0['rep_n']} -> {a1['rep_n']} (+{d_rep}), fill_coded +{d_fill}, over {a0['rel']:.1f}..{a1['rel']:.1f} s ({len(smp)} [RFA] samples)")
        # the cap and its structure are REPORTED readings (Amendment 2), never clauses: see _cap_readings
        rv["cap"] = _cap_readings(ends["c"], onset, leg)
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
        row["rep_vals"]["dwell_expected"] = f"H + delta_tick + 2 RTT = {H_S + 2 * rtt / 1000.0:.2f} + delta_tick, 0 <= delta_tick < {TICK_S:.0f}; server bounds [{H_S - 2 * TICK_S:.2f}, {H_S + 3 * TICK_S + 2 * rtt / 1000.0:.2f}]"
        put("dwell", ok, "; ".join(why) or "dwells " + ", ".join(f"{e} {rv[e]['dwell']:.2f}" for e in asked) + f" s (formula H + delta_tick + 2 RTT = {H_S + 2 * rtt / 1000.0:.2f} + delta_tick, 0 <= delta_tick < {TICK_S:.0f})")
    # the swap witness: required where the cell gives the end its own dial or an incoming; elsewhere the REPORT-only witness (`no rejoin needed` is the sim's truth for the O1s c2s dead end)
    req = pr.swap_ends(stage, direction)
    expect = pr.death_ends(stage, direction)
    # O2s: the client may never die (the sim's 4 s lag between the server's verdict and the client's is not reproduced on the VM: the restore can precede the client's verdict) and its leg then lives through the
    # outage: deaths 0, its leg active at the end of the log. Neither `swap` nor `deaths` is asked of it, its dwell is reported `-`
    c_alive = False
    if stage == "o2s":
        crj, cdg = ends["c"]["rj"], ends["c"]["diag"]
        cdeaths = crj[-1]["legs"].get(leg, {}).get("deaths", 0) if crj else 0
        c_alive = ends["c"]["died"] is None and cdeaths == 0 and bool(cdg) and ends["c"]["base_act"] is not None and cdg[-1]["np_act"] >= ends["c"]["base_act"]
        if c_alive:
            req = tuple(e for e in req if e != "c")
            expect = tuple(e for e in expect if e != "c")
    if (stage, direction) == FREE_RETURN_CELL:      # O1s c2s (amendment 1): the client is asked a swap (or revival) only if it died; route reported per row
        req = tuple(e for e in req if ends[e]["died"] is not None)
    row["rep_vals"]["client_never_died"] = c_alive
    why, via = [], {}
    for e in req:
        lg = ends[e]["rj"][-1]["legs"].get(leg, {}) if ends[e]["rj"] else {}
        if lg.get("gen", 0) >= 1 and lg.get("swaps", 0) >= 1:
            via[e] = "swap"
        elif (stage, e) in REVIVAL_ENDS and lg.get("gen", 0) == 0 and lg.get("deaths", 0) == 1 and ret_end.get(e) is True:
            via[e] = "revival"      # the old connection came back before a rejoin landed: gen 0, one death, the end's return reading holds (registration 2, 6.3 / 6.3b: swap or revival)
        else:
            why.append(f"{e}: gen {lg.get('gen')} swaps {lg.get('swaps')} (no [RJ] line)" if not ends[e]["rj"] else f"{e}: gen {lg.get('gen')} swaps {lg.get('swaps')}, want both >= 1" + (" or a revival (gen 0, deaths 1, the return holding)" if (stage, e) in REVIVAL_ENDS else ""))
    row["rep_vals"]["swap_via"] = via
    if (stage, direction) == FREE_RETURN_CELL:
        row["rep_vals"]["route"] = "client-swap" if via.get("c") == "swap" else ("revival" if ends["c"]["died"] is None or via.get("c") == "revival" else "none")
    if req:
        put("swap", not why, "; ".join(why) or "swap on " + "/".join(req) + ": " + ", ".join(f"{e} via {via[e]}" for e in req))
    row["rep_vals"]["swap_report"] = {e: (ends[e]["rj"][-1]["legs"].get(leg, {}).get("gen"), ends[e]["rj"][-1]["legs"].get(leg, {}).get("swaps")) if ends[e]["rj"] else None for e in "cs"}
    row["rep_vals"]["no_rejoin_needed"] = [e for e in "cs" if e not in req and ends[e]["died"] is not None and ends[e]["swap"] is None]
    # deaths: an end expected to die (both ends of O2 / O2s: the sim kills both; the named end of O1s) has exactly 1 [RJ] death on the leg (a second is a REFUTED clause, an end with no [RJ] line
    # did not die); an end not expected to die (the O1s other end) has deaths 0 or no [RJ] line at all (absence is normal, never "never came back").
    why = []
    for e in "cs":
        rj = ends[e]["rj"]
        fin = rj[-1]["legs"].get(leg, {}).get("deaths", 0) if rj else 0
        if e in expect and fin != 1:
            why.append(f"{e}: {fin} deaths on leg {leg} (want exactly 1)" + ("" if rj else ", no [RJ] line"))
        elif (stage, direction, e) == ("o1s", "c2s", "c") and fin >= 1:      # amendment 1: the client may die once, only later than t_e + 2 s (earlier = it died while the server's heartbeats still reached it)
            dt = ends["c"]["died"]["rel"] - restore if ends["c"]["died"] is not None else None
            if fin > 1:
                why.append(f"c: {fin} deaths on leg {leg} (at most 1 at O1s c2s)")
            elif dt is not None and dt <= O1S_C2S_CLIENT_DEATH_AFTER_S - AXIS_TOL_S:
                why.append(f"c: died {dt:.2f} s after the restore, before t_e + {O1S_C2S_CLIENT_DEATH_AFTER_S:g} s")
        elif e not in expect and fin > (S2C_SERVER_DEATHS_MAX if (stage, direction, e) == ("o1s", "s2c", "s") else 0):
            why.append(f"{e}: {fin} deaths on leg {leg} at an end not expected to die (want {S2C_SERVER_DEATHS_MAX if (stage, direction, e) == ('o1s', 's2c', 's') else 0})")
    put("deaths", not why, "; ".join(why) or "deaths on leg %d: " % leg + ", ".join(f"{e} {ends[e]['rj'][-1]['legs'].get(leg, {}).get('deaths', 0) if ends[e]['rj'] else 'no [RJ]'}" for e in "cs"))
    # leg 1 untouched: every other leg of a two-leg cell shows deaths 0 and no generation / swap change over the row, at each end that prints [RJ]
    others = [i for i in range(len(pr.CELL_LEGS[pr.STAGE_CELL[stage]])) if i != leg]
    if others:
        why, blind = [], []
        for e in "cs":
            rj = ends[e]["rj"]
            if not rj:
                continue
            for i in others:
                seen = [r["legs"][i] for r in rj if i in r["legs"]]
                if not seen:
                    blind.append(f"{e}: no leg {i} in the [RJ] lines")
                    continue
                if any(x["deaths"] > 0 for x in seen):
                    why.append(f"{e}: a death on leg {i} (deaths {max(x['deaths'] for x in seen)})")
                if any(x["gen"] != seen[0]["gen"] or x["swaps"] != seen[0]["swaps"] for x in seen):
                    why.append(f"{e}: leg {i} generation / swaps changed ({seen[0]['gen']}/{seen[0]['swaps']} -> {seen[-1]['gen']}/{seen[-1]['swaps']})")
        put("leg1", False if why else (None if blind else True), "; ".join(why) or "; ".join(blind) or f"leg(s) {others}: deaths 0 and gen / swaps unchanged at every end that prints [RJ]")
    _complete_clause(put, row, completed, dnf, rc, drv, cli, row_end)
    mx = max(ends["c"]["refused"], ends["s"]["refused"])
    put("refused", mx == 0, f"refused={mx} over both ends' [RJ] lines")
    if pr.OWNER_LINES:
        _owner_lines(row, put, ends, cli, srv, b, leg, start, seed)
        row["reported"] = {k: cl.pop(k) for k in list(cl) if k not in OWNER_HARD}
    row["fails"] = [k for k, v in cl.items() if v["ok"] is False]
    row["unknown"] = [k for k, v in cl.items() if v["ok"] is None]
    row["verdict"] = ("REFUTED" if row["fails"] else ("UNKNOWN" if row["unknown"] else "PASS")) if row["scored"] else "REPORT"
    return row, trace


def _complete_clause(put, row, completed, dnf, rc, drv, cli, row_end):
    has_summ = '"summary"' in ANSI.sub("", (drv or "") + " " + (cli or ""))
    put("complete", completed, "summary present, no dnf, rc 0" if completed else
        f"the transfer did not complete (rc {rc}, dnf={dnf}, summary {'yes' if has_summ else 'no'}, ended at {row_end:.1f} s" + (", inside the blackout (TERM-forced restore)" if row["died_in_blackout"] else "") + ")")


def _owner_lines(row, put, ends, cli, srv, b, leg, start, seed):
    """Registration 3 (rejoin-4): the owner's per-run lines `deaths` (<= 1 per end) and `lost`, the row's return from the logged recovery stamps, and the reported netem burst and handshake time.
    Wall clock throughout: the restore is the injector's `[BLACKOUT] off` wall_after (t_e), the death and recovery are the engines' own log lines, an [RJ] line's wall is its rel + the transfer start."""
    t_e, t_on = b["off"][0]["after"], b["on"][0]["before"]
    rec = {"c": recovery_wall(cli, t_on), "s": recovery_wall(srv, t_on)}
    if pr.OW_SESSION and rec["c"] is None:      # rejoin-7: the dialler that heard the acceptor all along logs no `path recovered`: its swap onto the new generation is its logged return
        rec["c"] = swap_wall(cli, t_on)
    ret = {e: (round(w - t_e, 3) if w is not None else None) for e, w in rec.items()}
    row["ret"] = {"c": ret["c"], "s": ret["s"], "row": max(ret.values()) if None not in ret.values() else None}
    row["ret_anomaly"] = any(x is not None and x < 0 for x in ret.values())      # a recovery before the restore cannot happen at a c2s outage (neither end hears the other): never read as a fast return
    if "return" in row["clauses"]:
        row["clauses"]["return_np"] = row["clauses"].pop("return")      # registration 2's np_act reading: reported (moved out below)
    rr = row["ret"]["row"]
    put("return", None if (rr is None or row["ret_anomaly"]) else rr <= RETURN_CAP_S,
        f"logged return {rr if rr is not None else 'unread'} s after the restore (c {ret['c']}, s {ret['s']}; per-row cap {RETURN_CAP_S} s)" + ("; a recovery stamp before the restore" if row["ret_anomaly"] else ""))
    fin = {e: (ends[e]["rj"][-1]["legs"].get(leg, {}).get("deaths", 0) if ends[e]["rj"] else None) for e in "cs"}
    put("deaths", (None if None in fin.values() and all(v is None or v <= 1 for v in fin.values()) else all(v is None or v <= 1 for v in fin.values())),
        f"deaths on leg {leg}: " + ", ".join(f"{e} {fin[e] if fin[e] is not None else 'no [RJ] line (unread)'}" for e in "cs") + " (at most 1 per end)")
    crj = ends["c"]["rj"]
    d = client_timeout_wall(cli, t_on - 1.0)
    grid = 0 if (d is None or d > t_e) else int((t_e - d) // T_A_S) + 1      # attempt k starts at the death verdict + (k - 1) T_a (the dialler's release clock; before the restore no attempt is established, so nothing moves it)
    at_r = [r for r in crj if r["rel"] + start <= t_e]
    rj_at = at_r[-1]["legs"].get(leg, {}).get("attempts", 0) if at_r else 0      # the [RJ] print lags up to one print interval: a cross-check, the larger of the two is used
    started = max(grid, rj_at)
    att_end = crj[-1]["legs"].get(leg, {}).get("attempts", 0) if crj else 0
    post = att_end - started
    disp = {}
    for e in "cs":
        ser = [(r["rel"] + start, r["legs"].get(leg, {}).get("displaced")) for r in ends[e]["rj"]]
        if not ser or any(x is None for _, x in ser):
            disp[e] = None      # a build that does not print `displaced` (session B's): not read, never 0
            continue
        before = [x for w, x in ser if w <= t_e]
        disp[e] = ser[-1][1] - (before[-1] if before else 0)
    row["rep_vals"]["attempts"] = {"grid": grid, "rj_at_restore": rj_at, "started_by_restore": started, "at_end": att_end, "after_restore": post, "displaced_after": disp}
    bad = []
    if post > 1:
        bad.append(f"{post} attempts started after the restore (at most 1, the one that swaps): {post - 1} lost")
    bad += [f"{e}: displaced rose by {x} after the restore" for e, x in disp.items() if x]
    ph = (t_e - d) % T_A_S if (d is not None and d <= t_e) else None
    near = ph is not None and ph < LOST_GRID_EPS_S and att_end - (started - 1) > 1 >= post      # the restore within EPS after a grid tick: the attempt's real start lags its tick, so it may not have started by t_e
    unread = [e for e in "cs" if disp[e] is None]
    detail = (f"client attempts started by the restore {started} (grid {grid}, [RJ] at the restore {rj_at}), at the end {att_end}: {post} after the restore; displaced after the restore "
              + ", ".join(f"{e} {disp[e] if disp[e] is not None else 'unread'}" for e in "cs"))
    if bad:
        ok = False
    elif (ends["c"]["died"] is not None and not crj) or unread or near:
        ok = None      # cannot say: no client [RJ], an unread `displaced` gauge, or the restore on the grid tick's edge
    else:
        ok = True
    put("lost", ok, ("; ".join(bad) + " -- " if bad else "") + detail + (f"; phase {ph:.3f} s < {LOST_GRID_EPS_S} s: attempt {started} may have started after the restore" if near else "")
        + (f"; displaced unread at {''.join(unread)}" if unread and not bad else ""))
    row["burst"] = pr.netem_early(seed, pr.NETEM_EARLY_K)
    sw = (d + (att_end - 1) * T_A_S) if (d is not None and att_end >= 1) else None
    row["hs"] = round(rec["c"] - max(t_e, sw if sw is not None else t_e), 3) if rec["c"] is not None else None
    if pr.HS_SESSION:
        row["_t_on"] = t_on      # the injector's blackout-on wall: _hs_row reads each end's pre-onset wire RTT before it
        _hs_row(row, ends, cli, srv, leg, sw, t_e, start)


def hs_infos(text):
    """The engine's `rejoin QUIC handshake` INFO lines of one end's log: [(wall, hs_us, rtt0_us)] (the fields render after the message; ANSI stripped)."""
    out = []
    for ln in ANSI.sub("", text or "").splitlines():
        if "rejoin QUIC handshake" not in ln:
            continue
        m, t = RE_HS_INFO.search(ln), RE_LOGT.match(ln.strip())
        if m and t:
            out.append((_log_wall(t.group(1)), int(m.group(1)), int(m.group(2))))
    return out


def hs_dgrams(r0_us):
    """d(r0): the datagrams of one dead attempt, 2 + 2 #{j >= 1 : 3 r0 (2^j - 1) < T_a} (raptorpath/tests/sim_rejoin.rs `dead_attempt_dgrams`)."""
    return 2 + 2 * sum(1 for j in range(1, 40) if 3 * r0_us * (2 ** j - 1) < pr.T_A_MS * 1000)


def hs_n_obs(ph, r0):
    """The ladder rounds that were sent after the restore and finished before the return: points of the attempt's ladder (the first attempt's, then T_a + the ladder for the next) at or after the restore
    (ph after the attempt's start) and at or before ph + ret - 0.15 (the caller passes the bound)."""
    ladder = pr.hs_ladder(r0)
    return [x for x in ladder + [T_A_S] + [T_A_S + y for y in ladder] if x >= ph]


def _hs_row(row, ends, cli, srv, leg, sw, t_e, start=None):
    """Session rejoin-5: the handshake readings of one row, both arms (B's reported only): the wait W the arm's own ladder predicts at the restore's phase, the error e = logged return - W, the candidate's
    gauges at both ends, the witness that the candidate's rtt0 was live, and the byte law of the client's dead attempts. On an M row the phase is the swapping attempt's MEASURED one, ph_real = the restore - the attempt's real
    start (the client's last handshake line's wall minus its hs_us; negative when the attempt started after the restore): the real start lags its grid tick by the owner's wake latency, enough to move a rung of the 12 ms ladder across
    the restore. Both ladders are then read at that phase (W_base too); without a handshake line the grid phase is used and the row says so (ph_src). The window stays on the registered grid phase `ph`. B rows read the grid phase.
    Reported on both arms: `swapped` (the attempt that swapped was `pending` at the restore or started after it: `next`; the measured phase on M, the grid on B) and `inc_at_ret` (the server's `incomings` on its first [RJ]
    line at or just after the client's return, on a row whose swapping attempt was pending: 2 or more = a blackout-era packet arrived)."""
    ph, ret_c = row.get("phase"), (row.get("ret") or {}).get("c")
    fin = {e: (ends[e]["rj"][-1]["legs"].get(leg, {}) if ends[e]["rj"] else {}) for e in "cs"}
    info = {"c": hs_infos(cli), "s": hs_infos(srv)}
    h = {"ph": ph, "ret_c": ret_c, "r0": None, "W_cand": None, "W_base": None, "e_cand": None, "e_base": None, "n_obs": None, "witness": None, "hs_tx": None, "sw_lag": None,
         "gauges": {e: {k: fin[e].get(k) for k in HS_FIELDS} for e in "cs"}, "info": {e: len(info[e]) for e in "cs"}, "detail": {}, "ceiling": [], "bind": {"c": None, "s": None},
         "starts": {"c": fin["c"].get("attempts"), "s": fin["s"].get("cands")}, "gen_c": fin["c"].get("gen"), "swapped": "-", "inc_at_ret": None}
    own_r0 = None
    h["ph_real"], h["ph_src"] = None, "grid"
    onset = (row["_t_on"] - start) if (row.get("_t_on") is not None and start is not None) else None      # reported: each end's last published wire RTT before the onset against its hs_rtt0 (the latch's reading; ms)
    pre = {e: ([d["wrtt"] for d in ends[e].get("diag", []) if "wrtt" in d and onset is not None and d.get("rel") is not None and d["rel"] < onset] or [None])[-1] for e in "cs"}
    h["rtt_pre"] = pre
    h["latch_d"] = {e: (round(fin[e]["hs_rtt0"] / 1000.0 - pre[e], 1) if (fin[e].get("hs_rtt0") and pre[e] is not None) else None) for e in "cs"}
    if row["seat"] == "M":
        us = fin["c"].get("hs_rtt0")
        h["r0"] = own_r0 = (us / 1e6 if us else None)      # a dead gauge (0) has no ladder: the witness FAILs it
        if info["c"] and fin["c"].get("hs_us") is not None:
            w_, us_, _ = info["c"][-1]
            h["ph_real"], h["ph_src"] = round(t_e - (w_ - us_ / 1e6), 3), "handshake"
    pu = h["ph_real"] if h["ph_real"] is not None else ph      # the phase both ladders are read at
    if pu is not None:
        h["W_base"] = round(pr.hs_wait(pu, pr.R0_BASE), 3)
        if own_r0 is not None:
            h["W_cand"] = round(pr.hs_wait(pu, own_r0), 3)
        if ret_c is not None:
            h["e_base"] = round(ret_c - pr.hs_wait(pu, pr.R0_BASE), 3)
            h["e_cand"] = None if own_r0 is None else round(ret_c - pr.hs_wait(pu, own_r0), 3)
            r_arm = own_r0 if row["seat"] == "M" else pr.R0_BASE
            if r_arm is not None:
                h["n_obs"] = len([x for x in hs_n_obs(pu, r_arm) if x <= pu + ret_c - 0.15])
    if info["c"] and sw is not None and fin["c"].get("hs_us") is not None:
        w, us_, _ = info["c"][-1]
        h["sw_lag"] = round((w - us_ / 1e6) - sw, 3)
    if (fin["c"].get("gen") or 0) >= 1:      # an end that swapped: was the attempt that swapped pending at the restore (it started before it) or the next one?
        pend = (h["ph_real"] >= 0) if h["ph_real"] is not None else ((sw <= t_e) if sw is not None else None)
        h["swapped"] = "-" if pend is None else ("pending" if pend else "next")
        if pend and start is not None and ret_c is not None:
            t_ret = t_e - start + ret_c
            after = [r for r in ends["s"]["rj"] if r["rel"] >= t_ret - AXIS_TOL_S]
            h["inc_at_ret"] = after[0]["legs"].get(leg, {}).get("incomings") if after else None
    if row["seat"] == "M":
        bad, unk, ok_, skip = [], [], [], []
        for e in "cs":
            g = fin[e]
            if not ends[e]["rj"]:
                unk.append(f"{e}: no [RJ] line")
                continue
            n_start = (g.get("attempts") if e == "c" else g.get("cands")) or 0      # the end that started no attempt (client) / pushed no candidate (server: an Incoming alone is not one) has nothing to witness
            swapped = (g.get("gen") or 0) >= 1
            if not n_start and not swapped:
                skip.append(f"{e}: no {'attempt' if e == 'c' else 'candidate'}, gen 0: not asked")
                continue
            rt = g.get("hs_rtt0")
            if n_start:
                if not rt:
                    bad.append(f"{e}: hs_rtt0 {'absent' if rt is None else '0'} at an end that started {'an attempt' if e == 'c' else 'a candidate'}")
                elif rt < HS_RTT0_US[0] or rt > HS_RTT0_US[1]:
                    bad.append(f"{e}: hs_rtt0 {rt} us outside [{HS_RTT0_US[0]}, {HS_RTT0_US[1]}]")
                if g.get("rtt0_cold"):
                    bad.append(f"{e}: rtt0_cold {g['rtt0_cold']}")
                if g.get("rtt0_hi") or rt == HS_CEIL_US:      # the clamp working, not a failure: its own label (CEILING-BIND)
                    h["ceiling"].append(e)
                h["bind"][e] = round(g["rtt0_hi"] / n_start, 3) if g.get("rtt0_hi") is not None else None
            if swapped and not info[e]:
                bad.append(f"{e}: gen {g.get('gen')} but no `rejoin QUIC handshake` log line")
            ok_.append(f"{e}: hs_rtt0 {rt} us, cold {g.get('rtt0_cold')}, hi {g.get('rtt0_hi')}, handshake lines {len(info[e])}" + ("" if n_start else " (nothing started: rtt0 not asked)"))
        h["witness"] = "FAIL" if bad else ("UNKNOWN" if unk else "ok")
        h["detail"]["witness"] = "; ".join(bad + unk) or "; ".join(ok_ + skip)
        h["lo_bind"] = {e: (round(fin[e].get("rtt0_lo", 0) / n, 3) if (fin[e].get("rtt0_lo") is not None and n) else None) for e, n in (("c", fin["c"].get("attempts")), ("s", fin["s"].get("incomings")))}
        tx, us, at, ab = fin["c"].get("hs_tx"), fin["c"].get("hs_rtt0"), fin["c"].get("attempts"), fin["c"].get("abandoned")
        if tx is None or not us or at is None or ab is None:
            h["hs_tx"], h["detail"]["hs_tx"] = "UNKNOWN", "no client [RJ] hs_tx / hs_rtt0"
        else:
            dg = hs_dgrams(us)
            hi, lo = at * dg * 1350 + 6000, ab * (dg - 2) * 1200      # the ladder's datagrams of a dead attempt (d), one rung of tolerance below on the floor: a dead gauge or a ladder that was not sent cannot pass
            why = ([f"hs_tx {tx} above attempts {at} x d {dg} x 1350 + 6000 = {hi}"] if tx > hi else []) + ([f"hs_tx {tx} below abandoned {ab} x (d - 2) x 1200 = {lo}"] if tx < lo else []) + ([f"hs_tx 0 with {ab} abandoned attempts"] if ab >= 1 and tx <= 0 else [])
            h["hs_tx"] = "FAIL" if why else "ok"
            h["detail"]["hs_tx"] = "; ".join(why) or f"hs_tx {tx} within [abandoned {ab} x (d - 2) x 1200 = {lo}, attempts {at} x d {dg} x 1350 + 6000 = {hi}], > 0 with {ab} abandoned"
    row["hsr"] = h


def hs_smoke_lines(h):
    """The CAND smoke row must prove the handshake-line parse before a session: ph_src handshake and at least one `rejoin QUIC handshake` line at each end (a revival row reads none). -> the reason, or None."""
    if h.get("ph_src") == "handshake" and min((h.get("info") or {"c": 0}).values()) >= 1:
        return None
    return f"the candidate's smoke row did not read its handshake lines (ph_src {h.get('ph_src')}, hs_info {(h.get('info') or {}).get('c')}/{(h.get('info') or {}).get('s')}; both ends need >= 1)"


def hs_rows(rows, arm):
    return [r for r in rows if r["arm"] == arm and r["status"] == "VALID" and r.get("hsr")]


def hs_window(m):
    """-> (window rows, n excluded): the valid M rows with the grid phase in WINDOW_PH and an e_cand, less the rows that read no measured start (`ph_src` grid: no handshake line, a revival), which are counted and not scored."""
    cand = [r for r in m if r["hsr"]["ph"] is not None and WINDOW_PH[0] <= r["hsr"]["ph"] <= WINDOW_PH[1] and r["hsr"]["e_cand"] is not None]
    win = [r for r in cand if r["hsr"].get("ph_src") == "handshake"]
    return win, len(cand) - len(win)


def hs_bind(m):
    """-> {end: (rtt0_hi sum, starts sum)} over the valid M rows: the clamp's ceiling bind fraction per end (the client's per attempt, the server's per candidate)."""
    out = {}
    for e in "cs":
        out[e] = (sum((r["hsr"]["gauges"][e].get("rtt0_hi") or 0) for r in m), sum((r["hsr"]["starts"][e] or 0) for r in m))
    return out


def _frac(a, n):
    return f"{a}/{n}" + (f"={a / n:.3f}" if n else "")


def hs_label(rows):
    """-> (label, window rows, m_cand, m_base, sep, reasons): HSPRED over the valid M rows, the first that applies:
    1 REFUTED on a witness or hs_tx FAIL (a ceiling bind is not one); 2 NOT SHOWN on an UNKNOWN or fewer than MIN_VALID_O1V valid rows; 3 NOT SHOWN `CEILING-BIND` on any row whose end that started something bound the clamp;
    4 NOT SHOWN with fewer than MIN_WINDOW window rows (WINDOW_PH, revival / no-measured-start rows excluded); 5 NOT SHOWN when the ladders do not separate (median(W_base - W_cand) < SEP_MIN);
    6 HOLDS iff the median e_cand over the window rows is in E_BAND; 7 else REFUTED only if the median e_base over the same rows is in E_BAND (the cold ladder explains them), otherwise NOT SHOWN (`neither ladder`)."""
    m = hs_rows(rows, "M")
    win, _ = hs_window(m)
    med = lambda k: round(statistics.median(r["hsr"][k] for r in win), 3) if win else None  # noqa: E731
    m_c, m_b = med("e_cand"), med("e_base")
    sep = round(statistics.median(r["hsr"]["W_base"] - r["hsr"]["W_cand"] for r in win), 3) if win else None
    name = lambda r: f"s{r['seed']} r{r['rep']}"  # noqa: E731
    bad = [f"{name(r)}: {k} FAIL ({r['hsr']['detail'].get(k)})" for r in m for k in ("witness", "hs_tx") if r["hsr"][k] == "FAIL"]
    if bad:
        return "REFUTED", win, m_c, m_b, sep, bad
    unk = [f"{name(r)}: {k} UNKNOWN ({r['hsr']['detail'].get(k)})" for r in m for k in ("witness", "hs_tx") if r["hsr"][k] != "ok"]
    if unk:
        return "NOT SHOWN", win, m_c, m_b, sep, unk
    if len(m) < pr.MIN_VALID_O1V:
        return "NOT SHOWN", win, m_c, m_b, sep, [f"{len(m)} valid M rows (minimum {pr.MIN_VALID_O1V})"]
    cb = [f"{name(r)} ({'/'.join(r['hsr']['ceiling'])})" for r in m if r["hsr"]["ceiling"]]
    if cb:
        bd = hs_bind(m)
        return "NOT SHOWN", win, m_c, m_b, sep, [f"CEILING-BIND: {len(cb)} row(s) read the {HS_CEIL_US} us ceiling at an end that started something: {', '.join(cb)}; bind fraction rtt0_hi/attempts at the client {_frac(*bd['c'])}, "
                                                  f"rtt0_hi/cands at the server {_frac(*bd['s'])}: the clamp acted, so the rows do not show the leg's own rtt0"]
    if len(win) < MIN_WINDOW:
        return "NOT SHOWN", win, m_c, m_b, sep, [f"{len(win)} window rows (ph in {list(WINDOW_PH)}, rows with a measured start only), minimum {MIN_WINDOW}"]
    if sep < SEP_MIN:
        return "NOT SHOWN", win, m_c, m_b, sep, [f"the ladders do not separate at the window rows' phase and rtt0: median(W_base - W_cand) {sep} < {SEP_MIN}"]
    if E_BAND[0] <= m_c <= E_BAND[1]:
        return "HOLDS", win, m_c, m_b, sep, []
    held = [f"s{r['seed']} r{r['rep']}" for r in m if (r["hsr"].get("inc_at_ret") or 0) >= 2]
    if E_BAND[0] <= m_b <= E_BAND[1] and held:      # a blackout-era packet reached a CAND row under the pin: the cold-ladder reading may be the held packet's, not the build's
        return "NOT SHOWN", win, m_c, m_b, sep, [f"the cold ladder explains CAND's rows (median e_base {m_b}), but {len(held)} CAND row(s) read inc_at_ret >= 2 under the neighbour pin ({', '.join(held)}): a held packet, not the build, may set the return"]
    if E_BAND[0] <= m_b <= E_BAND[1]:
        return "REFUTED", win, m_c, m_b, sep, [f"median e_cand {m_c} outside {list(E_BAND)} and median e_base {m_b} inside it: the cold ladder explains CAND's rows"]
    return "NOT SHOWN", win, m_c, m_b, sep, [f"neither ladder: median e_cand {m_c} and median e_base {m_b} are both outside {list(E_BAND)}"]


def hs_lines(rows, w):
    """The rejoin-5 report lines: HSROW per valid row (both arms), HSPRED over the M rows (the label), HSBASE over the B rows in the same window (reported), HSBIND (the ceiling bind fraction per end, printed binding or
    not), HSINC per arm (rows whose swapping attempt was pending at the restore and how many saw a blackout-era packet) and HSPAIR (the paired difference of the two arms' returns over the window groups; reported)."""
    f = lambda x: "-" if x is None else x  # noqa: E731
    for r in rows:
        h = r.get("hsr")
        if r["status"] != "VALID" or not h:
            continue
        s = (f"HSROW stage={r['stage']} arm={r['arm']} s{r['seed']} r{r['rep']} ph={f(h['ph'])} ph_real={f(h.get('ph_real'))}({h.get('ph_src', 'grid')}) r0={f(h['r0'])} W_cand={f(h['W_cand'])} W_base={f(h['W_base'])} ret_c={f(h['ret_c'])} e_cand={f(h['e_cand'])} e_base={f(h['e_base'])} "
             f"n_obs={f(h['n_obs'])} class={'early' if r.get('burst') else 'clean'} burst={','.join(map(str, r.get('burst') or [])) or 'none'}")
        if r["arm"] == "M":
            s += "".join(f" {k}={f(h['gauges']['c'][k])}/{f(h['gauges']['s'][k])}" for k in HS_FIELDS) + f" hs_info={h['info']['c']}/{h['info']['s']} sw_lag={f(h['sw_lag'])}"
            s += f" witness={h['witness']} hs_tx_law={h['hs_tx']} rtt0_lo_bind={f((h.get('lo_bind') or {}).get('c'))}/{f((h.get('lo_bind') or {}).get('s'))}"
            s += f" rtt0_hi_bind={f(h['bind']['c'])}/{f(h['bind']['s'])} ceiling={'/'.join(h['ceiling']) or 'none'}"
        s += f" swapped={h['swapped']} inc_at_ret={f(h['inc_at_ret'])}"
        if r["arm"] == "M":
            rp, ld = h.get("rtt_pre") or {}, h.get("latch_d") or {}
            s += f" rtt_pre={f(rp.get('c'))}/{f(rp.get('s'))} latch_d={f(ld.get('c'))}/{f(ld.get('s'))}"
        w(s)
    m = hs_rows(rows, "M")
    lab, win, m_c, m_b, sep, why = hs_label(rows)
    _, excl = hs_window(m)
    w(f"HSPRED stage=o1v {lab} window={len(win)} excluded_revival={excl} m_cand={m_c} m_base={m_b} sep={sep}" + (" -- " + "; ".join(why) if why else ""))
    bw = [r for r in hs_rows(rows, "B") if r["hsr"]["ph"] is not None and WINDOW_PH[0] <= r["hsr"]["ph"] <= WINDOW_PH[1] and r["hsr"]["e_base"] is not None]
    mb = round(statistics.median(r["hsr"]["e_base"] for r in bw), 3) if bw else None
    m12 = round(statistics.median(r["hsr"]["ret_c"] - pr.hs_wait(r["hsr"]["ph"], 0.012) for r in bw), 3) if bw else None
    w(f"HSBASE stage=o1v window={len(bw)} m_base={mb} m_cand_at_12ms={m12}")
    bd = hs_bind(m)
    ncb = sum(1 for r in m if r["hsr"]["ceiling"])
    w(f"HSBIND stage=o1v valid_m={len(m)} ceiling_rows={ncb} client_rtt0_hi/attempts={_frac(*bd['c'])} server_rtt0_hi/cands={_frac(*bd['s'])} binding={'yes' if ncb else 'no'}")
    for arm in ("M", "B"):
        ar = hs_rows(rows, arm)
        pend = [r for r in ar if r["hsr"]["swapped"] == "pending"]
        w(f"HSINC stage=o1v arm={arm} valid={len(ar)} swapped_pending={len(pend)} swapped_next={sum(1 for r in ar if r['hsr']['swapped'] == 'next')} inc_ge2={sum(1 for r in pend if (r['hsr']['inc_at_ret'] or 0) >= 2)}")
    bys = {r["seed"]: r for r in hs_rows(rows, "B")}
    pairs = [(r["seed"], round(bys[r["seed"]]["hsr"]["ret_c"] - r["hsr"]["ret_c"], 3)) for r in hs_window(m)[0] if r["seed"] in bys and bys[r["seed"]]["hsr"]["ret_c"] is not None and r["hsr"]["ret_c"] is not None]
    w(f"HSPAIR stage=o1v window_groups={len(pairs)} median_base_minus_cand={round(statistics.median(d for _, d in pairs), 3) if pairs else None} rows=" + (",".join(f"s{sd}:{d}" for sd, d in pairs) or "none"))


# ── the ledger ──
def rows_of(path):
    """The ledger's RJROW dicts, each with its RJTRACE lines attached ('trace'). The battery's machine witness (machine_witness.py) appends `VOID-MACHINE <problems>` and `VOID-MACHINE-ROW <name> s<seed>
    rep=<n> machine=<m>` after the row it voided: that row (matched by seed and rep) reads VOID-MACHINE-ROW here, so a replacement (plan_rejoin.replace) and the stage counts see it."""
    rows, cur, mdetail = [], None, ""
    with open(path, errors="replace") as fh:
        for ln in fh:
            ln = ln.rstrip("\n")
            if ln.startswith("VOID-MACHINE-ROW ") and cur is not None:
                if f" s{cur.get('seed')} rep={cur.get('rep')} " in ln + " " and cur.get("status") == "VALID":
                    cur["status"], cur["verdict"] = "VOID-MACHINE-ROW", "VOID"
                    cur["void_why"] = ("the battery's machine witness: " + mdetail) if mdetail else ln
                    cur["clauses"], cur["fails"], cur["unknown"] = {}, [], []
            elif ln.startswith("VOID-MACHINE ") and cur is not None:
                mdetail = ln[len("VOID-MACHINE "):]
            elif ln.startswith("RJROW "):
                mdetail = ""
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


def _modal(items):
    """The most common value of a list of JSON-able items; a tie keeps the first seen."""
    cnt = {}
    for x in items:
        k = json.dumps(x, sort_keys=True)
        cnt[k] = cnt.get(k, 0) + 1
    best = max(cnt.values())
    return json.loads(next(k for k in cnt if cnt[k] == best))


def gates_diff(rows):
    """The [GATES] comparison between arms (B, S, SR99, SG, X rows alike). Each row stores its two ends' [GATES] tokens without the arm's own gate key (RWM_HOFF_GATE is checked per row against the
    arm's expectation: VOID-WITNESS). The stage reference is, per end, the most common token set over the valid rows; a row whose tokens differ from it ran a different configuration than its
    siblings (a leaked shell env, a drifted default). -> {(arm, seed, rep): ["c KEY=val (ref val)", ...]}."""
    valid = [r for r in rows if r["status"] == "VALID" and r.get("gates")]
    out = {}
    for e in "cs":
        if not valid:
            break
        ref = _modal([r["gates"][e] for r in valid])
        for r in valid:
            g = r["gates"][e]
            d = [f"{e} {k}={g.get(k)} (ref {ref.get(k)})" for k in sorted(set(g) | set(ref)) if g.get(k) != ref.get(k)]
            if d:
                out.setdefault((r["arm"], r["seed"], r["rep"]), []).extend(d)
    return out


def _fs_over(r):
    return (r.get("gate_w") or (r.get("rep_vals") or {}).get("gate") or {}).get("fs_over") or 0


def fs_over_rows(rows, seats=("S",)):
    """The rows of the given seats (default: seat S, any S arm, any status) whose [HOFF] lines read fs_over > 0: the STOP of a table stage (stage_label withholds HOLDS). M and B rows (the reported seats) never stop a stage:
    their fs_over is only reported (fsover_report)."""
    return [f"{r['arm']} s{r['seed']} r{r['rep']} (fs_over={_fs_over(r)})" for r in rows if _fs_over(r) > 0 and r.get("seat") in seats]


def fsover_report(stage, rows):
    """`FSOVER-REPORT stage=<s> S=<n> M=<n> B=<n> [S:rows ...]`: the rows with fs_over > 0 per seat (any status). Reported, never a label (only seat S's rows stop a stage)."""
    per = {s: fs_over_rows(rows, (s,)) for s in "SMB"}
    return f"FSOVER-REPORT stage={stage} " + " ".join(f"{s}={len(per[s])}" for s in "SMB") + "".join(f" {s}:" + ",".join(x.split(" (")[0].replace(" ", "/") for x in per[s]) for s in "SMB" if per[s])


def rjfix_line(stage, rows, seat="S"):
    """The rejoin-fix witness of a stage (REPORTED, never a clause): over the VALID rows of the seat, the most candidates held at once (`cands`, leg 0, either end) and the rows that held two or more. LIVE iff at least one valid row did
    (the displacement race the fix targets was ever exercised); GUARD-BLIND otherwise (the fix saw no race: a pass says nothing about it). `displaced_sum` = the candidates given up, summed over both ends of the valid rows."""
    val = [r for r in rows if r["status"] == "VALID" and r.get("seat") == seat]
    per_row = []
    disp = 0
    for r in val:
        rv = r.get("rep_vals") or {}
        cs = [(rv.get(e) or {}).get("cands") for e in "cs"]
        cs = [c for c in cs if c is not None]
        per_row.append(max(cs) if cs else None)
        disp += sum((rv.get(e) or {}).get("displaced") or 0 for e in "cs")
    read = [c for c in per_row if c is not None]
    post = [r for r in val if r.get("cands2_post")]      # a row counts only if its first two-candidate [RJ] line is at or after the restore
    at = ",".join(str(r["cands2_at"]) for r in post)
    return (f"RJFIX{'' if seat == 'S' else '-' + seat} stage={stage} witness={'LIVE' if post else 'GUARD-BLIND'} cands_max={max(read) if read else '-'} rows_cands_ge2={len(post)}/{len(val)} "
            f"cands2_at={at or '-'} displaced_sum={disp}")


ROUTE_TRIPWIRE_FRAC = 0.5      # amendment 1: more than this fraction of a seat's valid O1s c2s rows returning by client swap reads ASK (the cell no longer separates a 2.5 s revival from an 8.5 s client swap)


def route_line(stage, rows, seat):
    """O1s c2s (amendment 1, REPORTED): per seat, how its valid c2s rows came back: `revival` (the old connection, the client never died or revived) or `client-swap` (the client died after its H of
    heartbeat silence and dialled). More than ROUTE_TRIPWIRE_FRAC of the rows by client swap reads ASK (a build that broke the old connection's revival would pass the 8.52 s bound by that route)."""
    val = [r for r in rows if r["status"] == "VALID" and r.get("seat") == seat and (r.get("rep_vals") or {}).get("route") is not None]
    cs = sum(1 for r in val if r["rep_vals"]["route"] == "client-swap")
    rv = sum(1 for r in val if r["rep_vals"]["route"] == "revival")
    reading = "ASK" if val and cs > ROUTE_TRIPWIRE_FRAC * len(val) else "OK"
    return f"ROUTE stage={stage} seat={seat} revival={rv} client_swap={cs} of={len(val)} reading={reading}"


def capfix_line(stage, rows):
    """`CAPFIX stage=<s> witness=LIVE|GUARD-BLIND ...` (REPORTED, never a clause): the store-cap fix (the cap must not jump to store_boot_cap when the last live path dies) is exercised where the client's only path dies (N = 1: O1s s2c, O1v).
    LIVE iff at least one B row whose client dies reads fs_over > 0 (the unfixed fallback burst) while every M row and every S row of the stage reads fs_over 0. At the two-leg stages the client's last path never dies: GUARD-BLIND by construction."""
    if stage not in ("o1s", "o1v"):
        return f"CAPFIX stage={stage} witness=GUARD-BLIND b_rows=0 b_fs_over=0 m_rows=0 m_fs_over=0 s_rows=0 s_fs_over=0 (N = 2: the client keeps a live path)"
    brows = [r for r in rows if r.get("seat") == "B" and (r.get("rep_vals") or {}).get("capfix")]
    mrows = [r for r in rows if r.get("seat") == "M"]
    srows = [r for r in rows if r.get("seat") == "S"]
    bpos = [r for r in brows if _fs_over(r) > 0]
    mpos = [r for r in mrows if _fs_over(r) > 0]
    spos = [r for r in srows if _fs_over(r) > 0]
    live = bool(bpos) and (bool(srows) or "S" not in pr.SEAT_ORDER) and bool(mrows) and not spos and not mpos
    return (f"CAPFIX stage={stage} witness={'LIVE' if live else 'GUARD-BLIND'} b_rows={len(brows)} b_fs_over={len(bpos)} m_rows={len(mrows)} m_fs_over={len(mpos)} "
            f"s_rows={len(srows)} s_fs_over={len(spos)}")


def tsend_echo_line(stage, rows):
    """`TSEND-ECHO stage=<s> S=<k>/<n> M=<k>/<n> B=<k>/<n>`: the valid rows of each seat whose client log has the T-send token (expected: every S row, no M or B row). Reported only."""
    out = []
    for s in "SMB":
        val = [r for r in rows if r["status"] == "VALID" and r.get("seat") == s]
        out.append(f"{s}={sum(1 for r in val if r.get('tsend'))}/{len(val)}")
    return f"TSEND-ECHO stage={stage} " + " ".join(out) + (" expected=M:all,B:all" if pr.HS_SESSION else " expected=S:all,M:none,B:none")      # rejoin-5: both seats are main-based and carry T-send


def stage_label(stage, rows, seat="S"):
    """-> (label, reasons). The 4.4 order inside the stage: REFUTED if any valid scored S row violates a clause; GUARD-BLIND if a clause's witness was not live (UNKNOWN) on enough valid scored rows
    that the clause cannot be read, or if the named leg never died on a scored row and no scored row is valid (the stage's S rows are VOID-NO-OUTAGE for it); NOT SHOWN if a scored arm lacks its minimum of valid rows; else HOLDS."""
    scored_arms = pr.scored_arms(stage, seat)      # one label per SEAT: M's scored arms are the rejoin decision, S's are T-send's outage reading
    g = _arm_groups(stage, rows)
    ref = [f"{a} s{r['seed']} r{r['rep']}: {','.join(r['fails'])}" for a in scored_arms for r in g[a] if r["status"] == "VALID" and r["verdict"] == "REFUTED"]
    if ref:
        return "REFUTED", ref
    need = MIN_VALID[stage]()
    blind = []
    for a in scored_arms:
        val = [r for r in g[a] if r["status"] == "VALID"]
        nodeath = [r for r in g[a] if r["status"] == "VOID-NO-OUTAGE" and r["void_why"].startswith("no [RJ] death")]
        if not val and nodeath:
            blind.append(f"{a}: the named leg never died on {len(nodeath)} row(s) and no row is valid: the guard did not see its target")
        for k in sorted({k for r in val for k in r["clauses"]}):
            live = sum(1 for r in val if r["clauses"].get(k, {}).get("ok") is not None)
            unk = sum(1 for r in val if r["clauses"].get(k, {}).get("ok") is None and k in r["clauses"])
            if unk and live < need:
                blind.append(f"{a}: clause {k} witness live on {live} of {len(val)} valid rows (minimum {need}); {unk} UNKNOWN: " + next(r["clauses"][k]["detail"] for r in val if r["clauses"].get(k, {}).get("ok") is None and k in r["clauses"]))
    if blind:
        return "GUARD-BLIND", blind
    short = [f"{a} {sum(1 for r in g[a] if r['status'] == 'VALID')} valid of {len(g[a])} (minimum {need})" for a in scored_arms if sum(1 for r in g[a] if r["status"] == "VALID") < need]
    if short:
        return "NOT SHOWN", short
    if pr.OWNER_LINES:      # registration 3: every hard line is read on every valid row (HARD per run), then the stage's median return (the logged recovery stamp) within BACK_BOUND
        hard_unk = lambda r: [k for k in r["unknown"] if (k in OWNER_HARD or not pr.OW_SESSION)]  # noqa: E731  (rejoin-7: dead_close UNKNOWN is its own witness, the GUARD-BLIND count above reads it)
        unk = [f"{a} s{r['seed']} r{r['rep']}: {','.join(hard_unk(r)) or 'recovery before the restore'}" for a in scored_arms for r in g[a] if r["status"] == "VALID" and (hard_unk(r) or r.get("ret_anomaly"))]
        if unk:
            return "NOT SHOWN", ["a hard line or the return could not be read on " + "; ".join(unk)]
        med, n, over, bound = return_median(stage, rows, seat)
        if med is None or med > bound:
            return "REFUTED", [f"median return {med if med is not None else 'UNREAD'} s over {n} valid {seat} rows > {bound:.2f} s (rows over: {', '.join(over) or '-'})"]
        if pr.OW_SESSION and stage in OW_COST_STAGES:      # rejoin-7: the light-load cost, the median of C - B over the paired reps
            cv_, cmed, cn, _ = ow_cost(stage, rows)
            if cv_ == "REFUTED":
                return "REFUTED", [f"light-load cost: median(C - B) logged return {cmed:.2f} s over {cn} pairs > {OW_COST_BOUND_S} s"]
            if cv_ == "UNKNOWN":
                return "NOT SHOWN", [f"light-load cost: {cn} paired reps with both returns read (minimum {OW_COST_MIN_PAIRS})"]
    stop = fs_over_rows(rows, (seat,))
    if stop:      # a STOP on any row of the label's own seat, a void included: PASS is withheld (the stack's rule; a seat's own rows stop its own label, B is only reported)
        return "NOT SHOWN", ["STOP: fs_over > 0 on " + ", ".join(stop) + " (the gate leaked past its cap): HOLDS is withheld"]
    return "HOLDS", []


def return_median(stage, rows, seat):
    """-> (median, n, [rows over the bound], bound): the valid scored rows of the seat; a row's return is the later end's logged recovery after the restore (no recovery stamp = infinitely late)."""
    val = [r for a in pr.scored_arms(stage, seat) for r in rows if r["arm"] == a and r["status"] == "VALID"]
    bound = (pr.T_A_MS + 2 * pr.rtt_leg_ms(pr.STAGE_CELL[stage]) + 500) / 1000.0
    rets = [((r.get("ret") or {}).get("row"), r) for r in val]
    xs = [x if x is not None else math.inf for x, _ in rets]
    med = statistics.median(xs) if xs else None
    over = [f"{r['arm']} s{r['seed']} r{r['rep']} {x if x is not None else 'none'}" for x, r in rets if x is None or x > bound]
    return (None if med is None else (round(med, 3) if med != math.inf else math.inf)), len(val), over, bound


def exact_sign_flip_p(deltas):
    """The exact one-sided null of a paired comparison (replaces a Monte Carlo draw; the stack's exact-null rule): S and B of a seed-paired group are exchangeable under the null, so each pair's
    difference keeps or flips its sign with probability 1/2. -> P(sum of the randomly signed differences >= the observed sum), every one of the 2^n sign patterns enumerated (n = the non-zero
    differences; zeros add nothing). 1.0 for no non-zero pair."""
    d = [x for x in deltas if x != 0]
    if not d:
        return 1.0
    obs = sum(d)
    n, hit = len(d), 0
    for mask in range(1 << n):
        tot = sum(x if (mask >> i) & 1 else -x for i, x in enumerate(d))
        if tot >= obs - 1e-12:
            hit += 1
    return hit / (1 << n)


PAIR_METRICS = {"completed": lambda r: 1 if r.get("completed") else 0,
                "returned": lambda r: 1 if any((r["rep_vals"].get(e) or {}).get("back") is not None for e in "cs") else 0,
                "swapped": lambda r: 1 if any((r["rep_vals"].get(e) or {}).get("swap") is not None for e in "cs") else 0}
PAIRS = {"o2": (("SR1", "BR1"), ("MR1", "BR1"), ("SR1", "MR1")), "o2s": (("S", "B"), ("M", "B"), ("S", "M")), "o1s": (("S-c2s", "B-c2s"), ("S-s2c", "B-s2c"), ("M-c2s", "B-c2s"), ("M-s2c", "B-s2c"), ("S-c2s", "M-c2s"), ("S-s2c", "M-s2c")), "o1v": (("S", "B"), ("M", "B"), ("S", "M"))}


def pair_rows(stage, rows):
    """REPORTED paired readings (never a verdict): per S / B pair of arms, the groups (the seed) where both have a valid row; per metric the per-pair differences S - B and the exact one-sided p."""
    out = []
    for sa, ba in PAIRS[stage]:
        sv = {r["seed"]: r for r in rows if r["arm"] == sa and r["status"] == "VALID"}
        bv = {r["seed"]: r for r in rows if r["arm"] == ba and r["status"] == "VALID"}
        seeds = sorted(set(sv) & set(bv))
        for m, f in PAIR_METRICS.items():
            d = [f(sv[s]) - f(bv[s]) for s in seeds]
            out.append((sa, ba, m, len(seeds), d, exact_sign_flip_p(d)))
    return out


def cap_text(c):
    """The cap readings as the REJOINROW line prints them: `cap=<ratio> (reported)`, the minimum, the structural identity per phase (ok/checked) and the outage leg's estimate return."""
    st = c.get("struct") or {}
    est = c.get("est")
    return (f"cap={c['ratio'] if c['ratio'] is not None else 'UNREAD'} (reported) cap_min={c['min_ratio'] if c['min_ratio'] is not None else 'UNREAD'} "
            + "cap_struct[" + " ".join(f"{k}={st[k][0]}/{st[k][1]}" for k in ("live", "dead", "post") if k in st) + "] "
            + "est_return[" + ("UNREAD" if est is None else (f"yes {est['delay']:.2f} s" if est["yes"] else ("no" if est["delay"] is None else f"no {est['delay']:.2f} s (> {EST_WITHIN_S:g} s)"))) + "]")


def _fmt(r):
    v = r["rep_vals"]
    parts = []
    for e in "cs":
        x = v.get(e)
        if x:
            parts.append(f"{e}[died={x['died']} np_back={x['np_back']} lag={x['back_lag']} dwell={x['dwell'] if x['dwell'] is not None else '-'} np_drop={x['np_drop_lines']} swap={x['swap']} gen={x['gen']} swaps={x['swaps']} rj_bytes={x['rj_bytes']} cands={x.get('cands')} displaced={x.get('displaced')}]")
    if v.get("client_never_died"):
        parts.append("c[never died: deaths 0, leg live; swap and deaths not asked, dwell -]")
    if v.get("capfix"):
        cf = v["capfix"]
        parts.append(f"capfix[at={cf['at']} cap_before={cf['cap_before']} cap_after={cf['cap_after']}]")
    if v.get("swap_via"):
        parts.append("via=" + ",".join(f"{e}:{x}" for e, x in sorted(v["swap_via"].items())))
    if v.get("dwell_expected"):
        parts.append("dwell_expected[" + v["dwell_expected"] + "]")
    if v.get("no_rejoin_needed"):
        parts.append("no_rejoin_needed=" + "".join(v["no_rejoin_needed"]))
    if v.get("rx"):
        parts.append("rx[" + " ".join(f"{k}={x}" for k, x in v["rx"].items()) + "]")
    if v.get("cap"):
        parts.append(cap_text(v["cap"]))
    if r.get("ret"):
        parts.append(f"ret[c={r['ret']['c']} s={r['ret']['s']} row={r['ret']['row']}]")
    if v.get("attempts"):
        a = v["attempts"]
        parts.append(f"attempts[by_restore={a['started_by_restore']} grid={a['grid']} rj={a['rj_at_restore']} end={a['at_end']} after={a['after_restore']}]")
    if "burst" in r:
        parts.append(f"burst={','.join(map(str, r['burst'])) or 'none'} hs={r.get('hs')}")
    if r.get("base_death"):
        parts.append("BASE-DEATH: " + (f"{r['base_death']['kind']} at {r['base_death']['t']} s" if r["base_death"]["died"] else "completed"))
    if r.get("unwitnessed"):
        parts.append("UNWITNESSED: the outage is not witnessed on this B row (no [RJ], at most one np line at the one-tick dead window); reported, not void")
    if v.get("gate"):
        parts.append("gate[" + " ".join(f"{k}={x}" for k, x in v["gate"].items()) + "]")
    return " ".join(parts)


def score(plan_id, ledger, out=sys.stdout):
    if plan_id == pr.T_PLAN:
        return srt.score(ledger, out)
    if plan_id == pr.R_PLAN:
        return srr.score(ledger, out)
    stage = pr.PLAN_STAGE[plan_id]
    t = open(ledger, errors="replace").read()
    rows = rows_of(ledger)
    alien = sorted({r.get("session", "rejoin-3") for r in rows} - {pr.SESSION_NAME})
    if alien:      # a row the battery scored under another session's design (RJ_SESSION not handed down): never scored under this one
        raise ValueError(f"rows scored under session(s) {alien}, not the active {pr.SESSION_NAME}")
    w = lambda s: print(s, file=out)  # noqa: E731
    cut = "LD-BATTERY-TRUNCATED" in t
    gd = gates_diff(rows)
    for r in rows:      # a row whose [GATES] differ from its siblings' is void (post hoc: the battery replaced nothing for it)
        k = (r["arm"], r["seed"], r["rep"])
        if r["status"] == "VALID" and k in gd:
            r["status"], r["verdict"], r["void_why"] = "VOID-WITNESS", "VOID", "[GATES] differs from the stage reference: " + "; ".join(gd[k][:6])
    w(f"REJOINREPORT stage={stage} plan={plan_id} rows={len(rows)} truncated={int(cut)}")
    g = _arm_groups(stage, rows)
    for a, rs in g.items():
        val = [r for r in rs if r["status"] == "VALID"]
        w(f"REJOINREPORT stage={stage} arm={a} rho={pr.arm_rho(a)} scored={int(pr.arm_scored(stage, a))} rows={len(rs)} valid={len(val)} void={len(rs) - len(val)} "
          f"pass={sum(1 for r in val if r['verdict'] == 'PASS')} refuted={sum(1 for r in val if r['verdict'] == 'REFUTED')} unknown={sum(1 for r in val if r['verdict'] == 'UNKNOWN')} "
          f"completed={sum(1 for r in val if r.get('completed'))} unwitnessed={sum(1 for r in val if r.get('unwitnessed'))}")
    w(f"REJOINGATES stage={stage} rows_compared={sum(1 for r in rows if r.get('gates'))} differing={len(gd)}" + "".join(f" {a}/s{s}/r{rp}" for a, s, rp in sorted(gd)))
    for r in rows:
        gw = r.get("gate_w") or {}
        w(f"REJOINROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} status={r['status']} verdict={r['verdict']} fails={','.join(r['fails']) or '-'} unknown={','.join(r.get('unknown', [])) or '-'} "
          f"onset={r.get('onset_p')} dur={r.get('dur_p')} phase={r['phase'] if r.get('phase') is not None else '-'} cands2_at={r['cands2_at'] if r.get('cands2_at') is not None else '-'} "
          f"hand_bind={gw.get('hand_bind', '-')} fs_over={gw.get('fs_over', '-')} {('why=' + r['void_why']) if r['void_why'] else _fmt(r)}")
        for k, c in r["clauses"].items():
            w(f"REJOINCLAUSE stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {k}={'ok' if c['ok'] else ('UNKNOWN' if c['ok'] is None else 'FAIL')} {c['detail']}")
        for k, c in (r.get("reported") or {}).items():
            w(f"REJOINREPORTED stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} {k}={'ok' if c['ok'] else ('UNKNOWN' if c['ok'] is None else 'FAIL')} {c['detail']}")
    for r in rows:
        if r.get("base_death") and r["status"] == "VALID":
            bd = r["base_death"]
            w(f"REJOINBASE stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} reported=1 " + (f"BASE-DEATH: {bd['kind']} at {bd['t']:.1f} s ({bd['after_onset']:.1f} s after the onset; rc {bd['rc']}, dnf={int(bd['dnf'])}, "
              f"{'inside the blackout' if bd['in_blackout'] else 'after the restore'}; t = the client's last [DIAG])" if bd["died"] else f"BASE-DEATH: completed (rc {bd['rc']})"))
    if any(r.get("base_death") and r["status"] == "VALID" for r in rows):
        bds = [r["base_death"] for r in rows if r.get("base_death") and r["status"] == "VALID"]
        w(f"REJOINBASE stage={stage} reported=1 rows={len(bds)} died={sum(1 for b in bds if b['kind'] == 'died')} timeout={sum(1 for b in bds if b['kind'] == 'timeout')} completed={sum(1 for b in bds if b['kind'] == 'completed')}")
    for sa, ba, m, n, d, p in ([] if (pr.FO_SESSION or pr.OW_SESSION) else pair_rows(stage, rows)):
        w(f"REJOINPAIR stage={stage} {sa}-{ba} metric={m} reported=1 pairs={n} diffs={','.join(str(x) for x in d) or '-'} p_exact={p:.6f}")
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
    seats = tuple(x for x in ("M", "S") if x in pr.SEAT_ORDER)      # rejoin-4 has seat M only
    labels = {}
    for sd_ in seats:      # two labels per outage stage: M's is the rejoin decision, S's is T-send's outage reading, each over that seat's scored arms
        lab_, why_ = stage_label(stage, rows, sd_)
        if cut and lab_ == "HOLDS":
            lab_, why_ = "NOT SHOWN", ["TRUNCATED at LD_HARD"]
        labels[sd_] = (lab_, why_)
    for sd_ in (() if (pr.FO_SESSION or pr.OW_SESSION) else ("S", "M")):
        if sd_ in seats:
            w(rjfix_line(stage, rows, sd_))      # reported, never part of the label: whether the rejoin fix's displacement race was ever exercised (cands >= 2 on a valid row)
    if pr.FO_SESSION:
        for r in rows:
            if r["status"] == "VALID":
                f = r["fo"]
                w(f"FOROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} recovery_s={'never' if f['never'] else (f['recovery'] if f['recovery'] is not None else 'UNREAD')} bound_s={FO_BOUND_S + f['interval']:.2f} "
                  f"thr_symps={f['thr']} pre_symps={f['pre']} interval_s={f['interval']} stall={f['stall']} stall_mean_us={f['stall_mean_us']} onset={r.get('t_on')} verdict={r['verdict']}")
        for a in pr.STAGE_ARMS[stage]:
            rr = sorted(r["fo"]["recovery"] if r["fo"]["recovery"] is not None else 1e9 for r in rows if r["arm"] == a and r["status"] == "VALID" and not r["fo"]["never"]) 
            nv = sum(1 for r in rows if r["arm"] == a and r["status"] == "VALID")
            nn = sum(1 for r in rows if r["arm"] == a and r["status"] == "VALID" and r["fo"]["never"])
            w(f"FOSUM stage={stage} arm={a} valid={nv} never={nn} median_s={statistics.median(rr) if rr else '-'} min_s={rr[0] if rr else '-'} max_s={rr[-1] if rr else '-'} reported={int(not pr.arm_scored(stage, a))}")
    elif pr.OW_SESSION:
        ow_lines(stage, rows, w)
    else:
        w(capfix_line(stage, rows))
    if stage == FREE_RETURN_CELL[0] and not pr.OW_SESSION:
        for sd_ in ("M", "S"):
            w(route_line(stage, rows, sd_))
    w(fsover_report(stage, rows))
    if not (pr.FO_SESSION or pr.OW_SESSION):
        w(tsend_echo_line(stage, rows))
    if pr.OWNER_LINES:
        for sd_ in seats:
            med, n, over, bound = return_median(stage, rows, sd_)
            rr = [(r.get("ret") or {}).get("row") for a in pr.scored_arms(stage, sd_) for r in rows if r["arm"] == a and r["status"] == "VALID"]
            w(f"RETURN-MEDIAN stage={stage} seat={sd_} n={n} median={med} bound={bound:.2f} max={max((x for x in rr if x is not None), default='-')} unread={sum(1 for x in rr if x is None)} over={';'.join(over) or '-'}")
            w(f"BURST stage={stage} seat={sd_} " + " ".join(f"s{r['seed']}:{','.join(map(str, r.get('burst') or [])) or 'none'}/hs={r.get('hs')}" for a in pr.scored_arms(stage, sd_) for r in rows if r["arm"] == a and r["status"] == "VALID"))
    if pr.HS_SESSION and stage == "o1v":
        hs_lines(rows, w)
    for sd_ in seats:
        lab_, why_ = labels[sd_]
        w(f"REJOINSTAGE stage={stage} arm={sd_} {lab_}" + (" -- " + "; ".join(why_) if why_ else ""))
    return 0


def ow_cost(stage, rows):
    """-> (verdict, median, n, [(rep, C - B)]): the paired reps (same group, so the same onset draw; NOT phase-paired on the client's attempt grid: the restore's phase there differs per arm) with both LOGGED returns read.
    verdict: UNKNOWN below OW_COST_MIN_PAIRS, REFUTED above OW_COST_BOUND_S, else HOLDS; None where the stage has no bound (o1h)."""
    sc, bs = pr.scored_arms(stage, "M")[0], next(a for a in pr.STAGE_ARMS[stage] if pr.arm_seat(a) == "B")
    by = {(r["arm"], int(r["rep"])): (r.get("ret") or {}).get("row") for r in rows if r["status"] == "VALID"}
    diffs = [(rep, round(by[(sc, rep)] - by[(bs, rep)], 3)) for rep in sorted({k[1] for k in by}) if by.get((sc, rep)) is not None and by.get((bs, rep)) is not None]
    med = statistics.median([d for _, d in diffs]) if diffs else None
    if stage not in OW_COST_STAGES:
        return None, med, len(diffs), diffs
    return ("UNKNOWN" if len(diffs) < OW_COST_MIN_PAIRS else ("REFUTED" if med > OW_COST_BOUND_S else "HOLDS")), med, len(diffs), diffs


def ow_lines(stage, rows, w):
    """Session rejoin-7: OWROW per valid row (the logged return is the scored metric; the goodput recovery, the pre-restore c>s coded-symbol count and the netem burst are reported), OWSUM per arm, OWPAIR (reported: the per-rep
    C minus B difference of the logged return, then of the goodput recovery), OWCOST (the light-load bound on the median of the logged-return differences). Both arms of a rep share the onset draw but are NOT phase-paired on the
    client's attempt grid (the restore's phase there differs per arm)."""
    num = lambda r: r["ow"]["recovery"] if (not r["ow"]["never"] and r["ow"]["recovery"] is not None) else None  # noqa: E731
    ret = lambda r: (r.get("ret") or {}).get("row")  # noqa: E731
    rows = [r for r in rows if r["status"] == "VALID" and r.get("ow")]      # an engine-ended row (early_end) has no readings: it is in the label (`complete`), not here
    bound = (pr.T_A_MS + 2 * pr.rtt_leg_ms(pr.STAGE_CELL[stage]) + 500) / 1000.0
    over = lambda r: ret(r) is None or ret(r) > bound  # noqa: E731
    for r in rows:
        o = r["ow"]
        w(f"OWROW stage={stage} arm={r['arm']} s{r['seed']} r{r['rep']} return_s={ret(r) if ret(r) is not None else 'UNREAD'} return_bound_s={bound:.2f} recovery_s={'never' if o['never'] else (o['recovery'] if o['recovery'] is not None else 'UNREAD')} "
          f"recovery_bound_s={o['bound'] + o['interval']:.2f} dead_tx={o['dead_tx']} dead_rx={o['dead_rx']} deaths_c={o['deaths_c']} deaths_s={o['deaths_s']} route={o['route']} class={o['class']} "
          f"burst={len(r.get('burst') or [])} burst_idx={','.join(map(str, r.get('burst') or [])) or '-'} pre4s={o.get('pre4s') if o.get('pre4s') is not None else '-'} pre4s_unit=coded_sym verdict={r['verdict']}")
    for a in pr.STAGE_ARMS[stage]:
        val = [r for r in rows if r["arm"] == a]
        rr = sorted(x for x in (num(r) for r in val) if x is not None)
        rt = sorted(x for x in (ret(r) for r in val) if x is not None)
        p4 = sorted(r["ow"]["pre4s"] for r in val if r["ow"].get("pre4s") is not None)
        isb = pr.arm_seat(a) == "B"
        bo = [r for r in val if over(r)]
        w(f"OWSUM stage={stage} arm={a} valid={len(val)} never={sum(1 for r in val if r['ow']['never'])} median_s={statistics.median(rr) if rr else '-'} min_s={rr[0] if rr else '-'} max_s={rr[-1] if rr else '-'} "
          f"return_median_s={round(statistics.median(rt), 3) if rt else '-'} return_max_s={rt[-1] if rt else '-'} lost_close={sum(1 for r in val if r['ow']['class'] == 'lost-close')} "
          f"lost_close_of_acceptor_deaths={sum(1 for r in val if r['ow']['class'] == 'lost-close')}/{sum(1 for r in val if r['ow']['class'] in ('lost-close', 'ok'))} "
          f"path_loss_median={round(statistics.median([r['ow']['path_loss'] for r in val if r['ow'].get('path_loss') is not None]), 4) if any(r['ow'].get('path_loss') is not None for r in val) else '-'} "
          f"early_seeds={sum(1 for r in val if r.get('burst'))} pre4s_median={statistics.median(p4) if p4 else '-'} pre4s_unit=coded_sym "
          + (f"b_over_bound={len(bo)} b_unread={sum(1 for r in bo if ret(r) is None)} b_over_pre4s={','.join(str(r['ow'].get('pre4s') if r['ow'].get('pre4s') is not None else '-') for r in bo) or '-'} b_over_bound_s={bound:.2f} " if isb else "")
          + f"reported={int(not pr.arm_scored(stage, a))}")
    mm_ = [r for r in rows if pr.arm_seat(r["arm"]) == "M"]
    for cls_ in ("ok", "lost-close", "no-death", "unread"):      # the M rows' logged returns split by class (ok = the close was read); reported
        rc_ = sorted(x for x in (ret(r) for r in mm_ if r["ow"]["class"] == cls_) if x is not None)
        w(f"OWCLASS stage={stage} class={cls_} rows={sum(1 for r in mm_ if r['ow']['class'] == cls_)} return_median_s={round(statistics.median(rc_), 3) if rc_ else '-'} return_max_s={rc_[-1] if rc_ else '-'} "
          f"returns_s={','.join(str(x) for x in rc_) or '-'} reported=1")
    sc, bs = pr.scored_arms(stage, "M")[0], next(a for a in pr.STAGE_ARMS[stage] if pr.arm_seat(a) == "B")
    by = {(r["arm"], int(r["rep"])): num(r) for r in rows}
    diffs = [(rep, round(by[(sc, rep)] - by[(bs, rep)], 2)) for rep in sorted({k[1] for k in by}) if by.get((sc, rep)) is not None and by.get((bs, rep)) is not None]
    ds = sorted(d for _, d in diffs)
    cv_, cmed, cn, cdiffs = ow_cost(stage, rows)
    cds = sorted(d for _, d in cdiffs)
    pnote = "pairs share the onset draw, NOT phase-paired on the attempt grid"
    w(f"OWPAIR stage={stage} metric=return_s reported=1 pairs={cn} diff_median={round(cmed, 2) if cmed is not None else '-'} diff_min={cds[0] if cds else '-'} diff_max={cds[-1] if cds else '-'} diffs={','.join(str(d) for _, d in cdiffs) or '-'} ({pnote})")
    w(f"OWPAIR stage={stage} metric=recovery_s reported=1 pairs={len(ds)} diff_median={round(statistics.median(ds), 2) if ds else '-'} diff_min={ds[0] if ds else '-'} diff_max={ds[-1] if ds else '-'} diffs={','.join(str(d) for _, d in diffs) or '-'} ({pnote})")
    w(f"OWCOST stage={stage} metric=return_s median_c_minus_b={round(cmed, 2) if cmed is not None else '-'} pairs={cn} bound_s={OW_COST_BOUND_S if stage in OW_COST_STAGES else 'none'} min_pairs={OW_COST_MIN_PAIRS} reading={cv_ or 'REPORTED'} ({pnote})")


def plan_slots(rows):
    d = {}
    for r in rows:
        d.setdefault((r["cell"], r["arm"], r["seed"], r["rep"]), []).append(r)
    return d


SEAM_VOIDS = ("blackout stamps", "no [RJ] death", "np_act < np", "the restore was forced")      # the void_why prefixes of a blackout that did not execute / did not reach the engine


def smoke(plan_id, path, out=sys.stdout):
    if plan_id == pr.T_PLAN:
        return srt.smoke(path, out)
    if plan_id == pr.R_PLAN:
        return srr.smoke(path, out)
    stage = pr.PLAN_STAGE[plan_id]
    rows = rows_of(path)
    bad, seam, clause = [], [], []
    for cell, _, arm, seed, _rep in pr.smoke_table(stage):
        rs = [r for r in rows if r["arm"] == arm and r["cell"] == cell]
        if not rs:
            bad.append(f"{arm}: no row at {cell}")
            continue
        r = rs[-1]
        if r["status"] != "VALID":
            bad.append(f"{arm}: {r['status']} ({r['void_why']})")
            if r["status"] == "VOID-NO-OUTAGE" and r["void_why"].startswith(SEAM_VOIDS):
                seam.append(f"{arm}: {r['void_why']}")
            continue
        if r["seat"] in rj_seats():
            ends = named_ends(r["dir"])
            if any(r["rj_lines"][e] == 0 for e in ends):
                bad.append(f"{arm}: no [RJ] line at the {''.join(ends)} end (the candidate's readout did not execute)")
            if pr.HS_SESSION and r["seat"] == "M" and not r.get("hsr"):
                bad.append(f"{arm}: the candidate's smoke row has no handshake readings at all (no hsr): the gauges cannot be read")
            elif pr.HS_SESSION and r["seat"] == "M" and not (r["hsr"]["witness"] == "ok" and r["hsr"]["hs_tx"] == "ok"):
                bad.append(f"{arm}: the candidate's handshake gauges did not read live (witness {r['hsr']['witness']}, hs_tx {r['hsr']['hs_tx']}: {r['hsr']['detail']})")
            elif pr.HS_SESSION and r["seat"] == "M" and hs_smoke_lines(r["hsr"]):
                bad.append(f"{arm}: {hs_smoke_lines(r['hsr'])}")
            if r.get("scored"):      # the rehearsal's one scored S row must read HOLDS on every clause of its stage: a clause that cannot be read (UNKNOWN) or fails on the smoke row would blind or refute the launch
                for k, c in r["clauses"].items():
                    if pr.OW_SESSION and k == "dead_close" and (r.get("ow") or {}).get("class") == "lost-close":
                        continue      # rejoin-7: the acceptor's DEAD close was sent (server dead_tx >= 1: the mechanism executed) and lost on the wire (one packet, not resent): the registered lost-close class, judged by the owner's lines and capped per stage, not a smoke failure
                    if c["ok"] is not True:
                        nm = f"{arm} clause {k} reads {'UNKNOWN' if c['ok'] is None else 'FAIL'} ({c['detail']})"
                        clause.append(nm)
                        bad.append("REHEARSAL-FAIL " + nm)
        elif r["rj_lines"]["c"] or r["rj_lines"]["s"]:
            bad.append(f"{arm}: B printed [RJ] lines ({r['rj_lines']}): it is not main's build")      # the T-send echo is reported per stage (TSEND-ECHO), not a smoke requirement
    if bad:
        if seam:      # the blackout seam did not execute on a smoke row (no on / off stamps, or no death on S): the rejoin harness's own abort class
            print("ABORT-RJSEAM the blackout seam did not execute: " + "; ".join(seam), file=out)
        if clause:
            print("REHEARSAL-FAIL " + "; ".join(clause), file=out)
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {plan_id}: {len(pr.smoke_table(stage))} rows valid, the blackout executed on each, [RJ] on the M and S rows and none on the B rows, every clause of the scored S row reads HOLDS", file=out)
    return 0


def stops(plan_id, ledger, out=sys.stdout):
    if plan_id == pr.T_PLAN:
        return srt.stops(ledger, out)
    t = open(ledger, errors="replace").read() if os.path.exists(ledger) else ""
    marks = []
    for pat in ("ABORT-RC", "ABORT-SHA", "ABORT-BIN", "ABORT-SEAT", "ABORT-SLOT", "LDROW-PARSE-FAIL", "UNKNOWN-ARM", "UNKNOWN-SLOT", "LD-BATTERY-TRUNCATED", "REPLACE-RJ"):
        n = len(re.findall(r"^" + pat, t, re.M))
        if n:
            marks.append(f"{pat}={n}")
    if "LD-BATTERY-DONE" not in t:
        marks.append("no-LD-BATTERY-DONE")
    rows = rows_of(ledger) if os.path.exists(ledger) else []
    capped = [f"{a} s{s} r{rp}" for (c, a, s, rp), v in plan_slots(rows).items() if all(x["status"] != "VALID" for x in v)]
    if capped:
        marks.append("slots-without-a-valid-row=" + ",".join(capped))
    fso = fs_over_rows(rows)      # a STOP on every seat-S row of every table stage (any S arm, a void included): the stage label withholds HOLDS (stage_label); M and B rows are only reported
    if fso:
        marks.append("STOP-fs_over>0=" + ",".join(x.replace(" ", "/") for x in fso))
    print("STOPS-REJOIN " + (" ".join(marks) if marks else "none"), file=out)
    return 0


CPU_BOUND = 1.12            # L1: stage R's median client CPU per GB, the arm over BL (the old main machine), at most this
GOODPUT_BOUND = 0.95        # L2: stage R's median goodput, the arm over BL, at least this
COLLAPSE_FRAC = 0.5         # L4: no valid row of the arm in stage R below this fraction of BL's median goodput


def _stage_texts(paths):
    return [_read(p) for p in paths]


def _kv(s):
    return dict(re.findall(r"(\w+)=(\S+)", s))


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _legs(rs, texts, arm_re, who):
    """-> {L1..L4: (HOLDS | FAILS | UNKNOWN, detail)} for ONE arm (`S` or `M`): L1 client CPU per GB against BL, L2 Realtime goodput against BL, L3 every valid row of the arm completes (stage T's transfers, which run on S, count for
    both arms; stage R's rows; the outage stages' `complete`), L4 no valid stage R row of the arm below COLLAPSE_FRAC x BL's median goodput."""
    out = {}
    pre = who.lower()
    cpu = rs.get("cpu", {})
    x = _num(cpu.get(f"{pre}_over_bl"))
    out["L1"] = ("UNKNOWN" if x is None else ("HOLDS" if x <= CPU_BOUND else "FAILS"), f"client CPU per GB median {who}/BL={cpu.get(pre + '_over_bl', 'NA')} (bound {CPU_BOUND}), S/M={cpu.get('s_over_m', 'NA')} reported")
    gp = rs.get("goodput" if who == "S" else "goodput_m", {})
    r = _num(gp.get("ratio"))
    out["L2"] = ("UNKNOWN" if r is None else ("HOLDS" if r >= GOODPUT_BOUND else "FAILS"), f"Realtime goodput median {who}/BL={gp.get('ratio', 'NA')} (bound {GOODPUT_BOUND}) over {gp.get('pairs', 0)} pairs")
    bad, unread = [], []
    for st in pr.SESSION[pr.SESSION_NAME]:
        if st == pr.R_STAGE:
            l3 = rs.get("l3", {})
            nv, ni = _num(l3.get(pre + "_valid")), _num(l3.get(pre + "_incomplete"))
            if nv is None or nv < 1:
                unread.append(st)
            elif ni:
                bad.append(f"{st}: {int(ni)} of {int(nv)} valid {who} rows did not complete")
            continue
        cl = []
        for tx in texts:
            if st == pr.T_STAGE:      # every S transfer finished (stage T runs seats B and S): reps_done a/b with a == b on each S invocation (the relative `completes` clause would pass a rep both seats lost)
                cl += [("S transfers", "ok" if (a_ == b_ and int(b_) > 0) else "FAIL") for a_, b_ in re.findall(r"^REJOINROW stage=t seat=S hint=\S+ reps_done=(\d+)/(\d+) ", tx, re.M)]
            else:      # the VALID rows of the arm only: a row voided post hoc keeps its clauses in the score file
                valid = set(re.findall(r"^REJOINROW stage=%s arm=(\S+) s(\S+) r(\S+) status=VALID " % st, tx, re.M))
                cl += [(a_, v_) for a_, sd_, rp_, v_ in re.findall(r"^REJOINCLAUSE stage=%s arm=(%s\S*) s(\S+) r(\S+) complete=(ok|FAIL|UNKNOWN) " % (st, arm_re), tx, re.M) if (a_, sd_, rp_) in valid]
        if not cl:
            unread.append(st)
        for wh, v in cl:
            if v == "FAIL":
                bad.append(f"{st}: {wh} did not complete")
            elif v != "ok":
                unread.append(f"{st}:{wh}")
    out["L3"] = ("FAILS" if bad else ("UNKNOWN" if unread else "HOLDS"), ("; ".join(bad) or ("unread: " + ",".join(sorted(set(unread))) if unread else f"every valid {who} row completed (T's S transfers, R without dnf, outage `complete`)")))
    l4 = rs.get("l4", {})
    col, fl = _num(l4.get("collapse" if who == "S" else "m_collapse")), _num(l4.get("floor"))
    out["L4"] = ("UNKNOWN" if col is None or fl is None else ("HOLDS" if col == 0 else "FAILS"), f"valid {who} rows of stage R below {COLLAPSE_FRAC} x BL's median goodput ({l4.get('floor', 'NA')} Mbit/s): {l4.get('collapse' if who == 'S' else 'm_collapse', 'NA')}")
    return out


def _aggregate(labels):
    """The session label of a list of stage labels (None = unread): REFUTED if any is; else UNKNOWN if any is not one this scorer prints (a name the aggregator does not know is never HOLDS) or a scorer fault; else NOT SHOWN if a stage
    is unread or reads NOT SHOWN (GUARD-BLIND outranks it); else GUARD-BLIND, else HOLDS."""
    vals = [x for x in labels if x is not None]
    if "REFUTED" in vals:
        return "REFUTED"
    if any(v not in LABELS for v in vals):
        return "UNKNOWN"
    if len(vals) != len(labels) or "NOT SHOWN" in vals:
        return "NOT SHOWN" if "GUARD-BLIND" not in vals else "GUARD-BLIND"
    return "GUARD-BLIND" if "GUARD-BLIND" in vals else "HOLDS"


def promotion(texts, rejoin_label, tsend_label, r_label, t_only_refuted=False):
    """-> (legs_M, legs_S, rejoin, tsend, why). The REJOIN legs L1-L4 are read on the arm M (rejoin-fix2: the rejoin decision), T-send's on the arm S, each against BL (the old main machine).
    rejoin = NO-MERGE if REJOINFINAL is REFUTED or a leg on M fails; ASK if REJOINFINAL is a label this scorer does not print or a leg on M is UNKNOWN; else MERGE. Stage T runs on B and S only, so where stage T is the
    ONLY REFUTED input to REJOINFINAL (`t_only_refuted`) or the only failing part of L3 on M, a T-send-only failure must not block rejoin-fix2: rejoin = ASK there (unless another input says NO-MERGE).
    tsend = NO-MERGE if TSENDFINAL or stage R is REFUTED or a leg on S fails; MERGE iff rejoin is MERGE, TSENDFINAL is not REFUTED, stage R HOLDS and every leg on S holds; else ASK."""
    rs = {}
    for tx in texts:
        for ln in tx.splitlines():
            m = re.match(r"RSTAGE (\w+) (.*)$", ln)
            if m:
                rs[m.group(1)] = _kv(m.group(2))
    lm, ls = _legs(rs, texts, "M", "M"), _legs(rs, texts, "S", "S")
    vs = [v for v, _ in ls.values()]
    l3_t_only = lm["L3"][0] == "FAILS" and all(p_.startswith(f"{pr.T_STAGE}: ") for p_ in lm["L3"][1].split("; "))
    vm_hard = [v for k, (v, _) in lm.items() if not (k == "L3" and l3_t_only)]
    vm = [v for v, _ in lm.values()]
    if (rejoin_label == "REFUTED" and not t_only_refuted) or "FAILS" in vm_hard:
        rj, why = "NO-MERGE", ("REJOINFINAL is REFUTED" if rejoin_label == "REFUTED" and not t_only_refuted else "a rejoin leg fails on M")
    elif t_only_refuted or l3_t_only:
        rj, why = "ASK", "stage T (run on B and S' only) is the only " + ("REFUTED input to REJOINFINAL" if t_only_refuted else "failing part of L3 on M") + ": a T-send-only failure cannot be told from a rejoin one"
    elif rejoin_label == "UNKNOWN" or "UNKNOWN" in vm:
        rj, why = "ASK", ("a stage label this scorer does not print (a scorer fault)" if rejoin_label == "UNKNOWN" else "a leg on M could not be read")
    else:
        rj, why = "MERGE", "no REJOINFINAL REFUTED and L1-L4 hold on M"
    if tsend_label == "REFUTED" or r_label == "REFUTED" or "FAILS" in vs:
        ts = "NO-MERGE"
    elif rj == "MERGE" and r_label == "HOLDS" and "UNKNOWN" not in vs and tsend_label in LABELS:
        ts = "MERGE"
    else:
        ts = "ASK"
    return lm, ls, rj, ts, why


def final(paths, out=sys.stdout, session=pr.SESSION_NAME):
    """The session lines from the stage score files. Each outage stage prints two labels (`arm=M`: the rejoin decision, `arm=S`: T-send's outage reading); a stage line without `arm=` at an outage stage is the old format and reads
    UNKNOWN. REJOINFINAL = stage T + the M labels of the four outage stages; TSENDFINAL = stage R + the S labels. Then RJFIX-SUMMARY / CAPFIX-SUMMARY, the PROMOTION legs L1-L4 on M (PROMOTION) and on S (PROMOTION-S) and the MERGE-RULE."""
    texts = _stage_texts(paths)
    if pr.FO_SESSION:
        return final_fo(texts, out, session)
    if pr.OW_SESSION:
        return final_ow(texts, out, session)
    if pr.HS_SESSION:
        return final_hs(texts, out, session)
    if pr.OWNER_LINES:
        return final_owner(texts, out, session)
    lab, fixw, capw, routew = {}, {}, {}, {}
    for tx in texts:
        for ln in tx.splitlines():      # a stage that never started (ABORT-BUDGET) has no score file: it reads UNREAD, never HOLDS
            m = re.match(r"REJOINSTAGE stage=(\S+) (?:arm=(\S+) )?(.+?)(?: -- .*)?$", ln)
            if m:
                st, arm, lb = m.group(1), m.group(2), m.group(3).strip()
                if st in (pr.T_STAGE, pr.R_STAGE):
                    lab[(st, None)] = lb
                else:
                    lab[(st, arm if arm in ("M", "S") else "?")] = lb if arm in ("M", "S") else "UNKNOWN"
            m = re.match(r"ABORT-SCORE stage=(\S+)", ln)
            if m:
                for a_ in (None, "M", "S"):
                    lab[(m.group(1), a_)] = "ABORT-SCORE"
            m = re.match(r"RJFIX(-M)? stage=(\S+) witness=(\S+)", ln)
            if m:
                fixw[(m.group(2), "M" if m.group(1) else "S")] = m.group(3)
            m = re.match(r"ROUTE stage=(\S+) seat=(\S+) .* reading=(\S+)", ln)
            if m:
                routew[m.group(2)] = m.group(3)
            m = re.match(r"CAPFIX stage=(\S+) witness=(\S+)", ln)
            if m:
                capw[m.group(1)] = m.group(2)
    outage = [s for s in pr.SESSION[session] if s not in (pr.T_STAGE, pr.R_STAGE)]

    def seat_label(st, seat):
        return "UNKNOWN" if ((st, "?") in lab and (st, seat) not in lab) else lab.get((st, seat))

    m_labels = [lab.get((pr.T_STAGE, None))] + [seat_label(s, "M") for s in outage]
    s_labels = [lab.get((pr.R_STAGE, None))] + [seat_label(s, "S") for s in outage]
    rj_lab, ts_lab = _aggregate(m_labels), _aggregate(s_labels)
    print(f"REJOINFINAL {rj_lab} t={m_labels[0] or 'UNREAD'} " + " ".join(f"{s}={m_labels[1 + i] or 'UNREAD'}" for i, s in enumerate(outage)), file=out)
    print(f"TSENDFINAL {ts_lab} r={s_labels[0] or 'UNREAD'} " + " ".join(f"{s}={s_labels[1 + i] or 'UNREAD'}" for i, s in enumerate(outage)), file=out)
    for seat in ("M", "S"):
        print(f"RJFIX-SUMMARY seat={seat} " + " ".join(f"{s}={fixw.get((s, seat), 'UNREAD')}" for s in outage), file=out)
    print("CAPFIX-SUMMARY " + " ".join(f"{s}={capw.get(s, 'UNREAD')}" for s in outage), file=out)
    t_only = rj_lab == "REFUTED" and m_labels[0] == "REFUTED" and "REFUTED" not in m_labels[1:]
    lm, ls, rj, ts, why = promotion(texts, rj_lab, ts_lab, lab.get((pr.R_STAGE, None)), t_only)
    if routew.get("M") == "ASK" and rj == "MERGE":      # amendment 1's tripwire: most of M's O1s c2s rows came back by client swap, not revival
        rj, why = "ASK", "O1s c2s route tripwire on M: more than half of its rows returned by client swap"
    if (routew.get("S") == "ASK" or rj != "MERGE") and ts == "MERGE":
        ts = "ASK"
    for k in ("L1", "L2", "L3", "L4"):
        print(f"PROMOTION L{k[1]} {lm[k][0]} {lm[k][1]}", file=out)
    for k in ("L1", "L2", "L3", "L4"):
        print(f"PROMOTION-S L{k[1]} {ls[k][0]} {ls[k][1]}", file=out)
    print("ROUTE-SUMMARY " + " ".join(f"seat={sd_}:{routew.get(sd_, 'UNREAD')}" for sd_ in ("M", "S")), file=out)
    print(f"MERGE-RULE rejoin={rj} tsend={ts} ({why})", file=out)
    return 0


def final_owner(texts, out, session):
    """Session rejoin-4 (registration 3): REJOINFINAL over M's O1v label; the promotion lines L1-L4 on M carried from session rj3 (the same VM seat sha: no stage R here); MERGE-RULE rejoin = MERGE iff O1v HOLDS
    (the carried lines hold), NO-MERGE iff it is REFUTED, else ASK."""
    lab, fixw, capw = {}, {}, {}
    for tx in texts:
        for ln in tx.splitlines():
            m = re.match(r"REJOINSTAGE stage=(\S+) arm=M (.+?)(?: -- .*)?$", ln)
            if m:
                lab[m.group(1)] = m.group(2).strip()
            m = re.match(r"ABORT-SCORE stage=(\S+)", ln)
            if m:
                lab[m.group(1)] = "ABORT-SCORE"
            m = re.match(r"RJFIX-M stage=(\S+) witness=(\S+)", ln)
            if m:
                fixw[m.group(1)] = m.group(2)
            m = re.match(r"CAPFIX stage=(\S+) witness=(\S+)", ln)
            if m:
                capw[m.group(1)] = m.group(2)
    stages = list(pr.SESSION[session])
    labels = [lab.get(s_) for s_ in stages]
    agg = _aggregate(labels)
    print(f"REJOINFINAL {agg} " + " ".join(f"{s_}={lab.get(s_) or 'UNREAD'}" for s_ in stages), file=out)
    print("RJFIX-SUMMARY seat=M " + " ".join(f"{s_}={fixw.get(s_, 'UNREAD')}" for s_ in stages), file=out)
    print("CAPFIX-SUMMARY " + " ".join(f"{s_}={capw.get(s_, 'UNREAD')}" for s_ in stages), file=out)
    for k, d in CARRIED_PROMOTION:
        print(f"PROMOTION {k} HOLDS (carried from session rj3, seat M sha 648c900d...) {d}", file=out)
    rj, why = ("MERGE", "O1v HOLDS under the owner's lines and L1-L4 on M hold (rj3)") if agg == "HOLDS" else (("NO-MERGE", "REJOINFINAL is REFUTED") if agg == "REFUTED" else ("ASK", f"REJOINFINAL reads {agg}"))
    print(f"MERGE-RULE rejoin={rj} ({why})", file=out)
    return 0


def final_fo(texts, out, session):
    """Session rejoin-6 (the stalled-leg term): REJOINFINAL over M's O2 label, the FOSUM lines of both arms; MERGE-RULE rejoin-failover is REPORTED (the registration asks no merge decision of this stage alone)."""
    lab, sums = {}, []
    for tx in texts:
        for ln in tx.splitlines():
            m = re.match(r"REJOINSTAGE stage=(\S+) arm=M (.+?)(?: -- .*)?$", ln)
            if m:
                lab[m.group(1)] = m.group(2).strip()
            m = re.match(r"ABORT-SCORE stage=(\S+)", ln)
            if m:
                lab[m.group(1)] = "ABORT-SCORE"
            if ln.startswith("FOSUM "):
                sums.append(ln)
    stages = list(pr.SESSION[session])
    agg = _aggregate([lab.get(s_) for s_ in stages])
    print(f"REJOINFINAL {agg} " + " ".join(f"{s_}={lab.get(s_) or 'UNREAD'}" for s_ in stages), file=out)
    for ln in sums:
        print(ln, file=out)
    rj = "MERGE" if agg == "HOLDS" else ("NO-MERGE" if agg == "REFUTED" else "ASK")
    print(f"MERGE-RULE rejoin-failover={rj} (O2a {agg}; reported: the stage's recovery clause on M, the core stages are the other session)", file=out)
    return 0


def final_ow(texts, out, session):
    """Session rejoin-7 (the acceptor's DEAD close): REJOINFINAL over M's O1s and O1h labels, the OWSUM and OWPAIR lines; MERGE-RULE rejoin-oneway = MERGE unless the aggregate is REFUTED (the owner's rule; NOT SHOWN / UNKNOWN do not block; the off-Bulk core session carries the other merge condition)."""
    lab, sums = {}, []
    for tx in texts:
        for ln in tx.splitlines():
            m = re.match(r"REJOINSTAGE stage=(\S+) arm=M (.+?)(?: -- .*)?$", ln)
            if m:
                lab[m.group(1)] = m.group(2).strip()
            m = re.match(r"ABORT-SCORE stage=(\S+)", ln)
            if m:
                lab[m.group(1)] = "ABORT-SCORE"
            if ln.startswith(("OWSUM ", "OWPAIR ", "OWCOST ")):
                sums.append(ln)
    stages = list(pr.SESSION[session])
    agg = _aggregate([lab.get(s_) for s_ in stages])
    print(f"REJOINFINAL {agg} " + " ".join(f"{s_}={lab.get(s_) or 'UNREAD'}" for s_ in stages), file=out)
    for ln in sums:
        print(ln, file=out)
    rj = "NO-MERGE" if agg == "REFUTED" else "MERGE"      # the owner's rule: merge unless refuted; NOT SHOWN / UNKNOWN / blind readings are reported, they do not block
    note = "" if agg == "HOLDS" else (" (a REFUTED stage blocks)" if agg == "REFUTED" else "; the reading is not a refutation: reported, not blocking")
    print(f"MERGE-RULE rejoin-oneway={rj} (O1s and O1h {agg}{note}; the off-Bulk core session carries the other merge condition and is separate)", file=out)
    return 0


def final_hs(texts, out, session):
    """Session rejoin-5: REJOINFINAL over M's O1v label (the owner's lines), the HSPRED line, then MERGE-RULE rejoin-hs: MERGE iff both HOLD, NO-MERGE iff either is REFUTED, else ASK. No carried promotion lines."""
    lab, hsl, hs_label_ = {}, None, None
    for tx in texts:
        for ln in tx.splitlines():
            m = re.match(r"REJOINSTAGE stage=(\S+) arm=M (.+?)(?: -- .*)?$", ln)
            if m:
                lab[m.group(1)] = m.group(2).strip()
            m = re.match(r"ABORT-SCORE stage=(\S+)", ln)
            if m:
                lab[m.group(1)] = "ABORT-SCORE"
            m = re.match(r"HSPRED stage=o1v (HOLDS|REFUTED|NOT SHOWN)\b", ln)
            if m:
                hsl, hs_label_ = ln, m.group(1)
    stages = list(pr.SESSION[session])
    agg = _aggregate([lab.get(s_) for s_ in stages])
    print(f"REJOINFINAL {agg} " + " ".join(f"{s_}={lab.get(s_) or 'UNREAD'}" for s_ in stages), file=out)
    print(hsl or "HSPRED stage=o1v UNREAD", file=out)
    hs = hs_label_ or "UNREAD"
    if agg == "HOLDS" and hs == "HOLDS":
        rj, why = "MERGE", "O1v HOLDS under the owner's lines and HSPRED HOLDS"
    elif "REFUTED" in (agg, hs):
        rj, why = "NO-MERGE", f"REJOINFINAL {agg}, HSPRED {hs}"
    else:
        rj, why = "ASK", f"REJOINFINAL {agg}, HSPRED {hs}"
    print(f"MERGE-RULE rejoin-hs={rj} ({why})", file=out)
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
    if stage == pr.R_STAGE:
        return srr.row_cmd(a)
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
        try:
            return score(a[0], a[1])
        except Exception as e:      # a scorer fault is its own abort (ABORT-SCORE), never a label: the aggregator reads the line as UNKNOWN
            print(f"ABORT-SCORE stage={pr.PLAN_STAGE.get(a[0], a[0])} plan={a[0]} {type(e).__name__}: {e}")
            return 4
    if cmd == "stops":
        return stops(a[0], a[1])
    if cmd == "final":
        if a and a[0] in pr.SESSION:      # `final <session> <score files>`: the session whose stages are expected; without it the registered one's
            if a[0] != pr.SESSION_NAME:
                pr.activate(a[0])      # the session's own design (rejoin-4's final has its own shape), whatever RJ_SESSION says
            return final(a[1:], session=a[0])
        return final(a)
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
