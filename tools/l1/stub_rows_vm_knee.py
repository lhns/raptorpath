#!/usr/bin/env python3
"""Synthetic rows of the vm-knee session (plan_vm_knee.py / s_vm_knee.py): the client / server / driver logs a perf_rwm_c.sh run leaves, in the real formats (`[GATES]`, the controller echo, `[DIAG] ... rtt= ... cum=src/cod/ack`,
`[DIAG] ... mpr[... pslot=N ...]`, `[SPAN] ... a_star=Some(n) ... rr=<the law's rate>`, the `[GATES] ... RWM_EMIT_BATCH=`, the `emission batching OFF|ACTIVE` echo, the driver's `[TRUTH]` line, `[HOFF] ... p0[... spare_bind=.. kc=a/b/c/d kb=a/b/c/d]`, the `perf configuration` line, the `turn from the dial` echo, the driver's summary lines). Used by test_s_vm_knee.py,
test_plan_vm_knee.py and stubrun_gen.gen_vmknee.

    make_row(stage, arm, seed="101", defects=(), rep=1, **over) -> dict(drv, cli, srv, blk, rc)
    ledger(stage, defects=None, over=None, truncated=False, groups=None) -> a battery ledger text of the stage's whole table: every (group, arm) row through s_vm_knee.analyse (`defects` / `over`: {(arm, rep): ...})

The clean rows follow the hole-wait model itself: a capped arm realises r just under its cap, the in-order delay is the model's d(r) at the uncapped arm's inputs, and goodput follows G(r) = G(r_law)(1 + D r_law) / (1 + D r),
so the scorer's model error on a clean stage is the rounding of the readers (a roundtrip test of the logs), and the fitted knee and the derived rate are the model's.
`over` replaces a reading: r (realised repair), inorder_ms, goodput (Mbit/s), W, srtt_ms, spare_bind, rr (the [SPAN] rate before the cap), react (the reactive share of r), gso, loss (the [TRUTH] line; clean rows read gso 1 and the sim's loss, so the registered model equals the sim-constants one).
The proactive part of r is r - REACT (pslot=; the rest is the NACK-driven coded repair).
defects (each breaks one thing): nokc (no kc= kb= in [HOFF]: VOID-SEAT), capviol (a capped arm realises the uncapped repair: VOID-WITNESS), wrongturn (the dial echo prints the other hint's turn: VOID-WITNESS), noecho (VOID-WITNESS), wrongbatch (the server's [GATES] RWM_EMIT_BATCH is the other value: VOID-WITNESS), nobatchline (no `emission batching OFF|ACTIVE` echo
at the client: VOID-WITNESS in a one-symbol arm and AD's t64), noactiveburst (the ACTIVE line prints burst=1), nopslot (no pslot= in [DIAG]: a capped row is VOID-WITNESS), slack (the law's rr never reaches the cap: an uncapped-replicate, VALID),
notruth (no [TRUTH] in the driver output: gso / loss unread),
nodelta (RWM_DELTA set: VOID-WITNESS), nogates (VOID-WITNESS), gateleak (the client's RWM_HOFF_GATE=0: VOID-MACHINE-ROW), ccleak, nohoff (no [HOFF] gate=on: VOID-WITNESS), nodiag (no client [DIAG]: VOID-HARNESS), rc127,
dnf (a row that never completes: goodput 0), wrongrho (window_reliable false: VOID-RHO), norho (no perf configuration line: reported, not a void).
"""
import plan_vm_knee as pk
from stub_rows_brake_dial import BRS_LINE, STOCK_LINE, _echo, _gates, _perf_cfg

REACT = 0.003      # the stub's reactive (NACK-driven) share of r; the proactive part is r - REACT

SYM_B = 1200            # payload bytes per source symbol of the stub's counters
TICK = 0.5
# per stage: the uncapped arm's inputs (the model's: d_inf, W, srtt) and its repair and goodput; the uncapped arm IS r_law
INPUTS = {"kr": dict(d_inf=31.0, W=120, srtt=10.0, r_law=0.19, G=74.6, spare=0.005),
          "ka": dict(d_inf=47.0, W=150, srtt=10.0, r_law=0.17, G=90.5, spare=0.050)}
