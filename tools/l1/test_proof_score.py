#!/usr/bin/env python3
"""Tests for tools/soak/proof_score.py (clause scorer of the whole-design proof, registration reg-triangle-proof section 5).
Stored rows: testdata/proof_rows holds the ladder session's Realtime-H rows (arms V, M no rate; VR, MR with a rate; content.txt
as stored, iperf.json and ping.txt trimmed to the fields the scorer reads) relabelled as the proof's cells RT-H-n / RT-H-r with
arm A = v0.2.0 and B = main. The registration's P1 (RT-H-r WINS, dU >= +20) and P3 (RT-H-n TRADE, dU about -12) are the
checks. Synthetic rows cover the other verdicts, blocks, bands, rails and the n re-estimate.
Exit code = number of failures. Run: python -I test_proof_score.py"""
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hermetic  # noqa: E402,F401
sys.path.insert(0, os.path.join(HERE, "..", "soak"))
import proof_score as ps  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"), flush=True)
    fails += 0 if ok else 1


# ---- formulas ---------------------------------------------------------------------------------------------------------
check("rails: Realtime 0.1216, Auto 0.2231, Bulk 10.38", abs(ps.delay_rail(50) - 0.12158) < 1e-4 and abs(ps.delay_rail(0.5) - math.log(1.25)) < 1e-12 and abs(ps.delay_rail(0.005) - 10.3792) < 1e-3)
check("goodput rail ln(1/0.95)", abs(ps.GP_RAIL - 0.051293) < 1e-5)
check("t975 exact: df 10 2.2281, df 2 4.3027", abs(ps.t975(10) - 2.22814) < 1e-4 and abs(ps.t975(2) - 4.30265) < 1e-4)
check("chi-square 0.025 point at df 10 (Wilson-Hilferty) is close to the exact 3.247", abs(ps.chi2_lower(0.025, 10) - 3.247) < 0.05, ps.chi2_lower(0.025, 10))
check("n rule reproduces the registered table: RT-H-n 77, RT-H-r 6, AU-H-n 10, AU-H-r 11",
      [ps.n_for(0.241, 14, ps.delay_rail(50)), ps.n_for(0.0026, 10, ps.delay_rail(50)), ps.n_for(0.0299, 10, ps.GP_RAIL), ps.n_for(0.0311, 10, ps.GP_RAIL)] == [77, 6, 10, 11],
      [ps.n_for(0.241, 14, ps.delay_rail(50)), ps.n_for(0.0026, 10, ps.delay_rail(50)), ps.n_for(0.0299, 10, ps.GP_RAIL), ps.n_for(0.0311, 10, ps.GP_RAIL)])
check("n rule: floor 6, unresolvable margin is None", ps.n_for(0.001, 10, 1.0) == 6 and ps.n_for(5.0, 10, 0.01) is None and ps.n_for(0.1, 10, 0.0) is None)

# ---- stored rows ------------------------------------------------------------------------------------------------------
STORED = os.path.join(HERE, "testdata", "proof_rows")
cfg = {"lambda_rt": 1.0}  # test value only: the owner's lambda_RT is not set; sigma is 1.0000 in both arms
rows, void = ps.load(STORED, cfg["lambda_rt"])
check("stored rows load: 16 RT-H-n and 12 RT-H-r rows, none void", len(rows["RT-H-n"]) == 16 and len(rows["RT-H-r"]) == 12 and not void, ({k: len(v) for k, v in rows.items()}, void))
r = ps.score_cell("RT-H-r", rows["RT-H-r"], "R", cfg)
check("stored RT-H-r: WINS under R with dU >= +20 (P1)", r["verdict"] == "WINS" and r["reported"]["u"] >= 20, (r["verdict"], r["reported"]))
check("stored RT-H-r: delay -0.441 and ping -0.302, both rails held and resolved (ladder MR - VR)",
      abs(r["reported"]["ln_d_mean"] + 0.4405) < 2e-3 and abs(r["reported"]["ln_ping_p50"] + 0.3019) < 2e-3 and r["clauses"]["C2"][0] == "held" and r["clauses"]["C3"][0] == "held", r["clauses"])
