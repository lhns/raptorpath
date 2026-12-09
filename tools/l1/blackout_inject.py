#!/usr/bin/env python3
"""The leg-blackout injector (leg-rejoin guard, docs/derivations/leg-rejoin-owner-loop.md 7.2; harness only, no engine code). Model: event_inject.py.

Started with the client by perf_rwm_c.sh (RWM_BLACKOUT=<leg>:<dir>:<onset_s>:<dur_s>). It polls the client log every 20 ms, takes TRANSFER START as the wall time
at which the warm-up JSON line (`"warmup":true`) appears, switches the named direction of the named leg to `loss 100%` at start + onset_s and restores it dur_s
later (`topo_dual.sh blackout`, a `tc qdisc change` of the FULL netem line each way). dir: c2s = the client namespace's egress on that leg (cli<leg>), s2c = the
server namespace's egress (srv<leg>), both = the two, c2s first.

It stamps the wall time at which every `[DIAG] t=` line of the client log AND of the server log appears (the two processes have their own t axes): the parser maps
each end's [RJ] / [DIAG] times onto one axis (offset = median(wall_seen - t_printed) per end, as plan 46's parser does; tolerance +-0.15 s).

Output (--out), one line each:
    [BLACKOUT] start wall=<s> leg=<i> dir=<d> onset_s=<s> dur_s=<s>
    [BLACKOUT] on  dir=<c2s|s2c> dev=<dev> wall_before=<s> wall_after=<s> rc=<n> diag_t=<s>
    [BLACKOUT] off dir=<c2s|s2c> dev=<dev> wall_before=<s> wall_after=<s> rc=<n> diag_t=<s> [forced=1]
    [BLACKOUT] done wall=<s>   |   [BLACKOUT] ABORT <reason>
    [DIAGSEEN] t=<s> wall=<s>        the client's [DIAG] lines, after the warm-up line
    [DIAGSEEN-S] t=<s> wall=<s>      the server's [DIAG] lines, from the warm-up line on
    [NEIGHPIN] ns=<cli|srv> dev=<dev> peer=<ip> lladdr=<mac> rc=<n>     (--neigh-pin only) the static neighbour entry set at the start
    [NEIGH] ns=<cli|srv> dev=<dev> peer=<ip> state=<STATE|MISSING> lladdr=<mac|->   (--neigh-pin only) the leg's neighbour entry for the peer, both namespaces, read right after the restore
`diag_t` is the injector's own estimate of the client's [DIAG] axis at the call. A SIGTERM (perf_rwm_c.sh stops the injector by PID when the client ended early)
restores a switched direction first and stamps the `off` line with `forced=1` (the row's netem is never left at loss 100%) and writes `ABORT terminated`; a TERM after the restore only writes `done ... terminated=1`. Exit 0; 3 abort (no warm-up line, no
base scenario); 4 any tc call returned non-zero (the restore is still attempted).

`--neigh-pin` (session rejoin-5, registration reg-rejoin-hs.md; test rig only): netem's 100 % loss also drops ARP, so the kernel's neighbour queue could hold blackout-era Initials and release them after the restore. Before the
warm-up wait (so before the transfer) the leg's two neighbour entries are made static in BOTH namespaces (`ip -n <ns> neigh replace <peer ip> lladdr <peer mac> dev <dev> nud permanent`; addresses read off the veth pair), and
right after the restore the injector prints the witness `[NEIGH]` line per namespace; the scorer voids a row whose entry is not PERMANENT. perf_rwm_c.sh passes the flag when LD_NEIGH_PIN=1 (loopdiag_rejoin.sh sets it for rejoin-5 only).

`realtc-check` (the rehearsal's real-tc idle-namespace check, registration section 8; loopdiag_rejoin.sh rj_realtc_check): the part the stub cannot cover. Brings an IDLE namespace pair up
(`topo_dual.sh up`, no engine), runs this injector once against the REAL `tc` for a one-second blackout of leg 0 client-to-server, and reads the live qdisc in the middle of the blackout (it must
carry `loss 100%`) and after the restore (it must be back to the line it had before). Prints `[REALTC] PASS ...` or `[REALTC] FAIL <why>` (and the same into --out), exit 0 / 3, and always takes the
topology down again. With --neigh-pin the injector child pins the leg's neighbour entries and the check also requires both namespaces' entries to read PERMANENT in the middle of the blackout, after the restore, and in
the injector's own [NEIGH] witness lines (the pin holds across the blackout's on / off).
    blackout_inject.py realtc-check --out <file> [--scenario c2] [--seed 1] [--dur-s 1] [--topo ./topo_dual.sh] [--ns-cli rp-cli] [--dev cli0] [--no-topo] [--probe "<cmd with {ns} {dev}>"] [--neigh-pin] [--ip-cmd ip]
"""
import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

