#!/usr/bin/env python3
"""Synthetic rows of the vm-knee session (plan_vm_knee.py / s_vm_knee.py): the client / server / driver logs a perf_rwm_c.sh run leaves, in the real formats (`[GATES]`, the controller echo, `[DIAG] ... rtt= ... cum=src/cod/ack`,
`[SPAN] ... a_star=Some(n)`, `[HOFF] ... p0[... spare_bind=.. kc=a/b/c/d kb=a/b/c/d]`, the `perf configuration` line, the `turn from the dial` echo, the driver's summary lines). Used by test_s_vm_knee.py,
test_plan_vm_knee.py and stubrun_gen.gen_vmknee.

    make_row(stage, arm, seed="101", defects=(), rep=1, **over) -> dict(drv, cli, srv, blk, rc)
    ledger(stage, defects=None, over=None, truncated=False, groups=None) -> a battery ledger text of the stage's whole table: every (group, arm) row through s_vm_knee.analyse (`defects` / `over`: {(arm, rep): ...})

The clean rows follow the hole-wait model itself: a capped arm realises r just under its cap, the in-order delay is the model's d(r) at the uncapped arm's inputs, and goodput follows G(r) = G(r_law)(1 + D r_law) / (1 + D r),
so the scorer's model error on a clean stage is the rounding of the readers (a roundtrip test of the logs), and the fitted knee and the derived rate are the model's.
`over` replaces a reading: r (realised repair), inorder_ms, goodput (Mbit/s), W, srtt_ms, spare_bind.
defects (each breaks one thing): nokc (no kc= kb= in [HOFF]: VOID-SEAT), capviol (a capped arm realises the uncapped repair: VOID-WITNESS), wrongturn (the echo prints the other stage's turn: VOID-WITNESS), noecho (VOID-WITNESS),
nodelta (RWM_DELTA set: VOID-WITNESS), nogates (VOID-WITNESS), gateleak (the client's RWM_HOFF_GATE=0: VOID-MACHINE-ROW), ccleak, nohoff (no [HOFF] gate=on: VOID-WITNESS), nodiag (no client [DIAG]: VOID-HARNESS), rc127,
dnf (a row that never completes: goodput 0), wrongrho (window_reliable false: VOID-RHO), norho (no perf configuration line: reported, not a void).
"""
import plan_vm_knee as pk
from stub_rows_brake_dial import BRS_LINE, STOCK_LINE, _echo, _gates, _perf_cfg

SYM_B = 1200            # payload bytes per source symbol of the stub's counters
TICK = 0.5
# per stage: the uncapped arm's inputs (the model's: d_inf, W, srtt) and its repair and goodput; the uncapped arm IS r_law
INPUTS = {"kr": dict(d_inf=31.0, W=120, srtt=10.0, r_law=0.19, G=74.6, spare=0.005),
          "ka": dict(d_inf=47.0, W=150, srtt=10.0, r_law=0.17, G=90.5, spare=0.050)}
AD = {"t64": dict(r=0.012, inorder_ms=47.0, goodput=90.5, spare_bind=0.980), "t1": dict(r=0.070, inorder_ms=31.5, goodput=86.0, spare_bind=0.050)}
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


def _diag(t, src_rate, cum, rtt):
    s, c, a = cum
    return (f"[DIAG] t={t:.1f}s win=100/1000 paused=0% good=5.8Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src={src_rate:.0f}sym/s cod=10sym/s cum={s}/{c}/{a} "
            f"sidle=0ms/0/mx0ms cwnd=20 infl=0 np=1 np_act=1 rtt={rtt:.1f}ms bdp100=100sym sweeps=0 retx=0 gapdrop=0 nbud=10 xattr=0/0")


def _span(t, w):
    return f"[SPAN] t={t:.1f}s ack=0 win=[0,0] wsize=0 a_star=Some({int(w)}) delta=None owed=0.00 rr=0.000 debt=0.00 retx_buf=0 rsat=1.0000 rlaw=a:core/sat,l:core/sat,b=0.5 pfec=0.5000"


def _hoff(t, spare, kc, kb, nokc):
    k = "" if nokc else f" kc={'/'.join(str(x) for x in kc)} kb={'/'.join(str(x) for x in kb)}"
    return f"[HOFF] t={t:.1f}s gate=on owner_timer_wakes=0 probe_acks=3 p0[B=1/2/3 n=10 dgq=0 hand_bind=0.120 spare_i=0 spare_bind={spare:.3f} reopen=0.000/0.000ms/0 fs_over=0{k}]"


def make_row(stage, arm, seed="101", defects=(), rep=1, **over):
    d = set(defects)
    base = clean(stage, arm)
    if "capviol" in d and pk.arm_capped(stage, arm):
        base = dict(base, r=INPUTS[stage]["r_law"])
    v = {k: over.get(k, base[k]) for k in ("r", "inorder_ms", "goodput", "W", "srtt_ms", "spare_bind")}
    gp, r = v["goodput"], v["r"]
    nbytes = pk.STAGE_BYTES[stage]
    total = nbytes // SYM_B
    dnf = "dnf" in d
    t_send = round(nbytes * 8 / (gp * 1e6), 3)
    end_t = float(pk.STAGE_TIMEOUT_S[stage]) if dnf else t_send
    want = pk.echo_want(stage, arm)
    turn = (64 if want == 1 else 1) if "wrongturn" in d else want
    wr = "wrongrho" not in d
    cli = ['{"seconds":0.01,"warmup":true}']
    srv = []
    delta = "5" if "nodelta" in d else "unset"
    if "nogates" not in d:
        cli.append(_gates("0" if "gateleak" in d else "1", delta))
        srv.append(_gates("1", delta))
    cli.append(STOCK_LINE if "ccleak" in d else BRS_LINE)
    srv.append(BRS_LINE)
    if "norho" not in d:
        cli.append(_perf_cfg(wr))
        srv.append(_perf_cfg(wr))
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
            cli.append(_diag(t, (per_tick / TICK) if sending else 0.0, (src, cod, ack), v["srtt_ms"]))
            cli.append(_span(t, v["W"]))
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
    drv = [summ, "    CPU: CPUSRV=8.20s CPUCLI=11.00s (srv=decoder cli=sender; whole-invocation incl warmup)"]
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