rn = ps.score_cell("RT-H-n", rows["RT-H-n"], "N", cfg)
check("stored RT-H-n under N: TRADE (delay +0.238 beyond the rail, dU about -12; P3)", rn["verdict"] == "TRADE" and rn["scored"] and abs(rn["reported"]["u"] + 11.9) < 0.3 and abs(rn["reported"]["ln_d_mean"] - 0.2384) < 2e-3, (rn["verdict"], rn["reported"]))
rr = ps.score_cell("RT-H-n", rows["RT-H-n"], "R", cfg)
check("stored RT-H-n under R: reported, no verdict, the clauses still computed", rr["verdict"] is None and not rr["scored"] and "C2" in rr["clauses"])
ok_r, bad_r = ps.overall([r, rr])
ok_n, bad_n = ps.overall([r, rn])
check("overall: reading R holds on the stored rows, reading N fails on RT-H-n", ok_r and not ok_n and bad_n == ["RT-H-n=TRADE"], (ok_r, bad_r, ok_n, bad_n))
with tempfile.TemporaryDirectory() as t:
    json.dump(cfg, open(f"{t}/c.json", "w"))
    rc = ps.main(["score", STORED, "--reading", "N", "--config", f"{t}/c.json"])
    check("main: score runs on the stored rows", rc == 0)
    rc = ps.main(["addendum", STORED, "--reading", "R", "--config", f"{t}/c.json"])
    check("main: addendum runs on the stored rows", rc == 0)

# ---- synthetic rows ---------------------------------------------------------------------------------------------------
_n = [0]


def mkrow(root, ps_dir, arm, block, cell, gp=50.0, d=40.0, sigma=1.0, g=100.0, ping=20.0, witnessed=True):
    pd = os.path.join(root, ps_dir)
    os.makedirs(os.path.join(pd, cell, "D4"), exist_ok=True)
    open(os.path.join(pd, "ARM"), "w").write(arm + "\n")
    if block:
        open(os.path.join(pd, "SESSION"), "w").write(block + "\n")
    rd = os.path.join(pd, cell, "D4")
    open(os.path.join(rd, "content.txt"), "w").write(f"d_mean={d} d_lnmean={math.log(d)} sigma={sigma} g_kBps={g} recv_reason=marker recv_margin_s=5.0\n")
    json.dump({"start": {"timestamp": {"timesecs": 1000}}, "end": {"sum_received": {"bits_per_second": gp * 1e6, "seconds": 100}}}, open(os.path.join(rd, "iperf.json"), "w"))
    open(os.path.join(rd, "ping.txt"), "w").write("".join(f"[{1010 + i}.0] 64 bytes from x: icmp_seq={i} ttl=62 time={ping} ms\n" for i in range(5)))
    if witnessed:
        open(os.path.join(rd, "witness.txt"), "w").write("WITNESS arm=" + arm + "\n")


def jit(i, k=0.004):
    """a deterministic small spread, mean 0 over a pass of 6"""
    return 1 + k * ((i % 6) - 2.5)


def fill(root, cell, a, b, n=6, block=None, tag="p", **kw):
    """a, b: dicts of metric overrides per arm; row i gets jitter."""
    for i in range(n):
        for arm, o in (("A", a), ("B", b)):
            v = {k: x * o.get(k, 1.0) * jit(i) for k, x in kw.items()}
            mkrow(root, f"pass{tag}{i:02d}{arm}", arm, block, cell, **v)


def score(root, cell, reading="N", conf=None):
    rows_, _ = ps.load(root, (conf or {}).get("lambda_rt"))
    return ps.score_cell(cell, rows_[cell], reading, conf or {})


with tempfile.TemporaryDirectory() as t:
    # Auto: identical arms are SAME; the delay and sigma terms are clauses
    fill(t, "AU-S-n", {}, {}, gp=100.0, d=50.0)
    v = score(t, "AU-S-n")
    check("Auto identical arms: SAME, all rails held and resolved", v["verdict"] == "SAME" and all(s in ("held", "ok", "same") for s, _ in v["clauses"].values()), v)
    # Auto goodput -8 % with the delay 33 % lower: U up, goodput rail broken -> TRADE
    fill(t, "AU-H-r", {}, {"gp": 0.92, "d": 0.67}, gp=100.0, d=50.0, g=100.0)
    v = score(t, "AU-H-r")
    check("Auto: goodput -8 % but U up: TRADE (a broken rail is a trade)", v["verdict"] == "TRADE" and v["clauses"]["C4"][0] == "broken" and v["clauses"]["C1"][0] == "win", v)
    # Auto: delay doubled with goodput flat: U down -> LOSES; C2 broken too, LOSES first
    fill(t, "BU-S-n", {}, {"d": 2.0}, gp=100.0, d=50.0)
    v = score(t, "BU-S-n")
    check("Bulk: delay x2 at delta 0.005: U within band or lower; the delay rail is not breakable", v["clauses"]["C2"][0] == "held", v)
    fill(t, "AU-S-r", {}, {"d": 1.5}, gp=100.0, d=50.0)
    v = score(t, "AU-S-r")
    check("Auto: delay x1.5, goodput flat: LOSES (U down beyond band; the rail also broken)", v["verdict"] == "LOSES" and v["clauses"]["C2"][0] == "broken", v)
    # Auto improved on both axes beyond band: DOMINATES
    fill(t, "BU-H-r", {}, {"gp": 1.3, "d": 0.7}, gp=100.0, d=50.0)
    v = score(t, "BU-H-r")
    check("Bulk: goodput up and delay down beyond band: DOMINATES", v["verdict"] == "DOMINATES", v)
    fill(t, "BU-H-n", {}, {"gp": 1.3}, gp=100.0, d=50.0)
    check("Bulk: goodput up only: WINS", score(t, "BU-H-n")["verdict"] == "WINS")
    # AU-H-n: only C4 and C5 are clauses; the accepted delay trade (x2.4) is reported, not scored
    fill(t, "AU-H-n", {}, {"gp": 1.2, "d": 2.4}, gp=100.0, d=50.0)
    v = score(t, "AU-H-n")
    check("AU-H-n: delay x2.4 is not a clause; goodput rail and sigma only", set(v["clauses"]) == {"C4", "C5"} and v["verdict"] == "SAME" and v["reported"]["ln_d_mean"] > 0.8, v)
