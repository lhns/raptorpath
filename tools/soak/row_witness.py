#!/usr/bin/env python3
"""Per-row witness for a whole-design proof (registration reg-triangle-proof, clause C0). Reads one intake_rows.sh row
directory (ROW_DIR = .../pass<N>/<cell>/<row>) and says WITNESS or VOID. A VOID row is not scored and not re-run.

  row_witness.py --arm A|B [--sha SHA256] --hint auto|bulk|realtime [--lambda-rt X] [--rate R] [--wire-version V] ROW_DIR...

Checks, every row:
  sha     meta.txt bin_sha256 equals SHA256 (the arm's binary, hash only)
  hint    both logs' "resolved configuration" line carries protocol_hint = HINT
  gate    content.txt exists, recv_reason=marker, recv_margin_s >= 4, UdpNoPorts 0 in every namespace of counters.txt
          (the content-row gate: a receiver that stopped early or a socket that was not open scores nothing)
  diag    both logs carry [GATES] ... RWM_DIAG=1 and the client log at least one [DIAG] line
  brake   zero per-entry give-up lines ("[GIVEUP-L] seq=", "[GIVEUP-NS] seq=") in either log: the diag brake of rhodel-bisect
          (1.1 M lines per row); the per-second "[GIVEUP-L] judged=" form is the only one allowed
  seam    client log: every [ENTR] line's seam_mbit equals R (--rate R, a rate cell) or 0 (no --rate); R is printed to 3 decimals
  wire    client log: every "handshake complete local_version=V peer_version=V" has the arm's V (--wire-version; arm A is 12)
Arm A (v0.2.0, tunnel-wide order, no price): no [DPRICE], [ORDER] or [GIVEUP-L] line in either log; window_reliable: true;
  --sha defaults to, and must equal, v0.2.0's binary hash (V020_SHA).
Arm B (the finished machine): both logs carry [DPRICE] lambda=L and [ORDER] hold_s=H, with L = X (--lambda-rt) and
  H = 0 at Realtime, L = inf and H = inf at Auto and Bulk; no [SHEDH] line; at Realtime at least one per-second
  "[GIVEUP-L] judged=" line in the client log (the per-second form executes).
Writes ROW_DIR/witness.txt (the verdict line, then per log its line count and tag histogram: reported per arm, no bound is
registered on it) (run it as the user that owns the row: intake_rows.sh runs under sudo); exit 1 when any row is VOID, 2 when a witness.txt cannot be written. The gate is the content-null2 gate (docs/results/content-null2.md),
carried over unchanged, including its 4 s margin: it is that registered gate's number, not a new one.
"""
import argparse
import math
import os
import re
import sys

import collections

# v0.2.0 (tag v0.2.0, abd0f670) release binary, built on VM1 twice (ladder arm V, the baseline soak): registration reg-triangle-proof section 1.
V020_SHA = "c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e"
V020_WIRE = 12  # v0.2.0's wire version (handshake local_version / peer_version)
SEAM_TOL = 5e-4  # [ENTR] prints seam_mbit to 3 decimals
ANSI = re.compile(r"\x1b\[[0-9;]*m")
HINT_LINE = re.compile(r"resolved configuration.*?\bprotocol_hint: (\w+)")
RELIABLE_LINE = re.compile(r"resolved configuration.*?\bwindow_reliable: (true|false)")
DPRICE = re.compile(r"\[DPRICE\] lambda=(\S+)")
ORDER = re.compile(r"\[ORDER\] hold_s=(\S+)")
GATES_DIAG = re.compile(r"\[GATES\].*?\bRWM_DIAG=(\w+)")
SEAM = re.compile(r"\[ENTR\] t=.*?\bseam_mbit=(\S+)")
HANDSHAKE = re.compile(r"handshake complete local_version=(\d+) peer_version=(\d+)")
TAG = re.compile(r"\[([A-Z][A-Z0-9-]{2,})\]")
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


def tag_histogram(text):
    h = collections.Counter()
    for ln in text.splitlines():
        g = TAG.search(ln)
        if g:
            h[g.group(1)] += 1
    return h


