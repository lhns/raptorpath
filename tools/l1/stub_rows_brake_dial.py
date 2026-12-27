#!/usr/bin/env python3
"""Synthetic rows of the brake-dial guard (plan_brake_dial.py / s_brake_dial.py): the client / server / driver logs a perf_rwm_c.sh run leaves, in the real formats (`[GATES]`, the controller echo,
`[DIAG] ... cum=src/cod/ack`, `[HOFF] ... p0[... spare_bind=..]`, the `perf configuration` line, the `turn from the dial` echo with the colour codes of a real log, the driver's summary lines).
Used by test_s_brake_dial.py and test_plan_brake_dial.py.

    make_row(stage, arm, seed="101", defects=(), rep=1, **over) -> dict(drv, cli, srv, blk, rc)
    ledger(stage, defects=None, over=None, truncated=False, groups=None) -> a battery ledger text of the stage's whole table: every (group, arm) row through s_brake_dial.analyse (`defects` / `over`: {(arm, rep): ...})

The clean values per (stage, arm) are CLEAN below: Bp (B') sits a little off B, S inside B's spread at the named points (IA, IR, Irho) and at the sim's means at the in-between stages (MA, MR).
`over` replaces a reading: goodput (Mbit/s), cs (coded share), inorder_ms, spare_bind, send_rate (symbols per second of the sending phase, Irho).
defects (each breaks one thing): noecho (S prints no echo: VOID-WITNESS), badecho (S echoes turn=7: the stage's line fails, not a void), echo_srv_bad (S's server end echoes other values), becho (a B / P row prints the
echo: VOID-SEAT), bfull (a B / P row prints full_share=: VOID-SEAT), wrongrho (the perf configuration says the other rho: VOID-RHO), norho (no perf configuration line: reported, not a void), nodelta (the stage's RWM_DELTA did not reach the row, B rows included: VOID-WITNESS), nogates (no [GATES]: VOID-WITNESS),
gateleak (the client's [GATES] RWM_HOFF_GATE=0: VOID-MACHINE-ROW), ccleak, nohoff (no [HOFF] gate=on: VOID-WITNESS), nodiag (no client [DIAG]: VOID-HARNESS), rc127, dnf (a rho = 1 row that never completes: counts 0).
"""
W_OBJ = {"ia": 600_000_000, "ir": 100_000_000, "ma": 600_000_000, "mr": 100_000_000, "irho": 100_000_000}
SYM_B = 1200            # payload bytes per source symbol of the stub's counters
TICK = 0.5
STOCK_LINE = "\x1b[2m2026-12-08T10:00:00Z\x1b[0m INFO quinn congestion controller: BBR (RWM_QUIC_CC=bbr; the legacy default, overridden by the bbr_rs default, ADR-0086)"
BRS_LINE = "\x1b[2m2026-12-08T10:00:00Z\x1b[0m INFO burst-robust BBR (in-tree controller, interval-guarded per-flight rate sampler — ADR-0061 family)"
# (goodput Mbit/s, coded share, in-order ms, spare_bind, send_rate sym/s) per stage and arm
CLEAN = {
    "ia": {"B": (90.5, 0.0120, 47.0, 0.980, None), "Bp": (90.7, 0.0126, 47.9, 0.975, None), "S": (90.6, 0.0122, 47.3, 0.979, None)},
    "ir": {"B": (74.6, 0.1530, 30.6, 0.0050, None), "Bp": (74.8, 0.1536, 31.1, 0.0060, None), "S": (74.7, 0.1532, 30.7, 0.0055, None)},
    "irho": {"B": (None, 0.1500, None, 0.0050, 1400.0), "S": (None, 0.1503, None, 0.0053, 1404.0)},
    "ma": {"B": (90.5, 0.0120, 47.0, 1.000, None), "S": (88.2, 0.0430, 39.0, 0.520, None)},
    "mr": {"B": (74.6, 0.1530, 30.6, 0.0050, None), "S": (78.7, 0.1050, 30.8, 0.265, None)},
}


def _gates(gate, delta="unset"):
    return f"[GATES] RWM_STORE=1 RWM_DIAG=1 RWM_HOFF_GATE={gate} RWM_DELTA={delta} RWM_COPA_DELTA=unset RWM_PERF_BURST=0"