with tempfile.TemporaryDirectory() as t:
    fill(t, "BU-S-r", {}, {"sigma": 0.97}, gp=100.0, d=50.0, sigma=1.0)
    v = score(t, "BU-S-r")
    check("Auto/Bulk: sigma below A beyond band is LOSES (C5)", v["verdict"] == "LOSES" and v["clauses"]["C5"][0] == "lose", v)
with tempfile.TemporaryDirectory() as t:
    # UNRESOLVED: no difference but a noisy goodput: band wider than the rail
    for i in range(6):
        for arm in "AB":
            mkrow(t, f"pass{i:02d}{arm}", arm, None, "BU-S-n", gp=100.0 * (1.15 if (i + (arm == "B")) % 2 else 0.87), d=50.0)
    v = score(t, "BU-S-n")
    check("a held rail with band95 above the rail is UNRESOLVED", v["clauses"]["C4"][0] == "unresolved" and v["verdict"] == "UNRESOLVED", v)
with tempfile.TemporaryDirectory() as t:
    # Realtime scored on content U: dU needs lambda_rt; without it the clause has no data
    fill(t, "RT-H-r", {}, {"d": 0.6}, gp=30.0, d=40.0, g=100.0, ping=20.0)
    check("Realtime without lambda_rt: C1 has no data, verdict NODATA", score(t, "RT-H-r")["verdict"] == "NODATA")
    v = score(t, "RT-H-r", conf={"lambda_rt": 125.0})
    check("Realtime with lambda_rt: delay -0.51 -> dU about +25.5, WINS", v["verdict"] == "WINS" and abs(v["reported"]["u"] - 50 * 0.5108) < 1.0, v)
with tempfile.TemporaryDirectory() as t:
    # a Realtime cell with a better delay but the ping rail broken is a TRADE
    fill(t, "RT-S-r", {}, {"d": 0.6, "ping": 1.2}, gp=30.0, d=40.0, g=100.0, ping=20.0)
    v = score(t, "RT-S-r", conf={"lambda_rt": 1.0})
    check("Realtime: delay better, ping +0.18 beyond the rail: TRADE", v["verdict"] == "TRADE" and v["clauses"]["C3"][0] == "broken", v)
with tempfile.TemporaryDirectory() as t:
    # Realtime SAME is a verdict, and under criterion 2 it is not a WIN
    fill(t, "RT-S-n", {}, {}, gp=30.0, d=40.0, g=100.0, ping=20.0)
    v = score(t, "RT-S-n", conf={"lambda_rt": 1.0})
    check("Realtime identical arms: SAME, and criterion 2 needs WINS there", v["verdict"] == "SAME" and ps.overall([v])[0] is False)
with tempfile.TemporaryDirectory() as t:
    # one arm missing, void rows
    fill(t, "BU-S-n", {}, {}, n=3, gp=100.0, d=50.0)
    mkrow(t, "passX00A", "A", None, "BU-S-n", witnessed=False)
    rows_, void_ = ps.load(t, None)
    check("a row without a WITNESS witness.txt is VOID and not scored", len(void_) == 1 and len(rows_["BU-S-n"]) == 6)
with tempfile.TemporaryDirectory() as t:
    for i in range(3):
        mkrow(t, f"pass{i}A", "A", None, "BU-S-n")
    check("a cell with one arm has no data", score(t, "BU-S-n")["verdict"] == "NODATA")

