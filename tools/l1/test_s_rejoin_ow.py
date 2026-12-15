#!/usr/bin/env python3
"""Session rejoin-7 (rel-oneway-gap, the acceptor's DEAD close): the plan (session, stages O1s and O1h, arms, pacing, bytes, budget, strings), the recovery reading from the restore (s_rejoin.ow_row on synthetic acked
series), the [RJ] dead_tx / dead_rx witness, OWPAIR, the final lines, a stored rejoin-3 O1s row read by the new reader, and that rejoin-3 .. rejoin-6 are unchanged.
Run: python3 test_s_rejoin_ow.py"""
import hermetic  # noqa: F401
import gzip
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["RJ_SESSION"] = "rejoin-7"
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def cli(*a, session="rejoin-7"):
    r = subprocess.run([sys.executable, os.path.join(HERE, "plan_rejoin.py")] + list(a), capture_output=True, text=True, env=dict(os.environ, RJ_SESSION=session))
    return r.returncode, r.stdout.strip()


# ── the plan ──
check("session rejoin-7 is active: stages o1s then o1h, seats B and M, OW_SESSION, the fresh seeds", pr.SESSION_NAME == "rejoin-7" and pr.SESSION["rejoin-7"] == ("o1s", "o1h") and pr.SEAT_ORDER == ("B", "M") and pr.OW_SESSION
      and pr.DRAW_SEED == 202612167 and pr.ORDER_SEED == 8167 and cli("stages", "rejoin-7") == (0, "o1s o1h") and cli("stage-plan", "o1h") == (0, "rjO1h"))
check("arms at both stages: M-c2s scored, B-c2s reported; 12 groups each carrying both arms; 24 rows per stage; min valid 10",
      all(pr.STAGE_ARMS[st] == ("M-c2s", "B-c2s") and pr.SCORED_ARMS[st] == ("M-c2s",) and pr.n_rows(st) == 24 and len(pr.registered_groups(st)) == 12 and all(g == ["M-c2s", "B-c2s"] for g in pr.registered_groups(st))
          and pr.stage_dirs(st) == ("c2s",) and pr.STAGE_HINT[st] == "auto" and pr.STAGE_CELL[st] == "c2-100" and pr.D_LO[(st, "c2s")] == 8.0 and pr.DATA_S[st] == 75 for st in ("o1s", "o1h"))
      and pr.MIN_VALID_O1S == 10 and pr.MIN_VALID_O1H == 10 and s.MIN_VALID["o1h"]() == 10 and not pr.arm_scored("o1s", "B-c2s"))
check("pacing is per stage: 6 Mbit/s at o1s (56.25 MB), 40 Mbit/s at o1h (375 MB = 75 s of data at 40 Mbit/s), timeout 200 s, auto, blackout 0:c2s:<onset>:8",
      pr.bytes_for("o1s") == 56_250_000 and pr.bytes_for("o1h") == 375_000_000 and pr.arm_env("o1s", "M-c2s") == ["RWM_PERF_RATE_MBIT=6"] and pr.arm_env("o1h", "B-c2s") == ["RWM_PERF_RATE_MBIT=40"])
for plan_, nb, rate in (("rjO1s", "56250000", "6"), ("rjO1h", "375000000", "40")):
    for arm in ("M-c2s", "B-c2s"):
        o = cli("armspec", plan_, "c2-100", arm, "111", "2")[1].split()
        check(f"armspec {plan_} {arm}: {nb} bytes, timeout 200, auto, blackout 0:c2s:2x:8, RWM_PERF_RATE_MBIT={rate}", o[:3] == [nb, "200", "auto"] and o[3].startswith("0:c2s:2") and o[3].endswith(":8") and o[4:] == [f"RWM_PERF_RATE_MBIT={rate}"], o)
check("armspec: the s2c arms and the S arms are dropped (rc 1)", cli("armspec", "rjO1s", "c2-100", "M-s2c", "111", "1")[0] == 1 and cli("armspec", "rjO1h", "c2-100", "S-c2s", "111", "1")[0] == 1)
check("both arms of a group share the onset at each stage; the two stages draw different onsets and seeds", pr.jitter("o1s", "M-c2s", 3) == pr.jitter("o1s", "B-c2s", 3) and pr.jitter("o1h", "M-c2s", 3) == pr.jitter("o1h", "B-c2s", 3)
      and [pr.jitter("o1s", "M-c2s", r) for r in range(1, 13)] != [pr.jitter("o1h", "M-c2s", r) for r in range(1, 13)] and len({pr.jitter("o1h", "M-c2s", r) for r in range(1, 13)}) >= 10
      and [x[1] for x in pr.draw("o1s")] != [x[1] for x in pr.draw("o1h")])