def _perf_cfg(wr):
    """lambda = inf at every stage the current engine runs (the `[DPRICE]` startup echo, ADR-0098); the Irho stage's evicting echo is the retired `perf configuration` line, kept so its historical scorer still has a row to read."""
    if wr:
        return "\x1b[2m2026-12-08T10:00:00.1Z\x1b[0m \x1b[32m INFO\x1b[0m \x1b[2mraptorpath\x1b[0m\x1b[2m:\x1b[0m [DPRICE] lambda=inf mu=0.5"
    return (f"\x1b[2m2026-12-08T10:00:00.1Z\x1b[0m \x1b[32m INFO\x1b[0m \x1b[2mraptorpath\x1b[0m\x1b[2m:\x1b[0m perf configuration \x1b[3mpeer_config\x1b[0m\x1b[2m=\x1b[0mPeerConfig {{ bind_addrs: [10.77.0.1:0], "
            f"tun_name: \"rpath0\", protocol_hint: Realtime, window_reliable: {'true' if wr else 'false'}, window_out_of_order: false }}")


def _echo(turn, hold):
    """The echo as a real log prints it: message first, then the fields, each field name italic and the `=` dim."""
    return ("\x1b[2m2026-12-08T10:00:00.2Z\x1b[0m \x1b[32m INFO\x1b[0m \x1b[2mraptorpath::net\x1b[0m\x1b[2m:\x1b[0m turn from the dial: first sends per producer turn and the packer's hold "
            f"\x1b[3mturn\x1b[0m\x1b[2m=\x1b[0m{turn} \x1b[3mpack_hold_us\x1b[0m\x1b[2m=\x1b[0m{hold}")


def _diag(t, src_rate, cum):
    s, c, a = cum
    return (f"[DIAG] t={t:.1f}s win=100/1000 paused=0% good=5.8Mbit ackrate_ewma=0sym/s eff_pace=0sym/s src={src_rate:.0f}sym/s cod=10sym/s cum={s}/{c}/{a} "
            "sidle=0ms/0/mx0ms cwnd=20 infl=0 np=1 np_act=1 rtt=10.0ms bdp100=100sym sweeps=0 retx=0 gapdrop=0 nbud=10 xattr=0/0")


def _hoff(t, spare, full):
    f = " full_share=0.950 full_time=0.940" if full else ""
    return f"[HOFF] t={t:.1f}s gate=on owner_timer_wakes=0 probe_acks=3 p0[B=1/2/3 n=10 dgq=0 hand_bind=0.120 spare_i=0 spare_bind={spare:.3f} reopen=0.000/0.000ms/0 fs_over=0{f}]"