AD = {"t64": dict(r=0.012, inorder_ms=47.0, goodput=90.5, spare_bind=0.980), "t1": dict(r=0.070, inorder_ms=31.5, goodput=86.0, spare_bind=0.050),
      "t1c02": dict(r=0.017, inorder_ms=36.0, goodput=90.0, spare_bind=0.050)}
RR_NATURAL = {"kr": 0.19, "ka": 0.17}      # the [SPAN] rr= of a stage's capped rows: the law's own rate (the uncapped arm's r_law), above every cap
BYTES_PER_KIND = (SYM_B + 48, SYM_B + 48, SYM_B + 56, 64)      # first / resend / repair / ctrl datagram bytes on the wire


def model_inputs(stage):
    i = INPUTS[stage]
    return {"d_inf": i["d_inf"], "W": i["W"], "srtt": i["srtt"], "x_src": i["G"] * 1e6 / 8 / SYM_B}


def clean(stage, arm):
    """-> dict(r, inorder_ms, goodput, W, srtt_ms, spare_bind) of a clean row."""
    import s_vm_knee as sk
    if stage == "ad":
        return dict(AD[arm], W=150, srtt_ms=10.0)
    i = INPUTS[stage]
    cap = pk.arm_cap(arm)
    r = i["r_law"] if cap is None else round(cap - 0.003, 4)
    D = pk.D_OF[stage]
    return dict(r=r, inorder_ms=round(sk.hole_delay(r, model_inputs(stage)), 2), goodput=round(i["G"] * (1 + D * i["r_law"]) / (1 + D * r), 3), W=i["W"], srtt_ms=i["srtt"],
                spare_bind=i["spare"])


def _diag(t, src_rate, cum, rtt, pslot=None):
    s, c, a = cum
    mpr = "" if pslot is None else f"mpr[rep=0 seqs=0 fired=0 y=0 r=0 fast=0 coal=0 supp=0/0/0 stale=0 plost=0 taper=0 pslot={pslot} age=0ms fp/on] "
    return (f"[DIAG] t={t:.1f}s win=100/1000 paused=0% good=5.8Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src={src_rate:.0f}sym/s cod=10sym/s cum={s}/{c}/{a} "
            f"sidle=0ms/0/mx0ms cwnd=20 infl=0 np=1 np_act=1 rtt={rtt:.1f}ms bdp100=100sym sweeps=0 retx=0 gapdrop=0 nbud=10 xattr=0/0 {mpr}")


def _span(t, w, rr=0.0):
    return f"[SPAN] t={t:.1f}s ack=0 win=[0,0] wsize=0 a_star=Some({int(w)}) delta=None owed=0.00 rr={rr:.3f} debt=0.00 retx_buf=0 rsat=1.0000 rlaw=a:core/sat,l:core/sat,b=0.5 pfec=0.5000"


def _hoff(t, spare, kc, kb, nokc):
    k = "" if nokc else f" kc={'/'.join(str(x) for x in kc)} kb={'/'.join(str(x) for x in kb)}"
    return f"[HOFF] t={t:.1f}s gate=on owner_timer_wakes=0 probe_acks=3 p0[B=1/2/3 n=10 dgq=0 hand_bind=0.120 spare_i=0 spare_bind={spare:.3f} reopen=0.000/0.000ms/0 fs_over=0{k}]"


def _batch_line(kind, burst=64):
    """The client's batching echo as a real log prints it (net/mod.rs): OFF has no field, ACTIVE carries burst=<n> after the message."""
    ts = "\x1b[2m2026-12-08T10:00:00.2Z\x1b[0m \x1b[32m INFO\x1b[0m \x1b[2mraptorpath::net\x1b[0m\x1b[2m:\x1b[0m "
    if kind == "off":
        return ts + pk.BATCH_OFF
    return ts + f"{pk.BATCH_ACTIVE} (RWM_EMIT_BATCH: pacer-quantum TUN intake + per-burst taper/span refresh; flow-control and pacing contracts enforced at symbol granularity) \x1b[3mburst\x1b[0m\x1b[2m=\x1b[0m{burst}"