DIAG_T = re.compile(r"\[DIAG\] t=([\d.]+)s ")
WARMUP = '"warmup":true'


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:            # e.g. no `bash` on a host without it: a failed call, never a crash of the injector
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def leg_ends(ns_cli, ns_srv, leg):
    """The leg's two ends as (tag, namespace, device): the client's cli<leg> and the server's srv<leg> (topo_dual.sh)."""
    return [("cli", ns_cli, f"cli{leg}"), ("srv", ns_srv, f"srv{leg}")]


def link_addr(ipc, ns, dev):
    """-> (ip, mac) of a device in a namespace, or None when either cannot be read."""
    mac = re.search(r"link/ether (\S+)", sh(ipc + ["-n", ns, "-o", "link", "show", "dev", dev]).stdout or "")
    ip4 = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", sh(ipc + ["-n", ns, "-o", "-4", "addr", "show", "dev", dev]).stdout or "")
    return (ip4.group(1), mac.group(1)) if mac and ip4 else None


def neigh_pin(ipc, ends, say):
    """Make the leg's neighbour entries static in both namespaces (`nud permanent`): each end gets the other's ip and mac. -> {tag: (ip, mac)} of the ends, or None when an address could not be read."""
    addr = {tag: link_addr(ipc, ns, dev) for tag, ns, dev in ends}
    if None in addr.values():
        say(f"[NEIGHPIN] FAIL no address: {', '.join(f'{tag}={v}' for tag, v in addr.items())}")
        return None
    for (tag, ns, dev), (otag, _, _) in zip(ends, reversed(ends)):
        pip, pmac = addr[otag]
        r = sh(ipc + ["-n", ns, "neigh", "replace", pip, "lladdr", pmac, "dev", dev, "nud", "permanent"])
        say(f"[NEIGHPIN] ns={tag} dev={dev} peer={pip} lladdr={pmac} rc={r.returncode}")
    return addr


def neigh_state(ipc, ns, dev, peer_ip):
    """-> (state, lladdr) of the namespace's neighbour entry for the peer: the last word of its `ip neigh show` line (PERMANENT, REACHABLE, STALE, INCOMPLETE, FAILED ...), MISSING when the entry or the call is absent."""
    r = sh(ipc + ["-n", ns, "neigh", "show", "dev", dev])
    for ln in (r.stdout or "").splitlines():
        w = ln.split()
        if w and w[0] == peer_ip:
            m = re.search(r"lladdr (\S+)", ln)
            return w[-1], (m.group(1) if m else "-")
    return "MISSING", "-"


def neigh_read(ipc, ends, addr=None):
    """-> [(tag, dev, peer_ip, state, lladdr)] for both ends, the peer's ip read off the pair when the pin did not return it."""
    out = []
    for (tag, ns, dev), (otag, ons, odev) in zip(ends, reversed(ends)):
        a = (addr or {}).get(otag) or link_addr(ipc, ons, odev)
        pip = a[0] if a else "-"
        out.append((tag, dev, pip) + (neigh_state(ipc, ns, dev, pip) if a else ("MISSING", "-")))
    return out