# ---- blocks and bands -------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as t:
    # two sessions that differ by x2 in level for BOTH arms: a cross-session pooled sd would be huge; the block contrast is about 0
    fill(t, "BU-S-n", {}, {}, block="s1", tag="a", gp=100.0, d=50.0)
    fill(t, "BU-S-n", {}, {}, block="s2", tag="b", gp=200.0, d=50.0)
    rows_, _ = ps.load(t, None)
    c = ps.contrast(rows_["BU-S-n"], "ln_gp")
    check("blocks: per-session B - A, not across sessions: diff about 0, df = rows - 2 x blocks, small band", abs(c["diff"]) < 1e-9 and c["df"] == 24 - 4 and c["blocks"] == 2 and c["band"] < 0.01, c)
    pooled = ps.contrast([dict(r, block="x") for r in rows_["BU-S-n"]], "ln_gp")
    check("blocks: pooling the sessions into one block would blow the band up", pooled["band"] > 10 * c["band"], (pooled["band"], c["band"]))
    # a session in which only arm A ran drops out of the contrast
    mkrow(t, "passc00A", "A", "s3", "BU-S-n", gp=1.0)
    rows_, _ = ps.load(t, None)
    c = ps.contrast(rows_["BU-S-n"], "ln_gp")
    check("blocks: a session with one arm is left out and counted", c["dropped"] == 1 and abs(c["diff"]) < 1e-9, c)
with tempfile.TemporaryDirectory() as t:
    fill(t, "BU-S-n", {}, {"gp": 1.01}, gp=100.0, d=50.0)
    rows_, _ = ps.load(t, None)
    own = ps.contrast(rows_["BU-S-n"], "ln_gp")
    reg = ps.contrast(rows_["BU-S-n"], "ln_gp", src_sd=0.0188)
    check("band95 is the wider of the session's own and the registered one", abs(reg["band"] - ps.t975(10) * 0.0188 * math.sqrt(2 / 6)) < 1e-9 and reg["band"] > own["band"], (own["band"], reg["band"]))
    check("the registered band never narrows the session's own", ps.contrast(rows_["BU-S-n"], "ln_gp", src_sd=1e-9)["band"] == own["band"])

# ---- the n re-estimate and R ------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as t:
    fill(t, "RT-H-n", {}, {}, n=6, gp=40.0, d=40.0, g=100.0, ping=20.0)
    fill(t, "RT-S-r", {}, {}, n=6, gp=30.0, d=200.0, g=100.0, ping=20.0)
    fill(t, "AU-H-r", {}, {}, n=8, gp=100.0, d=50.0)
    fill(t, "AU-H-n", {}, {}, n=6, gp=90.0, d=50.0)
    src = {"sources": {"RT-H-n": {"ln_d_mean": 0.241}}, "source_df": {"RT-H-n": {"ln_d_mean": 14}}, "delay_win": {"RT-S-r": {"gain_ms": 12.7}}, "lambda_rt": 1.0}
    rows_, _ = ps.load(t, 1.0)
    N = ps.addendum(rows_, "N", src, 6)
    Rr = ps.addendum(rows_, "R", src, 6)
    check("addendum N: RT-H-n takes the source's n (77), top-up = n_final - n_have", N["RT-H-n"]["n_final"] == 77 and N["RT-H-n"]["topup_per_arm"] == 71, N["RT-H-n"])
    check("addendum R: RT-H-n is reported, so the floor 6", Rr["RT-H-n"]["n_final"] == 6 and Rr["RT-H-n"]["topup_per_arm"] == 0, Rr["RT-H-n"])
    check("addendum: R per arm = 0.95 x the arm's stage-1 mean goodput, for the rate cell of the pair",
          abs(Rr["RT-H-n"]["R"]["A"] - 0.95 * 40.0) < 0.5 and Rr["RT-H-n"]["R_for"] == "RT-H-r", Rr["RT-H-n"])
    check("addendum: AU-H-n (C4 and C5 only) stays at the floor on tight rows, no R pair mismatch", Rr["AU-H-n"]["n_final"] == 6 and Rr["AU-H-n"]["R_for"] == "AU-H-r")
    m = ps.margins("RT-S-r", ps.stage1_rows(rows_["RT-S-r"], 6), src)
    want = math.log(200 / (200 - 12.7))
    check("margin: a predicted WIN's low end below the rail (d_A 200 ms, 12.7 ms gain)", abs(m["ln_d_mean"] - want) < 5e-3 and m["ln_d_mean"] < ps.delay_rail(50), (m, want))
    big = ps.stage1_rows(rows_["AU-H-r"], 6)
    check("stage 1 takes the first n rows per arm in pass order", len(big) == 12 and {r["arm"] for r in big} == {"A", "B"})
sys.exit(fails)
