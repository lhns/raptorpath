#!/usr/bin/env python3
"""The off-Bulk guard on the flipped machine (ADR-0086): the `new` plans run with NO pin and the row proves it from its own echo.

  * machine_witness: no default machine (LD_MACHINE unset is ABORT-MACHINE, rc 3, in the module and the CLI); an arm's own legacy pins at a `new` plan move the expectation (the rejoin SG arm).
  * s_offbulk.row_of reads the machine witness itself, at BOTH endpoints (the [GATES] RWM_HOFF_GATE token and the controller echo): a mutant row is VOID-MACHINE-ROW, replaceable once.
  * BASE's repair witness is machine-aware (rr_med 0 is live on a gate-on row, void on a gate-off one), cod and fill_coded still required.
  * fs_over > 0 is a STOP row on every gate-on row (status unchanged, a voided original too); an unreadable fs_over on a gate-on row is a VOID-WITNESS.
  * the stage report prints the order draw, hand_bind and the real stop record; the offbulk-2 fixture (stage E at rho < 1) is its own session.
Rows come from the stub generator (stubrun_gen.py, the real row parsers read them), so the mutants are defects of a row that otherwise scores LIVE."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FX = os.path.join(HERE, "fixtures", "offbulk")
REG = os.path.join(FX, "rejoin_a_reg.md")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


for k in ("LD_MACHINE", "RWM_QUIC_CC", "RWM_HOFF_GATE", "LD_ROW_SLOT", "LD_ROW_BYTES"):
    os.environ.pop(k, None)
os.environ["LD_OB_REG"] = REG
SHA = {"BASE": "b" * 64, "CAND": "c" * 64}
os.environ["LD_SHA_BASE"], os.environ["LD_SHA_CAND"] = SHA["BASE"], SHA["CAND"]
import machine_witness as mw  # noqa: E402
import plan_offbulk as po  # noqa: E402
import s_offbulk as so  # noqa: E402

# ---- the witness: no default, arm env on top ------------------------------------------------------------------------------------------------------------
r = subprocess.run([sys.executable, "-c", "import machine_witness as m; m.declared()"], capture_output=True, text=True, cwd=HERE, env={k: v for k, v in os.environ.items() if k != "LD_MACHINE"})
check("declared(): LD_MACHINE unset aborts (rc 3, ABORT-MACHINE on stderr), it does not default to legacy", r.returncode == 3 and "ABORT-MACHINE" in r.stderr, (r.returncode, r.stderr))
with tempfile.TemporaryDirectory() as d:
    c, s = os.path.join(d, "c.log"), os.path.join(d, "s.log")
    open(c, "w").write("x\n")
    open(s, "w").write("x\n")
    for m in ("", "-"):
        r = subprocess.run([sys.executable, os.path.join(HERE, "machine_witness.py"), "check", m, c, s], capture_output=True, text=True)
        check(f"machine_witness.py check with machine {m!r}: ABORT-MACHINE rc 3, never a pass", r.returncode == 3 and "ABORT-MACHINE" in r.stderr and r.stdout == "", (r.returncode, r.stderr, r.stdout))
G = lambda g: f"[GATES] RWM_DIAG=1 RWM_HOFF_GATE={g}"      # noqa: E731
STOCK, BRS = "INFO quinn congestion controller: BBR (shipped default; RWM_QUIC_CC overrides)", "INFO RWM_QUIC_CC=bbr_rs: burst-robust BBR (in-tree controller)"
ok = lambda m, g, cc, env=(): not mw.problems(m, [G(g), cc], [G(g), cc], env)      # noqa: E731
SG = ["RWM_QUIC_CC=bbr", "RWM_HOFF_GATE=0"]      # the rejoin SG arm: the real legacy override at a `new` plan
check("new plan, no arm env: the row must echo bbr_rs and gate 1 at both ends", ok("new", "1", BRS) and not ok("new", "0", BRS) and not ok("new", "1", STOCK))
check("new plan, SG arm (RWM_QUIC_CC=bbr RWM_HOFF_GATE=0): the arm's own pair is expected (quinn's echo, gate 0); a row that ran the shipped default under that arm, or a half override, is VOID",
      ok("new", "0", STOCK, SG) and not ok("new", "1", BRS, SG) and not ok("new", "0", BRS, SG) and not ok("new", "1", STOCK, SG)
      and ok("new", "0", BRS, ["RWM_HOFF_GATE=0"]) and not ok("new", "1", BRS, ["RWM_HOFF_GATE=0"]))
check("the endpoints are read separately: a server that printed gate 0 or the other controller's echo voids a row whose client is right",
      mw.problems("new", [G("1"), BRS], [G("0"), BRS]) == ["gate-srv=0 (want 1)"] and "cc-echo-srv" in mw.problems("new", [G("1"), BRS], [G("1"), STOCK])[0])
NOTOK = "[GATES] RWM_DIAG=1"      # a binary that no longer prints RWM_HOFF_GATE
check("an absent RWM_HOFF_GATE token reads as 1 when the endpoint's controller echo says burst-robust BBR (and not quinn's): good under `new`, still VOID under `legacy`, and VOID with no or the stock echo",
      not mw.problems("new", [NOTOK, BRS], [NOTOK, BRS]) and mw.problems("new", [NOTOK, BRS], [NOTOK, BRS], ["RWM_HOFF_GATE=1"]) == []
      and mw.problems("legacy", [NOTOK, BRS], [NOTOK, BRS])
      and mw.problems("new", [NOTOK], [NOTOK, BRS]) == ["gate-cli=absent (want 1)", "cc-echo-cli stock=0 brs=0 (want burst-robust BBR only)"]
      and mw.problems("new", [NOTOK, STOCK], [NOTOK, BRS])[0] == "gate-cli=absent (want 1)")

# ---- B's repair witness ---------------------------------------------------------------------------------------------------------------------------------
reg = po.parse_registration(open(REG, encoding="utf-8").read())
w0 = {"cod": 5, "rr_med": 0.0, "fill_coded": 100, "wr_cli": True, "wr_srv": True, "pace_ok": True, "delta_echo": "0.05"}
wp = lambda machine, arm_env=(), **kw: [lab for lab, _ in po.witness_problems("A", "c2-100", "B", dict(w0, **kw), reg, machine, arm_env)]      # noqa: E731
check("gate-on machine (new): BASE with rr_med 0, cod > 0 and fill_coded > 0 is live (69b stage A: 12 of 12 gate rows read rr_med 0.000)", wp("new") == [])
check("... and still void without repair: cod 0 is VOID-NOREPAIR, fill_coded 0 is VOID-NOREPAIR-RX", wp("new", cod=0) == ["VOID-NOREPAIR"] and wp("new", fill_coded=0) == ["VOID-NOREPAIR-RX"])
check("legacy machine, or a legacy arm override at a new plan: rr_med > 0 is still required (rr_med 0 is VOID-NOREPAIR), an unknown machine is read as gate-off",
      wp("legacy") == ["VOID-NOREPAIR"] and wp("legacy", rr_med=0.2) == [] and wp("new", SG) == ["VOID-NOREPAIR"] and wp("new", ["RWM_HOFF_GATE=1"]) == [] and wp("sideways") == ["VOID-NOREPAIR"])

# ---- rows from the stub generator ---------------------------------------------------------------------------------------------------------------------
def gen(seat, plan="obA", env=None, cell=("c2", "c1"), nbytes="600000000", hint="auto"):
    d = tempfile.mkdtemp(prefix="obm-")
    e = {k: v for k, v in os.environ.items() if k not in ("RWM_QUIC_CC", "RWM_HOFF_GATE")}
    e.update(STUB_TMP=d, LD_PLAN=plan, SEED="42", RWM_BIN="/x/bin-%s/raptorpath" % seat, **(env or {}))
    r = subprocess.run([sys.executable, os.path.join(HERE, "stubrun_gen.py"), *cell, hint, nbytes, "1", "single"], capture_output=True, text=True, env=e)
    rd = lambda p: open(os.path.join(d, p), encoding="utf-8").read().splitlines()      # noqa: E731
    return r.stdout.splitlines(), rd("rwm-c.log"), rd("rwm-s.log")


def row(arm="B", machine="new", mut=None, plan="obA", **kw):
    seat = po.seat_of(arm)
    drv, cli, srv = gen(seat, plan=plan, **kw)
    if mut:
        cli, srv = mut(cli, srv)
    old = os.environ.get("LD_MACHINE")
    if machine:
        os.environ["LD_MACHINE"] = machine
    else:
        os.environ.pop("LD_MACHINE", None)
    try:
        return so.row_of(plan, "c2-100", arm, "42", 1, 0, 60, drv, cli, srv, 0, SHA[seat])
    finally:
        os.environ.pop("LD_MACHINE", None)
        if old:
            os.environ["LD_MACHINE"] = old


sub = lambda a, b: (lambda cli, srv: ([ln.replace(a, b) for ln in cli], srv))      # noqa: E731
subs = lambda a, b: (lambda cli, srv: (cli, [ln.replace(a, b) for ln in srv]))      # noqa: E731
good = {a: row(a) for a in ("B", "C")}
check("a stub row on the shipped default (no pin) at the new machine is LIVE for both arms, nothing voided, nothing stopped", all(r["status"] == "LIVE" and not r["void69"] and not r["stop69"] for r in good.values()), [(r["status"], r["problems"], r["void69"]) for r in good.values()])
check("the gate's readings are on the row: fs_over 0, hand_bind > 0", all(r["w69"]["fs_over"] == 0 and (r["w69"]["hand_bind"] or 0) > 0 for r in good.values()), good["B"]["w69"].get("hand_bind"))
mut = {"client gate token 0": sub("RWM_HOFF_GATE=1", "RWM_HOFF_GATE=0"), "server gate token 0": subs("RWM_HOFF_GATE=1", "RWM_HOFF_GATE=0"),
       "client echo stock": sub("burst-robust BBR", "quinn congestion controller: BBR"), "server echo stock": subs("burst-robust BBR", "quinn congestion controller: BBR"),
       "server echo missing": lambda cli, srv: (cli, [ln for ln in srv if "burst-robust" not in ln and "quinn congestion" not in ln])}
for name, m in mut.items():
    for arm in ("B", "C"):
        rw_ = row(arm, mut=m)
        check(f"mutant ({name}) on arm {arm}: VOID-MACHINE-ROW, the status is that void, and it is a replaceable witness void (the pin the plan table declares is not what the row ran)",
              rw_["status"] == "VOID-MACHINE-ROW" and "VOID-MACHINE-ROW" in rw_["void69"] and po.replaceable(rw_["status"], arm), (rw_["status"], rw_["problems"]))
leg = row("B", machine="legacy")
check("the same good row under the declared legacy machine is VOID-MACHINE-ROW (the scorer reads the echo against the declaration, not against itself)", leg["status"] == "VOID-MACHINE-ROW", (leg["status"], leg["problems"]))
r = subprocess.run([sys.executable, "-c", "import os,sys; sys.path.insert(0, %r); os.environ['LD_OB_REG']=%r; import s_offbulk as so; so.row_of('obA','c2-100','B','42',1,0,60,[],[],[],0,None)" % (HERE, REG)], capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "LD_MACHINE"})
check("row_of with LD_MACHINE unset: ABORT-MACHINE rc 3 (no row, no default)", r.returncode == 3 and "ABORT-MACHINE" in r.stderr, (r.returncode, r.stderr[-300:]))
r = subprocess.run([sys.executable, os.path.join(HERE, "s_offbulk.py"), "row", "obA", "c2-100", "B", "42", "1", "0", "60", os.devnull, os.devnull, os.devnull], capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "LD_MACHINE"})
check("s_offbulk.py row as the battery calls it, LD_MACHINE unset: rc 3, no P69ROW line (the `never raise` handler does not swallow the abort)", r.returncode == 3 and "P69ROW" not in r.stdout and "ABORT-MACHINE" in r.stderr, (r.returncode, r.stdout[:200], r.stderr[-200:]))

# ---- B2: a gate-on BASE row at rr_med 0 ---------------------------------------------------------------------------------------------------------------
zero = lambda cli, srv: ([ln for ln in cli], srv)      # noqa: E731
drv, cli, srv = gen("BASE")
cli0 = [re.sub(r"\brr=[\d.]+", "rr=0.000", ln) if ln.startswith("[SPAN]") else ln for ln in cli]
os.environ["LD_MACHINE"] = "new"
r0 = so.row_of("obA", "c2-100", "B", "42", 1, 0, 60, drv, cli0, srv, 0, SHA["BASE"])
os.environ.pop("LD_MACHINE")
check("B2: a stub row whose [SPAN] rr= is 0 on every line (cod and fill_coded > 0) reads LIVE on the new machine (the offbulk-1 rehearsal's `every smoke row is LIVE` holds for BASE)", r0["status"] == "LIVE" and r0["w69"]["rr_med"] in (0, 0.0) and r0["w69"]["cod"] > 0 and r0["w69"]["fill_coded"] > 0, (r0["status"], r0["problems"], r0["w69"].get("rr_med")))

# ---- fs_over: a STOP on every gate-on row, hand_bind read ------------------------------------------------------------------------------------------
fsov = lambda cli, srv: ([ln.replace("fs_over=0", "fs_over=3") if ln.startswith("[HOFF]") else ln for ln in cli], srv)      # noqa: E731
for arm in ("B", "C"):
    rs = row(arm, mut=fsov)
    check(f"fs_over > 0 on a gate-on {arm} row: stop69 names it, the row stays LIVE (a STOP is a label, not a void)", rs["stop69"] == ["fs_over=%d" % rs["w69"]["fs_over"]] and rs["w69"]["fs_over"] > 0 and rs["status"] == "LIVE", (rs["stop69"], rs["status"]))
nohoff = lambda cli, srv: ([ln for ln in cli if not ln.startswith("[HOFF]")], srv)      # noqa: E731
rn = row("C", mut=nohoff)
check("a gate-on row with no [HOFF] line (fs_over unreadable) is a VOID-WITNESS: a stop cannot hide behind a missing line", rn["status"] == "VOID-WITNESS" and "fs-over-unreadable" in " ".join(rn["problems"]), (rn["status"], rn["problems"]))
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "ld.log")
    rows_ = [dict(row("C", mut=fsov), cell="c2-100"), dict(good["B"]), dict(good["C"], stop69=[])]
    import json
    open(p, "w", newline="\n").write("".join("P69ROW " + json.dumps(x, default=str) + "\n" for x in rows_))
    line = so.stops_line([p])
    check("the stop record counts the stop rows: STOPS-OB count=1 and names cell / arm / seed / rep / reason", re.match(r"^STOPS-OB count=1 rows=c2-100/C/s42/r1:fs_over=[1-9]\d*$", line) is not None, line)
    out = []
    so.stage_report("obA", [p], out.append)
    check("the stage report prints OBORDER (the seed this session draws from), an OBHAND line per cell and arm (hand_bind min/median/max, fs_over sum) and the real STOPS-OB record",
          any(x == "OBORDER " + po.order_line(reg) and "randomised 20261204" in x for x in out) and any(x.startswith("OBHAND A/c2-100 arm=B ") and "hand_bind=0.620/0.620/0.620" in x for x in out)
          and any(x.startswith("OBHAND A/c2-100 arm=C ") and re.search(r"fs_over_sum=[1-9]", x) for x in out) and out[-1] == line, out)

# ---- the order draw and the stage-E session ------------------------------------------------------------------------------------------------------------
check("order_line names the seed of the registration (session A: randomised 20261204, exact null); a registration without the option reads cyclic",
      "randomised 20261204" in po.order_line(reg) and "null=exact" in po.order_line(reg) and po.order_line(dict(reg, order_seed=None)).startswith("order=cyclic rotation"))
regE = po.parse_registration(open(os.path.join(FX, "rejoin_a_e_reg.md"), encoding="utf-8").read())
ss = {}
for tok in ("offbulk-1", "offbulk-2"):
    old = os.environ.get("LD_OB_REG")
    ss[tok] = po.session_stages(regE).get(tok)
check("the stage-E fixture: offbulk-2 is stage E alone (its own session), offbulk-1 the core; the registration of session A itself has no offbulk-2", ss["offbulk-2"] == ["E"] and ss["offbulk-1"] == ["G", "A", "R", "P", "M"] and "offbulk-2" not in po.session_stages(reg))
check("stage E: c2, Realtime, evicting (RWM_C_RELIABLE=0), paced 35 Mbit/s, B against C, 12 + 12 rows (24)", po.armspec(regE, "E", "c2-100", "B") == (262_500_000, 75, "realtime", ["RWM_C_RELIABLE=0", "RWM_PERF_RATE_MBIT=35"]) and len(po.table("E", regE)) == 24 and not po.STAGE_RHO1["E"])
check("offbulk-2's budget is installs + 24 rows at 65 s = 1 820 s, LD_HARD at the form's +4.5 h", po.session_budget(regE, "offbulk-2") == (260 + 24 * 65, int(4.5 * 3600)), po.session_budget(regE, "offbulk-2"))
rE = row("B", plan="obE", env={"RWM_C_RELIABLE": "0", "RWM_PERF_RATE_MBIT": "35"}, nbytes="262500000", hint="realtime")
check("a stub E row (evicting, paced) on the shipped default is LIVE with its machine witnessed", rE["status"] == "LIVE" and not rE["void69"], (rE["status"], rE["problems"]))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