def _truth(E, gso, loss):
    """The driver's `[TRUTH]` line (lib.sh truth_compute) of one leg: E egress datagrams, skbs = E / gso, lost = E x loss."""
    lost = int(round(E * loss))
    return (f"    [TRUTH] leg=0 dev=cli0 egress_dgrams={E} egress_skbs={int(round(E / gso))} gso={gso:.2f} netem_sent_dgrams={E - lost} netem_dropped_skbs={int(round(lost / gso))} backlog=0 lost={lost} loss={lost / E:.6f} rcvbuf_drops=0 rcvbuf_scope=netns")


def make_row(stage, arm, seed="101", defects=(), rep=1, **over):
    d = set(defects)
    base = clean(stage, arm)
    if "capviol" in d and pk.arm_capped(stage, arm):
        base = dict(base, r=INPUTS[stage]["r_law"])
    v = {k: over.get(k, base[k]) for k in ("r", "inorder_ms", "goodput", "W", "srtt_ms", "spare_bind")}
    nat = RR_NATURAL[stage] if stage != "ad" else AD["t1" if arm.startswith("t1") else "t64"]["r"]      # the [SPAN] rate before the cap: the law's own
    cap = pk.arm_cap(arm) if pk.arm_capped(stage, arm) else None
    rr = over.get("rr", (cap - 0.01) if ("slack" in d and cap is not None) else nat)
    gp, r = v["goodput"], v["r"]
    nbytes = pk.STAGE_BYTES[stage]
    total = nbytes // SYM_B
    dnf = "dnf" in d
    t_send = round(nbytes * 8 / (gp * 1e6), 3)
    end_t = float(pk.STAGE_TIMEOUT_S[stage]) if dnf else t_send
    want = pk.echo_want(stage, arm)
    turn = (64 if want == 1 else 1) if "wrongturn" in d else want
    bw, bl = pk.batch_want(stage, arm)
    wr = "wrongrho" not in d
    cli = ['{"seconds":0.01,"warmup":true}']
    srv = []
    delta = "5" if "nodelta" in d else "unset"
    if "nogates" not in d:
        cli.append(_gates("0" if "gateleak" in d else "1", delta) + f" RWM_EMIT_BATCH={bw} RWM_EMIT_BURST=64")
        srv.append(_gates("1", delta) + f" RWM_EMIT_BATCH={'1' if bw == '0' else '0'} RWM_EMIT_BURST=64" if "wrongbatch" in d else _gates("1", delta) + f" RWM_EMIT_BATCH={bw} RWM_EMIT_BURST=64")
    cli.append(STOCK_LINE if "ccleak" in d else BRS_LINE)
    srv.append(BRS_LINE)
    if "norho" not in d:
        cli.append(_perf_cfg(wr))
        srv.append(_perf_cfg(wr))
    if "nobatchline" not in d:      # KR (Realtime: burst 1) echoes ACTIVE too, though only the gate is witnessed there
        cli.append(_batch_line("off") if bl == "off" else _batch_line("active", 1 if ("noactiveburst" in d or stage == "kr") else 64))
    if "noecho" not in d:
        cli.append(_echo(turn, 0))
        srv.append(_echo(turn, 0))
    n_send = max(1, int(round(t_send / TICK)))
    per_tick = total / n_send
    lag = v["inorder_ms"] / 1e3 / TICK * per_tick
    n_tick = int(end_t / TICK) if dnf else n_send
    if "nodiag" not in d:
        for k in range(1, n_tick + 1):
            t = round(TICK * k, 3)
            sending = k <= n_send
            src = int(per_tick * min(k, n_send))
            cod = int(src * r)
            ack = max(0, int(src - lag)) if sending else src
            cli.append(_diag(t, (per_tick / TICK) if sending else 0.0, (src, cod, ack), v["srtt_ms"], None if "nopslot" in d else int(src * max(r - over.get("react", REACT), 0.0))))
            cli.append(_span(t, v["W"], rr))
            if "nohoff" not in d and k % 2 == 0:
                kc = (src, int(src * 0.02), cod, int(t * 500))
                kb = tuple(c * b for c, b in zip(kc, BYTES_PER_KIND))
                cli.append(_hoff(t, v["spare_bind"], kc, kb, "nokc" in d))
    if dnf:
        run = '{"bytes":%d,"hint":"%s","proto":"rp-native","run":1,"dnf":true,"timeout_s":%d}' % (nbytes, pk.STAGE_HINT[stage], pk.STAGE_TIMEOUT_S[stage])
        summ = '{"bytes":%d,"dnf":1,"hint":"%s","proto":"rp-native","runs":1,"summary":true}' % (nbytes, pk.STAGE_HINT[stage])
        cli += [run, summ]
    else:
        secs = round(nbytes * 8 / (gp * 1e6), 3)
        run = '{"bytes":%d,"hint":"%s","mbps":%.3f,"proto":"rp-native","run":1,"seconds":%s}' % (nbytes, pk.STAGE_HINT[stage], gp, secs)
        summ = ('{"bytes":%d,"dnf":0,"hint":"%s","max_s":%s,"mean_mbps":%.3f,"mean_s":%s,"median_s":%s,"min_s":%s,"proto":"rp-native","runs":1,"stdev_s":0.0,"summary":true}'
                % (nbytes, pk.STAGE_HINT[stage], secs, gp, secs, secs, secs))
        cli += [run, summ]
    E = int(total * (1 + r))
    gso, loss = over.get("gso", 1.0), over.get("loss", pk.EPS)
    drv = [summ, "    CPU: CPUSRV=8.20s CPUCLI=11.00s (srv=decoder cli=sender; whole-invocation incl warmup)"]
    if "notruth" not in d:
        drv.append(_truth(E, gso, loss))
    return {"drv": "\n".join(drv) + "\n", "cli": "\n".join(cli) + "\n", "srv": "\n".join(srv) + "\n", "blk": "", "rc": 127 if "rc127" in d else 0}


