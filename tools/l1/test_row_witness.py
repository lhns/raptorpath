#!/usr/bin/env python3
"""Tests for tools/soak/row_witness.py (per-row arm witness and content-row gate of the whole-design proof).
Exit code = number of failures. Run: python -I test_row_witness.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I does not put the script dir on the path
import hermetic  # noqa: E402,F401  (Amendment 1: no launch env leaks into a test)
sys.path.insert(0, os.path.join(HERE, "..", "soak"))
import row_witness as rw  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    fails += 0 if ok else 1


SHA = "ab" * 32
REAL_CFG = ("2026-12-22T12:15:32.082184Z  INFO raptorpath: resolved configuration peer_config=PeerConfig { bind_addrs: [0.0.0.0:4433, 0.0.0.0:4434], "
            "peer_addrs: [], tun_name: \"rpath0\", tun_addr: \"10.99.0.1/24\", target_tail_loss: 1e-5, max_fec_overhead: 0.5, protocol_hint: Auto, "
            "is_server: true, status_addr: None, routes: [], dns: None, psk: Psk(<redacted>), quic_idle_timeout: 30s, rate_limit: Some(PerPath([13.7, 6.8])), "
            "fec_backend: Rlc, window_reliable: true, enable_pi_feedback: true, reorder_timeout_ms: 20, reorder_max_size: 500, inner_feedback_weight: 0.0, "
            "window_out_of_order: false }\n")


def make(td, hint="Auto", dprice=None, order=None, reliable="true", shed=False, sha=SHA, reason="marker", margin="5.0", noports=0, content=True):
    os.makedirs(td, exist_ok=True)
    open(os.path.join(td, "meta.txt"), "w").write(f"row=D4 hint=auto\nbin_sha256={sha} kernel=x\n")
    for r in ("server", "client"):
        # the engine's real line (a v0.2.0 server.log), with the cell's hint and reliable bit substituted
        t = REAL_CFG.replace("protocol_hint: Auto", f"protocol_hint: {hint}").replace("window_reliable: true", f"window_reliable: {reliable}")
        if dprice is not None:
            t += f"INFO [DPRICE] lambda={dprice} mu=1\n"
        if order is not None:
            t += f"INFO [ORDER] hold_s={order}\n"
        if shed:
            t += "[SHEDH] evals=1\n"
        open(os.path.join(td, f"{r}.log"), "w").write(t)
    if content:
        open(os.path.join(td, "content.txt"), "w").write(f"sigma=0.99 recv_reason={reason} recv_margin_s={margin}\n")
    open(os.path.join(td, "counters.txt"), "w").write(f"=== a\nUdpNoPorts                      {noports}   0.0\n=== b\nUdpNoPorts                      0   0.0\n")
    return td


def bad(d, arm, hint, lam=None, sha=SHA):
    return rw.witness(d, arm, sha, hint, lam)


with tempfile.TemporaryDirectory() as t:
    a = make(f"{t}/a")
    check("A: v0.2.0-shaped row witnesses", bad(a, "A", "auto") == [], bad(a, "A", "auto"))
    check("A: wrong binary sha is void", any("sha" in x for x in bad(a, "A", "auto", sha="cd" * 32)))
    check("A: a different hint in the logs is void", any("protocol_hint" in x for x in bad(a, "A", "realtime")))
    check("A: [DPRICE] present is void", any("[DPRICE]" in x for x in bad(make(f"{t}/a2", dprice="inf"), "A", "auto")))
    check("A: [ORDER] present is void", any("[ORDER]" in x for x in bad(make(f"{t}/a3", order="inf"), "A", "auto")))
    check("A: window_reliable false is void", any("window_reliable" in x for x in bad(make(f"{t}/a4", reliable="false"), "A", "auto")))
    b = make(f"{t}/b", dprice="inf", order="inf")
    check("B auto: lambda inf, hold inf witnesses", bad(b, "B", "auto") == [], bad(b, "B", "auto"))
    check("B auto: the lines absent is void", len(bad(a, "B", "auto")) >= 4)
    br = make(f"{t}/br", hint="Realtime", dprice="125", order="0")
    check("B realtime: lambda 125, hold 0 witnesses", bad(br, "B", "realtime", 125.0) == [], bad(br, "B", "realtime", 125.0))
    check("B realtime: another lambda is void", any("[DPRICE]" in x for x in bad(br, "B", "realtime", 100.0)))
    check("B realtime: hold inf is void", any("[ORDER]" in x for x in bad(make(f"{t}/br2", hint="Realtime", dprice="125", order="inf"), "B", "realtime", 125.0)))
    check("B auto: a finite lambda is void", any("[DPRICE]" in x for x in bad(make(f"{t}/b2", dprice="125", order="inf"), "B", "auto")))
    check("B: [SHEDH] is void", any("SHEDH" in x for x in bad(make(f"{t}/b3", dprice="inf", order="inf", shed=True), "B", "auto")))
    check("gate: a timeout stop is void", any("recv_reason" in x for x in bad(make(f"{t}/g1", reason="timeout"), "A", "auto")))
    check("gate: margin 3.9 is void, 4.0 passes", any("margin" in x for x in bad(make(f"{t}/g2", margin="3.9"), "A", "auto")) and not any("margin" in x for x in bad(make(f"{t}/g3", margin="4.0"), "A", "auto")))
    check("gate: UdpNoPorts in any namespace is void", any("UdpNoPorts" in x for x in bad(make(f"{t}/g4", noports=2), "A", "auto")))
    check("gate: missing content.txt is void", any("content.txt" in x for x in bad(make(f"{t}/g5", content=False), "A", "auto")))
    rc = rw.main(["--arm", "A", "--sha", SHA, "--hint", "auto", a, f"{t}/g1"])
    check("main: exit 1 when a row is void, witness.txt written", rc == 1 and open(f"{a}/witness.txt").read().startswith("WITNESS") and open(f"{t}/g1/witness.txt").read().startswith("VOID"))

check("write_witness reports a failed write", rw.write_witness(os.path.join(tempfile.gettempdir(), "no-such-dir-x", "y"), "z") is False)
sys.exit(fails)
