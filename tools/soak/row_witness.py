#!/usr/bin/env python3
"""Per-row witness for a whole-design proof (registration reg-triangle-proof, clause C0). Reads one intake_rows.sh row
directory (ROW_DIR = .../pass<N>/<cell>/<row>) and says WITNESS or VOID. A VOID row is not scored and not re-run.

  row_witness.py --arm A|B --sha SHA256 --hint auto|bulk|realtime [--lambda-rt X] ROW_DIR...

Checks, every row:
  sha     meta.txt bin_sha256 equals SHA256 (the arm's binary, hash only)
  hint    both logs' "resolved configuration" line carries protocol_hint = HINT
  gate    content.txt exists, recv_reason=marker, recv_margin_s >= 4, UdpNoPorts 0 in every namespace of counters.txt
          (the content-row gate: a receiver that stopped early or a socket that was not open scores nothing)
Arm A (v0.2.0, tunnel-wide order, no price): no [DPRICE] and no [ORDER] line in either log; window_reliable: true.
Arm B (the finished machine): both logs carry [DPRICE] lambda=L and [ORDER] hold_s=H, with L = X (--lambda-rt) and
  H = 0 at Realtime, L = inf and H = inf at Auto and Bulk; no [SHEDH] line.
Writes ROW_DIR/witness.txt (run it as the user that owns the row: intake_rows.sh runs under sudo); exit 1 when any row is VOID, 2 when a witness.txt cannot be written. The gate is the content-null2 gate (release/content-row2/gate.py),
carried over unchanged, including its 4 s margin: it is that registered gate's number, not a new one.
"""
import argparse
import math
import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
HINT_LINE = re.compile(r"resolved configuration.*?\bprotocol_hint: (\w+)")
RELIABLE_LINE = re.compile(r"resolved configuration.*?\bwindow_reliable: (true|false)")
DPRICE = re.compile(r"\[DPRICE\] lambda=(\S+)")
ORDER = re.compile(r"\[ORDER\] hold_s=(\S+)")
MARGIN_S = 4.0


def read(path):
    try:
        return ANSI.sub("", open(path, errors="replace").read())
    except OSError:
        return None


def num(s):
    try:
        return float(s)  # float("inf") parses
    except ValueError:
        return None


def same(a, b):
    return a is not None and b is not None and (a == b or math.isclose(a, b, rel_tol=1e-9))


def witness(row, arm, sha, hint, lambda_rt):
    """-> list of problems; empty = WITNESS."""
    bad = []
    meta = read(os.path.join(row, "meta.txt")) or ""
    m = re.search(r"\bbin_sha256=(\w+)", meta)
    if not m or m.group(1) != sha:
        bad.append(f"sha {m.group(1)[:12] if m else 'missing'} is not the arm's {sha[:12]}")
    logs = {r: read(os.path.join(row, f"{r}.log")) for r in ("server", "client")}
    for r, t in logs.items():
        if t is None:
            bad.append(f"{r}.log missing")
            continue
        h = HINT_LINE.findall(t)
        if not h or any(x.lower() != hint for x in h):
            bad.append(f"{r} resolved protocol_hint {'/'.join(sorted(set(h))) or 'absent'}, the cell is {hint}")
        dp, od = DPRICE.findall(t), ORDER.findall(t)
        if arm == "A":
            if "[DPRICE]" in t or "[ORDER]" in t:
                bad.append(f"{r} prints [DPRICE]/[ORDER] (not v0.2.0)")
            rel = RELIABLE_LINE.findall(t)
            if not rel or any(x != "true" for x in rel):
                bad.append(f"{r} window_reliable {'/'.join(sorted(set(rel))) or 'absent'}, v0.2.0 is true")
        else:
            want_l = lambda_rt if hint == "realtime" else math.inf
            want_h = 0.0 if hint == "realtime" else math.inf
            if not dp or not all(same(num(x), want_l) for x in dp):
                bad.append(f"{r} [DPRICE] lambda={'/'.join(sorted(set(dp))) or 'absent'}, expected {want_l}")
            if not od or not all(same(num(x), want_h) for x in od):
                bad.append(f"{r} [ORDER] hold_s={'/'.join(sorted(set(od))) or 'absent'}, expected {want_h}")
            if "[SHEDH]" in t:
                bad.append(f"{r} prints [SHEDH]")
    c = read(os.path.join(row, "content.txt"))
    if c is None:
        bad.append("no content.txt")
    else:
        kv = dict(p.split("=", 1) for p in c.split() if "=" in p)
        if kv.get("recv_reason") != "marker":
            bad.append(f"recv_reason={kv.get('recv_reason', '?')}")
        if (num(kv.get("recv_margin_s", "")) or 0.0) < MARGIN_S:
            bad.append(f"recv_margin_s={kv.get('recv_margin_s', '?')}")
    cnt = read(os.path.join(row, "counters.txt"))
    n = sum(int(x) for x in re.findall(r"^UdpNoPorts\s+(\d+)", cnt, re.M)) if cnt is not None else -1
    if n != 0:
        bad.append(f"UdpNoPorts={n}")
    return bad


def write_witness(row, line):
    """False (and a message) when witness.txt cannot be written: a row run by root is not writable by the VM user, and a
    silent failure would leave every row looking unwitnessed."""
    try:
        with open(os.path.join(row, "witness.txt"), "w") as f:
            f.write(line + "\n")
        return True
    except OSError as e:
        print(f"ERROR cannot write witness.txt in {row}: {e}", file=sys.stderr)
        return False


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm", required=True, choices=("A", "B"))
    ap.add_argument("--sha", required=True)
    ap.add_argument("--hint", required=True, choices=("auto", "bulk", "realtime"))
    ap.add_argument("--lambda-rt", type=float, default=None, help="arm B at Realtime: the registered lambda")
    ap.add_argument("rows", nargs="+")
    a = ap.parse_args(argv)
    if a.arm == "B" and a.hint == "realtime" and a.lambda_rt is None:
        ap.error("arm B at realtime needs --lambda-rt")
    void = 0
    unwritten = 0
    for row in a.rows:
        bad = witness(row, a.arm, a.sha, a.hint, a.lambda_rt)
        line = f"{'VOID' if bad else 'WITNESS'} arm={a.arm} sha={a.sha[:12]} hint={a.hint} row={row}" + (" :: " + "; ".join(bad) if bad else "")
        print(line)
        unwritten += not write_witness(row, line)
        void += bool(bad)
    return 2 if unwritten else (1 if void else 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