def witness(row, arm, sha, hint, lambda_rt, rate=None, wire=None):
    """-> list of problems; empty = WITNESS. rate: the cell's --rate-limit R (None = a no-rate cell); wire: the arm's wire version."""
    bad = []
    if wire is None and arm == "A":
        wire = V020_WIRE
    if arm == "A" and sha != V020_SHA:
        bad.append(f"arm A is v0.2.0: sha {sha[:12]} is not {V020_SHA[:12]}")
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
        gt = GATES_DIAG.findall(t)
        if not gt or any(x != "1" for x in gt):
            bad.append(f"{r} [GATES] RWM_DIAG={'/'.join(sorted(set(gt))) or 'absent'}, want 1")
        perseq = t.count("[GIVEUP-L] seq=") + t.count("[GIVEUP-NS] seq=")
        if perseq:
            bad.append(f"{r} has {perseq} per-entry give-up lines (the diag brake)")
        tick = t.count("[GIVEUP-L] judged=")
        if arm == "A" and "[GIVEUP-L]" in t:
            bad.append(f"{r} prints [GIVEUP-L] (not v0.2.0)")
        if r == "client":
            if "[DIAG]" not in t:
                bad.append("no [DIAG] line in client.log")
            if arm == "B" and hint == "realtime" and tick == 0:
                bad.append("client.log has no per-second [GIVEUP-L] judged= line at Realtime")
            seam = [num(x) for x in SEAM.findall(t)]
            want = 0.0 if rate is None else rate
            if not seam or any(x is None or abs(x - want) > SEAM_TOL for x in seam):
                bad.append(f"client [ENTR] seam_mbit {'/'.join(sorted({str(x) for x in seam})) or 'absent'}, want {want}")
            ver = HANDSHAKE.findall(t)
            if not ver:
                bad.append("client.log has no handshake line")
            elif any(a != b for a, b in ver) or (wire is not None and any(int(a) != wire for a, _ in ver)):
                bad.append(f"client wire version {'/'.join(sorted({a + '/' + b for a, b in ver}))}, want {wire if wire is not None else 'equal ends'}")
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


def evidence(row):
    """Per log: line count and the tag histogram (witness.txt, reported per arm)."""
    out = []
    for r in ("client", "server"):
        t = read(os.path.join(row, f"{r}.log"))
        if t is not None:
            out.append(f"{r}: lines={t.count(chr(10))} tags=" + ",".join(f"{k}:{v}" for k, v in tag_histogram(t).most_common(8)))
    return out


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
    ap.add_argument("--sha", default=None, help="the arm's binary sha256 (arm A defaults to v0.2.0's)")
    ap.add_argument("--hint", required=True, choices=("auto", "bulk", "realtime"))
    ap.add_argument("--lambda-rt", type=float, default=None, help="arm B at Realtime: the registered lambda")
    ap.add_argument("--rate", type=float, default=None, help="rate cell: the --rate-limit R the engines were given (omit at a no-rate cell)")
    ap.add_argument("--wire-version", type=int, default=None, help="the arm's handshake version (arm A: 12)")
    ap.add_argument("rows", nargs="+")
    a = ap.parse_args(argv)
    if a.arm == "B" and a.hint == "realtime" and a.lambda_rt is None:
        ap.error("arm B at realtime needs --lambda-rt")
    if a.sha is None:
        if a.arm == "B":
            ap.error("arm B needs --sha")
        a.sha = V020_SHA
    void = 0
    unwritten = 0
    for row in a.rows:
        bad = witness(row, a.arm, a.sha, a.hint, a.lambda_rt, a.rate, a.wire_version)
        line = f"{'VOID' if bad else 'WITNESS'} arm={a.arm} sha={a.sha[:12]} hint={a.hint} row={row}" + (" :: " + "; ".join(bad) if bad else "")
        print(line)
        ev = evidence(row)
        for e in ev:
            print("  " + e)
        unwritten += not write_witness(row, "\n".join([line] + ev))
        void += bool(bad)
    return 2 if unwritten else (1 if void else 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
