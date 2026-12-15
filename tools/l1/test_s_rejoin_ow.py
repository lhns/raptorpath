#!/usr/bin/env python3
"""Session rejoin-7 (rel-oneway-gap, the acceptor's DEAD close): the plan (session, stages O1s and O1h, arms, pacing, bytes, budget, strings), the owner's per-row lines on the logged return (s_rejoin.ow_row with the
owner's lines on synthetic and stored rows; the goodput recovery is reported only), the [RJ] dead_tx / dead_rx witness, the stage label (median return, lost-close cap, light-load cost), OWROW / OWSUM / OWPAIR / OWCOST, the final lines, a stored rejoin-3 O1s row read by the new reader, and that rejoin-3 .. rejoin-6 are unchanged.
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
    return {"diag": [{"t": t, "cum_s": 1000, "cum_b": 2 * c, "cum_a": c} for t, c in ser], "rj": rjs}


def row_of(seat, rec, c_legs, s_legs, c_rj=True, ret=1.0, complete=True):
    """ow_row with a fake owner that puts the owner's four lines as the real ones would for a logged return `ret` (cap s.RETURN_CAP_S per row)."""
    base = {"status": "VALID", "clauses": {}, "fails": [], "unknown": [], "verdict": "REPORT", "rep_vals": {}}

    def owner(put):
        base["ret"] = {"c": ret, "s": ret, "row": ret}
        put("complete", complete, "")
        put("deaths", c_legs.get("deaths", 0) <= 1 and s_legs.get("deaths", 0) <= 1, "")
        put("lost", True, "")
        put("return", None if ret is None else ret <= s.RETURN_CAP_S, "")
    return s.ow_row(base, parsed(series(rec), [rj(c_legs)] if c_rj else []), parsed([], [rj(s_legs)]), "", 0.0, 0.0, ONSET, RESTORE, seat, 0, 2.52, owner)


OK_C, OK_S = {"gen": 1, "swaps": 1, "deaths": 1, "dead_rx": 1}, {"deaths": 1, "dead_tx": 1}
m = row_of("M", 0.5, OK_C, OK_S)
check("M, DEAD sent and read, one death each, return 1.0 s: PASS; clauses are the owner's four lines plus dead_close (no `recovery` clause); route client-swap; class ok; goodput recovery 0.5 s reported",
      m["verdict"] == "PASS" and set(m["clauses"]) == {"complete", "deaths", "lost", "return", "dead_close"} and abs(m["ow"]["recovery"] - 0.5) <= 0.5 and m["ow"]["class"] == "ok" and m["ow"]["route"] == "client-swap" and m["ow"]["bound"] == 2.52, m)
check("pre4s: the client's coded symbols sent in the 4 s before the restore (640 sym/s at 0.25 s ticks, 2 coded per acked in the synthetic series, but the outage runs to the restore: 3 sym/s) is read, not None", m["ow"]["pre4s"] is not None and m["ow"]["pre4s"] >= 0, m["ow"]["pre4s"])
m = row_of("M", 0.5, OK_C, OK_S, ret=4.0)
check("a SINGLE row with a 4 s logged return does NOT refute (per-row cap 4.5 s; the median bound 2.52 s is a stage line)", m["verdict"] == "PASS" and m["clauses"]["return"]["ok"] is True, m["clauses"])
m = row_of("M", 0.5, OK_C, OK_S, ret=4.6)
check("a row with a 4.6 s logged return REFUTES on `return` (cap 4.5 s)", m["verdict"] == "REFUTED" and m["fails"] == ["return"], m)
m = row_of("M", 99.0, OK_C, OK_S, ret=1.0)
check("goodput recovery never: reported (never=True), NOT a clause: the logged return decides", m["ow"]["never"] and m["ow"]["recovery"] is None and m["verdict"] == "PASS", m)
m = row_of("M", 0.5, OK_C, OK_S, complete=False)
check("the transfer did not complete: REFUTED on `complete`", m["fails"] == ["complete"], m)
m = s.ow_row({"status": "VALID", "clauses": {}, "fails": [], "unknown": [], "verdict": "REPORT", "rep_vals": {}}, parsed([(19.9, 1), (20.1, 2), (29.0, 30)], [rj(OK_C)]), parsed([], [rj(OK_S)]), "", 0.0, 0.0, ONSET, RESTORE, "M", 0, 2.52)
check("no pre-outage rate: the goodput recovery reads None (reported), no clause depends on it", m["ow"]["recovery"] is None and not m["ow"]["never"] and m["verdict"] == "PASS" and set(m["clauses"]) == {"dead_close"}, m)
m = row_of("M", 0.5, OK_C, {"deaths": 1, "dead_tx": 0})
check("M, the server sent no DEAD close (dead_tx 0): the mechanism did not execute, dead_close UNKNOWN, class no-death, the owner's lines still judge", m["unknown"] == ["dead_close"] and m["ow"]["class"] == "no-death" and m["clauses"]["return"]["ok"] is True, m)
m = row_of("M", 14.0, dict(OK_C, dead_rx=0), OK_S, ret=3.5)
check("M, server dead_tx 1 and client dead_rx 0 (lost-close) with a 3.5 s return: judged by the owner's lines (return ok), only dead_close UNKNOWN; class lost-close",
      m["ow"]["class"] == "lost-close" and m["clauses"]["dead_close"]["ok"] is None and m["clauses"]["return"]["ok"] is True and m["unknown"] == ["dead_close"] and not m["fails"], m)