check("seat strings: M needs dead_tx:, B forbids it; both need the [RJ] readout and T-send", ("need", "dead_tx:") in pr.strings("M") and ("forbid", "dead_tx:") in pr.strings("B")
      and all(("need", x) in pr.strings(sd) for sd in ("B", "M") for x in pr.RJ_STRINGS) and all(("need", pr.TSEND_STRING) in pr.strings(sd) for sd in ("B", "M")) and ("forbid", "stall=") not in pr.strings("M") and not pr.BASE_DIES)
check("the rejoin seats include B (main rejoins)", set(s.rj_seats()) >= {"M", "B"})
w = pr.worst_s("rejoin-7")
check("budget: 48 rows of 92 s + installs 260 + replacements 600 = 5276; the offsets 6600 / 6000 are offset_rule_s of the worst case and the rehearsal, under the 5 h cap",
      w == 260 + 48 * 92 + 600 == 5276 and pr.HARD_OFFSET_S["rejoin-7"] == pr.offset_rule_s(w) == 6600 and pr.HARD_OFFSET_S["rejoin-7-rehearsal"] == pr.offset_rule_s(pr.rehearsal_s("rejoin-7")) == 6000
      and pr.HARD_OFFSET_S["rejoin-7"] < pr.SESSION_CAP_S and all(left >= mn for _, left, mn in pr.reachable("rejoin-7")), (w, pr.rehearsal_s("rejoin-7")))
check("seams: none differ from the registered rejoin-7 design", pr.seams() == [], pr.seams())
# the other sessions are unchanged: no o1h, their stage tuples and tables
for sess, stg in (("rejoin-3", "t r o2 o2s o1s o1v"), ("rejoin-4", "o1v"), ("rejoin-5", "o1v"), ("rejoin-6", "o2")):
    check(f"{sess}: stages '{stg}', no o1h, no pacing override",
          cli("stages", sess, session=sess) == (0, stg) and cli("stage-plan", "o1h", session=sess)[0] != 0 and cli("seams", session=sess) == (0, "")
          and cli("armspec", "rjO1h", "c2-100", "M-c2s", "1", "1", session=sess)[0] != 0, cli("stages", sess, session=sess))
check("rejoin-3 keeps its o1s arms, six of them, and the 6 Mbit/s pacing at every stage", cli("draw", "o1s", session="rejoin-3")[0] == 0 and "o1h" not in cli("stages", "all", session="rejoin-3")[1]
      and cli("armspec", "rjO1s", "c2-100", "S-s2c", "1", "1", session="rejoin-3")[1].split()[0] == "56250000")
pr.activate("rejoin-3")
check("activate round trip: rejoin-3 has no o1h and the o1s tables are back; rejoin-7 restores", "o1h" not in pr.STAGE_PLAN and pr.STAGES == ("r", "o2", "o2s", "o1s", "o1v") and len(pr.STAGE_ARMS["o1s"]) == 6 and not pr.OW_SESSION and pr.PACE_MBIT_AT == {})
pr.activate("rejoin-7")
check("... and back to rejoin-7", pr.STAGES == ("o1s", "o1h") and pr.OW_SESSION and pr.PACE_MBIT_AT == {"o1h": 40})

# ── the recovery reading from the restore, on synthetic acked series: 0.25 s ticks, 640 sym/s before the outage at t = 20, restore at 28 ──
ONSET, RESTORE = 20.0, 28.0


def series(rec_at, dark_rate=3.0, t_end=60.0):
    out, c, t = [], 1000, 0.0
    while t <= t_end:
        out.append((round(t, 2), c))
        c += int((640.0 if (t < ONSET or t >= RESTORE + rec_at) else dark_rate) * 0.25)
        t += 0.25
    return out


def rj(legs):
    return {"t": 40.0, "legs": {0: dict({"gen": 0, "deaths": 0, "swaps": 0, "dead_tx": 0, "dead_rx": 0}, **legs)}}


def parsed(ser, rjs):
    return {"diag": [{"t": t, "cum_s": 1000, "cum_a": c} for t, c in ser], "rj": rjs}


