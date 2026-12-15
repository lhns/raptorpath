#!/usr/bin/env python3
"""Synthetic rows of the leg-rejoin outage stages (plan_rejoin.py / s_rejoin.py): the logs a perf_rwm_c.sh run with RWM_BLACKOUT leaves, in the real formats
(raptorpath/src/net/diag.rs `[DIAG]` and `[RJ]`, transport/quic.rs rejoin_readout, blackout_inject.py stamps). Used by test_s_rejoin.py and by stubrun_gen.py (the stub run's driver).

    make_row(stage, arm, seed, defects=(), ...) -> dict(drv, cli, srv, blk, rc)

A CLEAN row is the sim's shape (sim_rejoin.rs T3 / short outage): the end the direction names dies at onset + H + 0.4 s, the other end (two-leg stages) H later, the leg is back
0.4-0.5 s after the restore, np_act drops while the leg is dead, coded symbols keep flowing, the store cap returns, the client's rejoin bytes are about 1.25 kB per attempt.
The client prints every 0.2 s, the server every 2 s, on an axis 37.3 s ahead of the client's (the injector maps both onto transfer start).
`defects` (each breaks exactly one thing): noswap (no rejoin swap at the client), otherdeath (the O1s s2c server, not expected to die, shows a death), norj_other, rcfail, nosummary, abort, nostamps, noserver, short, stall, nooutage_rc, nodeath, nonp, noback, lateback, norepair, caplow, bytes, refused, dwellshort, dwelllong,
dnf, forced, bpr (B prints an [RJ] line), cap_other (the np witness only at the other end), rc127 (the driver could not exec: a harness fault),
died (the session dies 6 s after the restore: rc 1, no summary, the blackout executed and the end(s) died as before: a clause failure, not a void),
early / early2 (the engine ends the session at 15 s, before the onset / at 28 s, after the onset but before the death verdict window: rc 1, no summary, the injector TERMed),
capbreak (the client's per-leg `bdp` terms stop adding up to the cap after the return: the structural identity misses), estlate (the outage leg's est=Y comes 6 s after the return), noest (never again), norx (repair is emitted but the receiver's repair-symbol count is flat over the window), nofa (no [RFA] line: the receiver witness is not live), capfixed (the store cap never moves), death2 (a second death
on the leg), leg1death (a death and a generation change on leg 1), gateleak (the client's [GATES] echoes the other arm's RWM_HOFF_GATE value: a leaked env), ccleak (the client's controller echo is the other arm's), srvgateleak (the server's [GATES] gate echoes the other arm's value), npfull (the np line is printed at every end on every tick: np_act = np, the dead leg never reads), nogates (no [GATES] line), gatesdiff (the client's [GATES] differs from the other rows' in a token the arm's env does not set),
fsover (a gate-on arm's [HOFF] reads fs_over > 0), diedin (the session dies INSIDE the blackout, 25 s after the onset: rc 1, no summary, the injector's restore forced by the TERM: the B arm of o1v, the engine's
expected death without rejoin),
cands2 (an S or M row's client [RJ] shows cands:2 on leg 0: the rejoin-fix gauge saw a second candidate), revive (both ends return on the OLD generation: gen 0, swaps 0, deaths 1: the O1v revival),
cnodie (O2s: the client never dies; its leg lives through the outage), s2cdeath (O1s s2c: the server dies once too), cands2pre (the second candidate shows DURING the blackout: not counted), cands2 shows it
after the restore, tsendleak (an M / B row prints a ` tsend=` token), notsend (an S row prints none), fsover applies to any gate-on arm.
Session rejoin-5 (plan_rejoin.HS_SESSION): at o1v both seats print `[RJ]` (B is main, which rejoins), the restore's phase on the client's attempt grid is the model's (onset - 18.89) mod 2, a row recovers on its seat's own ladder
(M: the candidate's rtt0 12 ms, with the handshake gauges and the `rejoin QUIC handshake` log line; B: BASE's 0.333 s, no gauges) 0.03 s after the rung that lands.
The injector's neighbour pin is stamped on those rows too (`[NEIGHPIN]` at the start, one `[NEIGH] ... state=PERMANENT` per end at the restore); defects neighstale (the client's entry STALE), neighfailed (the server's FAILED), neighmissing (no `[NEIGH]` line).
Seats: B prints no `[RJ]`; M and S print `[RJ]` with cands / displaced; S's client [SPAN] lines carry the T-send gauge (` tsend=x<x>/h<ms>/s<ms>`). Stage R rows come from make_row_r (below).
Every row prints a [GATES] line and the controller echo on both ends (RWM_HOFF_GATE=0 and quinn's stock BBR on the legacy override SG, the shipped default, gate 1 and burst-robust BBR, elsewhere), the gate-on arms print [HOFF] gate=on lines, and the server (the receiver of a c2s transfer) prints [RFA].
np_act is below np only while the end's own leg is dead (an end that never dies keeps np_act): at O1s c2s (D = 8 s) the server, which prints every 2 s, shows ONE low line (the death tick) and the client none, as in the sim logs (rvoutage c2s8-*.log).
"""
import datetime
import statistics