m = row_of("M", 14.0, dict(OK_C, dead_rx=0), OK_S, ret=5.0)
check("M, lost-close with a 5.0 s return: REFUTED on `return` like any row (not excused as UNKNOWN)", m["ow"]["class"] == "lost-close" and m["fails"] == ["return"] and m["verdict"] == "REFUTED", m)
m = row_of("M", 0.5, dict(OK_C, deaths=2), OK_S)
check("M, two leg deaths at the client: REFUTED on `deaths`", m["verdict"] == "REFUTED" and m["fails"] == ["deaths"], m)
m = row_of("M", 0.5, OK_C, dict(OK_S, deaths=2))
check("M, two leg deaths at the server: REFUTED on `deaths`", m["fails"] == ["deaths"], m)
m = row_of("M", 0.5, {"gen": 0, "swaps": 0, "deaths": 1, "dead_rx": 1}, OK_S)
check("M, the client never swapped: route none (reported, not a clause)", m["ow"]["route"] == "none" and m["verdict"] == "PASS", m)
m = row_of("M", 0.5, {}, OK_S, c_rj=False)
check("M, no [RJ] line at the client: class unread (NOT lost-close), dead_close UNKNOWN, never a crash", m["ow"]["class"] == "unread" and m["clauses"]["dead_close"]["ok"] is None and "unread" in m["clauses"]["dead_close"]["detail"], m)
b = row_of("B", 14.0, {"deaths": 1}, {"deaths": 1}, ret=9.0)
check("B row: reported, no clause (the owner's lines are scratch), no verdict, class base; the logged return and goodput recovery (14 s) are read", b["verdict"] == "REPORT" and not b["clauses"] and abs(b["ow"]["recovery"] - 14.0) <= 0.5 and b["ow"]["class"] == "base" and b["ret"]["row"] == 9.0, b)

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
check("a stored rejoin-3 O1s row (r3r M-c2s s715 r1: no dead_tx fields, no client [RJ]) is read by the new reader: VALID, a recovery number (reported), class unread (the client printed no [RJ]), the owner's four lines plus dead_close are the clauses, "
      "the client's lines UNKNOWN (unread), burst= is the seed's netem draw",
      row["status"] == "VALID" and "ow" in row and row["ow"]["class"] == "unread" and (row["ow"]["recovery"] is not None or row["ow"]["never"]) and set(row["clauses"]) == {"complete", "deaths", "lost", "return", "dead_close"}
      and row["clauses"]["dead_close"]["ok"] is None and row["clauses"]["complete"]["ok"] is True and row["clauses"]["return"]["ok"] is None and row["ret"]["s"] is not None and row["burst"] == pr.netem_early("715", pr.NETEM_EARLY_K)
      and "refused" not in row["clauses"] and "return_np" not in row["clauses"], (row["status"], row["void_why"], row.get("ow"), row["clauses"]))