def make_row(stage, arm, seed="101", defects=(), rep=1, **over):
    import plan_brake_dial as pb
    d = set(defects)
    seat = pb.arm_seat(arm)
    gp0, cs0, io0, sb0, sr0 = CLEAN[stage][arm]
    gp, cs, inorder, spare, send_rate = (over.get(k, v) for k, v in zip(("goodput", "cs", "inorder_ms", "spare_bind", "send_rate"), (gp0, cs0, io0, sb0, sr0)))
    nbytes = W_OBJ[stage]
    total = nbytes // SYM_B
    dnf = stage == "irho" or "dnf" in d
    if stage == "irho":
        t_send = total / send_rate
        end_t = float(pb.STAGE_TIMEOUT_S["irho"])
    else:
        t_send = round(nbytes * 8 / (gp * 1e6), 3) if not dnf else 0.8 * pb.STAGE_TIMEOUT_S[stage]
        end_t = t_send if not dnf else float(pb.STAGE_TIMEOUT_S[stage])
    want = pb.ECHO_WANT[stage]
    turn, hold = (7, want[1]) if "badecho" in d else want
    wr = stage != "irho"
    if "wrongrho" in d:
        wr = not wr
    cli = ['{"seconds":0.01,"warmup":true}']
    srv = []
    gate = "0" if "gateleak" in d else "1"
    cc = STOCK_LINE if "ccleak" in d else BRS_LINE
    delta = pb.STAGE_DELTA[stage] or "unset"
    if "nodelta" in d:
        delta = "unset" if delta != "unset" else "5"      # the stage's delta did not reach the row
    if "nogates" not in d:
        cli.append(_gates(gate, delta))
        srv.append(_gates("1", delta))
    cli.append(cc)
    srv.append(BRS_LINE)
    if "norho" not in d:
        cli.append(_perf_cfg(wr))
        srv.append(_perf_cfg(wr))
    if seat == "S" and "noecho" not in d:
        cli.append(_echo(turn, hold))
    if seat == "S" and "echo_srv_bad" in d:
        srv.append(_echo(7, 1))
    if seat != "S" and "becho" in d:
        cli.append(_echo(*want))
    n_send = max(1, int(round(t_send / TICK)))
    per_tick = total / n_send
    lag = (inorder or 0.0) / 1e3 / TICK * per_tick
    n_tick = int(end_t / TICK) if dnf else n_send
    full = seat == "S" or "bfull" in d
    if "nodiag" not in d:
        for k in range(1, n_tick + 1):
            t = round(TICK * k, 3)
            sending = k <= n_send
            src = int(per_tick * min(k, n_send))
            cod = int(src * cs / (1 - cs))
            ack = max(0, int(src - lag)) if sending else src
            cli.append(_diag(t, (per_tick / TICK) if sending else 0.0, (src, cod, ack)))
            if "nohoff" not in d and k % 2 == 0:
                cli.append(_hoff(t, spare, full))
    if dnf:
        run = '{"bytes":%d,"hint":"%s","proto":"rp-native","run":1,"dnf":true,"timeout_s":%d}' % (nbytes, pb.STAGE_HINT[stage], pb.STAGE_TIMEOUT_S[stage])
        summ = '{"bytes":%d,"dnf":1,"hint":"%s","proto":"rp-native","runs":1,"summary":true}' % (nbytes, pb.STAGE_HINT[stage])
        cli += [run, summ]
    else:
        secs = round(nbytes * 8 / (gp * 1e6), 3)
        run = '{"bytes":%d,"hint":"%s","mbps":%.3f,"proto":"rp-native","run":1,"seconds":%s}' % (nbytes, pb.STAGE_HINT[stage], gp, secs)
        summ = ('{"bytes":%d,"dnf":0,"hint":"%s","max_s":%s,"mean_mbps":%.3f,"mean_s":%s,"median_s":%s,"min_s":%s,"proto":"rp-native","runs":1,"stdev_s":0.0,"summary":true}'
                % (nbytes, pb.STAGE_HINT[stage], secs, gp, secs, secs, secs))
        cli += [run, summ]
    drv = [summ, "    CPU: CPUSRV=8.20s CPUCLI=11.00s (srv=decoder cli=sender; whole-invocation incl warmup)"]
    return {"drv": "\n".join(drv) + "\n", "cli": "\n".join(cli) + "\n", "srv": "\n".join(srv) + "\n", "blk": "", "rc": 127 if "rc127" in d else 0}


_CLEAN = {}


def ledger(stage, defects=None, over=None, truncated=False, groups=None):
    """The ledger of one stage as the battery leaves it: an RJROW line per table slot (rows of `groups` only, default all), LD-BATTERY-DONE (or LD-BATTERY-TRUNCATED)."""
    import json
    import plan_brake_dial as pb
    import s_brake_dial as sb
    defects, over = defects or {}, over or {}
    lines = ["=== LOOP-DIAG BATTERY stub"]
    for cell, _, arm, seed, rep in pb.table(stage):
        if groups is not None and rep - 1 not in groups:
            continue
        key = (arm, rep)
        if key in defects or key in over:
            r = make_row(stage, arm, seed, defects.get(key, ()), rep, **over.get(key, {}))
            row, _ = sb.analyse(stage, arm, seed, rep, r["rc"], r["drv"], r["cli"], r["srv"])
        else:      # a clean row is the same log whatever its slot: analysed once per (stage, arm), re-keyed
            if (stage, arm) not in _CLEAN:
                r = make_row(stage, arm)
                _CLEAN[(stage, arm)] = sb.analyse(stage, arm, "0", 0, r["rc"], r["drv"], r["cli"], r["srv"])[0]
            row = dict(_CLEAN[(stage, arm)], seed=str(seed), rep=str(rep))
        lines.append("RJROW " + json.dumps(row, sort_keys=True))
    lines.append("LD-BATTERY-TRUNCATED at LD_HARD 0" if truncated else "LD-BATTERY-DONE tag=ld blocks=1 stub")
    return chr(10).join(lines) + chr(10)
