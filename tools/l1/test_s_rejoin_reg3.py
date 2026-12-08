#!/usr/bin/env python3
"""Registration 3's BLOCKING replay (docs/derivations/rejoin-vm-guard-registration-3.md, section 6): the rejoin-4 scorer on real O1v rows, scrubbed to the lines the scorer reads (fixtures/rejoin/*_o1v_*).

- session rj3 (registration 2), seat M = a151e9a8, its six O1v rows: each PASSES the owner's per-run lines and the stage HOLDS on the median return from the logged recovery stamp (s534's 3.20 s single included);
- session B (registration 1), the candidate 17c10fbe, its four O1v rows where an attempt started after the restore was lost (displacement: s191, s875, s665, s710): each REFUTED on `lost`;
  its two other rows (s390 clean, s399 revival) pass `lost`.
The fixtures ran under other draws, so each row's onset and duration are read from its own [BLACKOUT] start stamp. Session B's rows are scored on arm M (its candidate seat, the rejoin build)."""
import hermetic  # noqa: F401
import gzip
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402

FXD = os.path.join(HERE, "fixtures", "rejoin")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        fails += 1


def fx(n):
    p = os.path.join(FXD, n)
    return gzip.open(p, "rt", encoding="utf-8").read() if n.endswith(".gz") else open(p, encoding="utf-8").read()


RJ3 = {"859": (1, 0.753), "534": (2, 3.203), "662": (3, 0.827), "744": (4, 1.705), "790": (5, 1.591), "694": (6, 1.292)}      # rep, the logged client recovery after the restore (rvrj3/NOTES.txt 3)
SB = {"191": (1, 2.928), "875": (2, 2.943), "665": (3, 2.948), "390": (4, 1.017), "399": (5, 0.077), "710": (6, 2.930)}
SB_LOST = ("191", "875", "665", "710")


def row(tag, arm_fx, seed, rep, arm="M"):
    n = f"{tag}_o1v_{arm_fx}_s{seed}_r{rep}"
    blk = fx(n + "-blk.txt")
    m = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk)
    jit = pr.jitter
    pr.jitter = lambda stage, a, r: (float(m.group(1)), float(m.group(2)))
    try:
        return s.analyse("o1v", arm, seed, str(rep), 0, fx(n + "-drv.out"), fx(n + "-c.log.gz"), fx(n + "-s.log.gz"), blk)[0]
    finally:
        pr.jitter = jit


# ── 0. the scrubbed fixtures score as the session did under registration 2 (rejoin-3): s534 REFUTED on `return`, the other five PASS ──
for sd, (rp, _) in RJ3.items():
    r = row("rj3", "M", sd, rp)
    want = ["return"] if sd == "534" else []
    check(f"rejoin-3 scorer on the scrubbed rj3 M s{sd}: {r['verdict']} fails={r['fails']} as session rj3 read it", r["status"] == "VALID" and r["fails"] == want, (r["status"], r["void_why"], r["fails"]))

# ── 1. rejoin-4 ──
pr.activate("rejoin-4")
check("rejoin-4 is active: seats B M, O1v arms M B, M scored, n 12 M + 6 B, minimum 10, owner lines on", pr.SEAT_ORDER == ("B", "M") and pr.STAGE_ARMS["o1v"] == ("M", "B") and pr.SCORED_ARMS["o1v"] == ("M",)
      and len(pr.table("o1v")) == 18 and sum(1 for x in pr.table("o1v") if x[2] == "M") == 12 and pr.MIN_VALID_O1V == 10 and pr.OWNER_LINES and pr.seams() == [], pr.seams())