def neigh_witness(ipc, ends, addr, say):
    """The `[NEIGH]` witness lines, one per end, read at the restore."""
    for tag, dev, pip, state, mac in neigh_read(ipc, ends, addr):
        say(f"[NEIGH] ns={tag} dev={dev} peer={pip} state={state} lladdr={mac}")


class Tail:
    """Incremental reader of a log: complete lines only."""

    def __init__(self, path):
        self.path, self.pos, self.buf = path, 0, b""

    def lines(self):
        if not self.path:
            return []
        try:
            with open(self.path, "rb") as fh:
                fh.seek(self.pos)
                data = fh.read()
        except OSError:
            return []
        self.pos += len(data)
        self.buf += data
        parts = self.buf.split(b"\n")
        self.buf = parts.pop()
        return [p.decode("utf-8", "replace") for p in parts]


class Terminated(Exception):
    pass


def _on_term(signum, frame):
    raise Terminated()


def realtc_main(argv):
    ap = argparse.ArgumentParser(prog="blackout_inject.py realtc-check")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenario", default="c2")
    ap.add_argument("--scenario-b", default="c3")
    ap.add_argument("--seed", default="1")
    ap.add_argument("--dur-s", type=float, default=1.0)
    ap.add_argument("--topo", default="./topo_dual.sh")
    ap.add_argument("--ns-cli", default="rp-cli")
    ap.add_argument("--ns-srv", default="rp-srv")
    ap.add_argument("--dev", default="cli0")
    ap.add_argument("--no-topo", action="store_true", help="the topology is already up (and is left up)")
    ap.add_argument("--probe", default="ip netns exec {ns} tc qdisc show dev {dev}")
    ap.add_argument("--neigh-pin", action="store_true", help="the injector child pins the leg's neighbour entries; the check requires them PERMANENT mid-blackout and after the restore")
    ap.add_argument("--ip-cmd", default="ip", help="the ip command (a test seam)")
    a = ap.parse_args(argv)
    ipc = a.ip_cmd.split()
    why = []
    out = open(a.out, "w", buffering=1)

    def say(s):
        out.write(s + chr(10))
        print(s)

    probe_cmd = [x.format(ns=a.ns_cli, dev=a.dev) for x in a.probe.split()]

    def qdisc():
        r = sh(probe_cmd)
        return (r.stdout or "") if r.returncode == 0 else None

    up = False
    td = tempfile.mkdtemp(prefix="rj-realtc-")
    inj = None
    try:
        if not a.no_topo:
            r = sh(["bash", a.topo, "up", a.scenario, a.scenario_b, "--seed", a.seed])
            if r.returncode != 0:
                say(f"[REALTC] FAIL topology up rc={r.returncode}: {(r.stderr or r.stdout or '')[-200:].strip()}")
                return 3
            up = True
        before = qdisc()
        if before is None:
            say("[REALTC] FAIL the live qdisc cannot be read (the probe command failed)")
            return 3
        clog, blk = os.path.join(td, "cli.log"), os.path.join(td, "blk.txt")
        with open(clog, "w") as fh:
            fh.write('{"seconds":0.01,"warmup":true}' + chr(10))      # the warm-up line starts the injector's clock
        onset = 0.3
        inj = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--log", clog, "--out", blk, "--ns-cli", a.ns_cli, "--ns-srv", a.ns_srv, "--leg", "0", "--dir", "c2s",
                                "--scenario", a.scenario, "--seed", a.seed, "--onset-s", str(onset), "--dur-s", str(a.dur_s), "--tail-s", "0.2", "--topo", a.topo, "--ip-cmd", a.ip_cmd] + (["--neigh-pin"] if a.neigh_pin else []), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        # Read the live qdisc until `loss 100%` shows (or the injector has ended): a fixed sleep to the middle of the window raced the injector's own start-up
        # (python3 + the first `tc` call take longer on a loaded host, so the probe came before the blackout and the check failed on a healthy injector).
        mid, t_end = None, time.time() + onset + a.dur_s + 60.0
        while inj.poll() is None and time.time() < t_end:
            mid = qdisc()
            if mid is not None and "loss 100%" in mid:
                break
            time.sleep(0.02)
        nb_mid = neigh_read(ipc, leg_ends(a.ns_cli, a.ns_srv, 0)) if a.neigh_pin else []      # the entries in the middle of the blackout
        rc = inj.wait(timeout=60)
        inj = None
        after = qdisc()
        nb_after = neigh_read(ipc, leg_ends(a.ns_cli, a.ns_srv, 0)) if a.neigh_pin else []
        txt = open(blk).read() if os.path.exists(blk) else ""
        if rc != 0:
            why.append(f"the injector exited {rc}: {txt.strip()[-200:]}")
        if len(re.findall(r"^\[BLACKOUT\] on .* rc=0 ", txt, re.M)) != 1 or len(re.findall(r"^\[BLACKOUT\] off .* rc=0 ", txt, re.M)) != 1:
            why.append("the injector's on / off stamps are not one rc=0 each")
        if mid is None or "loss 100%" not in mid:
            why.append(f"no `loss 100%` on {a.dev} in the middle of the blackout: {(mid or 'unreadable').strip()[:160]}")
        if after is None or "loss 100%" in after or after.split() != before.split():
            why.append(f"{a.dev} was not restored to its pre-blackout line: before {before.strip()[:100]!r} after {(after or 'unreadable').strip()[:100]!r}")
        if a.neigh_pin:      # the pin holds across the blackout's on / off: PERMANENT at both ends mid-blackout, after the restore, and in the injector's own witness lines at the restore
            for when, rd in (("mid-blackout", nb_mid), ("after the restore", nb_after)):
                bad = [f"{tag} {state}" for tag, _, _, state, _ in rd if state != "PERMANENT"]
                if len(rd) != 2 or bad:
                    why.append(f"the neighbour entry is not PERMANENT at both ends {when}: {', '.join(bad) or 'unread'}")
            wl = re.findall(r"^\[NEIGH\] ns=(\w+) .* state=(\S+)", txt, re.M)
            if sorted(t_ for t_, _ in wl) != ["cli", "srv"] or any(st != "PERMANENT" for _, st in wl):
                why.append(f"the injector's [NEIGH] witness lines at the restore are not one PERMANENT per end: {wl}")
        say("[REALTC] " + ("PASS one-second blackout on the idle pair: on / off rc 0, `loss 100%` seen mid-blackout, the line restored" + (", the neighbour entries PERMANENT at both ends mid-blackout, after the restore and at the witness" if a.neigh_pin else "") if not why else "FAIL " + "; ".join(why)))
        return 0 if not why else 3
    finally:
        if inj is not None:
            inj.terminate()
        if up:
            sh(["bash", a.topo, "down"])