# the rehearsal's real M row on VM2 (oneway_o1s_M-c2s_s986_r1: release build with the DEAD close): the acceptor dies at its verdict before the restore and closes DEAD, the dialler hears it, dials and swaps onto
# generation 1 without ever logging `path recovered` (it never marked its path inactive): its logged return is the swap line
NAME2 = "oneway_o1s_M-c2s_s986_r1"
blk2 = fx(NAME2 + "-blk.txt")
mm2 = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk2)
jit0 = pr.jitter
pr.jitter = lambda stage, a, r: (float(mm2.group(1)), float(mm2.group(2)))
try:
    row2, _ = s.analyse("o1s", "M-c2s", "986", "1", 0, fx(NAME2 + "-drv.out"), fx(NAME2 + "-c.log.gz"), fx(NAME2 + "-s.log.gz"), blk2)
finally:
    pr.jitter = jit0
check("the real VM2 rehearsal row (server dead_tx 1, client dead_rx 1, client swap at gen 1, no client `path recovered`) reads class ok, dead_close ok, the client's logged return is its swap (0 to 1 s after the restore), return ok",
      row2["status"] == "VALID" and row2["ow"]["class"] == "ok" and row2["clauses"]["dead_close"]["ok"] is True and row2["ret"]["c"] is not None and 0 <= row2["ret"]["c"] <= 1.0 and row2["clauses"]["return"]["ok"] is True
      and row2["verdict"] in ("PASS", "UNKNOWN"), (row2["status"], row2["void_why"], row2.get("ow"), row2["ret"], row2["clauses"]))
# the second VM2 rehearsal's M smoke row (oneway_o1s_M-c2s_s986_r1_lostclose): the same cell and seed, the acceptor sent its DEAD close and the single packet was lost; the dialler met a stateless Reset at its next
# packet and swapped onto generation 1 anyway (about 1.6 s after the acceptor's verdict)
NAME3 = "oneway_o1s_M-c2s_s986_r1_lostclose"
blk3 = fx(NAME3 + "-blk.txt")
mm3 = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk3)
jit0 = pr.jitter
pr.jitter = lambda stage, a, r: (float(mm3.group(1)), float(mm3.group(2)))
try:
    row3, _ = s.analyse("o1s", "M-c2s", "986", "1", 0, fx(NAME3 + "-drv.out"), fx(NAME3 + "-c.log.gz"), fx(NAME3 + "-s.log.gz"), blk3)
finally:
    pr.jitter = jit0
check("the real lost-close row carries its own [TRUTH] datagram loss (0.0293, the path's loss) for the lost-close-rate reading", abs((row3["ow"]["path_loss"] or 0) - 0.029339) < 1e-6, row3["ow"].get("path_loss"))
check("the real lost-close row (server dead_tx 1, client dead_rx 0): class lost-close, dead_close UNKNOWN, judged by the owner's lines (return ok, deaths ok, complete ok)",
      row3["ow"]["class"] == "lost-close" and row3["clauses"]["dead_close"]["ok"] is None and row3["clauses"]["return"]["ok"] is True and row3["clauses"]["deaths"]["ok"] is True and row3["clauses"]["complete"]["ok"] is True,
      (row3["ow"], row3["clauses"]))
print("   stored row reading:", row.get("ow"))
check("B printing a DEAD close (dead_tx in either log) is VOID-WITNESS, not a verdict", rowb["status"] == "VOID-WITNESS" and "DEAD close" in rowb["void_why"], (rowb["status"], rowb["void_why"]))

# ── the score lines and the stage label on a ledger of synthetic rows ──
def mk(arm, rep, rec, ret="same", never=False, cls="ok", stage="o1s", verdict=None, seed="1", burst=(), pre4s=300):
    seat = pr.arm_seat(arm)
    v = verdict or ("PASS" if seat == "M" else "REPORT")
    ret = (None if (rec is None or never) else rec + 0.1) if ret == "same" else ret
    return {"session": "rejoin-7", "stage": stage, "arm": arm, "seat": seat, "seed": f"{seed}{rep}", "rep": str(rep), "cell": "c2-100", "status": "VALID", "void_why": "", "verdict": v, "fails": [], "unknown": [],
            "clauses": {} if seat == "B" else {k: {"ok": True, "detail": ""} for k in ("complete", "deaths", "lost", "return", "dead_close")}, "rep_vals": {}, "trace": [], "completed": True, "scored": seat == "M",
            "onset_p": 20.0, "dur_p": 8.0, "ret": {"c": ret, "s": ret, "row": ret}, "burst": list(burst),
            "ow": {"recovery": rec, "never": never, "bound": 2.52, "interval": 0.25, "dead_tx": 1 if seat == "M" else 0, "dead_rx": 1 if seat == "M" else 0, "deaths_c": 1, "deaths_s": 1, "route": "client-swap",
                   "class": cls if seat == "M" else "base", "pre4s": pre4s}}