check("rejoin-4 budget: worst 3758 s (260 + 12 x 134 + 6 x 215 + 600), rehearsal 3969 s; both hard offsets 5400 s = the rule (worst + 1200, rounded up to 600); O1v reachable",
      pr.worst_s("rejoin-4") == 3758 and pr.rehearsal_s("rejoin-4") == 3969 and pr.HARD_OFFSET_S["rejoin-4"] == pr.offset_rule_s(3758) == 5400 and pr.HARD_OFFSET_S["rejoin-4-rehearsal"] == pr.offset_rule_s(3969) == 5400
      and pr.reachable("rejoin-4") == [("o1v", 5140, 3498)] and pr.budget("rejoin-4") == 3758, (pr.worst_s("rejoin-4"), pr.rehearsal_s("rejoin-4"), pr.reachable("rejoin-4")))
check("rejoin-4 draw: registered sha 18936cce, the netem pattern after the restore printed per group (g11 seed 197: skb 7)", pr.draw_sha("o1v").startswith("18936cce") and "g11 seed=197 " in pr.draw_text("o1v") and "netem_after_restore[60]=7" + chr(10) in pr.draw_text("o1v"), pr.draw_text("o1v")[-200:])
try:
    pr.activate("rejoin-3")
    pr.budget("rejoin-4")
    check("pricing rejoin-4 under the rejoin-3 design refuses", False)
except KeyError:
    check("pricing rejoin-4 under the rejoin-3 design refuses (set RJ_SESSION)", True)
pr.activate("rejoin-4")
rj3 = {sd: row("rj3", "M", sd, rp) for sd, (rp, _) in RJ3.items()}
sb = {sd: row("sB", "S", sd, rp) for sd, (rp, _) in SB.items()}
for sd, r in rj3.items():
    want = RJ3[sd][1]
    check(f"rj3 M s{sd}: VALID PASS under the owner's lines (complete, deaths <= 1, lost), return {r.get('ret', {}).get('row')} s from the logged recovery (NOTES {want})",
          r["status"] == "VALID" and r["verdict"] == "PASS" and r["fails"] == [] and set(r["clauses"]) == set(s.OWNER_HARD) and abs(r["ret"]["row"] - want) < 0.01,
          (r["status"], r["void_why"], r["fails"], r["clauses"], r.get("ret")))
check("rj3 M s534: registration 2's per-row np_act return (`return_np`) still FAILS, but only as a reported reading; the hard `return` (logged 3.203 s <= the 4.5 s cap) holds", rj3["534"]["reported"]["return_np"]["ok"] is False and "return" not in rj3["534"]["fails"] and rj3["534"]["clauses"]["return"]["ok"] is True)
check("rj3 M s534: one attempt after the restore (attempt 8, the one that swapped; attempt 7 pending at the restore and released at +0.244 s is not counted)",
      rj3["534"]["rep_vals"]["attempts"]["started_by_restore"] == 7 and rj3["534"]["rep_vals"]["attempts"]["after_restore"] == 1, rj3["534"]["rep_vals"]["attempts"])
for sd, r in sb.items():
    lost = sd in SB_LOST
    check(f"session B s{sd}: {'REFUTED on `lost` alone (an attempt started after the restore was lost: two after it)' if lost else '`lost` does not fail (at most one attempt after the restore; UNKNOWN only because this build prints no `displaced`)'}; return {r.get('ret', {}).get('row')} s (NOTES {SB[sd][1]})",
          r["status"] == "VALID" and abs(r["ret"]["row"] - SB[sd][1]) < 0.01 and (r["verdict"] == "REFUTED" and r["fails"] == ["lost"] and r["rep_vals"]["attempts"]["after_restore"] == 2 if lost else (r["clauses"]["lost"]["ok"] is None and r["rep_vals"]["attempts"]["after_restore"] <= 1 and "displaced unread" in r["clauses"]["lost"]["detail"])),
          (r["status"], r["void_why"], r["verdict"], r["fails"], r["rep_vals"].get("attempts"), r.get("ret")))
check("session B's build prints no `displaced`: read as unread (None), never 0", all(r["rep_vals"]["attempts"]["displaced_after"] == {"c": None, "s": None} for r in sb.values()))
check("rj3's build prints `displaced`: 0 after the restore at both ends on every row", all(r["rep_vals"]["attempts"]["displaced_after"] == {"c": 0, "s": 0} for r in rj3.values()))