def main(argv):
    if argv and argv[0] == "realtc-check":
        return realtc_main(argv[1:])
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True, help="the client log (transfer start = its warm-up line)")
    ap.add_argument("--srv-log", default="", help="the server log (its [DIAG] lines are stamped too)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ns-cli", default="rp-cli")
    ap.add_argument("--ns-srv", default="rp-srv")
    ap.add_argument("--leg", type=int, required=True)
    ap.add_argument("--dir", required=True, choices=("c2s", "s2c", "both"))
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--seed", default="")
    ap.add_argument("--onset-s", type=float, required=True)
    ap.add_argument("--dur-s", type=float, required=True)
    ap.add_argument("--topo", default="./topo_dual.sh")
    ap.add_argument("--max-wait-s", type=float, default=180.0)
    ap.add_argument("--poll-s", type=float, default=0.02)
    ap.add_argument("--tail-s", type=float, default=5.0, help="keep stamping [DIAG] lines this long after the restore")
    ap.add_argument("--neigh-pin", action="store_true", help="pin the leg's neighbour entries (static, both namespaces) before the warm-up wait and print the [NEIGH] witness at the restore")
    ap.add_argument("--ip-cmd", default="ip", help="the ip command (a test seam)")
    a = ap.parse_args(argv)
    ipc = a.ip_cmd.split()
    ends = leg_ends(a.ns_cli, a.ns_srv, a.leg)
    pinned = [None]

    out = open(a.out, "w", buffering=1)
    signal.signal(signal.SIGTERM, _on_term)
    calls = []      # (dir, ns, dev) in switch order
    if a.dir in ("c2s", "both"):
        calls.append(("c2s", a.ns_cli, f"cli{a.leg}"))
    if a.dir in ("s2c", "both"):
        calls.append(("s2c", a.ns_srv, f"srv{a.leg}"))
    ctail, stail = Tail(a.log), Tail(a.srv_log)
    last = {"t": None, "wall": None}
    started = [None]
    state = {"on": False, "off": False, "rc": 0}

    def poll():
        """Read new log lines; stamp the [DIAG] ones. -> True if the warm-up line was among the client's."""
        seen_warm = False
        for ln in ctail.lines():
            now = time.time()
            if WARMUP in ln:
                seen_warm = True
            m = DIAG_T.search(ln)
            if m and started[0] is not None:
                out.write(f"[DIAGSEEN] t={m.group(1)} wall={now:.3f}\n")
                last["t"], last["wall"] = float(m.group(1)), now
        for ln in stail.lines():
            now = time.time()
            m = DIAG_T.search(ln)
            if m and started[0] is not None:
                out.write(f"[DIAGSEEN-S] t={m.group(1)} wall={now:.3f}\n")
        return seen_warm

    def est():
        if last["t"] is None:
            return "-"
        return f"{last['t'] + (time.time() - last['wall']):.2f}"

    def switch(mode, forced=False):
        for d, ns, dev in calls:
            t0 = time.time()
            r = sh(["bash", a.topo, "blackout", ns, dev, a.scenario, a.seed, mode])
            t1 = time.time()
            if r.returncode != 0:
                state["rc"] = 4
            out.write(f"[BLACKOUT] {mode} dir={d} dev={dev} wall_before={t0:.3f} wall_after={t1:.3f} rc={r.returncode} diag_t={est()}{' forced=1' if forced else ''}\n")
        state["on" if mode == "on" else "off"] = True
        if mode == "off" and a.neigh_pin:
            neigh_witness(ipc, ends, pinned[0], lambda s: out.write(s + "\n"))      # the pin's witness: both ends' entries for the peer, right after the restore

    def idle_until(t_wall):
        while time.time() < t_wall:
            poll()
            time.sleep(min(a.poll_s, max(0.0, t_wall - time.time())))

    try:
        if a.neigh_pin:
            pinned[0] = neigh_pin(ipc, ends, lambda s: out.write(s + "\n"))      # before the warm-up wait, so before the transfer
        t_enter = time.time()
        while started[0] is None:
            if time.time() - t_enter > a.max_wait_s:
                out.write("[BLACKOUT] ABORT no-warmup-line\n")
                return 3
            if poll():
                started[0] = time.time()
            else:
                time.sleep(a.poll_s)
        out.write(f"[BLACKOUT] start wall={started[0]:.3f} leg={a.leg} dir={a.dir} onset_s={a.onset_s} dur_s={a.dur_s}\n")
        idle_until(started[0] + a.onset_s)
        switch("on")
        t_on = time.time()
        idle_until(t_on + a.dur_s)
        switch("off")
        idle_until(time.time() + a.tail_s)
        out.write(f"[BLACKOUT] done wall={time.time():.3f}\n")
        return state["rc"]
    except Terminated:
        # the client ended (or the row was cut): never leave the leg at loss 100%
        restored = state["off"]
        if state["on"] and not restored:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            switch("off", forced=True)
        if restored:      # the restore had run: the TERM only cut the tail stamping
            out.write(f"[BLACKOUT] done wall={time.time():.3f} terminated=1\n")
        else:
            out.write(f"[BLACKOUT] ABORT terminated wall={time.time():.3f}\n")
        return 4 if state["rc"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