W0 = 1_000_000.0          # wall time of transfer start
SRV_AXIS = 37.3           # the server's t axis is this far ahead of the client's
CLI_DT, SRV_DT = 0.2, 2.0
LEG_KEYS = ("gen", "deaths", "attempts", "abandoned", "rj_bytes", "swaps", "swap_live", "incomings", "drained", "unread_dropped")
OPT_KEYS = ("cands", "displaced")      # the rejoin-fix gauges: printed by the M and S seats only (a B build has no `[RJ]` at all)
RJ_SEATS = ("M", "S")
HS_KEYS = ("hs_rtt0", "hs_us", "hs_max_us", "rtt0_lo", "rtt0_hi", "rtt0_cold", "hs_tx")      # session rejoin-5: the candidate's handshake gauges (printed by seat M only)
HS_R0_US = 12000      # the stub candidate's leg srtt (the rtt0 it starts the handshake with)
HS_LAG_S = 0.08       # the swapping attempt's real start lags its grid tick by this much (the owner's wake latency): both ladders run from the real start (ph_real = grid phase - lag, negative for a restore that precedes it)
HS_SETTLE_S = 0.03                     # the stub's handshake time after the rung that lands (a row's e = ret_c - W reads this)


def pr_dgrams(r0_us):
    import s_rejoin
    return s_rejoin.hs_dgrams(r0_us)


def _diag(t, ln, cap, src, cum_b, np_, npa, terms=""):
    return (f"[DIAG] t={t:.1f}s win={ln}/{cap} paused=0% good=5.8Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src={src:.0f}sym/s cod=10sym/s cum={cum_b + 1000}/{cum_b}/{cum_b + 1000} "
            f"sidle=0ms/0/mx0ms cwnd=20 infl=0 np={np_} np_act={npa} rtt=10.0ms bdp100=100sym sweeps=0 retx=0 gapdrop=0 nbud=10 xattr=0/0" + terms)


def _terms(cap, np_, leg, dead_phase, est_y, bump=0):
    """The client's per-leg `p<i>:infl=../bdp<a_i>(cap0) .. est=Y|n` terms of a real [DIAG] line (diag.rs), consistent with the store law: cap = 1.05 * (sum of the live legs' bdp terms); the outage leg's term is a
    dead decoy (50) and left out of the sum while the leg is dead. `bump` breaks the identity on the legs that count (the capbreak defect)."""
    live = [i for i in range(np_) if not (dead_phase and i == leg)]
    tot = cap / 1.05
    share = {i: round(tot) for i in live}
    if len(live) == 2:
        share = {live[0]: round(0.4 * tot), live[1]: round(tot) - round(0.4 * tot)}
    out = ""
    for i in range(np_):
        b = share.get(i, 50) + (bump if i in live else 0)
        e = "Y" if (i != leg or est_y) else "n"
        out += f" p{i}:infl=1/sinfl=0/bdp{b}(cap0) sout=0 khr=1.00 btlbw=1000 est={e} pl=0.0000"
    return out


def _rj(t, leg0, refused, leg1=None):
    """One `[RJ]` line. The cands / displaced fields are printed only when leg 0 carries them (the M and S seats; a B build has neither, and the scorer reads their absence as None)."""
    keys = LEG_KEYS + (OPT_KEYS if "cands" in leg0 else ()) + (HS_KEYS if "hs_rtt0" in leg0 else ())

    def one(i, d):
        return f" leg{i}=" + ",".join(f"{k}:{d.get(k, 0)}" for k in keys)
    zero = dict.fromkeys(LEG_KEYS, 0)
    return f"[RJ] t={t:.1f}s" + one(0, leg0) + one(1, leg1 or zero) + f" refused={refused}"


