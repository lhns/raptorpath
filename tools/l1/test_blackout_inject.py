#!/usr/bin/env python3
"""Tests for the leg-blackout injector (blackout_inject.py), as test_harness46 tests event_inject.py: a fake client / server log written by a thread, a fake topology
script that records its argv, the real topo_dual.sh against a stubbed `ip`, an ABORT row (no warm-up line), a row whose tc call returns non-zero, a SIGTERM before and
after the restore, and the perf_rwm_c.sh hook (its RWM_BLACKOUT block extracted and executed, as stubrun's PERF_STUB executes the F2 lines).
Run: python3 test_blackout_inject.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
INJ = os.path.join(HERE, "blackout_inject.py")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:900]) if not ok else ""))
    if not ok:
        fails += 1


def parse(txt):
    d = {"start": None, "on": [], "off": [], "done": False, "abort": None, "seen": [], "seen_s": [], "terminated": False}
    for ln in txt.splitlines():
        kv = dict(re.findall(r"(\w+)=(\S+)", ln))
        if ln.startswith("[BLACKOUT] start"):
            d["start"] = float(kv["wall"])
        elif ln.startswith("[BLACKOUT] on ") or ln.startswith("[BLACKOUT] off "):
            d["on" if ln.startswith("[BLACKOUT] on ") else "off"].append(kv)
        elif ln.startswith("[BLACKOUT] done"):
            d["done"] = True
            d["terminated"] = "terminated=1" in ln
        elif ln.startswith("[BLACKOUT] ABORT"):
            d["abort"] = ln[len("[BLACKOUT] ABORT"):].strip()
        elif ln.startswith("[DIAGSEEN-S]"):
            d["seen_s"].append((float(kv["t"]), float(kv["wall"])))
        elif ln.startswith("[DIAGSEEN]"):
            d["seen"].append((float(kv["t"]), float(kv["wall"])))
    return d


td = tempfile.mkdtemp()
fake = os.path.join(td, "fake_topo.sh")
open(fake, "w", newline="\n").write('#!/bin/bash\ncase "$1" in\n  blackout) echo "$@" >> "$FAKE_LOG"; exit "${FAKE_RC:-0}" ;;\nesac\n')
clog, slog, outp, flog = (os.path.join(td, n) for n in ("c.log", "s.log", "blk.txt", "fake.log"))
os.environ["FAKE_LOG"] = flog


def wait_for(path, needle, timeout=60.0):
    """Block until `needle` is in the file at `path` (the observable event), bounded. -> bool"""
    t_end = time.time() + timeout
    while time.time() < t_end:
        try:
            if needle in open(path).read():
                return True
        except OSError:
            pass
        time.sleep(0.02)
    return False


def writers(stop, warm=True):
    """The fake client / server logs. They write until `stop` is set: a fixed write time raced the injector's own start-up (a loaded host starts a python3 child
    late, the writers had already ended and the stamped-line counts came up short)."""
    def cli():
        with open(clog, "w", buffering=1) as fh:
            for i in range(3):
                fh.write(f"[DIAG] t={0.1 * i:.1f}s win=1/1\n")        # the warm-up run's own lines: ignored
                time.sleep(0.05)
            if warm:
                fh.write('{"seconds":0.01,"warmup":true}\n')
            k = 0
            while not stop.is_set():
                k += 1
                fh.write(f"[DIAG] t={k * 0.1:.1f}s win=1/1\n")
                time.sleep(0.1)

    def srv():
        with open(slog, "w", buffering=1) as fh:
            k = 0
            while not stop.is_set():
                k += 1
                fh.write(f"[DIAG] t={k * 0.2 + 40:.1f}s np=2 np_act=2\n")      # the server's own axis: 40 s ahead
                time.sleep(0.2)

    return [threading.Thread(target=cli), threading.Thread(target=srv)]


def run(direction, leg="0", extra=(), warm=True, rc_env=None, topo=fake, onset="0.6", dur="0.8"):
    open(flog, "w").close()
    env = dict(os.environ)
    env.pop("FAKE_RC", None)
    if rc_env:
        env["FAKE_RC"] = rc_env
    stop = threading.Event()
    ths = writers(stop, warm)
    for t in ths:
        t.start()
    cp = subprocess.run([sys.executable, INJ, "--log", clog, "--srv-log", slog, "--out", outp, "--ns-cli", "rp-cli", "--ns-srv", "rp-srv", "--leg", leg, "--dir", direction,
                         "--scenario", "c2", "--seed", "42", "--onset-s", onset, "--dur-s", dur, "--tail-s", "0.4", "--topo", topo, *extra],
                        cwd=td, capture_output=True, text=True, env=env)
    stop.set()
    for t in ths:
        t.join()
    return cp, parse(open(outp).read()), open(flog).read().splitlines()


# ── c2s on leg 0: one tc call out, one back, on the client namespace's cli0 ──
cp, e, calls = run("c2s")
check("c2s: exit 0; start stamped at the warm-up line; exactly two topo calls: `blackout rp-cli cli0 c2 42 on`, then `... off`",
      cp.returncode == 0 and e["start"] is not None and len(calls) == 2 and calls[0].endswith("blackout rp-cli cli0 c2 42 on") and calls[1].endswith("blackout rp-cli cli0 c2 42 off"), (cp.returncode, calls, cp.stderr))
# Tolerances from 64 runs under 120 busy loops: onset error (on.wall_before - start - 0.6) max 0.09 s, p95 0.009; restore error (off - on - 0.8, which includes the on call) max 0.13 s,
# p95 0.053; so +-0.30 / +-0.40 are 3.3x / 3x the observed max. (The injector's START lags the warm-up write by up to 3.0 s under that load; nothing here is keyed to it.)
check("c2s: onset at start + 0.6 s (+-0.30), the restore 0.8 s after the onset call (+-0.40), both rc=0, `done` written, no ABORT",
      len(e["on"]) == 1 and len(e["off"]) == 1 and abs(float(e["on"][0]["wall_before"]) - e["start"] - 0.6) < 0.30
      and abs(float(e["off"][0]["wall_before"]) - float(e["on"][0]["wall_before"]) - 0.8) < 0.40 and e["on"][0]["rc"] == e["off"][0]["rc"] == "0"
      and e["on"][0]["dir"] == "c2s" and e["on"][0]["dev"] == "cli0" and e["done"] and e["abort"] is None, open(outp).read()[:500])
check("the client's [DIAG] lines are stamped only AFTER the warm-up line, the server's [DIAGSEEN-S] on its own axis, diag_t rides on the on/off lines",
      len(e["seen"]) >= 10 and min(t for t, _ in e["seen"]) >= 0.1 and len(e["seen_s"]) >= 5 and min(t for t, _ in e["seen_s"]) > 40 and "diag_t=" in open(outp).read())
# ── s2c on leg 1: the server namespace's srv1 ──
cp, e, calls = run("s2c", leg="1")
check("s2c leg 1: the calls go to rp-srv srv1 (the server's egress), on then off", cp.returncode == 0 and [c.split("blackout ")[1] for c in calls] == ["rp-srv srv1 c2 42 on", "rp-srv srv1 c2 42 off"]
      and e["on"][0]["dir"] == "s2c", (calls, cp.stderr))
# ── both: c2s then s2c at the onset, the same order at the restore ──
cp, e, calls = run("both")
check("both: four calls, c2s then s2c at the onset and again at the restore; four stamps", cp.returncode == 0 and [c.split("blackout ")[1] for c in calls] == [
    "rp-cli cli0 c2 42 on", "rp-srv srv0 c2 42 on", "rp-cli cli0 c2 42 off", "rp-srv srv0 c2 42 off"] and [x["dir"] for x in e["on"]] == ["c2s", "s2c"] and [x["dir"] for x in e["off"]] == ["c2s", "s2c"], (calls, e))
# ── an ABORT row: no warm-up line ──
cp, e, calls = run("c2s", warm=False, extra=("--max-wait-s", "0.8"))
check("ABORT row: no warm-up line within --max-wait-s -> `[BLACKOUT] ABORT no-warmup-line`, exit 3, NO topo call (nothing was switched)",
      cp.returncode == 3 and e["abort"] == "no-warmup-line" and calls == [] and e["start"] is None and not e["on"], (cp.returncode, e, calls))
# ── a tc call that returns non-zero ──
cp, e, calls = run("c2s", rc_env="1")
check("rc != 0 row: both stamps carry rc=1, the restore is STILL attempted, exit 4 (the scorer reads the row as a void: the blackout did not execute)",
      cp.returncode == 4 and len(calls) == 2 and e["on"][0]["rc"] == "1" and e["off"][0]["rc"] == "1", (cp.returncode, calls, e))

# ── SIGTERM: perf_rwm_c.sh stops the injector by PID once the client is gone ──
if os.name != "nt":
    def term_at(marker, onset="0.3", **kw):
        """TERM the injector once `marker` is in its output (a fixed delay raced its start-up on a loaded host)."""
        open(flog, "w").close()
        open(outp, "w").close()
        stop = threading.Event()
        ths = writers(stop)
        for t in ths:
            t.start()
        p = subprocess.Popen([sys.executable, INJ, "--log", clog, "--srv-log", slog, "--out", outp, "--leg", "0", "--dir", "c2s", "--scenario", "c2", "--seed", "42",
                              "--onset-s", onset, "--dur-s", "30", "--tail-s", "30", "--topo", fake, *kw.get("extra", ())], cwd=td, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        wait_for(outp, marker)
        p.send_signal(signal.SIGTERM)
        p.wait(timeout=30)
        stop.set()
        for t in ths:
            t.join()
        return p.returncode, parse(open(outp).read()), open(flog).read().splitlines()
    rc, e, calls = term_at("[BLACKOUT] on ")
    check("SIGTERM during the blackout: the leg is restored first (`off ... forced=1`), then `ABORT terminated`; the netem is never left at loss 100%",
          len(calls) == 2 and calls[1].endswith("off") and e["off"] and "forced" in e["off"][0] and e["abort"] is not None and e["abort"].startswith("terminated"), (rc, calls, e))
    rc, e, calls = term_at("[BLACKOUT] start", onset="20")
    check("SIGTERM before the onset (the client ended early): no tc call at all, `ABORT terminated` (the scorer reads it as an early end, not a harness fault)",
          calls == [] and e["abort"] is not None and e["abort"].startswith("terminated") and not e["on"], (rc, calls, e))
    # after the restore: a short dur, a long tail
    open(flog, "w").close()
    open(outp, "w").close()
    stop = threading.Event()
    ths = writers(stop)
    for t in ths:
        t.start()
    p = subprocess.Popen([sys.executable, INJ, "--log", clog, "--srv-log", slog, "--out", outp, "--leg", "0", "--dir", "c2s", "--scenario", "c2", "--seed", "42", "--onset-s", "0.2",
                          "--dur-s", "0.3", "--tail-s", "30", "--topo", fake], cwd=td, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    wait_for(outp, "[BLACKOUT] off ")
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=30)
    stop.set()
    for t in ths:
        t.join()
    e = parse(open(outp).read())
    check("SIGTERM after the restore (in the stamping tail): `done ... terminated=1`, no ABORT, exactly the two calls", e["done"] and e["terminated"] and e["abort"] is None and len(open(flog).read().splitlines()) == 2, e)

# ── the real topo_dual.sh against a stubbed `ip`: injector -> blackout verb -> the tc argv ──
if shutil.which("bash"):
    bind = os.path.join(td, "bin")
    os.makedirs(bind)
    open(os.path.join(bind, "ip"), "w", newline="\n").write('#!/bin/bash\nprintf "%s\\n" "$*" >> "$IP_LOG"\n')
    os.chmod(os.path.join(bind, "ip"), 0o755)
    iplog = os.path.join(td, "ip.log")
    os.environ["IP_LOG"] = iplog
    open(iplog, "w").close()
    env_path = os.environ["PATH"]
    os.environ["PATH"] = bind + os.pathsep + env_path
    cp, e, calls = run("both", topo=os.path.join(HERE, "topo_dual.sh"), extra=())
    os.environ["PATH"] = env_path
    ips = open(iplog).read().splitlines()
    want = ["netns exec rp-cli tc qdisc change dev cli0 root netem delay 5ms 3ms rate 100mbit seed 42 loss 100%",
            "netns exec rp-srv tc qdisc change dev srv0 root netem delay 5ms 3ms rate 100mbit loss 100%",
            "netns exec rp-cli tc qdisc change dev cli0 root netem delay 5ms 3ms rate 100mbit loss gemodel 1.3% 50% seed 42",
            "netns exec rp-srv tc qdisc change dev srv0 root netem delay 5ms 3ms rate 100mbit"]
    check("real topo_dual.sh under the injector (both directions, leg 0, c2): the tc argv is, in order, loss 100% on cli0 and srv0, then the two full lines restored; nothing else",
          cp.returncode == 0 and ips == want, (cp.returncode, cp.stderr[-300:], ips))

# ── session rejoin-5: the neighbour pin (--neigh-pin): static entries in both namespaces before the transfer, the [NEIGH] witness right after the restore. A fake `ip` keeps one neighbour entry per namespace ──
fake_ip = os.path.join(td, "fake_ip.sh")
open(fake_ip, "w", newline="\n").write(r'''#!/bin/bash
# fake ip: `-n NS -o link show dev DEV`, `-n NS -o -4 addr show dev DEV`, `-n NS neigh replace IP lladdr MAC dev DEV nud permanent`, `-n NS neigh show dev DEV`; every argv is logged in $IP_LOG
printf "%s\n" "$*" >> "$IP_LOG"
ns="$2"; n=1; [ "$ns" = rp-srv ] && n=2
case "$3 $4 $5" in
  "-o link show") echo "7: $7@if8: <BROADCAST,MULTICAST,UP> mtu 1500 qdisc netem state UP link/ether 6e:00:00:00:00:0$n brd ff:ff:ff:ff:ff:ff" ;;
  "-o -4 addr") echo "7: $8 inet 10.77.0.$n/24 scope global $8" ;;
  "neigh replace "*) [ -z "$FAKE_PIN_RC" ] || exit "$FAKE_PIN_RC"; echo "$5 lladdr $7 PERMANENT" > "$IP_STATE.$ns" ;;
  "neigh show dev")
    [ -f "$IP_STATE.$ns" ] || exit 0
    line="$(cat "$IP_STATE.$ns")"
    case "$FAKE_NEIGH_BAD" in "$ns:"*) line="${line% PERMANENT} ${FAKE_NEIGH_BAD#*:}" ;; esac
    echo "$line" ;;
esac
''')
ip_log, ip_state = os.path.join(td, "ip.argv"), os.path.join(td, "ip.state")
os.environ["IP_LOG"], os.environ["IP_STATE"] = ip_log, ip_state


def neigh_run(extra, env_extra=None):
    for f in [ip_log] + [ip_state + "." + n for n in ("rp-cli", "rp-srv")]:
        if os.path.exists(f):
            os.remove(f)
    env = dict(os.environ, FAKE_PIN_RC="", FAKE_NEIGH_BAD="")
    env.update(env_extra or {})
    open(flog, "w").close()
    stop = threading.Event()
    ths = writers(stop)
    for th in ths:
        th.start()
    cp = subprocess.run([sys.executable, INJ, "--log", clog, "--srv-log", slog, "--out", outp, "--ns-cli", "rp-cli", "--ns-srv", "rp-srv", "--leg", "0", "--dir", "c2s", "--scenario", "c2", "--seed", "42",
                         "--onset-s", "0.4", "--dur-s", "0.5", "--tail-s", "0.3", "--topo", fake, "--ip-cmd", "bash " + fake_ip, *extra], cwd=td, capture_output=True, text=True, env=env)
    stop.set()
    for th in ths:
        th.join()
    return cp, open(outp).read(), (open(ip_log).read().splitlines() if os.path.exists(ip_log) else [])


cp, txt, ipl = neigh_run(["--neigh-pin"])
ls = txt.splitlines()
pin_cmds = [x for x in ipl if " neigh replace " in x]
check("--neigh-pin: the pin command is `ip -n <ns> neigh replace <peer ip> lladdr <peer mac> dev <dev> nud permanent`, client to server and server to client, addresses read off the pair",
      cp.returncode == 0 and pin_cmds == ["-n rp-cli neigh replace 10.77.0.2 lladdr 6e:00:00:00:00:02 dev cli0 nud permanent", "-n rp-srv neigh replace 10.77.0.1 lladdr 6e:00:00:00:00:01 dev srv0 nud permanent"], (cp.returncode, cp.stderr[-300:], ipl))
i_pin = max((i for i, x in enumerate(ls) if x.startswith("[NEIGHPIN]")), default=-1)
i_start = next((i for i, x in enumerate(ls) if x.startswith("[BLACKOUT] start")), -1)
i_on = next((i for i, x in enumerate(ls) if x.startswith("[BLACKOUT] on ")), -1)
i_off = next((i for i, x in enumerate(ls) if x.startswith("[BLACKOUT] off ")), -1)
neigh_lines = [x for x in ls if x.startswith("[NEIGH] ")]
check("... the pin is stamped (rc=0 per end) BEFORE the warm-up wait / start stamp and the first blackout call, the witness is two `[NEIGH]` lines (cli, srv: state=PERMANENT) written AFTER the restore stamp",
      sum(1 for x in ls if x.startswith("[NEIGHPIN] ") and x.endswith("rc=0")) == 2 and 0 <= i_pin < i_start < i_on < i_off < min((i for i, x in enumerate(ls) if x.startswith("[NEIGH] ")), default=-1)
      and len(neigh_lines) == 2 and neigh_lines[0].startswith("[NEIGH] ns=cli dev=cli0 peer=10.77.0.2 state=PERMANENT") and neigh_lines[1].startswith("[NEIGH] ns=srv dev=srv0 peer=10.77.0.1 state=PERMANENT"), (i_pin, i_start, i_on, i_off, ls[:12]))
cp2, txt2, ipl2 = neigh_run(["--neigh-pin"], {"FAKE_NEIGH_BAD": "rp-srv:STALE"})
check("--neigh-pin: an entry that is not PERMANENT at the restore is printed as it reads (`state=STALE`): the scorer voids the row", cp2.returncode == 0 and "[NEIGH] ns=srv dev=srv0 peer=10.77.0.1 state=STALE" in txt2 and "[NEIGH] ns=cli dev=cli0 peer=10.77.0.2 state=PERMANENT" in txt2, txt2[-500:])
cp3, txt3, ipl3 = neigh_run(["--neigh-pin"], {"FAKE_PIN_RC": "2"})
check("--neigh-pin: a pin command that fails is stamped rc=2 and the witness reads MISSING (the row voids; the injector still switches and restores)", cp3.returncode == 0 and txt3.count("[NEIGHPIN] ns=") == 2 and "rc=2" in txt3 and txt3.count("state=MISSING") == 2 and "[BLACKOUT] off " in txt3, txt3[-500:])
cp4, txt4, ipl4 = neigh_run([])
check("without --neigh-pin (rejoin-3 / rejoin-4 rows): no `ip` call at all, no [NEIGHPIN] / [NEIGH] line: the injector runs exactly as before", cp4.returncode == 0 and ipl4 == [] and "[NEIGH" not in txt4 and "[BLACKOUT] done" in txt4, (ipl4, txt4[-300:]))

# ── the perf_rwm_c.sh hook: the RWM_BLACKOUT block and the stop block are extracted between their marker comments and EXECUTED (as stubrun's PERF_STUB executes the F2 lines) ──
perf = open(os.path.join(HERE, "perf_rwm_c.sh"), encoding="utf-8").read()
m = re.search(r"^# BLACKOUT-BEGIN.*?\n(.*?)^# BLACKOUT-END", perf, re.S | re.M)
ms = re.search(r"^# BLACKOUT-STOP-BEGIN.*?\n(.*?)^# BLACKOUT-STOP-END", perf, re.S | re.M)
check("perf_rwm_c.sh carries the RWM_BLACKOUT block (BLACKOUT-BEGIN / END) and the stop block (BLACKOUT-STOP-BEGIN / END): the injector is started with the leg's scenario and leg_seed and stopped by PID after the client",
      m is not None and ms is not None and "blackout_inject.py" in m.group(1) and 'if [[ -n "${RWM_BLACKOUT:-}" ]]' in m.group(1) and 'leg_seed "${SEED:-42}" "$_blleg"' in m.group(1) and 'kill -TERM "$BLK_PID"' in ms.group(1))
if m and ms and shutil.which("bash"):
    hd = os.path.join(td, "hook")
    os.makedirs(hd)
    for f in ("blackout_inject.py", "lib.sh"):
        shutil.copyfile(os.path.join(HERE, f), os.path.join(hd, f))
    shutil.copyfile(fake, os.path.join(hd, "topo_dual.sh"))
    cl, sl = os.path.join(td, "rwm-c.log"), os.path.join(td, "rwm-s.log")
    # the extracted blocks write /tmp/rwm-*.txt in the real script; the sandbox's paths here
    blk, stop = (x.group(1).replace("/tmp/", td + "/") for x in (m, ms))
    # "the client runs" until the injector has restored the leg (a fixed `sleep 2.5` raced the injector's start-up on a loaded host); bounded at 60 s
    wait_off = "for _i in $(seq 1 1200); do grep -q '^.BLACKOUT. off ' " + td + "/rwm-blk.txt 2>/dev/null && break; sleep 0.05; done\n"
    script = "set -euo pipefail\nsource ./lib.sh\nNS_CLI=rp-cli; NS_SRV=rp-srv; SCENA=c2; SCENB=c3; SEED=42\n" + blk + wait_off + stop + "echo HOOK-END\n"

    def hook(spec, neigh=None):
        open(flog, "w").close()
        for f in ("rwm-blk.txt", "rwm-blk.err"):
            try:
                os.remove(os.path.join(td, f))
            except OSError:
                pass
        open(cl, "w").write('[DIAG] t=0.1s x\n{"seconds":0.01,"warmup":true}\n')
        open(sl, "w").write("")

        stop = threading.Event()

        def feed():
            k = 0
            while not stop.is_set():      # until the hook has ended: a fixed feed time raced the injector's start-up
                k += 1
                with open(cl, "a") as fh:
                    fh.write(f"[DIAG] t={k * 0.1:.1f}s x\n")
                with open(sl, "a") as fh:
                    fh.write(f"[DIAG] t={k * 0.2 + 50:.1f}s x\n")
                time.sleep(0.1)
        env = dict(os.environ)
        env.pop("RWM_BLACKOUT", None)
        env.pop("LD_NEIGH_PIN", None)
        if neigh is not None:
            env["LD_NEIGH_PIN"] = neigh
        if spec:
            env["RWM_BLACKOUT"] = spec
        th = threading.Thread(target=feed)
        th.start()
        cp = subprocess.run(["bash", "-c", script], cwd=hd, env=env, capture_output=True, text=True)
        stop.set()
        th.join()
        p = os.path.join(td, "rwm-blk.txt")
        return cp, parse(open(p).read()) if os.path.exists(p) else None

    cp, got = hook("0:c2s:0.4:0.5")
    flogtxt = open(flog).read().splitlines()
    check("the hook EXECUTES (RWM_BLACKOUT=0:c2s:0.4:0.5): the injector starts at the warm-up line, switches cli0 on then off with leg 0's scenario c2 and `leg_seed 42 0`, writes rwm-blk.txt, the stop block ends it by PID",
          cp.returncode == 0 and "HOOK-END" in cp.stdout and got and got["start"] is not None and len(got["on"]) == 1 and len(got["off"]) == 1 and got["on"][0]["dev"] == "cli0"
          and len(flogtxt) == 2 and " c2 " in flogtxt[0] and flogtxt[0].endswith(" on") and flogtxt[1].endswith(" off"), (cp.returncode, cp.stderr[-300:], flogtxt, got))
    check("... and the server's [DIAG] lines reach rwm-blk.txt as [DIAGSEEN-S] (the server's own axis)", got and len(got["seen_s"]) >= 3 and min(t for t, _ in got["seen_s"]) > 50, got and got["seen_s"][:3])
    # the neighbour pin's switch: LD_NEIGH_PIN=1 adds --neigh-pin to the injector (this host's `ip` has no rp-cli namespace, so the pin FAILs and says so in the stamp file: proof the flag arrived); unset or 0 adds nothing
    raw = lambda: open(os.path.join(td, "rwm-blk.txt")).read()  # noqa: E731
    cp, got = hook("0:c2s:0.4:0.5", neigh="1")
    check("LD_NEIGH_PIN=1: the hook starts the injector with --neigh-pin (a [NEIGHPIN] stamp and a [NEIGH] witness line are in rwm-blk.txt)", cp.returncode == 0 and "[NEIGHPIN]" in raw() and "[NEIGH] ns=cli" in raw() and "[NEIGH] ns=srv" in raw(), (cp.returncode, cp.stderr[-300:], raw()[:300]))
    for v in (None, "0"):
        cp, got = hook("0:c2s:0.4:0.5", neigh=v)
        check(f"LD_NEIGH_PIN {'unset' if v is None else '=0'}: no --neigh-pin, no [NEIGH*] stamp (rejoin-3 / rejoin-4 rows)", cp.returncode == 0 and got and "[NEIGH" not in raw(), (cp.returncode, raw()[:300]))
    cp, got = hook("")
    check("RWM_BLACKOUT unset: nothing runs, nothing is written (no rwm-blk.txt, no topo call)", cp.returncode == 0 and got is None and open(flog).read() == "", (cp.returncode, cp.stderr[-300:]))
    cp, got = hook("0:sideways:20:40")
    check("a malformed RWM_BLACKOUT (direction sideways) is refused with exit 2 before any injector starts", cp.returncode == 2 and got is None and open(flog).read() == "", (cp.returncode, cp.stderr[-300:]))
    cp, got = hook("x:c2s:20:40")
    check("a non-numeric leg is refused with exit 2", cp.returncode == 2 and got is None, (cp.returncode, cp.stderr[-300:]))

# ── realtc-check: the rehearsal's real-tc idle-namespace check, against a fake topology that keeps a qdisc line in a state file ──
rt_state, rt_log, rt_out = (os.path.join(td, n) for n in ("rt_state", "rt_topo.log", "rt_out.txt"))
rt_topo = os.path.join(td, "rt_topo.sh")
open(rt_topo, "w", newline="\n").write('''#!/bin/bash
# fake topo_dual.sh: up / down / blackout keep a one-line qdisc in $RT_STATE (the probe is `cat $RT_STATE`)
echo "$@" >> "$RT_LOG"
base="qdisc netem 1: root refcnt 2 limit 1000 delay 5ms rate 100Mbit loss gemodel 1% 25%"
case "$1" in
  up) [ -z "$RT_UP_RC" ] || exit "$RT_UP_RC"; echo "$base" > "$RT_STATE" ;;
  down) rm -f "$RT_STATE" ;;
  blackout) if [ "$6" = on ]; then [ -z "$RT_ON_DELAY" ] || sleep "$RT_ON_DELAY"; [ "$RT_STUCK" = "noloss" ] && exit 0; echo "qdisc netem 1: root refcnt 2 limit 1000 delay 5ms rate 100Mbit loss 100%" > "$RT_STATE"
            else [ "$RT_STUCK" = "stuck" ] && exit 0; echo "$base" > "$RT_STATE"; fi ;;
esac
''')


def realtc(env_extra=None, args=()):
    for f in (rt_state, rt_log, rt_out):
        if os.path.exists(f):
            os.remove(f)
    env = dict(os.environ, RT_STATE=rt_state, RT_LOG=rt_log, RT_UP_RC="", RT_STUCK="", RT_ON_DELAY="")
    env.update(env_extra or {})
    cp = subprocess.run([sys.executable, INJ, "realtc-check", "--out", rt_out, "--topo", rt_topo, "--probe", "cat " + rt_state, "--dur-s", "0.8", *args], capture_output=True, text=True, env=env, timeout=60)
    return cp, (open(rt_log).read() if os.path.exists(rt_log) else "")


cp, tl = realtc()
check("realtc-check: a one-second-class blackout on the idle pair passes: topology up, one on and one off (rc 0), `loss 100%` seen mid-blackout, the line restored, topology down again",
      cp.returncode == 0 and "[REALTC] PASS" in cp.stdout and tl.startswith("up c2 c3 --seed 1") and tl.count("blackout rp-cli cli0 c2 1 on") == 1 and tl.count("blackout rp-cli cli0 c2 1 off") == 1 and tl.strip().endswith("down") and not os.path.exists(rt_state)
      and "[REALTC] PASS" in open(rt_out).read(), (cp.returncode, cp.stdout, cp.stderr[-300:], tl))
cp, tl = realtc({"RT_ON_DELAY": "1.5"})
check("realtc-check: a slow start (the first tc call takes 1.5 s, as on a loaded host) still passes: the probe waits for `loss 100%` instead of reading at a fixed time (this FAILED with the fixed 0.95 s sleep)",
      cp.returncode == 0 and "[REALTC] PASS" in cp.stdout, (cp.returncode, cp.stdout, tl))
cp, tl = realtc({"RT_STUCK": "noloss"})
check("realtc-check: a blackout that never reaches the qdisc (no `loss 100%` mid-blackout) is [REALTC] FAIL, exit 3, naming it; the topology is still taken down", cp.returncode == 3 and "[REALTC] FAIL" in cp.stdout and "no `loss 100%`" in cp.stdout and tl.strip().endswith("down"), (cp.returncode, cp.stdout))
cp, tl = realtc({"RT_STUCK": "stuck"})
check("realtc-check: a restore that leaves the line at loss 100% is FAIL (not restored to its pre-blackout line)", cp.returncode == 3 and "not restored" in cp.stdout and tl.strip().endswith("down"), (cp.returncode, cp.stdout))
cp, tl = realtc({"RT_UP_RC": "1"})
check("realtc-check: a topology that does not come up is FAIL (exit 3) before any blackout", cp.returncode == 3 and "topology up" in cp.stdout and "blackout" not in tl, (cp.returncode, cp.stdout, tl))
cp, tl = realtc({"RT_FAIL_NOTHING": "1"}, ("--probe", "false"))
check("realtc-check: a probe that cannot read the qdisc is FAIL, never a pass", cp.returncode == 3 and "cannot be read" in cp.stdout, (cp.returncode, cp.stdout))
def realtc_pin(env_extra=None):
    for f in [ip_log] + [ip_state + "." + n for n in ("rp-cli", "rp-srv")]:
        if os.path.exists(f):
            os.remove(f)
    return realtc(dict({"FAKE_PIN_RC": "", "FAKE_NEIGH_BAD": ""}, **(env_extra or {})), ("--neigh-pin", "--ip-cmd", "bash " + fake_ip))


cp, tl = realtc_pin()
check("realtc-check --neigh-pin: the pin holds across the blackout on / off: both namespaces' entries read PERMANENT mid-blackout and after the restore, and in the injector's own [NEIGH] witness lines: PASS names it",
      cp.returncode == 0 and "[REALTC] PASS" in cp.stdout and "neighbour entries PERMANENT" in cp.stdout and sum(1 for x in open(ip_log).read().splitlines() if " neigh show " in x) >= 6, (cp.returncode, cp.stdout, cp.stderr[-300:]))
cp, tl = realtc_pin({"FAKE_NEIGH_BAD": "rp-cli:REACHABLE"})
check("realtc-check --neigh-pin: an entry that is not PERMANENT (REACHABLE at the client end) is FAIL naming mid-blackout, after the restore and the witness lines", cp.returncode == 3 and "[REALTC] FAIL" in cp.stdout and "not PERMANENT at both ends mid-blackout: cli REACHABLE" in cp.stdout and "after the restore" in cp.stdout and "witness lines" in cp.stdout, (cp.returncode, cp.stdout))
cp, tl = realtc_pin({"FAKE_PIN_RC": "1"})
check("realtc-check --neigh-pin: a pin that did not take (no entry at all) is FAIL", cp.returncode == 3 and "MISSING" in cp.stdout, (cp.returncode, cp.stdout))
cp, tl = realtc()
check("realtc-check without --neigh-pin is unchanged (no `ip` call, PASS has no neighbour clause)", cp.returncode == 0 and "neighbour" not in cp.stdout, (cp.returncode, cp.stdout))
src_inj = open(INJ).read()
check("the real-tc check runs the injector as a child with the registered leg 0 / c2s direction and takes no live-row path (it never touches an engine or a log of a row)", 'a.ns_cli, "--ns-srv", a.ns_srv, "--leg", "0", "--dir", "c2s"' in src_inj and "raptorpath" not in src_inj)

shutil.rmtree(td, ignore_errors=True)
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