rows = [mk("M-c2s", 1, 0.5), mk("B-c2s", 1, 8.5, burst=(3,)), mk("M-c2s", 2, 1.0, cls="lost-close"), mk("B-c2s", 2, 7.5, pre4s=40), mk("M-c2s", 3, 2.0), mk("B-c2s", 3, None, never=True, pre4s=10), mk("M-c2s", 4, 0.75), mk("B-c2s", 4, 8.0)]
buf = io.StringIO()
s.ow_lines("o1s", rows, lambda x: print(x, file=buf))
txt = buf.getvalue()
check("OWPAIR (metric return_s): reps 1, 2, 4 pair (rep 3 has no B return): diffs M minus B -8, -6.5, -7.25; median -7.25; the line says the pairs are NOT phase-paired on the attempt grid",
      "OWPAIR stage=o1s metric=return_s reported=1 pairs=3 diff_median=-7.25 diff_min=-8.0 diff_max=-6.5 diffs=-8.0,-6.5,-7.25 (pairs share the onset draw, NOT phase-paired on the attempt grid)" in txt, txt)
check("OWPAIR (metric recovery_s, reported as the second line): the same diffs on the goodput recovery", "OWPAIR stage=o1s metric=recovery_s reported=1 pairs=3 diff_median=-7.25 diff_min=-8.0 diff_max=-6.5 diffs=-8.0,-6.5,-7.25 (pairs share" in txt, txt)
check("OWCOST: 3 pairs below the 6 minimum read UNKNOWN, bound 1.5 s, median C - B printed", "OWCOST stage=o1s metric=return_s median_c_minus_b=-7.25 pairs=3 bound_s=1.5 min_pairs=6 reading=UNKNOWN" in txt, txt)
check("OWSUM: M valid 4, one lost-close, median recovery 0.875, return median 0.975; B valid 4, never 1, b_over_bound 4 (3 returns over 2.52 s plus one unread) with the pre4s of those rows, early_seeds 1 (the B row with a burst), reported 1",
      "OWSUM stage=o1s arm=M-c2s valid=4 never=0 median_s=0.875 min_s=0.5 max_s=2.0 return_median_s=0.975 return_max_s=2.1 lost_close=1 lost_close_of_acceptor_deaths=1/4 path_loss_median=- early_seeds=0 pre4s_median=300.0 pre4s_unit=coded_sym reported=0" in txt
      and "arm=B-c2s valid=4 never=1 median_s=8.0 min_s=7.5 max_s=8.5 return_median_s=8.1 return_max_s=8.6 lost_close=0 lost_close_of_acceptor_deaths=0/0 path_loss_median=- early_seeds=1 pre4s_median=170.0 pre4s_unit=coded_sym b_over_bound=4 b_unread=1 b_over_pre4s=300,40,10,300 b_over_bound_s=2.52 reported=1" in txt, txt)
check("OWROW per valid row: logged return, its bound 2.52, the goodput recovery and its bound 2.77, dead_tx / dead_rx, class, burst= (count and indices), pre4s= with its unit",
      "OWROW stage=o1s arm=M-c2s s12 r2 return_s=1.1 return_bound_s=2.52 recovery_s=1.0 recovery_bound_s=2.77 dead_tx=1 dead_rx=1 deaths_c=1 deaths_s=1 route=client-swap class=lost-close burst=0 burst_idx=- pre4s=300 pre4s_unit=coded_sym verdict=PASS" in txt
      and "arm=B-c2s s11 r1 return_s=8.6" in txt and "burst=1 burst_idx=3 " in txt and "recovery_s=never" in txt and txt.count("OWROW") == 8, txt)


def reps(n, m_ret, b_ret, lost=0, stage="o1s", **kw):
    """n paired reps; M returns m_ret(rep), B returns b_ret(rep); the first `lost` M rows are lost-close."""
    out = []
    for i in range(1, n + 1):
        out.append(mk("M-c2s", i, 0.5, ret=m_ret(i), cls="lost-close" if i <= lost else "ok", stage=stage, **kw))
        out.append(mk("B-c2s", i, 8.0, ret=b_ret(i), stage=stage, **kw))
    return out