def _gates(gate, extra=""):
    return f"[GATES] RWM_STORE=1 RWM_DIAG=1 RWM_HOFF_GATE={gate} RWM_PERF_RATE_MBIT=6 RWM_PERF_BURST=0{extra}"


STOCK_LINE = "[2m2026-11-12T10:00:00Z[0m INFO quinn congestion controller: BBR (RWM_QUIC_CC=bbr; the legacy default, overridden by the bbr_rs default, ADR-0086)"
BRS_LINE = "[2m2026-11-12T10:00:00Z[0m INFO burst-robust BBR (in-tree controller, interval-guarded per-flight rate sampler — ADR-0061 family)"


def _hoff(t, hand_bind=0.12, fs_over=0):
    return f"[HOFF] t={t:.1f}s gate=on owner_timer_wakes=0 probe_acks=3 p0[B=1/2/3 n=10 dgq=0 hand_bind={hand_bind:.2f} spare_i=0] fs_over={fs_over}"


def _rfa(rep_n, fill_coded):
    return (f"[RFA] gen=1 fires=3 false=0 false_frac=0.0000 fill_coded={fill_coded} fill_src=1 dup_src=0 preempt_src=0 src_n=1000 rep_n={rep_n} "
            f"nu_recv=0.00300 fa_class=0.0100 rep_redundant=0 late_after_aban=0")


