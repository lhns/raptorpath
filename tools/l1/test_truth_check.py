#!/usr/bin/env python3
"""truth_check.py: the T-loss clause per row and leg, the loss-count floor, UNREAD-LOWCOUNT, the class rules of 5.2 / 5.3, and truth_owed.txt (shrink-only). Pins read the stored rows of
VM batch 1's sa (S2 at c8: 1.26-2.12 on leg 0 on 12 of 12 rows) and plan 69b (B at c8: 1.20-3.22 on leg 0; L: 101-104 lost per row)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import copy
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rows as rw  # noqa: E402
import truth_check as tc  # noqa: E402

FX = os.path.join(HERE, "fixtures", "offbulk")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


owed = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
sa = rw.load_rows(os.path.join(FX, "sa.rows"))
ha = rw.load_rows(os.path.join(FX, "hoff_a.rows"))
hl = rw.load_rows(os.path.join(FX, "hoff_l.rows"))

# ---- the stored readings -----------------------------------------------------------------------------------------------------------------------
s2 = tc.read_arm(rw.live(sa, "S2", "c8-100"))
leg0 = s2["legs"][0]["readings"]
check("S2 c8 leg 0 reads 1.26-2.12 on 12 of 12 rows (per row: every row lost >= 1 000)", len(leg0) == 12 and min(leg0) > 1.25 and max(leg0) < 2.13 and s2["legs"][0]["mode"] == "row", (min(leg0), max(leg0), s2["legs"][0]["mode"]))
b = tc.read_arm(rw.live(ha, "B", "c8-100"))
l0 = b["legs"][0]["readings"]
check("69b B at c8 reads 1.20-3.22 on leg 0 on 6 of 6 rows", len(l0) == 6 and abs(min(l0) - 1.20) < 0.01 and abs(max(l0) - 3.22) < 0.01, (min(l0), max(l0)))
check("S1 (copies) at c8 is in band on every row and leg", tc.read_arm(rw.live(sa, "S1", "c8-100"))["n_out"] == 0)
cl = tc.classify(rw.live(sa, "S1", "c8-100"), rw.live(sa, "S2", "c8-100"), "A/c8-100", owed)
check("CAND out of band where BASE is in band: ABS-FAIL, whatever the owed list says", cl["verdict"] == "ABS-FAIL" and cl["n_out_cand"] >= 12, cl["verdict"])
cl = tc.classify(rw.live(ha, "B", "c8-100"), rw.live(ha, "Z", "c8-100"), "A/c8-100", owed)
check("both arms out of band in a class on the owed list: held under its node", cl["verdict"] == "HELD-rate-defect-loss-feed-local-drops" and cl["node"] == "rate-defect-loss-feed-local-drops", cl["verdict"])
cl = tc.classify(rw.live(ha, "B", "c8-100"), rw.live(ha, "Z", "c8-100"), "A/c8-100", {})
check("both out of band in a class NOT on the list: held under a proposed node (a new defect finding)", cl["verdict"] == "HELD-NEW:A/c8-100", cl["verdict"])
cl = tc.classify(rw.live(ha, "B", "c8-100"), rw.live(sa, "S1", "c8-100"), "A/c8-100", owed)
check("BASE out, CAND in band: the cell is held as well (part of any gain is BASE's defect)", cl["verdict"].startswith("HELD-") and cl["n_out_base"] > 0 and cl["n_out_cand"] == 0, cl["verdict"])
cl = tc.classify(rw.live(ha, "B", "c8-100"), rw.live(sa, "S1", "c8-100"), "A/c8-100", owed, fixes=True)
check("the guard of the change that fixes the input scores the ratio on CAND: in band -> IN-BAND, not held", cl["verdict"] == "IN-BAND", cl["verdict"])
cl = tc.classify(rw.live(sa, "S1", "c8-100"), rw.live(sa, "S2", "c8-100"), "A/c8-100", owed, fixes=True)
check("... and out of band on CAND -> ABS-FAIL", cl["verdict"] == "ABS-FAIL")

# ---- the floor and the low-rate truth -----------------------------------------------------------------------------------------------------------
lrows = [r for r in hl if r["arm"] == "B"]
grows = [r for r in hl if r["arm"] == "G"]
check("L rows lost 101-104 packets each on the harness's [TRUTH] (every UDP packet incl. QUIC ACK-only ones), and 59-90 engine datagrams", all(100 <= r["truth_lost_p0"] <= 105 for r in hl) and all(50 <= r["tdata_lost_p0"] <= 95 for r in hl), (sorted({r["truth_lost_p0"] for r in hl}), sorted({r["tdata_lost_p0"] for r in hl})))
per = [tc.leg_reading(r, 0) for r in hl]
check("on the engine's datagram loss fed/truth reads 0.973-0.994 on 12 of 12 L rows (both arms): the over-read was the instrument", len(per) == 12 and all(x["mode"] == "data" for x in per) and 0.972 <= min(x["ratio"] for x in per) and max(x["ratio"] for x in per) <= 0.995, (min(x["ratio"] for x in per), max(x["ratio"] for x in per)))
check("the old total-packet ratio stays beside it (reported, never scored): 1.10-1.48 on the same 12 rows", len(hl) == 12 and 1.09 <= min(x["ratio_all"] for x in per) and max(x["ratio_all"] for x in per) <= 1.49, (min(x["ratio_all"] for x in per), max(x["ratio_all"] for x in per)))
check("the old basis is the fallback for a row with no [IOWN] counts: mode `all`, its ratio the packet ratio", tc.leg_reading({k: v for k, v in hl[0].items() if not k.startswith("tdata")}, 0)["mode"] == "all" and abs(tc.leg_reading({k: v for k, v in hl[0].items() if not k.startswith("tdata")}, 0)["ratio"] - per[0]["ratio_all"]) < 1e-12)
rd = tc.read_arm(lrows)
check("6 stored L rows pool to about 460 lost datagrams: UNREAD-LOWCOUNT (a count, not a defect)", rd["legs"][0]["status"] == "UNREAD-LOWCOUNT" and rd["unread"] and not rd["legs"][0]["readings"] and 440 <= rd["legs"][0]["lost"] <= 480, rd["legs"][0])
cl = tc.classify(lrows, grows, "L/c2-100", owed)
check("a cell with an UNREAD-LOWCOUNT arm reads UNREAD-LOWCOUNT (treated as held, 5.3)", cl["verdict"] == "UNREAD-LOWCOUNT", cl["verdict"])
dbl = lambda rows: rows + [dict(r, rep=r["rep"] + 10) for r in rows]      # noqa: E731      # 12 rows per arm, as the form runs L
rd12 = tc.read_arm(dbl(lrows))
check("at 12 rows an arm pools about 920 lost datagrams, still under the 1 000 floor: UNREAD-LOWCOUNT; 14 rows clear it and read in band (the floor needs 13+ rows an arm at about 76 a row)",
      rd12["legs"][0]["status"] == "UNREAD-LOWCOUNT" and 900 <= rd12["legs"][0]["lost"] < 1000
      and tc.read_arm(dbl(lrows) + lrows[:2])["legs"][0]["mode"] == "pooled" and tc.read_arm(dbl(lrows) + lrows[:2])["n_out"] == 0 and 0.97 <= tc.read_arm(dbl(lrows) + lrows[:2])["legs"][0]["readings"][0] <= 1.0, rd12["legs"][0])
cl = tc.classify(dbl(lrows) + lrows[:2], dbl(grows) + grows[:2], "L/c2-100", owed)
check("L is no longer held for loss-feed reasons: with the count met both arms read in band", cl["verdict"] == "IN-BAND" and "L/c2-100" not in owed, cl["verdict"])
# a mixed leg: rows over the floor read per row, the small ones pool
mix = copy.deepcopy(rw.live(sa, "S1", "c2-100")[:3]) + dbl(lrows)
for r in mix[:3]:
    r["truth_lost_p0"] = 5000
for r in mix[3:]:
    r["plc_p0"], r["truth_loss_p0"], r["truth_lost_p0"], r["truth_egress_p0"] = 0.05, 0.05, 150, 3000
    r.pop("tdata_sent_p0", None)
    r.pop("tdata_lost_p0", None)      # the packet basis (no [IOWN] counts) for this synthetic leg
rd = tc.read_arm(mix)
check("a leg with big and small rows reads the big ones per row and the small ones pooled (mode row+pooled)", rd["legs"][0]["mode"] == "row+pooled" and len(rd["legs"][0]["readings"]) == 4, rd["legs"][0])
# band edges
edge = [dict(sa[0], plc_p0=0.0110, truth_loss_p0=0.01, truth_lost_p0=5000), dict(sa[0], plc_p0=0.0090, truth_loss_p0=0.01, truth_lost_p0=5000), dict(sa[0], plc_p0=0.01101, truth_loss_p0=0.01, truth_lost_p0=5000)]
check("the band is [0.90, 1.10] inclusive", tc.read_arm(edge)["legs"][0]["n_out"] == 1)
check("T-loss not worse: max over legs of |ln(fed/truth)|, infinity for a leg that fed 0", abs(rw.t_loss_not_worse({"plc_p0": 0.011, "truth_loss_p0": 0.01, "plc_p1": 0.02, "truth_loss_p1": 0.01}) - 0.6931) < 1e-3
      and rw.t_loss_not_worse({"plc_p0": 0.0, "truth_loss_p0": 0.01}) == float("inf") and rw.t_loss_not_worse({"x": 1}) is None)

# ---- truth_owed.txt: the format and the shrink-only pin ------------------------------------------------------------------------------------------
MAXIMUM = {"A/c8-100": "rate-defect-loss-feed-local-drops", "L/c2-100": "rate-defect-loss-feed-low-rate"}      # the list of 2026-12-02 (L left it the same day: instrument, not feed); it can lose lines, never gain one
check("truth_owed.txt parses, every entry carries a node and a date, and A/c8-100 is still held while L is not", all(v["node"] and v["date"] for v in owed.values()) and set(owed) == {"A/c8-100"})
check("shrink-only: every owed class and node is in the 2026-12-02 maximum", all(k in MAXIMUM and v["node"] == MAXIMUM[k] for k, v in owed.items()), owed)
for bad, why in (("OWED A/c8-100 | node=x\n", "no date"), ("OWED A/c8-100 | node=x date=2026-12-02 | r\nOWED A/c8-100 | node=y date=2026-12-02 | r\n", "duplicate"), ("junk\n", "not an OWED line")):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "o.txt")
        open(p, "w").write(bad)
        try:
            tc.load_owed(p)
            check("a malformed owed list is refused: " + why, False)
        except ValueError:
            check("a malformed owed list is refused: " + why, True)

# ---- the wire-overhead unit on the stored paced rows ---------------------------------------------------------------------------------------------
hp = rw.load_rows(os.path.join(FX, "hoff_p.rows"))
check("wire overhead (egress datagrams per source datagram) is >= 1 on every stored P and L row", all(rw.wire_overhead(r) >= 1 for r in hp + hl), [round(rw.wire_overhead(r), 3) for r in hp + hl])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