_CLEAN = {}


def ledger(stage, defects=None, over=None, truncated=False, groups=None):
    """The ledger of one stage as the battery leaves it: an RJROW line per table slot (rows of `groups` only, default all), LD-BATTERY-DONE (or LD-BATTERY-TRUNCATED)."""
    import json
    import s_vm_knee as sk
    defects, over = defects or {}, over or {}
    lines = ["=== LOOP-DIAG BATTERY stub"]
    for cell, _, arm, seed, rep in pk.table(stage):
        if groups is not None and rep - 1 not in groups:
            continue
        key = (arm, rep)
        if key in defects or key in over:
            r = make_row(stage, arm, seed, defects.get(key, ()), rep, **over.get(key, {}))
            row, _ = sk.analyse(stage, arm, seed, rep, r["rc"], r["drv"], r["cli"], r["srv"])
        else:      # a clean row is the same log whatever its slot: analysed once per (stage, arm), re-keyed
            if (stage, arm) not in _CLEAN:
                r = make_row(stage, arm)
                _CLEAN[(stage, arm)] = sk.analyse(stage, arm, "0", 0, r["rc"], r["drv"], r["cli"], r["srv"])[0]
            row = dict(_CLEAN[(stage, arm)], seed=str(seed), rep=str(rep))
        lines.append("RJROW " + json.dumps(row, sort_keys=True))
    lines.append("LD-BATTERY-TRUNCATED at LD_HARD 0" if truncated else "LD-BATTERY-DONE tag=ld blocks=1 stub")
    return chr(10).join(lines) + chr(10)