def make_row(stage, arm, seed="101", defects=(), onset=None, dur=None, direction=None, rho="1", row_end=None, np_total=None, rep=1):
    import plan_rejoin as pr
    d = set(defects)
    seat = pr.arm_seat(arm)
    RJ_SEATS = ("M", "S", "B") if pr.HS_SESSION else ("M", "S")      # the seats that print `[RJ]` in the active session (rejoin-5: main rejoins)
    hs = pr.HS_SESSION and stage == "o1v" and seat in ("M", "B")      # rejoin-5's rows recover on their seat's own ladder
    r0 = HS_R0_US / 1e6 if seat == "M" else pr.R0_BASE
    leg, dir_, on_p, dur_p, _rho, rtt = pr.spec_of(stage, arm, rep)
    onset = on_p if onset is None else onset      # the row's own jittered onset and duration (plan_rejoin.jitter) unless a test sets them
    direction = direction or dir_
    dur = dur_p if dur is None else dur
    if "dwellshort" in d:        # the blackout ends within 0.5 s of the server's death verdict: its np_act returns almost at once after the verdict (below H - 2 ticks)
        dur = pr.H_S + 0.3
    restore = onset + dur
    nleg = len(pr.CELL_LEGS[pr.STAGE_CELL[stage]])
    np_ = np_total or nleg
    first = "s" if direction == "c2s" else "c"           # the end the direction names dies first
    other = "c" if first == "s" else "s"
    two_end = stage in ("o2", "o2s", "o1v")      # o1v (c2s, D = 27 s): the client's liveness expires too, both ends die and swap
    no_swap_end = {"s"} if (stage in ("o1s", "o1h") and direction == "c2s") else set()      # the sim's truth: the O1s c2s dead end (server) returns with NO swap (gen 0, swaps 0), and the client prints no [RJ] at all
    if "noswap" in d:
        no_swap_end = no_swap_end | {"c"}
    if "revive" in d:      # the O1v revival: both ends come back on the old generation (no swap)
        no_swap_end = no_swap_end | {"c", "s"}
    death = {first: onset + pr.H_S + 0.4}
    if two_end:
        death[other] = death[first] + pr.H_S
    back = {"c": restore + 0.5, "s": restore + 0.4}
    if "lateback" in d:
        back = {"c": restore + 4.8, "s": restore + 5.0}
    if "dwellshort" in d:        # the server returns almost at once after its death verdict (below H - 2 ticks)
        back["s"] = death["s"] + 0.5 if "s" in death else back["s"]
    if "dwelllong" in d:
        back["s"] = (death["s"] + 14.0) if "s" in death else back["s"]
    if hs:      # the restore falls (onset - 18.89) mod 2 into the client's attempt (the registered model); the client's wait is its seat's ladder at that phase, then the handshake
        ph_t = (onset - pr.HS_PH_ORIGIN) % pr.T_A_S
        death["c"] = restore - ph_t - 14.0
        ph_real = ph_t + 0.02 - HS_LAG_S      # the injector's restore stamp is 0.02 s after the planned one
        wait = pr.hs_wait(ph_real, r0)
        hs_us = round((ph_real + wait + HS_SETTLE_S) * 1e6)      # the engine's handshake time: from the attempt's real start to the rung that landed, plus the handshake
        back = {"c": restore + 0.02 + wait + HS_SETTLE_S, "s": restore + 0.02 + wait + HS_SETTLE_S - 0.01}
    if "nodeath" in d:
        death.pop(first, None)
    if "cnodie" in d:      # O2s on the VM: the restore precedes the client's verdict, the client never dies (no [RJ] death, np_act never drops)
        death.pop("c", None)
    if "c2sdial" in d and stage == "o1s" and direction == "c2s":      # amendment 1 (rehearsal rj3r S' s715): the old connection misses its PTO rung, the client dies after its own H of silence
        death["c"] = restore + (1.2 if "c2searly" in d else 5.3)      # (or too early: c2searly) and dials; both ends back by the client's swap 31 ms later, the server's read on its 2 s cadence
        back = {"c": death["c"] + 0.05, "s": death["c"] + 0.05}
    if "s2cdeath" in d and stage == "o1s" and direction == "s2c":      # O1s s2c at D = 12: the server dies too (4 s after the client's verdict), once, and returns after the restore
        death["s"] = death["c"] + 4.0
    end = row_end if row_end is not None else (15.0 if "early" in d else (28.0 if "early2" in d else (45.0 if "short" in d else (restore + 6.0 if "died" in d else (onset + 25.0 if "diedin" in d else 112.0)))))
    if "stall" in d:
        pass
    blk = []
    gate = pr.GATE_ARM if pr.arm_gate(arm) else pr.GATE_DEFAULT
    cli_gate = ("1" if gate == "0" else "0") if "gateleak" in d else gate
    cli = ['{"seconds":0.01,"warmup":true}']
    srv = []
    cc_line = STOCK_LINE if pr.arm_gate(arm) else BRS_LINE
    other_cc = BRS_LINE if pr.arm_gate(arm) else STOCK_LINE
    cli.insert(0, other_cc if "ccleak" in d else cc_line)
    srv.append(cc_line)
    if "nogates" not in d:
        cli.insert(0, _gates(cli_gate).replace("RWM_STORE=1", "RWM_STORE=0") if "gatesdiff" in d else _gates(cli_gate))
        srv.insert(0, _gates(("1" if gate == "0" else "0") if "srvgateleak" in d else gate))
    ends = {"c": [], "s": []}
    cli_t = [round(CLI_DT * k, 3) for k in range(1, int(end / CLI_DT) + 1)]
    srv_t = [round(SRV_DT * k + 1.0, 3) for k in range(0, int(end / SRV_DT))]
    cum = {"c": 0, "s": 0}
    prev_dwell_c = None
    for e, ticks in (("c", cli_t), ("s", srv_t)):
        lines = []
        cum_b = 0
        att_prev = 0
        for tk in ticks:
            dead_t = death.get(e)
            back_t = back[e] if (dead_t is not None and "noback" not in d) else None
            dead = dead_t is not None and tk >= dead_t and (back_t is None or tk < back_t)
            came = back_t is not None and tk >= back_t
            # np_act reads below np only while THIS end's leg is dead (its death verdict to its return): the sim's shape. An end that never dies keeps np_act (O1s c2s: the client none, the server one line, the death tick).
            sat = dead_t is not None and ((onset + 2.0) if "dwellshort" in d else dead_t) <= tk < ((restore if "dwellshort" in d else back_t + 0.2) if back_t is not None else restore + 30.0)
            if "nonp" in d:
                sat = False
            if "cap_other" in d and e == first:
                sat = False
            npa = (np_ - 1 if np_ > 1 else 0) if sat else np_
            cap = 800
            if "capfixed" not in d and onset <= tk and (dead or (dead_t is not None and tk < dead_t)) and tk >= onset + 1.0:
                cap = 400
            if came and "caplow" in d and "capfixed" not in d:
                cap = 500 if tk < back_t + 30 else 800
            src = 700.0
            if "stall" in d and 4.0 <= tk <= 7.0:
                src = 0.0
            if e == "c":
                flat = "norepair" in d and (death.get("c") is not None) and (death["c"] + 1.5 <= tk <= restore)
                if not flat:
                    cum_b += 8
            lines.append((tk, cap, src, cum_b, npa, dead, came, dead_t, back_t))
        ends[e] = lines
    # client log
    for tk, cap, src, cum_b, npa, dead, came, dead_t, back_t in ends["c"]:
        # a synthetic shape (the R2 VM rows read est=Y on every line): est=n from the death verdict until 1 s after the return; `estlate` 6 s, `noest` never again
        est_y = not (dead_t is not None and tk >= dead_t and ("noest" in d or tk < (back_t if back_t is not None else 1e9) + (6.0 if "estlate" in d else 1.0)))
        bump = 40 if ("capbreak" in d and came and npa == np_) else 0
        cli.append(_diag(tk, min(cap, 790), cap, src, cum_b, np_, npa, _terms(cap, np_, leg, npa < np_, est_y, bump)))
        if seat in RJ_SEATS and dead_t is not None and tk >= dead_t:
            att = 0 if "bytes_" in d else int(max(0.0, ((back_t if (back_t and tk >= back_t) else tk) - dead_t) / pr.T_A_MS * 1000.0))
            bts = 1250 * att * (65 if "bytes" in d else 1)
            leg0 = dict.fromkeys(LEG_KEYS, 0)
            sw = 1 if (came and "c" not in no_swap_end) else 0
            leg0.update(gen=sw, deaths=2 if ("death2" in d and came and tk > back_t + 1.0) else 1, attempts=att, rj_bytes=bts, swaps=sw, swap_live=sw, cands=2 if (("cands2" in d and came) or "cands2pre" in d) else 1, displaced=0)
            if hs and seat == "M":
                leg0.update(hs_rtt0=HS_R0_US, hs_us=hs_us if sw else 0, hs_max_us=hs_us if sw else 0, rtt0_lo=0, rtt0_hi=0, rtt0_cold=0, hs_tx=att * pr_dgrams(HS_R0_US) * 1200)
            leg1 = None
            if "leg1death" in d and tk > death.get(first, 0) + 1.0:
                leg1 = dict.fromkeys(LEG_KEYS, 0)
                leg1.update(deaths=1, gen=1)
            cli.append(_rj(tk, leg0, 1 if "refused" in d else 0, leg1))
        elif seat == "B" and "bpr" in d and tk > 50:
            cli.append(_rj(tk, dict.fromkeys(LEG_KEYS, 0), 0))
        if gate == pr.GATE_DEFAULT and int(round(tk * 5)) % 10 == 0:
            cli.append(_hoff(tk, fs_over=3 if "fsover" in d else 0))
        if int(round(tk * 5)) % 25 == 0:      # a [SPAN] line every 5 s: the T-send gauge only on the S seat
            cli.append(_span(tk, 1.0, tsend=(seat == "S" and "notsend" not in d) or ("tsendleak" in d and seat != "S") or (pr.HS_SESSION and seat in ("M", "B"))))
    # server log
    rx_n = rx_fc = 0
    for tk, cap, src, cum_b, npa, dead, came, dead_t, back_t in ends["s"]:
        srv.append(_diag(tk + SRV_AXIS, 100, 1000, 0.0, 0, np_, npa))
        if direction == "c2s" and "nofa" not in d:      # the receiver of a c2s transfer: [RFA] counters (repair symbols that arrived, seqs rebuilt from coded repair), rising unless norx
            flat = "norx" in d and death.get("c") is not None and death["c"] - 2.0 <= tk <= restore + 1.0
            if not flat:
                rx_n += 40
                rx_fc += 5
            srv.append(_rfa(rx_n, rx_fc))
        if seat in RJ_SEATS and dead_t is not None and tk >= dead_t:
            leg0 = dict.fromkeys(LEG_KEYS, 0)
            sw = 1 if (came and "s" not in no_swap_end) else 0
            leg0.update(gen=sw, deaths=2 if ("death2" in d and came and tk > back_t + 1.0) else 1, rj_bytes=400 if came else 0, swaps=sw, swap_live=sw, incomings=1 if came else 0, cands=1, displaced=0)
            if hs and seat == "M":
                leg0.update(hs_rtt0=HS_R0_US, hs_us=hs_us if sw else 0, hs_max_us=hs_us if sw else 0, rtt0_lo=0, rtt0_hi=0, rtt0_cold=0, hs_tx=0)
            srv.append(_rj(tk + SRV_AXIS, leg0, 0))
        elif seat in RJ_SEATS and stage == "o1s" and direction == "s2c" and tk >= restore + 0.5 and "norj_other" not in d:
            # the O1s s2c server: swaps with deaths 0 (incomings), the optional report-only line
            leg0 = dict.fromkeys(LEG_KEYS, 0)
            leg0.update(gen=1, swaps=1, incomings=4, deaths=1 if "otherdeath" in d else 0, cands=1, displaced=0)
            srv.append(_rj(tk + SRV_AXIS, leg0, 0))
    # the injector's stamps
    calls = [("c2s", "cli%d" % leg)] if direction == "c2s" else [("s2c", "srv%d" % leg)] if direction == "s2c" else [("c2s", "cli%d" % leg), ("s2c", "srv%d" % leg)]
    blk.append(f"[BLACKOUT] start wall={W0:.3f} leg={leg} dir={direction} onset_s={onset:g} dur_s={dur:g}")
    peers = (("cli", f"cli{leg}", f"10.{77 + leg}.0.2", "6e:00:00:00:00:02"), ("srv", f"srv{leg}", f"10.{77 + leg}.0.1", "6e:00:00:00:00:01"))      # the stub pair's addresses (topo_dual.sh's: client .1, server .2)
    if hs:      # rejoin-5: the injector pins the leg's neighbour entries (--neigh-pin) and prints the witness at the restore
        blk += [f"[NEIGHPIN] ns={tag} dev={dev} peer={pip} lladdr={mac} rc=0" for tag, dev, pip, mac in peers]
    for tk, *_ in ends["c"]:
        blk.append(f"[DIAGSEEN] t={tk:.1f} wall={W0 + tk + 0.01:.3f}")
    if "noserver" not in d:
        for tk, *_ in ends["s"]:
            blk.append(f"[DIAGSEEN-S] t={tk + SRV_AXIS:.1f} wall={W0 + tk + 0.02:.3f}")
    for mode, t0 in (("on", onset), ("off", restore)):
        if t0 > end - 1.0 and "short" not in d and "diedin" not in d:
            continue
        if "diedin" in d and mode == "off":
            t0 = end      # the TERM-forced restore at the session's end
        for dr, dev in calls:
            if "short" in d and t0 >= end:
                continue
            rc = 1 if ("nooutage_rc" in d and mode == "on") else 0
            blk.append(f"[BLACKOUT] {mode} dir={dr} dev={dev} wall_before={W0 + t0 - 0.02:.3f} wall_after={W0 + t0 + 0.02:.3f} rc={rc} diag_t={t0:.2f}" + (" forced=1" if (("forced" in d or "diedin" in d) and mode == "off") else ""))
        if hs and mode == "off" and "neighmissing" not in d:      # the [NEIGH] witness at the restore, one line per end (defects: neighstale = the client's entry STALE, neighfailed = the server's FAILED, neighmissing = no line)
            for tag, dev, pip, mac in peers:
                st = "STALE" if (tag == "cli" and "neighstale" in d) else "FAILED" if (tag == "srv" and "neighfailed" in d) else "PERMANENT"
                blk.append(f"[NEIGH] ns={tag} dev={dev} peer={pip} state={st} lladdr={mac if st != 'FAILED' else '-'}")
    if "short" in d or "early" in d or "early2" in d or "diedin" in d:
        blk.append(f"[BLACKOUT] ABORT terminated wall={W0 + end:.3f}")
    else:
        blk.append(f"[BLACKOUT] done wall={W0 + end:.3f}")
    if "abort" in d:
        blk = ["[BLACKOUT] ABORT no-warmup-line"]
    if "nostamps" in d:
        blk = []
    if "c" in death:      # the engine's own death-verdict line (the scorer's phase reads it with the injector's restore stamp)
        cli.append(datetime.datetime.fromtimestamp(W0 + death["c"], tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ") + "  WARN raptorpath::scheduler: path timed out \u2014 marking inactive path_id=0")
    for e, lg in (("c", cli), ("s", srv)):      # the engine's own recovery line at each end that came back (registration 3 reads the return from it)
        if death.get(e) is not None and back.get(e) is not None and "noback" not in d:
            if hs and seat == "M":      # the candidate's one INFO line per completed rejoin handshake (io_owner.rs established(): the message, then the fields)
                lg.append(datetime.datetime.fromtimestamp(W0 + back[e] - 0.001, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                          + f"  INFO raptorpath::transport::io_owner: rejoin QUIC handshake path=0 server={'true' if e == 's' else 'false'} hs_us={hs_us} rtt0_us={HS_R0_US}")
            lg.append(datetime.datetime.fromtimestamp(W0 + back[e], tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ") + "  INFO raptorpath::scheduler: path recovered — marking active path_id=0")
    summ = ('{"bytes":82500000,"dnf":1,"hint":"%s","proto":"rp-native","runs":1,"summary":true}' if "dnf" in d else
            '{"bytes":82500000,"dnf":0,"hint":"%s","max_s":%s,"mean_mbps":5.9,"mean_s":%s,"median_s":%s,"min_s":%s,"proto":"rp-native","runs":1,"stdev_s":0.0,"summary":true}')
    hint = pr.STAGE_HINT[stage]
    secs = round(end - 1.5, 3)
    if "died" in d or "diedin" in d or "early" in d or "early2" in d:
        s_line = ""
    elif "dnf" in d:
        s_line = summ % hint
        cli += ['{"dnf":true}', s_line]
    else:
        run_line = '{"bytes":82500000,"hint":"%s","mbps":5.9,"proto":"rp-native","run":1,"seconds":%s}' % (hint, secs)
        s_line = summ % (hint, secs, secs, secs, secs)
        cli += [run_line, s_line]
    drv = [] if ("nosummary" in d or "died" in d or "diedin" in d or "early" in d or "early2" in d) else [s_line]
    if "nosummary" in d:
        cli = [ln for ln in cli if '"summary"' not in ln and '"seconds":' not in ln or "warmup" in ln]
    return {"drv": "\n".join(drv) + "\n", "cli": "\n".join(cli) + "\n", "srv": "\n".join(srv) + "\n", "blk": "\n".join(blk) + "\n", "rc": 127 if "rc127" in d else (1 if ("rcfail" in d or "died" in d or "diedin" in d or "early" in d or "early2" in d) else 0),
            "onset": onset, "restore": restore, "death": death, "back": back}


def _span(t, rsat, tsend=False, x=1200):
    """A client `[SPAN]` line (emit_source.rs): the gauges before ` rsat=` and, on the T-send build, ` tsend=x<x>/h<H ms>/s<8 SRTT ms>` before it."""
    ts = f" tsend=x{x}/h200/s160" if tsend else ""
    return (f"[SPAN] t={t:.1f}s ack=0 win=[0,0] wsize=0 a_star=None delta=None owed=0.00 rr=0.000 debt=0.00 retx_buf=0{ts} rsat={rsat:.4f} rlaw=1 pfec=0.0100")


R_GOODPUT = {"BL": 80.0, "M": 79.5, "S": 80.0, "SL": 80.0}      # Mbit/s per arm: the clean stage R row (S against BL 1.0, S against M 1.006)
R_CPU_GB = {"BL": 100.0, "M": 105.0, "S": 110.0, "SL": 105.0}  # client CPU seconds per GB (S against M 1.048)
R_DIAG_COUNT = 40


def make_row_r(arm, seed="101", defects=(), rep=1, goodput=None, cpu_gb=None):
    """A stage R row (plan_rejoin R: c2-100, Realtime, 100 MB, no pacing, no blackout): the client's [GATES] line, controller echo, [DIAG] ticks (cum= the source / coded / acked counters, the start-up ratio
    cod/src over t <= 2 s is 0.1), [HOFF] on a gate-on arm, [SPAN] every 0.5 s (rsat < 1 and, on S / SL, the T-send gauge from the first line; M / BL: rsat stays 1 until 4 s and no gauge), the summary with the
    goodput and the driver's CPU line. Defects: cpuhigh (client CPU 140 s/GB), rslow (S at 0.7 of its goodput), dnf (no summary, rc 1), notsend / latersat / lateTsend (S / SL witness voids), tsendleak (M / BL prints the gauge), gateleak, ccleak, srvgateleak, nogates,
    nohoff, fsover (gate-on arm), rc127, nodiag."""
    import plan_rejoin as pr
    d = set(defects)
    seat = pr.arm_seat(arm)
    legacy = pr.arm_gate(arm)
    gate = pr.GATE_ARM if legacy else pr.GATE_DEFAULT
    gp = (R_GOODPUT[arm] if goodput is None else goodput) * (0.7 if ("rslow" in d and arm == "S") else 1.0)
    secs = round(100e6 * 8 / (gp * 1e6), 3)
    cc_line = STOCK_LINE if legacy else BRS_LINE
    cli = ['{"seconds":0.01,"warmup":true}']
    srv = []
    cli.insert(0, (BRS_LINE if legacy else STOCK_LINE) if "ccleak" in d else cc_line)
    srv.append(cc_line)
    if "nogates" not in d:
        cli.insert(0, _gates(("1" if gate == "0" else "0") if "gateleak" in d else gate).replace(" RWM_PERF_RATE_MBIT=6", ""))
        srv.insert(0, _gates(("1" if gate == "0" else "0") if "srvgateleak" in d else gate).replace(" RWM_PERF_RATE_MBIT=6", ""))
    end = secs if "dnf" not in d else 12.0
    n_tk = int(end / CLI_DT)
    sym_per_tick = 100
    if "nodiag" not in d:
        for k in range(1, n_tk + 1):
            tk = round(CLI_DT * k, 3)
            src_tot = sym_per_tick * k
            cod_tot = int(src_tot * 0.1)
            cli.append(_diag(tk, 100, 1000, 700.0, 0, 1, 1).replace("cum=1000/0/1000", f"cum={src_tot}/{cod_tot}/{src_tot}"))
            if not legacy and "nohoff" not in d and k % 5 == 0:
                cli.append(_hoff(tk, fs_over=3 if "fsover" in d else 0))
    # the [SPAN] lines: printed every > 0.5 s from the first sender tick (0.6 s on): 0.6, 1.1, 1.6, ...
    has_gauge = seat == "S" and "notsend" not in d
    leak = "tsendleak" in d and seat != "S"
    t_sp = 0.6
    while t_sp < end:
        sat_t = 2.0 if "latersat" in d else 0.0
        if seat == "S":
            rsat = 0.4 if t_sp >= sat_t else 1.0
        else:
            rsat = 1.0 if t_sp < 4.0 else 0.9      # M / BL: the rate law saturates late (>= 3.5 s)
        x = 0 if (has_gauge and "lateTsend" in d and t_sp < 2.0) else 1200
        cli.append(_span(t_sp, rsat, tsend=has_gauge or leak, x=x))
        t_sp = round(t_sp + 0.5, 1)
    if "dnf" in d:
        cli += ['{"dnf":true}', '{"bytes":100000000,"dnf":1,"hint":"realtime","proto":"rp-native","runs":1,"summary":true}']
        drv = ['{"bytes":100000000,"dnf":1,"hint":"realtime","proto":"rp-native","runs":1,"summary":true}']
    else:
        run_line = '{"bytes":100000000,"hint":"realtime","mbps":%.3f,"proto":"rp-native","run":1,"seconds":%s}' % (gp, secs)
        s_line = ('{"bytes":100000000,"dnf":0,"hint":"realtime","max_s":%s,"mean_mbps":%.3f,"mean_s":%s,"median_s":%s,"min_s":%s,"proto":"rp-native","runs":1,"stdev_s":0.0,"summary":true}' % (secs, gp, secs, secs, secs))
        cli += [run_line, s_line]
        drv = [s_line]
    cpu = (140.0 if "cpuhigh" in d else (R_CPU_GB[arm] if cpu_gb is None else cpu_gb)) * 0.1      # cpuhigh: the client burns 140 s per GB (1.4 x BL)
    drv.append(f"    CPU: CPUSRV=8.20s CPUCLI={cpu:.2f}s (srv=decoder cli=sender; whole-invocation incl warmup)")
    return {"drv": chr(10).join(drv) + chr(10), "cli": chr(10).join(cli) + chr(10), "srv": chr(10).join(srv) + chr(10), "blk": "", "rc": 127 if "rc127" in d else (1 if "dnf" in d else 0), "secs": secs}