def score_rows(rows, min_valid):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as fh:
        for r in rows:
            fh.write("RJROW " + json.dumps(r, sort_keys=True) + "\n")
        fh.write("LD-BATTERY-DONE\n")
    old = pr.MIN_VALID_O1V
    pr.MIN_VALID_O1V = min_valid
    buf = io.StringIO()
    try:
        s.score("rjO1v", fh.name, buf)
    finally:
        pr.MIN_VALID_O1V = old
        os.unlink(fh.name)
    return buf.getvalue()


t = score_rows(list(rj3.values()), 5)
check("stage: rj3's six M rows HOLD (median 1.442 s <= 2.52 s; the 3.203 s single is reported over the bound)", "REJOINSTAGE stage=o1v arm=M HOLDS" in t and "median=1.442" in t and "over=M s534 r2 3.203" in t,
      [x for x in t.splitlines() if x.startswith(("REJOINSTAGE", "RETURN-MEDIAN"))])
t10 = score_rows(list(rj3.values()), 10)
check("... and at the registered minimum (10 valid M rows) six rows read NOT SHOWN, never HOLDS", "REJOINSTAGE stage=o1v arm=M NOT SHOWN" in t10, [x for x in t10.splitlines() if x.startswith("REJOINSTAGE")])
t = score_rows(list(sb.values()), 5)
check("stage: session B's six rows REFUTED, naming the four lost rows", "REJOINSTAGE stage=o1v arm=M REFUTED" in t and all(f"s{x} " in t.split("REJOINSTAGE stage=o1v arm=M REFUTED")[1] for x in SB_LOST),
      [x for x in t.splitlines() if x.startswith("REJOINSTAGE")])
t = score_rows([dict(r, gate_w=dict(r["gate_w"], fs_over=5)) if i == 0 else r for i, r in enumerate(rj3.values())], 5)
check("the fs_over stop (registration 2, 6.6) still withholds HOLDS", "REJOINSTAGE stage=o1v arm=M NOT SHOWN -- STOP: fs_over > 0" in t, [x for x in t.splitlines() if x.startswith("REJOINSTAGE")])
t = score_rows([sb[x] for x in ("390", "399")] + [rj3[x] for x in ("859", "662", "744")], 3)      # minimum 3: the GUARD-BLIND count (2 UNKNOWN of 5) does not fire, as with 2 of 12 at the registered minimum 10
check("HARD per run: a valid M row whose `lost` cannot be read (session B's build: no `displaced`) withholds HOLDS (NOT SHOWN), whatever the median", "REJOINSTAGE stage=o1v arm=M NOT SHOWN -- a hard line or the return could not be read on M s390" in t, [x for x in t.splitlines() if x.startswith("REJOINSTAGE")])
n_ = "rj3_o1v_M_s859_r1"
_b = fx(n_ + "-blk.txt")
_m = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", _b)
_jit = pr.jitter
pr.jitter = lambda stage, a, r: (float(_m.group(1)), float(_m.group(2)))
_nos = chr(10).join(x for x in fx(n_ + "-s.log.gz").splitlines() if not x.startswith("[RJ]"))
_rs, _ = s.analyse("o1v", "M", "859", "1", 0, fx(n_ + "-drv.out"), fx(n_ + "-c.log.gz"), _nos, _b)
pr.jitter = _jit
check("an M row whose server printed no [RJ] line reads `deaths` UNKNOWN (never a silent pass) or is void for the missing death witness", _rs["status"] != "VALID" or _rs["clauses"]["deaths"]["ok"] is None, (_rs["status"], _rs["void_why"], _rs.get("clauses")))
n_ = "rj3_o1v_M_s534_r2"
_b = fx(n_ + "-blk.txt")
_m = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", _b)
_jit = pr.jitter
pr.jitter = lambda stage, a, r: (float(_m.group(1)), float(_m.group(2)))
_cap = s.RETURN_CAP_S
s.RETURN_CAP_S = 3.0
_r3, _ = s.analyse("o1v", "M", "534", "2", 0, fx(n_ + "-drv.out"), fx(n_ + "-c.log.gz"), fx(n_ + "-s.log.gz"), _b)
s.RETURN_CAP_S = _cap
pr.jitter = _jit
check("the per-row cap: s534 (3.203 s) holds at the registered 4.5 s and REFUTES `return` with the cap at 3.0 s", s.RETURN_CAP_S == 4.5 and _r3["verdict"] == "REFUTED" and _r3["fails"] == ["return"], (_r3["fails"], _r3["clauses"].get("return")))
slow = [dict(r, ret=dict(r["ret"], row=3.0)) for r in rj3.values()]
t = score_rows(slow, 5)
check("... and the same rows with every return at 3.0 s REFUTE on the median", "REJOINSTAGE stage=o1v arm=M REFUTED -- median return 3.0 s" in t, [x for x in t.splitlines() if x.startswith("REJOINSTAGE")])
unread = [dict(r, ret=dict(r["ret"], row=None)) if i < 4 else r for i, r in enumerate(rj3.values())]
t = score_rows(unread, 5)
check("a row without a recovery stamp counts as infinitely late (four of six unread: the median is inf, REFUTED)", "REJOINSTAGE stage=o1v arm=M REFUTED" in t, [x for x in t.splitlines() if x.startswith(("REJOINSTAGE", "RETURN-MEDIAN"))])
try:
    score_rows([dict(rj3["859"], session="rejoin-3")], 1)
    check("a rejoin-3 row in a rejoin-4 ledger raises (main prints ABORT-SCORE)", False)
