#!/usr/bin/env python3
"""R4: tools/soak/intake_rows.sh must not leave its per-second sampler loops (ss, netem) running after a row.
The script runs end to end against stubbed ip/tc/ss/iperf3/ping/raptorpath (no namespaces, no root); after it exits, the row's
ss.txt and netem.txt must stop growing. Exit code = number of failures. Run: python -I test_intake_rows_leak.py"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hermetic  # noqa: E402,F401
SCRIPT = os.path.join(HERE, "..", "soak", "intake_rows.sh")

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"), flush=True)
    fails += 0 if ok else 1


STUBS = {
    "ip": '[ "$1" = netns ] && [ "$2" = exec ] && { shift 3; exec "$@"; }\nexit 0\n',
    "tc": "exit 0\n",
    "iptables": "exit 0\n",
    "sysctl": "exit 0\n",
    "pgrep": "exit 1\n",
    "id": "echo 0\n",
    "ping": "echo '64 bytes from stub: icmp_seq=1 ttl=64 time=1.0 ms'\nexit 0\n",
    "ss": "echo 'ESTAB 0 0 stub'\nsleep 0.4\n",
    "iperf3": 'case " $* " in *" -s "*) exec sleep 60;; esac\nsleep 1; echo "{}"\n',
    "raptorpath": "exec sleep 60\n",
}


def leaked(out):
    """pids (other than ours) whose command line names the unique out dir: a loop that outlived the script."""
    res = []
    for p in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if p.isdigit() and int(p) != os.getpid():
            try:
                if out.encode() in open(f"/proc/{p}/cmdline", "rb").read():
                    res.append(int(p))
            except OSError:
                pass
    return res


with tempfile.TemporaryDirectory() as t:
    bin_dir = os.path.join(t, "bin")
    os.makedirs(bin_dir)
    for n, body in STUBS.items():
        p = os.path.join(bin_dir, n)
        open(p, "w", newline="\n").write("#!/bin/sh\n" + body)
        os.chmod(p, 0o755)
    out = os.path.join(t, "out")
    env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
    r = subprocess.run(["bash", SCRIPT, "--bin", os.path.join(bin_dir, "raptorpath"), "--rows", "D4", "--duration", "3", "--out", out],
                       env=env, capture_output=True, text=True, timeout=300)
    row = os.path.join(out, "D4")
    check("stub row ran to the end", "done:" in r.stdout and os.path.isfile(os.path.join(row, "ss.txt")), (r.stdout + r.stderr)[-600:])
    sizes = {f: os.path.getsize(os.path.join(row, f)) for f in ("ss.txt", "netem.txt") if os.path.isfile(os.path.join(row, f))}
    check("ss.txt and netem.txt were sampled", len(sizes) == 2 and all(sizes.values()), sizes)
    time.sleep(2.5)
    after = {f: os.path.getsize(os.path.join(row, f)) for f in sizes}
    check("the 1 Hz ss and netem loops are gone after the row", after == sizes, f"before {sizes} after {after}")
    left = leaked(out)
    check("no process of the script outlives it", left == [], left)
    for pid in left:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
sys.exit(fails)