def row_of(seat, rec, c_legs, s_legs, c_rj=True):
    base = {"status": "VALID", "clauses": {}, "fails": [], "unknown": [], "verdict": "REPORT", "rep_vals": {}}
    return s.ow_row(base, parsed(series(rec), [rj(c_legs)] if c_rj else []), parsed([], [rj(s_legs)]), "", 0.0, 0.0, ONSET, RESTORE, seat, 0, 2.52)


OK_C, OK_S = {"gen": 1, "swaps": 1, "deaths": 1, "dead_rx": 1}, {"deaths": 1, "dead_tx": 1}
m = row_of("M", 0.5, OK_C, OK_S)
check("M, recovery 0.5 s after the restore inside the bound, DEAD sent and read, one death each: PASS on recovery, dead_close, deaths; route client-swap; class ok",
      m["verdict"] == "PASS" and set(m["clauses"]) == {"recovery", "dead_close", "deaths"} and abs(m["ow"]["recovery"] - 0.5) <= 0.5 and m["ow"]["class"] == "ok" and m["ow"]["route"] == "client-swap" and m["ow"]["bound"] == 2.52, m)
m = row_of("M", 2.5, OK_C, OK_S)
check("M, recovery 2.5 s: inside the bound 2.52 s plus one 0.25 s interval, PASS", m["verdict"] == "PASS" and m["clauses"]["recovery"]["ok"], m["clauses"]["recovery"])
m = row_of("M", 4.0, OK_C, OK_S)
check("M, recovery 4 s: beyond the bound, REFUTED on `recovery`", m["verdict"] == "REFUTED" and m["fails"] == ["recovery"], m)
m = row_of("M", 99.0, OK_C, OK_S)
check("M, never recovering: REFUTED on `recovery`, reported `never`", m["verdict"] == "REFUTED" and m["fails"] == ["recovery"] and m["ow"]["never"] and m["ow"]["recovery"] is None, m)
m = s.ow_row({"status": "VALID", "clauses": {}, "fails": [], "unknown": [], "verdict": "REPORT", "rep_vals": {}}, parsed([(19.9, 1), (20.1, 2), (29.0, 30)], [rj(OK_C)]), parsed([], [rj(OK_S)]), "", 0.0, 0.0, ONSET, RESTORE, "M", 0, 2.52)
check("M, no pre-outage rate (fewer than two points in the 5 s before the onset): recovery UNKNOWN", m["verdict"] == "UNKNOWN" and m["unknown"] == ["recovery"], m)
m = row_of("M", 0.5, OK_C, {"deaths": 1, "dead_tx": 0})
check("M, the server sent no DEAD close (dead_tx 0): the mechanism did not execute, dead_close UNKNOWN, class no-death, recovery still read", m["unknown"] == ["dead_close"] and m["ow"]["class"] == "no-death" and m["clauses"]["recovery"]["ok"] is True, m)
m = row_of("M", 14.0, dict(OK_C, dead_rx=0), OK_S)
check("M, server dead_tx 1 and client dead_rx 0 (lost-close): dead_close and recovery both UNKNOWN (read against B's return), never REFUTED on the slow recovery; class lost-close",
      m["ow"]["class"] == "lost-close" and m["clauses"]["dead_close"]["ok"] is None and m["clauses"]["recovery"]["ok"] is None and m["clauses"]["dead_close"]["detail"].startswith("lost-close") and m["verdict"] == "UNKNOWN" and not m["fails"], m)
m = row_of("M", 0.5, dict(OK_C, deaths=2), OK_S)
check("M, two leg deaths at the client: REFUTED on `deaths`", m["verdict"] == "REFUTED" and m["fails"] == ["deaths"], m)
m = row_of("M", 0.5, OK_C, dict(OK_S, deaths=2))
check("M, two leg deaths at the server: REFUTED on `deaths`", m["fails"] == ["deaths"], m)
m = row_of("M", 0.5, {"gen": 0, "swaps": 0, "deaths": 1, "dead_rx": 1}, OK_S)
check("M, the client never swapped: route none (reported, not a clause)", m["ow"]["route"] == "none" and m["verdict"] == "PASS", m)
m = row_of("M", 0.5, {}, OK_S, c_rj=False)
check("M, no [RJ] line at the client: reads 0 (dead_rx 0 = lost-close, UNKNOWN), never a crash", m["ow"]["class"] == "lost-close" and m["verdict"] == "UNKNOWN", m)
b = row_of("B", 14.0, {"deaths": 1}, {"deaths": 1})
check("B row: reported, recovery read (14 s), no clause, no verdict, class base", b["verdict"] == "REPORT" and not b["clauses"] and abs(b["ow"]["recovery"] - 14.0) <= 0.5 and b["ow"]["class"] == "base", b)