except ValueError as e:
    check("a rejoin-3 row in a rejoin-4 ledger raises (main prints ABORT-SCORE)", "rejoin-3" in str(e))
check("burst per row: rj3 s534's seed meets drops 8, 14-17 within the first 20 skbs after the restore; s859 none", rj3["534"]["burst"] == [8, 14, 15, 16, 17] and rj3["859"]["burst"] == [])
check("handshake time per row: s534 2.959 s (attempt 8 started +0.244 s, recovered +3.203 s)", abs(rj3["534"]["hs"] - 2.959) < 0.01, rj3["534"]["hs"])
buf = io.StringIO()
fs_ = [tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") for _ in range(2)]
fs_[0].write("REJOINSTAGE stage=o1v arm=M HOLDS\nRJFIX-M stage=o1v witness=LIVE\n"); fs_[0].close()
s.final([fs_[0].name], buf, "rejoin-4")
check("final (rejoin-4): O1v HOLDS -> REJOINFINAL HOLDS, the carried L1-L4, MERGE-RULE rejoin=MERGE", "REJOINFINAL HOLDS o1v=HOLDS" in buf.getvalue() and buf.getvalue().count("PROMOTION L") == 4 and "MERGE-RULE rejoin=MERGE" in buf.getvalue(), buf.getvalue())
fs_[1].write("REJOINSTAGE stage=o1v arm=M REFUTED -- x\n"); fs_[1].close()
buf = io.StringIO()
s.final([fs_[1].name], buf, "rejoin-4")
check("final (rejoin-4): O1v REFUTED -> MERGE-RULE rejoin=NO-MERGE", "MERGE-RULE rejoin=NO-MERGE" in buf.getvalue(), buf.getvalue())
buf = io.StringIO()
s.final([], buf, "rejoin-4")
check("final (rejoin-4): no stage file -> UNREAD, MERGE-RULE rejoin=ASK", "REJOINFINAL NOT SHOWN o1v=UNREAD" in buf.getvalue() and "MERGE-RULE rejoin=ASK" in buf.getvalue(), buf.getvalue())
for f in fs_:
    os.unlink(f.name)
pr.activate("rejoin-3")
check("activate(rejoin-3) restores registration 2's design (O1v S M B, draw sha a1906380)", pr.STAGE_ARMS["o1v"] == ("S", "M", "B") and pr.draw_sha("o1v").startswith("a1906380") and not pr.OWNER_LINES)
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
