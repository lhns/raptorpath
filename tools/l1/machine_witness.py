#!/usr/bin/env python3
"""Row witness for the declared machine (ADR-0086): the [GATES] line's RWM_HOFF_GATE and the controller echo of both endpoints must be
the ones the row's env asks for (the plan's declared machine, then the arm's own RWM_QUIC_CC / RWM_HOFF_GATE on top). A mismatch VOIDs the row.

  machine_witness.py check <machine> <cli.log> <srv.log> [NAME=VALUE ...]     rc 0 ok, 1 VOID (the problems on stdout), 3 ABORT-MACHINE (no machine named)

Machines: legacy = quinn BBR, no hand-off gate (its rows pin RWM_QUIC_CC=bbr RWM_HOFF_GATE=0); new = bbr_rs, gate on, the shipped default: its rows run with NO pin and this witness proves the
echo says so. An arm's own RWM_QUIC_CC / RWM_HOFF_GATE (a legacy override at a `new` plan) replaces the machine's value in the expectation.
There is no default machine: LD_MACHINE unset is ABORT-MACHINE (rc 3) in every scorer and in this CLI."""
import os
import re
import sys

MACHINES = {"legacy": {"RWM_QUIC_CC": "bbr", "RWM_HOFF_GATE": "0"}, "new": {"RWM_QUIC_CC": "bbr_rs", "RWM_HOFF_GATE": "1"}}
STOCK = "quinn congestion controller: BBR"      # transport/quic.rs, QuicCcMode::Bbr
BRS = "burst-robust BBR"                         # transport/quic.rs, QuicCcMode::BbrRs


def abort_machine(why):
    """ABORT-MACHINE: a scorer that does not know the row's machine must not guess one (a host re-parse of a flipped ledger as legacy would void every row; the reverse would pass them)."""
    sys.stderr.write(f"ABORT-MACHINE {why}" + chr(10))
    raise SystemExit(3)      # SystemExit is not an Exception: the row parsers' `never raise` handlers do not swallow it


def declared():
    """The machine the battery declared for the row being parsed (LD_MACHINE, exported by loopdiag_battery.sh from its MACHINE table). Unset or empty aborts (ABORT-MACHINE, rc 3): there is no default.
    An unknown name is returned as it is: problems() reports it."""
    m = os.environ.get("LD_MACHINE")
    if not m:
        abort_machine("LD_MACHINE is unset: the scorer needs the plan's declared machine (legacy | new); host re-parses pass it explicitly, e.g. LD_MACHINE=new python3 ... (no default)")
    return m


def expected(machine, arm_env):
    e = dict(MACHINES[machine])
    for kv in arm_env:
        k, _, v = kv.partition("=")
        if k in e:
            e[k] = v
    return e


def problems(machine, cli, srv, arm_env=()):
    """-> list of problems. cli / srv are the endpoint logs' lines. An unknown machine is a problem, not a pass."""
    if machine not in MACHINES:
        return [f"unknown-machine-{machine}"]
    want = expected(machine, arm_env)
    out = []
    for side, lines in (("cli", cli), ("srv", srv)):
        lines = list(lines or [])
        gate = None
        for ln in lines:
            if "[GATES]" in ln:
                m = re.search(r"RWM_HOFF_GATE=(\w+)", ln)
                if m:
                    gate = m.group(1)
        stock = any(STOCK in ln for ln in lines)
        brs = any(BRS in ln for ln in lines)
        if gate is None and brs and not stock:
            # A binary that no longer prints the token (the gate is the only sender) says so through its controller echo.
            # Keyed on the echo alone: [HOFF] is a periodic gauge line and may be missing on one end.
            gate = "1"
        if gate is None:
            # A binary that predates the gate has no token; that is the legacy machine only.
            if want["RWM_HOFF_GATE"] != "0":
                out.append(f"gate-{side}=absent (want {want['RWM_HOFF_GATE']})")
        elif gate != want["RWM_HOFF_GATE"]:
            out.append(f"gate-{side}={gate} (want {want['RWM_HOFF_GATE']})")
        cc = want["RWM_QUIC_CC"]
        if cc == "bbr" and (not stock or brs):
            out.append(f"cc-echo-{side} stock={int(stock)} brs={int(brs)} (want quinn's BBR only)")
        if cc == "bbr_rs" and (not brs or stock):
            out.append(f"cc-echo-{side} stock={int(stock)} brs={int(brs)} (want burst-robust BBR only)")
    return out


def main(argv):
    if len(argv) < 5 or argv[1] != "check":
        print(__doc__)
        return 2
    if not argv[2] or argv[2] == "-":
        abort_machine("no machine named (the battery passes $MACHINE from its table; there is no default)")
    rd = lambda p: open(p, encoding="utf-8", errors="replace").read().splitlines()
    try:
        p = problems(argv[2], rd(argv[3]), rd(argv[4]), argv[5:])
    except OSError as e:
        p = [f"unreadable-log {e}"]
    if p:
        print("VOID-MACHINE " + " ".join(p))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