lab = lambda rs, stage="o1s": s.stage_label(stage, rs, "M")  # noqa: E731
base_rows = reps(12, lambda i: 1.0, lambda i: 0.5)
check("stage label: 12 pairs, every M return 1.0 s, cost +0.5 s: HOLDS", lab(base_rows) == ("HOLDS", []), lab(base_rows))
check("stage label: median M return 3 s (every row under the 4.5 s cap) REFUTES on the stage median bound 2.52 s", lab(reps(12, lambda i: 3.0, lambda i: 2.9))[0] == "REFUTED" and "median return 3.0" in lab(reps(12, lambda i: 3.0, lambda i: 2.9))[1][0], lab(reps(12, lambda i: 3.0, lambda i: 2.9)))
check("stage label: one 4 s row among 1.0 s rows does not refute (median 1.0)", lab(reps(12, lambda i: 4.0 if i == 1 else 1.0, lambda i: 0.5))[0] == "HOLDS", lab(reps(12, lambda i: 4.0 if i == 1 else 1.0, lambda i: 0.5)))
one = reps(12, lambda i: 1.0, lambda i: 0.5, lost=1)
check("stage label: one lost-close row (judged by the lines, its dead_close UNKNOWN in the real row) is allowed", lab(one)[0] == "HOLDS", lab(one))
two = reps(12, lambda i: 1.0, lambda i: 0.5, lost=2)
check("stage label: two lost-close rows do NOT refute the stage (no count cap: each is judged by the owner's lines and the stage median carries the bound)", lab(two)[0] == "HOLDS", lab(two))
many = reps(12, lambda i: 1.0, lambda i: 0.5, lost=6)
check("stage label: six lost-close rows of twelve (each within 4.5 s, median 1.0 s) still HOLD", lab(many)[0] == "HOLDS", lab(many))
lost_slow = [dict(r, verdict="REFUTED", fails=["return"]) if (r["arm"] == "M-c2s" and r["rep"] == "1") else r for r in reps(12, lambda i: 5.0 if i == 1 else 1.0, lambda i: 0.5, lost=1)]
check("stage label: a lost-close row over the 4.5 s cap is a refuted row like any other", lab(lost_slow)[0] == "REFUTED" and "return" in lab(lost_slow)[1][0], lab(lost_slow))
unr = reps(12, lambda i: 1.0, lambda i: 0.5)
for r in unr:
    if r["arm"] == "M-c2s" and r["rep"] == "1":
        r["ow"]["class"], r["verdict"], r["unknown"] = "unread", "UNKNOWN", ["deaths", "dead_close"]
        r["clauses"]["deaths"] = {"ok": None, "detail": ""}
        r["clauses"]["dead_close"] = {"ok": None, "detail": ""}
check("stage label: a client with no [RJ] line (unread, not lost-close) cannot be read: NOT SHOWN, never counted toward the lost-close cap", lab(unr)[0] == "NOT SHOWN" and "deaths" in lab(unr)[1][0], lab(unr))
dc = reps(12, lambda i: 1.0, lambda i: 0.5)
for r in dc:
    if r["arm"] == "M-c2s" and r["rep"] == "1":
        r["ow"]["class"], r["verdict"], r["unknown"] = "no-death", "UNKNOWN", ["dead_close"]
        r["clauses"]["dead_close"] = {"ok": None, "detail": ""}
check("stage label: dead_close UNKNOWN alone on one row (no-death) does not make the stage NOT SHOWN (the guard-blind count reads it)", lab(dc)[0] == "HOLDS", lab(dc))
cost_hi = reps(12, lambda i: 2.0, lambda i: 0.3)
check("stage label: light-load cost median(C - B) = 1.7 s over 12 pairs > 1.5 s REFUTES (every return inside the 2.52 s bound)", lab(cost_hi)[0] == "REFUTED" and "light-load cost" in lab(cost_hi)[1][0], lab(cost_hi))
cost_ok = reps(12, lambda i: 2.0, lambda i: 0.6)
check("stage label: cost median 1.4 s <= 1.5 s HOLDS", lab(cost_ok)[0] == "HOLDS", lab(cost_ok))
few = reps(12, lambda i: 1.0, lambda i: 0.5)
for r in few:
    if r["arm"] == "B-c2s" and int(r["rep"]) <= 7:
        r["ret"] = {"c": None, "s": None, "row": None}