# ── the [RJ] parse: dead_tx / dead_rx after hs_tx; lines without them read 0 ──
RJL = "[RJ] t=44.0s leg0=gen:1,deaths:1,attempts:1,abandoned:0,rj_bytes:5,swaps:1,swap_live:1,incomings:0,drained:0,unread_dropped:0,cands:1,displaced:0,hs_tx:2,dead_tx:3,dead_rx:4 leg1=gen:0,deaths:0 refused=0"
p_new = s.parse_log(RJL)
p_old = s.parse_log(RJL.replace(",dead_tx:3,dead_rx:4", "").replace(",hs_tx:2", ""))
check("parse_log reads dead_tx 3 / dead_rx 4 from the [RJ] line; a line without the fields reads 0", s.ow_end(p_new, 0)["dead_tx"] == 3 and s.ow_end(p_new, 0)["dead_rx"] == 4 and s.ow_end(p_old, 0)["dead_tx"] == 0 and s.ow_end(p_old, 0)["dead_rx"] == 0 and s.ow_end(p_old, 0)["found"], s.ow_end(p_new, 0))
check("ow_end reads the LAST [RJ] line of an end", s.ow_end(s.parse_log(RJL + "\n" + RJL.replace("dead_tx:3", "dead_tx:5").replace("t=44.0s", "t=46.0s")), 0)["dead_tx"] == 5 and not s.ow_end(s.parse_log(""), 0)["found"])

# ── a row analysed end to end: B printing a DEAD close is a seat void ──
FXD = os.path.join(HERE, "fixtures", "rejoin")


def fx(n):
    p = os.path.join(FXD, n)
    return gzip.open(p, "rt", encoding="utf-8").read() if n.endswith(".gz") else open(p, encoding="utf-8").read()


NAME = "r3r_o1s_M-c2s_s715_r1"
blk = fx(NAME + "-blk.txt")
import re  # noqa: E402
mm = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk)
jit0 = pr.jitter
pr.jitter = lambda stage, a, r: (float(mm.group(1)), float(mm.group(2)))
try:
    cli_log, srv_log = fx(NAME + "-c.log.gz"), fx(NAME + "-s.log.gz")
    row, _ = s.analyse("o1s", "M-c2s", "715", "1", 0, fx(NAME + "-drv.out"), cli_log, srv_log, blk)
    srv_dead = "\n".join(re.sub(r"(displaced:\d+)", r"\1,dead_tx:1,dead_rx:0", ln) if ln.startswith("[RJ]") else ln for ln in srv_log.splitlines())
    rowb, _ = s.analyse("o1s", "B-c2s", "715", "1", 0, fx(NAME + "-drv.out"), cli_log, srv_dead, blk)
finally:
    pr.jitter = jit0
check("a stored rejoin-3 O1s row (r3r M-c2s s715 r1: no dead_tx fields) is read by the new reader: VALID, a recovery number, class no-death (dead_tx 0), clauses recovery / dead_close / deaths, dead_close UNKNOWN",
      row["status"] == "VALID" and "ow" in row and row["ow"]["class"] == "no-death" and (row["ow"]["recovery"] is not None or row["ow"]["never"]) and set(row["clauses"]) == {"recovery", "dead_close", "deaths"}
      and row["clauses"]["dead_close"]["ok"] is None, (row["status"], row["void_why"], row.get("ow")))
print("   stored row reading:", row.get("ow"))
check("B printing a DEAD close (dead_tx in either log) is VOID-WITNESS, not a verdict", rowb["status"] == "VOID-WITNESS" and "DEAD close" in rowb["void_why"], (rowb["status"], rowb["void_why"]))