check("stage label: only 5 pairs with both returns read: the cost clause is UNKNOWN, the stage reads NOT SHOWN", lab(few)[0] == "NOT SHOWN" and "light-load cost: 5 paired" in lab(few)[1][0], lab(few))
hi = reps(12, lambda i: 2.0, lambda i: 0.3, stage="o1h")
check("o1h: the same 1.7 s cost is reported, not bounded (OWCOST bound none, label HOLDS)", lab(hi, "o1h")[0] == "HOLDS", lab(hi, "o1h"))
bh = io.StringIO()
s.ow_lines("o1h", hi, lambda x: print(x, file=bh))
check("o1h OWCOST: bound_s=none reading=REPORTED", "OWCOST stage=o1h metric=return_s median_c_minus_b=1.7 pairs=12 bound_s=none min_pairs=6 reading=REPORTED" in bh.getvalue(), bh.getvalue())
bc = io.StringIO()
s.ow_lines("o1s", cost_hi, lambda x: print(x, file=bc))
check("o1s OWCOST: 12 pairs, median 1.7, reading REFUTED", "OWCOST stage=o1s metric=return_s median_c_minus_b=1.7 pairs=12 bound_s=1.5 min_pairs=6 reading=REFUTED" in bc.getvalue(), bc.getvalue())
bo = io.StringIO()
s.ow_lines("o1s", reps(12, lambda i: 1.0, lambda i: 3.0 if i <= 5 else 0.5, burst=(2, 9)), lambda x: print(x, file=bo))
check("B over bound: 5 B rows return after 2.52 s (3.0 s): b_over_bound=5; early_seeds counts the rows with a nonzero burst (12 per arm here)", "b_over_bound=5 b_unread=0" in bo.getvalue() and bo.getvalue().count("early_seeds=12") == 2, bo.getvalue())

# ── final_ow ──
def final_text(o1s="HOLDS", o1h="HOLDS"):
    sc = {"o1s": f"REJOINSTAGE stage=o1s arm=M {o1s}\nOWSUM stage=o1s arm=M-c2s valid=12\nOWPAIR stage=o1s metric=return_s reported=1 pairs=12\nOWCOST stage=o1s metric=return_s pairs=12\n",
          "o1h": (f"REJOINSTAGE stage=o1h arm=M {o1h} -- why\nOWPAIR stage=o1h metric=return_s reported=1 pairs=11\n" if o1h else "")}
    o = io.StringIO()
    s.final_ow([sc["o1s"], sc["o1h"]], o, "rejoin-7")
    return o.getvalue()


t = final_text()
check("final_ow: both stages HOLDS: REJOINFINAL HOLDS o1s=HOLDS o1h=HOLDS, the OWSUM / OWPAIR / OWCOST lines, MERGE-RULE rejoin-oneway=MERGE naming the other session", "REJOINFINAL HOLDS o1s=HOLDS o1h=HOLDS" in t and "OWSUM stage=o1s" in t and t.count("OWPAIR") == 2
      and "OWCOST stage=o1s" in t and "MERGE-RULE rejoin-oneway=MERGE" in t and "off-Bulk core session" in t, t)
check("final_ow: MERGE unless REFUTED: a REFUTED stage is NO-MERGE; an unread stage (NOT SHOWN), NOT SHOWN / UNKNOWN / GUARD-BLIND labels all MERGE and say so in the line (reported, not blocking)",
      "REJOINFINAL REFUTED o1s=HOLDS o1h=REFUTED" in final_text(o1h="REFUTED") and "rejoin-oneway=NO-MERGE" in final_text(o1h="REFUTED")
      and "REJOINFINAL NOT SHOWN o1s=HOLDS o1h=UNREAD" in final_text(o1h="") and "rejoin-oneway=MERGE" in final_text(o1h="") and "not blocking" in final_text(o1h="")
      and "rejoin-oneway=MERGE" in final_text(o1s="GUARD-BLIND") and "rejoin-oneway=MERGE" in final_text(o1s="NOT SHOWN") and "rejoin-oneway=NO-MERGE" in final_text(o1s="REFUTED", o1h=""), final_text(o1h=""))
print("FAILS", fails)
sys.exit(1 if fails else 0)