# ── the score lines on a ledger of synthetic rows ──
def mk(arm, rep, rec, never=False, cls="ok", stage="o1s", verdict=None, seed="1"):
    seat = pr.arm_seat(arm)
    v = verdict or ("PASS" if seat == "M" else "REPORT")
    return {"session": "rejoin-7", "stage": stage, "arm": arm, "seat": seat, "seed": seed, "rep": str(rep), "cell": "c2-100", "status": "VALID", "void_why": "", "verdict": v, "fails": [], "unknown": [],
            "clauses": {} if seat == "B" else {"recovery": {"ok": True, "detail": ""}}, "rep_vals": {}, "trace": [], "completed": True, "scored": seat == "M", "onset_p": 20.0, "dur_p": 8.0,
            "ow": {"recovery": rec, "never": never, "bound": 2.52, "interval": 0.25, "dead_tx": 1 if seat == "M" else 0, "dead_rx": 1 if seat == "M" else 0, "deaths_c": 1, "deaths_s": 1, "route": "client-swap", "class": cls if seat == "M" else "base"}}


rows = [mk("M-c2s", 1, 0.5), mk("B-c2s", 1, 8.5), mk("M-c2s", 2, 1.0, cls="lost-close"), mk("B-c2s", 2, 7.5), mk("M-c2s", 3, 2.0), mk("B-c2s", 3, None, never=True), mk("M-c2s", 4, 0.75), mk("B-c2s", 4, 8.0)]
buf = io.StringIO()
s.ow_lines("o1s", rows, lambda x: print(x, file=buf))
txt = buf.getvalue()
check("OWPAIR: reps 1, 2, 4 pair (rep 3 has no B number): diffs M minus B -8, -6.5, -7.25; median -7.25, min -8, max -6.5",
      "OWPAIR stage=o1s metric=recovery_s reported=1 pairs=3 diff_median=-7.25 diff_min=-8.0 diff_max=-6.5 diffs=-8.0,-6.5,-7.25" in txt, txt)
check("OWSUM: M valid 4, never 0, median 0.875, one lost-close, reported 0; B valid 4, never 1, median 8.0, reported 1",
      "OWSUM stage=o1s arm=M-c2s valid=4 never=0 median_s=0.875 min_s=0.5 max_s=2.0 lost_close=1 reported=0" in txt and "OWSUM stage=o1s arm=B-c2s valid=4 never=1 median_s=8.0 min_s=7.5 max_s=8.5 lost_close=0 reported=1" in txt, txt)
check("OWROW per valid row with recovery, bound 2.77 (2.52 + 0.25), dead_tx / dead_rx, class", "OWROW stage=o1s arm=M-c2s s1 r2 recovery_s=1.0 bound_s=2.77 dead_tx=1 dead_rx=1 deaths_c=1 deaths_s=1 route=client-swap class=lost-close verdict=PASS" in txt
      and "recovery_s=never" in txt and txt.count("OWROW") == 8, txt)

# ── final_ow ──
def final_text(o1s="HOLDS", o1h="HOLDS"):
    sc = {"o1s": f"REJOINSTAGE stage=o1s arm=M {o1s}\nOWSUM stage=o1s arm=M-c2s valid=12\nOWPAIR stage=o1s metric=recovery_s reported=1 pairs=12\n", "o1h": (f"REJOINSTAGE stage=o1h arm=M {o1h} -- why\nOWPAIR stage=o1h metric=recovery_s reported=1 pairs=11\n" if o1h else "")}
    o = io.StringIO()
    s.final_ow([sc["o1s"], sc["o1h"]], o, "rejoin-7")
    return o.getvalue()


t = final_text()
check("final_ow: both stages HOLDS: REJOINFINAL HOLDS o1s=HOLDS o1h=HOLDS, the OWSUM / OWPAIR lines, MERGE-RULE rejoin-oneway=MERGE naming the other session", "REJOINFINAL HOLDS o1s=HOLDS o1h=HOLDS" in t and "OWSUM stage=o1s" in t and t.count("OWPAIR") == 2
      and "MERGE-RULE rejoin-oneway=MERGE" in t and "off-Bulk core session" in t, t)
check("final_ow: a REFUTED stage is NO-MERGE; an unread stage is NOT SHOWN and ASK; GUARD-BLIND stays ASK", "REJOINFINAL REFUTED o1s=HOLDS o1h=REFUTED" in final_text(o1h="REFUTED") and "rejoin-oneway=NO-MERGE" in final_text(o1h="REFUTED")
      and "REJOINFINAL NOT SHOWN o1s=HOLDS o1h=UNREAD" in final_text(o1h="") and "rejoin-oneway=ASK" in final_text(o1h="") and "rejoin-oneway=ASK" in final_text(o1s="GUARD-BLIND"), final_text(o1h=""))
print("FAILS", fails)
sys.exit(1 if fails else 0)
