#!/usr/bin/env python3
"""Batch 1's harness (docs/derivations/batch1-vm-guard-registration.md section 11): per-member row statistics, the cumulative bind gauges (rwz=, swp=) and their cell class, the sweep-horizon finding,
the IFD-ID reader, T-count as infl / sout on every arm, the gate and ack-merge row witnesses, stage E as R2 (twin seats BASET, CANDT), the configurable arm list, the registered session split and budget,
seat strings, the two parser bugs, and a stub case for each. Logs are built here in the shape the real build prints (net/diag.rs on lossfeed-build): `ifd=<n - E>` signed, `rwz=<binds>/<calls>/m<mass>`,
`swp=<floor binds>/<sweeps>/m<mass>` inside each `p<i>:` block."""
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import offbulk_b1 as b1  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


BASE, MID, CAND = "a" * 40, "d" * 40, "b" * 40


def path_blk(i, infl, sout=2000, scw=900, ifd=None, rwz=(0, 0, 0), swp=(0, 0, 0)):
    ifd = infl if ifd is None else ifd
    return (f" p{i}:infl={infl}/sinfl=0/bdp356(cap0) sout={sout} khr=1.00/kraw=- btlbw=1 est=Y pl=0.0000 cmp=- rtt=15/wrtt=15/rtp2ms rtp_us=1 | ANCHOR sent=1 plu=0.0 plc=0.0100 wpl_us=- scw={scw} plx=0e0"
            f" ifd={ifd} rwz={rwz[0]}/{rwz[1]}/m{rwz[2]} swp={swp[0]}/{swp[1]}/m{swp[2]}")


def P(i, infl, **kw):
    return (i, infl, kw)


def tick(t, paths, retx=0, top=None, cum="100/10/90"):
    top = sum(p[1] for p in paths) if top is None else top
    return (f"[DIAG] t={t:.1f}s win=838/838 paused=0% good=1.0Mbit src=250sym/s cod=20sym/s cum={cum} cwnd=647 infl={top} np={len(paths)} np_act={len(paths)} rtt=15.8ms bdp100=165sym sweeps=0 retx={retx} gapdrop=0 nbud=0"
            + "".join(path_blk(p[0], p[1], **p[2]) for p in paths))


# ---- 2. per-member row statistics ----------------------------------------------------------------------------------------------------------------
lg = [tick(1.0, [P(0, 5000)]), tick(4.9, [P(0, 4000)])] + [tick(5.0 + k, [P(0, v)]) for k, v in enumerate([10, 30, 20, 100, 40])] + ["[DIAG] t=6.0s cwnd=1 infl=99999 np=1 cum=1/0/1 retx=0"]
check("infl row statistic: the post-boot (t >= 5 s) median and max over the data-sender ticks; boot ticks and the reply sender's cum=1/0/1 line are out",
      b1.row_stat(lg, "infl=", "median") == 30 and b1.row_stat(lg, "infl=", "max") == 100 and b1.row_stat(lg, "infl=", "last") == 40)
check("the row statistic reads infl= only and None on an empty log", b1.row_stat([], "infl=", "median") is None)
try:
    b1.row_stat(lg, "plc=", "median")
    check("row_stat refuses other tokens (they keep the last-tick readers)", False)
except ValueError:
    check("row_stat refuses other tokens (they keep the last-tick readers)", True)
cw = b1.charge_witness([tick(6.0, [P(0, 10)], retx=0), tick(7.0, [P(0, 10)], retx=40)])
check("member 1's ran witness: retx fired (last tick > 0) reads 1; the margin half has no token: UNREAD (None), never inferred from cod", cw["ran"] == 1 and cw["retx"] == 40 and cw["margin"] is None)
check("... retx 0 reads 0 even with infl 5000 (max infl > 0 is NOT the witness); a log with no retx token reads None",
      b1.charge_witness([tick(6.0, [P(0, 5000)], retx=0)])["ran"] == 0 and b1.charge_witness(["[DIAG] t=6.0s p0:infl=5/x"])["ran"] is None)

# ---- 3. cumulative bind gauges ---------------------------------------------------------------------------------------------------------------------
# 900 binds before boot and none after: a per-tick "value > 0" read says PIN on every tick; delta binds / delta calls reads 0
pre = [tick(1.0 + 0.5 * k, [P(0, 100, rwz=(900, 1000, 40))]) for k in range(4)] + [tick(5.0 + k, [P(0, 100, rwz=(900, 1000 + 20 * k, 40))]) for k in range(6)]
bx = b1.cum_bind(pre, "rwz")
check("rwz: delta binds / delta calls over the post-boot ticks (the first post-boot tick is the baseline): 0 / 100, moving, though the cumulative counter is > 0 on every tick",
      bx["paths"][0]["binds"] == 0 and bx["paths"][0]["calls"] == 100 and bx["frac"] == 0.0 and b1.row_bind_class(bx) == "moving")
hot = [tick(5.0 + k, [P(0, 100, swp=(10 * k, 20 * k, 3 * k))]) for k in range(8)]
bh = b1.cum_bind(hot, "swp")
check("swp: 70 floor binds over 140 sweeps = 0.5, PIN; mass delta 21 (field 3, the `m` prefix)", bh["frac"] == 0.5 and bh["mass"] == 21 and b1.row_bind_class(bh) == "PIN")
two = [tick(5.0 + k, [P(0, 100, rwz=(10 * k, 10 * k, 0)), P(1, 100, rwz=(0, 10 * k, 0))]) for k in range(6)]
b2 = b1.cum_bind(two, "rwz")
check("per path: path 0 binds on every call (1.0), path 1 on none (0.0); the row's combined fraction is 0.5, its class MIXED (one PIN path, one moving)",
      b2["paths"][0]["frac"] == 1.0 and b2["paths"][1]["frac"] == 0.0 and b2["frac"] == 0.5 and b1.row_bind_class(b2) == "MIXED")
few = b1.cum_bind([tick(5.0 + k, [P(0, 100, rwz=(k, k, 0))]) for k in range(4)], "rwz")
check("a path called fewer than MIN_CALLS times in the window reads no fraction (the row is UNREAD), never 0 / 0", few["paths"][0]["frac"] is None and b1.row_bind_class(few) == "UNREAD")
check("a log that never prints the token reads None", b1.cum_bind([tick(5.0, [P(0, 1)]).split(" rwz=")[0]], "rwz") is None)
check("cell class (the combination rule): PIN when every S row is PIN, moving when every row is, MIXED when rows differ, BIND-UNREAD when any row is unread or absent",
      b1.cell_bind_class([bh, bh]) == "PIN" and b1.cell_bind_class([bx, bx]) == "moving" and b1.cell_bind_class([bh, bx]) == "MIXED"
      and b1.cell_bind_class([bh, few]) == "BIND-UNREAD" and b1.cell_bind_class([bh, None]) == "BIND-UNREAD" and b1.cell_bind_class([]) == "BIND-UNREAD")


def mk(frac, mass, calls=100):
    return {"paths": {0: {"binds": int(frac * calls), "calls": calls, "mass": mass, "frac": frac}}, "binds": int(frac * calls), "calls": calls, "mass": mass, "frac": frac}


z, zm, r0, r40 = mk(0.9, 0), mk(0.9, 30), mk(0.0, 0), mk(0.05, 40)
f = b1.swp_finding([z, z], [r0, r0])
check("the floor binding with ~zero swept mass is the FINDING (a constant horizon) but does NOT pin member 1 (two zero masses never PIN)", f["finding"] == "SWEEP-HORIZON-FLOOR-PINNED" and not f["pins_member1"] and f["class"] == "PIN", f)
f = b1.swp_finding([zm, zm], [r0, r0])
check("... swept 60, released 0: `pinned and acting`, the cell PINs for member 1", f["finding"] == "SWEEP-HORIZON-FLOOR-PINNED-ACTING" and f["pins_member1"], f)
check("... swept 60 >= 0.5 x released 80: PIN", b1.swp_finding([zm, zm], [r40, r40])["pins_member1"])
f = b1.swp_finding([zm, zm], [mk(0.05, 200), mk(0.05, 200)])
check("... swept 60 < 0.5 x released 400: the finding stands, the cell does NOT read PIN for member 1", f["finding"] and not f["pins_member1"], f)
f = b1.swp_finding([r0, r0], [r0, r0])
check("a moving floor is no finding", f["finding"] is None and f["class"] == "moving")
cc = b1.copa_cap([tick(0.5, [P(0, 1, scw=10000)])] + [tick(1.0 + k, [P(0, 1, scw=10000 if k % 2 else 500), P(1, 1, scw=10000)]) for k in range(6)])
check("Copa cap: the share of t >= 1 s path-ticks with scw at 10 000 (boot tick out), per path", abs(cc["frac"] - 9 / 12) < 1e-9 and cc["paths"][1] == 1.0)


# ---- 4. IFD-ID -------------------------------------------------------------------------------------------------------------------------------------
def bal(i, infl=2000, rm=0, sm=0):
    """a balanced path block: infl - ifd = m_rwz - m_swp"""
    return P(i, infl, ifd=infl - (rm - sm), rwz=(0, 0, rm), swp=(0, 0, sm))


ok_log = [tick(5.0 + k, [bal(0, 2000 + k, rm=7, sm=3), bal(1, 90, rm=0, sm=11)]) for k in range(20)]
r = b1.ifd_id(ok_log)
check("IFD-ID exact on a balanced log (both mass terms non-zero, both paths): 40 scored path-ticks, no violation", r["scored"] == 40 and r["violations"] == 0 and not r["unread"], r)
bad_log = list(ok_log)
bad_log[7] = tick(12.0, [P(0, 2007, ifd=2007 - 4 + 1, rwz=(0, 0, 7), swp=(0, 0, 3)), bal(1, 90, rm=0, sm=11)])
r = b1.ifd_id(bad_log)
check("ONE tick off by one is a violation, reported with its tick, path and both sides", r["violations"] == 1 and r["first"] == (12.0, 0, 3, 4), r)
rs = ok_log[:8] + ["2026-12-04T10:00:00Z  INFO raptorpath::scheduler: path recovered — marking active path_id=1"] + ok_log[8:]
rs = rs[:9] + [x.replace("p1:infl=90/", "p1:infl=0/") for x in rs[9:]]      # path 1's count was reset to 0 at the recovery, so its identity no longer holds
r = b1.ifd_id(rs)
check("ticks after a path recovery on that path are excluded to the row's end (the reset writes the count to 0); the other path is still scored; no violation", r["violations"] == 0 and r["excluded"] == 12 and r["scored"] == 28, r)
r = b1.ifd_id(ok_log[:8] + ["\x1b[32m INFO\x1b[0m raptorpath::scheduler: path timed out — marking inactive path_id=0"] + ok_log[8:])
check("ANSI-coloured tracing output and `path timed out` are read the same way", r["excluded"] == 12, r)
r = b1.ifd_id(ok_log[:4] + ["path recovered — marking active path_id=0", "path recovered — marking active path_id=1"] + ok_log[4:])
check("UNREAD floor: resets that leave fewer than %d scored path-ticks (or under %.0f %% of the post-boot ones) read UNREAD, never a pass" % (b1.IFD_MIN_TICKS, 100 * b1.IFD_MIN_SHARE), r["unread"] and r["scored"] < b1.IFD_MIN_TICKS, r)
check("a build that prints no ifd= / rwz= / swp= reads UNREAD, not a pass", b1.ifd_id(["[DIAG] t=6.0s cwnd=1 infl=5 np=1 p0:infl=5/sinfl=0 sout=9"] * 20)["unread"])

# ---- 5. T-count ------------------------------------------------------------------------------------------------------------------------------------
tl = [tick(6.0 + k, [P(0, 150, sout=1000)]) for k in range(6)]
r = b1.tcount(tl)
check("T-count: infl / sout on flat pairs, count > 100 at BOTH ticks: 0.15 over 5 pairs", abs(r["ratio"] - 0.15) < 1e-9 and r["pairs"] == 5, r)
check("... a count at or under 100 (B at P) is UNREAD, a moving sout (|d sout| > 20) is not flat, and one tick at 100 breaks the pair",
      b1.tcount([tick(6.0 + k, [P(0, 35, sout=1000)]) for k in range(6)])["ratio"] is None and b1.tcount([tick(6.0 + k, [P(0, 150, sout=1000 + 50 * k)]) for k in range(6)])["ratio"] is None
      and b1.tcount([tick(6.0, [P(0, 150, sout=1000)]), tick(7.0, [P(0, 100, sout=1000)])])["ratio"] is None)
import tcount  # noqa: E402
check("tcount.py is the same reader on every arm: no source key, no ifd branch, one flat-pair constant", tcount.read_tcount(tl) == r and tcount.MIN_COUNT == b1.FLAT_COUNT == 100)

# ---- registration: members, arms, sessions, seat strings, witnesses ------------------------------------------------------------------------------------
MEMBERS = ("Batch members: inflight-fix: token infl= stat median ran-via charge-paths ran > 0 direction up fixes T-count fixes IFD-ID readouts A/c2-100 coded_share=down inorder_delay=none"
           " | lossfeed: token plc= ran present direction down readouts A/c8-100 coded_share=down inorder_delay=none also ld<i>= field 1 ran > 0 cells A/c8-100")


def reg_text(extra="", members=MEMBERS, mid=True, ext="L, E, C", bounds="release-floor=rwz@inflight-fix, sweep-horizon-floor=swp@inflight-fix"):
    return ("## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)\n- Variant: law; change: batch-1; fixes: n; ledger rows: E15, E06; default-off arm: no\n"
            f"- BASE: main {BASE} (merge base); {('STACK-1: ' + MID + '; ') if mid else ''}CAND: {CAND}; engine tree: {'c' * 64}\n" + (f"- {members}\n" if members else "")
            + f"- Bounds in the closure: {bounds}\n- Stages: core A, R, P, M; extensions {ext}; C cells c2-100, c8-100\n- Trade clauses: none\n- Absolute clauses: held cells L; fixes an owed input? no\n- null: exact\n" + extra)


S3 = ("- Stage E: R2 (6 plain + 6 twin rows per arm with a twin: BASET, CANDT)\n- Row witnesses: gate, ack-merge\n"
      "- Sessions: 1 = G, GZ, E (replacements 3, hard 3.5); 2 = A, R, P, M (replacements 4); 3 = C, L (replacements 4)\n"
      "- Seat strings: BASE forbid ifd=,rwz=,swp= | MID need ifd=,rwz=,swp= forbid ldm | CAND need ifd=,rwz=,swp=,ldm\n")
reg3 = po.parse_registration(reg_text(S3))
m1, m2 = reg3["members"]
check("member 1 parses with a row statistic (median) and a ran witness (charge-paths); member 2 keeps the plain last-tick reading",
      m1["law"]["stat"] == "median" and m1["law"]["ran_via"] == "charge-paths" and m1["law"]["ran_key"] == "infl~ran" and m1["law"]["ran"] == "> 0" and m2["law"]["stat"] == "last"
      and m2["law"]["ran_key"] is None and m1["fixes"] == ["T-count", "IFD-ID"])
check("the three-arm default: arms B, P, C; seats BASE, MID, CAND plus the twins BASET, CANDT (no MIDT) when stage E is R2", po.arms(reg3) == ("B", "P", "C") and po.seats(reg3) == ("BASE", "MID", "CAND", "BASET", "CANDT")
      and po.has_mid(reg3) and po.e_r2(reg3))
reg2 = po.parse_registration(reg_text(S3 + "- Arms: B, C\n", mid=False))
check("the arm list is configurable: `Arms: B, C` runs two arms with no STACK-1, no MID seat and no GZ stage; the same members",
      po.arms(reg2) == ("B", "C") and not po.has_mid(reg2) and po.seats(reg2) == ("BASE", "CAND", "BASET", "CANDT") and "GZ" not in po.session_stages(reg2)["offbulk-1"]
      and po.seats_of_stage("G", reg2) == ("BASE", "CAND") and po.seats_of_stage("A", reg2) == ("BASE", "CAND"))
check("... and `Arms: B, P, C` is the explicit three-arm list", po.arms(po.parse_registration(reg_text(S3 + "- Arms: B, P, C\n"))) == ("B", "P", "C"))
for bad in ("- Arms: C, B\n", "- Arms: B, P\n", "- Arms: B, X, C\n", "- Arms: B, C, C\n"):
    try:
        po.parse_registration(reg_text(bad, mid=False))
        check("a bad arm list is refused: " + bad.strip(), False)
    except ValueError:
        check("a bad arm list is refused: " + bad.strip(), True)
try:
    po.parse_registration(reg_text(S3, mid=False))
    check("with P in the arm list a batch still needs STACK-1", False)
except ValueError:
    check("with P in the arm list a batch still needs STACK-1", True)
check("bounds carry their owner: release-floor=rwz and sweep-horizon-floor=swp belong to member 1", reg3["bounds"] == [("release-floor", "rwz"), ("sweep-horizon-floor", "swp")]
      and reg3["bound_owner"] == {"rwz": "inflight-fix", "swp": "inflight-fix"})
o = po.parse_registration(reg_text())
check("an old registration has none of the new options set: no arm list, no R2, no sessions, no seat strings, no row witnesses, no bound owner", not any((o["arm_list"], o["e_r2"], o["sessions"], o["seat_strings"], o["witnesses"])))
# -- 16. seat strings
st = lambda seat: po.strings(reg3, seat)  # noqa: E731
check("seat strings (16): BASE forbids ifd= rwz= swp= and needs none of them; MID needs ifd= rwz= swp= and forbids ldm; CAND needs all of them plus ldm",
      ("forbid", "ifd=") in st("BASE") and ("need", "ifd=") not in st("BASE") and [x for k, x in st("MID") if k == "need"] == ["RWM_STORE", "ifd=", "rwz=", "swp="] and ("forbid", "ldm") in st("MID")
      and ("need", "ldm") in st("CAND") and ("forbid", "ldm") not in st("CAND"))
check("twin seats hold their counterpart's strings plus [ACCT-RX]; the plain seats forbid it (R2 only)", ("need", "[ACCT-RX]") in st("BASET") and ("need", "[ACCT-RX]") in st("CANDT") and ("forbid", "[ACCT-RX]") in st("CAND")
      and ("forbid", "[ACCT-RX]") not in st("CANDT") and ("forbid", "ifd=") in st("BASET") and ("need", "ldm") in st("CANDT"))
os.environ["LD_OB_AA"] = "1"
check("no forbid strings under LD_OB_AA (every seat is one binary)", all(k == "need" for k, _ in po.strings(reg3, "BASE")))
del os.environ["LD_OB_AA"]
# -- 12. twin seats
check("twin seats (12): BASET and CANDT only (no MIDT): pins LD_PIN_BASET / LD_PIN_CANDT, the arms BT and CT run them", po.SEAT_PIN["BASET"] == "LD_PIN_BASET" and po.SEAT_PIN["CANDT"] == "LD_PIN_CANDT" and "MIDT" not in po.SEAT_PIN
      and po.seat_of("BT") == "BASET" and po.seat_of("CT") == "CANDT" and po.seat_of("P") == "MID")
tmp = tempfile.mkdtemp(prefix="b1test-")
rp = os.path.join(tmp, "reg.md")
open(rp, "w", newline="\n").write(reg_text(S3))


def verb(*a):
    e = dict(os.environ, LD_OB_REG=rp)
    e.pop("LD_TEST_SEAMS", None)
    r_ = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py")] + list(a), capture_output=True, text=True, env=e, cwd=HERE)
    return r_.returncode, r_.stdout.strip()


check("the verbs: session-seats lists the twins, seat-features says test-seams for them only, pin-prefix of a twin is its counterpart's commit, `seat obE BT` is BASET",
      verb("session-seats")[1] == "BASE MID CAND BASET CANDT" and verb("seat-features", "CANDT")[1] == "test-seams" and verb("seat-features", "CAND")[1] == "" and verb("pin-prefix", "CANDT")[1] == "b" * 8
      and verb("seat", "obE", "BT")[1] == "BASET" and verb("stage-seats", "E")[1] == "BASE MID CAND BASET CANDT" and verb("count", "obE")[1] == "30")

# ---- 11. stage E as R2 ------------------------------------------------------------------------------------------------------------------------------
tE = po.table("E", reg3)
cnt = lambda arm: sum(1 for r in tE if r[2] == arm)  # noqa: E731
check("stage E (11): 6 plain + 6 twin rows for B and C, 6 plain for S-1 (no twin): 30 rows over 6 groups, every group one row per arm",
      len(tE) == 30 and [cnt(a) for a in ("B", "BT", "C", "CT", "P")] == [6, 6, 6, 6, 6] and all(r[1] == "def" for r in tE))
tE2 = po.table("E", reg2)
check("... with two arms 24 rows (B, BT, C, CT, six each)", len(tE2) == 24 and {r[2] for r in tE2} == {"B", "BT", "C", "CT"})
check("the twin arm runs stage E's cell spec (Realtime, paced 35 Mbit/s, evicting) on its twin seat; a twin of an arm that has none is refused",
      po.armspec(reg3, "E", "c2-100", "BT") == po.armspec(reg3, "E", "c2-100", "B") and po.armspec(reg3, "E", "c2-100", "BT") is not None and po.armspec(reg3, "E", "c2-100", "PT") is None
      and po.armspec(reg3, "A", "c2-100", "BT") is None)
check("an old registration's stage E is untouched: 12 plain rows per arm", len(po.table("E", o)) == 36 and len(po.table("E", po.parse_registration(reg_text(mid=False, members=None, ext="E")))) == 24)
reg_rand = po.parse_registration(reg_text(S3 + "- order: randomised 7111\n"))
gr = po.table_groups("E", reg_rand)
check("randomised order: 6 groups of the 5 arms, every group a permutation; the slot map is a bijection over the five arms",
      len(gr) == 30 and all(sorted(r[2] for r in gr if r[5] == g) == ["B", "BT", "C", "CT", "P"] for g in range(6)) and sorted(po.slot_map(reg_rand, "E", 0).values()) == [0, 1, 2, 3, 4])


def twin_rows(delta=0.0, n=6, miss=False):
    rows = []
    for arm in ("BT", "CT"):
        for i in range(n):
            d = delta if arm == "CT" else 0
            rows.append({"arm": arm, "cell": "c2-100", "stage": "E", "status": "LIVE", "seed": ("42", "7")[i % 2], "rep": i // 2 + 1,
                         "w69": {"acct": {"oldest_unchanged_max": None if miss else 50 + i + d}, "acct_rx": {}, "acct_U": 100 + i + d, "acct_label": "final"}})
    return rows


r2c, r2f = b1.score_r2(twin_rows(0.0), min_twin=5), b1.score_r2(twin_rows(100.0), min_twin=5)
check("R2-HOLD (S's twin against B's, exact one-sided rank sum, S worse): CLEAR on equal twins, FIRED on a shifted S twin", r2c["verdict"] == "CLEAR" and r2f["verdict"] == "FIRED", (r2c, r2f))
check("... UNSCOREABLE (never `did not fire`) below the minimum twin rows or with a missing field", b1.score_r2(twin_rows(0.0, n=3), min_twin=5)["verdict"] == "UNSCOREABLE"
      and b1.score_r2(twin_rows(0.0, miss=True), min_twin=5)["verdict"] == "UNSCOREABLE")

# ---- 13. session split and budget ------------------------------------------------------------------------------------------------------------------
ss = po.session_stages(reg3)
check("session split (13): session 1 = G, GZ, E; session 2 = the core; session 3 = C, L (in that order)", ss == {"offbulk-1": ["G", "GZ", "E"], "offbulk-2": ["A", "R", "P", "M"], "offbulk-3": ["C", "L"]}, ss)
b1_, b2_, b3_ = (po.session_budget(reg3, f"offbulk-{i}") for i in (1, 2, 3))
check("budget, session 1: installs 260 + G and GZ 2 x 2 930 + stage E's 30 rows x 65 s + 3 replacements x 600, at +3.5 h", b1_ == (260 + 2 * 2930 + 30 * 65 + 3 * 600, 12600), b1_)
check("session 2: 260 + A 72 x 80 + R 36 x 30 + P 36 x 75 + M 36 x 80 + 4 x 600 = 15 080 (the registration's own figure), at +4.5 h", b2_ == (15080, 16200), b2_)
check("session 3 counts C at the registration's TWO cells (72 rows x 80 s) and the replacements: 260 + 5 760 + L 36 x 75 + 4 x 600", b3_ == (260 + 72 * 80 + 36 * 75 + 4 * 600, 16200), b3_)
bu = po.budget(reg3)
check("the budget verb reports the registered sessions (C at both cells, replacements in) and the cap check", [w for _, w, _ in bu["sessions"]] == [b1_[0], b2_[0], b3_[0]] and bu["over_cap"] == [] and bu["worst"] == b1_[0] + b2_[0] + b3_[0], bu)
old = po.parse_registration(reg_text(ext="E, C"))
old_c1 = po.parse_registration(reg_text(ext="E, C").replace("; C cells c2-100, c8-100", ""))
check("the generic budget counts stage C at the registration's cells too (a c2-only registration keeps its figure)", po.budget(old)["sessions"][-1][1] - po.budget(old_c1)["sessions"][-1][1] == 36 * 80)
for bad in ("- Sessions: 1 = G, X\n", "- Sessions: 1 = A; 1 = R\n", "- Sessions: one = A\n"):
    try:
        po.parse_registration(reg_text(bad))
        check("a bad session split is refused: " + bad.strip(), False)
    except ValueError:
        check("a bad session split is refused: " + bad.strip(), True)


# ---- 10. row witnesses -------------------------------------------------------------------------------------------------------------------------------
def wit(arm, reg=reg3, **kw):
    w = {"cod": 1, "rr_med": 1, "fill_coded": 1, "wr_cli": True, "wr_srv": True, "pace_ok": True, "gates": ["off"], "ack_merge": "1", "release_1to1": "0", "law": 1, "acct": {"x": 1}, "acct_rx": {"x": 1}}
    w.update(kw)
    return po.witness_problems("A", "c2-100", arm, w, reg, "new")


check("gate witness (10): the arm's gate state is read from the echo on every row (gate off on every arm here): an echo of on, or none, is VOID-WITNESS",
      wit("B") == [] and wit("C") == [] and [x for x, _ in wit("C", gates=["on"])] == ["VOID-WITNESS"] and [x for x, _ in wit("P", gates=[])] == ["VOID-WITNESS"])
reg_h = po.parse_registration(reg_text(S3))
reg_h["armspec_env"] = None
_orig = po.arm_env
po.arm_env = lambda reg, arm: ["RWM_HOFF_GATE=1"] if arm == "C" else []      # stage H's arm env (not built here): the expectation follows the arm's own env token
check("... an arm whose env sets RWM_HOFF_GATE=1 expects the echo ON (green on, void off); the others still expect off", wit("C", reg_h, gates=["on"]) == [] and [x for x, _ in wit("C", reg_h)] == ["VOID-WITNESS"] and wit("B", reg_h) == [])
po.arm_env = _orig
check("ack-merge witness: [GATES] RWM_ACK_MERGE absent or 1 and RWM_RELEASE_1TO1 absent or 0 on every arm (a BASE seat prints them, the build without the switches does not); anything else is VOID-WITNESS",
      bool(wit("B", ack_merge="0")) and bool(wit("C", release_1to1="1")) and not wit("P", ack_merge=None) and not wit("C") and not wit("C", release_1to1=None))
w_tw = po.witness_problems("E", "c2-100", "CT", {"gates": ["off"], "ack_merge": "1", "release_1to1": "0", "wr_cli": False, "wr_srv": False, "pace_ok": True, "cod": 1, "acct": None, "acct_rx": {"x": 1}}, reg3, "new")
check("a twin row without its [ACCT] / [ACCT-RX] lines is VOID-WITNESS", any("ACCT" in t for _, t in w_tw), w_tw)
check("an old registration carries none of these witnesses (its rows are judged as before)", po.witness_problems("A", "c2-100", "C", {"cod": 1, "rr_med": 1, "fill_coded": 1, "wr_cli": True, "wr_srv": True, "pace_ok": True, "law": 1}, o, "new") == [])

# ---- 17. parser bugs ----------------------------------------------------------------------------------------------------------------------------------
regd = po.parse_registration(reg_text("- Decision readouts: P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=down inorder_delay=none\n"))
check("17a: a block-level `Decision readouts` line with cell items beside a batch's member readouts no longer crashes the parse (tuple keys); both sets are kept",
      ("P", "c2-100") in regd["readouts"] and ("A", "c2-100") in regd["readouts"] and ("M", "c2-100") in regd["readouts"])
open(rp, "w", newline="\n").write(reg_text(S3 + "- Decision readouts: P/c2-100 coded_share=none inorder_delay=none\n"))
r = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), "parse", rp], capture_output=True, text=True)
js = json.loads(r.stdout) if r.returncode == 0 else {}
check("17b: the `parse` verb's JSON dump handles tuple keys at any depth (a member's readouts, the block's)", r.returncode == 0 and "A/c2-100" in js["members"][0]["readouts"] and "P/c2-100" in js["readouts"] and js["e_r2"] is True,
      (r.returncode, r.stderr[-300:]))

# ---- the family: member 1 on rows (ran witness, row statistic, per-member pins, IFD-ID, T-count report, findings) -----------------------------
OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))


def rows_for(cell, stage="A", n=12, arms="BPC", swp=0.0, swp_mass=0, extra=None, seed=3):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        b = {"mbps": 80 + rng.random(), "cpu_cli": 20 + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + 5 * rng.random(), "coded_share": 0.2 + 0.001 * rng.random()}
        for arm in arms:
            law = {"infl": {"B": 120.0, "P": 2000.0, "C": 2000.0}[arm] + 0.01 * i, "infl~ran": 1}
            law["plc"] = 0.01 if arm == "C" else 0.03      # member 2's gauge (the fixture gives it a clean ACTS at c8; its own items are not this harness's)
            if arm == "C":
                law["ld[1]"] = 5.0
            r = {"arm": arm, "cell": cell, "stage": stage, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": b["mbps"], "cpu_cli": b["cpu_cli"], "cpu_srv": b["cpu_srv"],
                 "inorder_mean": b["inorder_mean"], "coded_share": b["coded_share"], "src": 500000, "cod": 90000, "truth_loss_p0": 0.025, "plc_p0": 0.025, "truth_lost_p0": 15000, "truth_egress_p0": 600000,
                 "w67": {"rr_med": 0.2}, "law": law, "tcount_ratio": 0.12 if arm == "B" else 1.0}
            if arm != "B":
                r["bindx"] = {"rwz": mk(0.0, 0), "swp": mk(swp, swp_mass)}
                r["ifd_id"] = {"scored": 300, "excluded": 0, "violations": 0, "first": None, "unread": False, "why": ""}
            else:
                r["bindx"] = {"rwz": None, "swp": None}
            r["copa_cap"] = {"frac": 0.75 if arm == "B" else 0.3, "paths": {0: 0.5}}
            r.update((extra or {}).get(arm, {}))
            out.append(r)
    return out


def run(stages, reg=reg3, **kw):
    return fam.score_guard(reg, stages, owed=OWED, n_perm=400, **kw)


res = run({"A": rows_for("c2-100") + rows_for("c8-100")})
mr = {m["name"]: m for m in res.members}
check("member 1 reads ACTS where infl (the post-boot median) moves up and its ran witness (the charge paths) fired on every row; no FAIL, no defect",
      "A/c2-100" in mr["inflight-fix"]["acts"] and res.verdict not in ("FAIL", "ABS-FAIL", "DEFECT-DIAGNOSE"), (res.verdict, res.fired, mr["inflight-fix"]["reads"]))
res = run({"A": rows_for("c2-100", extra={"P": {"law": {"infl": 2000.0, "infl~ran": 0}}, "C": {"law": {"infl": 2000.0, "infl~ran": 0, "plc": 0.01}}})})
check("the ran witness is the charge paths, not max infl: rows with infl 2000 and no retransmit are VOID-INERT for member 1, which reads BLIND", "inflight-fix" in res.blind_members, (res.blind_members, res.verdict))
res = run({"A": rows_for("c2-100", swp=0.9, swp_mass=0) + rows_for("c8-100")})
bn = {(b["bound"], b["stage"], b["cell"]): b for b in res.binds}
mr = {m["name"]: m for m in res.members}
check("swp at 0.9 with zero swept mass: the cell class is PIN and the FINDING is registered, but member 1 is NOT pinned (it still ACTS): the floor alone does not make the count constant",
      bn[("sweep-horizon-floor", "A", "c2-100")]["class"] == "PIN" and any(f["finding"] == "SWEEP-HORIZON-FLOOR-PINNED" and f["cell"] == "c2-100" for f in res.findings) and "A/c2-100" in mr["inflight-fix"]["acts"],
      (res.findings, bn))
res = run({"A": rows_for("c2-100", swp=0.9, swp_mass=50) + rows_for("c8-100")})
mr = {m["name"]: m for m in res.members}
check("swp at 0.9 with swept mass 50 and released mass 0 (rule met): `pinned and acting`, member 1's cell reads PIN and supplies no ACTS",
      any(f["finding"] == "SWEEP-HORIZON-FLOOR-PINNED-ACTING" and f["pins_member1"] for f in res.findings) and "A/c2-100" not in mr["inflight-fix"]["acts"] and mr["inflight-fix"]["reads"]["A/c2-100"][0] == "PIN",
      (res.findings, mr["inflight-fix"]["reads"]))
check("... the bound is member 1's: member 2's read at that cell is not PIN", mr["lossfeed"]["reads"]["A/c2-100"][0] != "PIN", mr["lossfeed"]["reads"])
check("the Copa cap is reported per arm (copa list: B 0.75, S-1 and S 0.30), is no class and pins nothing", {c["arm"]: c["median"] for c in res.copa if c["cell"] == "c2-100"} == {"B": 0.75, "P": 0.3, "C": 0.3}
      and all(b["bound"] != "copa-cap" for b in res.binds))
viol = {"scored": 300, "excluded": 0, "violations": 1, "first": (12.0, 0, 3, 4), "unread": False, "why": ""}
res = run({"A": rows_for("c2-100", extra={"C": {"ifd_id": viol}}) + rows_for("c8-100")})
check("IFD-ID: ONE violating tick on one S row is DEFECT-DIAGNOSE (no HOLD-CONFIRM, no confirmation run); the label names the cell and arm",
      res.verdict == "DEFECT-DIAGNOSE" and "HOLD-CONFIRM" not in [x for _, x in res.fired] and any(a["clause"] == "IFD-ID" and a["verdict"] == "DEFECT-DIAGNOSE" for a in res.abs_lines)
      and "IFD-ID A/c2-100 arm C" in dict((x, d) for _, x, d in res.fired_detail)["DEFECT-DIAGNOSE"], (res.verdict, res.fired_detail))
res = run({"A": rows_for("c2-100", extra={"P": {"ifd_id": viol}}) + rows_for("c8-100")})
check("... S-1's rows are read too (the arms that print ifd=); B is never read", res.verdict == "DEFECT-DIAGNOSE" and "arm P" in dict((x, d) for _, x, d in res.fired_detail)["DEFECT-DIAGNOSE"]
      and not any(a["clause"] == "IFD-ID" and "arm=B" in a.get("detail", "") for a in res.abs_lines))
res = run({"A": rows_for("c2-100") + rows_for("c8-100")})
check("IFD-ID exact on every row: one EXACT line per cell and arm (S-1 and S at two cells), no verdict from it",
      [a["verdict"] for a in res.abs_lines if a["clause"] == "IFD-ID"] == ["EXACT"] * 4)
un = {"scored": 4, "excluded": 400, "violations": 0, "first": None, "unread": True, "why": "400 of 404 post-boot path-ticks excluded by path resets"}
res = run({"A": rows_for("c2-100", extra={"C": {"ifd_id": un}}) + rows_for("c8-100")})
check("IFD-ID UNREAD floor at the cell (every S row UNREAD): the label is NO VERDICT, never a pass", res.verdict == "NO VERDICT" and any(a["clause"] == "IFD-ID" and a["verdict"] == "UNREAD" for a in res.abs_lines),
      (res.verdict, res.fired_detail))
res = run({"A": rows_for("c2-100", extra={"C": {"ifd_id": viol}}) + rows_for("c8-100")}, flags={"_reported": True})
check("(the reported S-1 / S sub-scores do not re-read IFD-ID)", res.verdict != "DEFECT-DIAGNOSE")
res = run({"A": rows_for("c2-100") + rows_for("c8-100")})
tcl = [a for a in res.abs_lines if a["clause"] == "T-count"]
check("T-count is reported on every arm (B, S-1 and S), unbanded, and draws no verdict", len(tcl) == 1 and tcl[0]["band"] is None and tcl[0]["verdict"] == "REPORTED" and "s1=1.000..1.000" in tcl[0]["detail"]
      and res.verdict != "ABS-FAIL", tcl)
res = run({"A": [dict(r, tcount_ratio=None) for r in rows_for("c2-100")] + rows_for("c8-100")})
check("rows with no flat pair are UNREAD (the cell reads UNREAD), never a pass and never a fail", [a["verdict"] for a in res.abs_lines if a["clause"] == "T-count"] == ["UNREAD"] and res.verdict not in ("ABS-FAIL", "FAIL"))
st2 = {"A": rows_for("c2-100", arms="BC") + rows_for("c8-100", arms="BC")}
res = run(st2, reg=reg2)
check("the same harness scores two arms (B, C): both members read, no S-1 comparison, no attribution", res.reported == {} and not res.attribution and {m["name"] for m in res.members} == {"inflight-fix", "lossfeed"}
      and "A/c2-100" in {m["name"]: m for m in res.members}["inflight-fix"]["acts"], (res.verdict, res.reported))

# ---- the row parser (s_offbulk.row_of) on a stub log: every reading lands on the row ----------------------------------------------------------------
reg_row = reg_text("- Row witnesses: gate, ack-merge"+chr(10), members="Batch members: inflight-fix: token infl= stat median ran-via charge-paths ran > 0 direction up fixes T-count fixes IFD-ID | lossfeed: token plc= ran present direction down", ext="E").replace("- null: exact"+chr(10), "")
open(rp, "w", newline="\n").write(reg_row)
os.environ["LD_OB_REG"] = rp
os.environ["LD_MACHINE"] = "new"
import s_offbulk as so  # noqa: E402
gates = "[GATES] RWM_ACK_MERGE=1 RWM_RELEASE_1TO1=0"
cli = [tick(1.0, [P(0, 9999)])] + [tick(5.0 + k, [P(0, 2000 + k, ifd=2000 + k, rwz=(0, 20 * k, 0), swp=(k, 5 * k, 0), scw=10000)], retx=3 * k) for k in range(20)] + [gates]
row = so.row_of("obA", "c2-100", "C", "42", 1, 0, 60, ["x"], cli, [gates], 0, None)
check("row_of: the registered row statistic (post-boot median of infl=, its max beside it), the ran witness (retx fired), IFD-ID, T-count (infl / sout), the cumulative binds and the Copa cap all land on the row",
      row["law"]["infl"] == 2009.5 and row["law"]["infl^max"] == 2019 and row["law"]["infl~ran"] == 1 and row["charge_witness"]["margin"] is None and row["ifd_id"]["scored"] == 20 and row["ifd_id"]["violations"] == 0
      and abs(row["tcount_ratio"] - 1.00475) < 1e-9 and row["bindx"]["rwz"]["paths"][0]["calls"] == 380 and row["bindx"]["rwz"]["frac"] == 0.0 and abs(row["bindx"]["swp"]["frac"] - 0.2) < 1e-9 and abs(row["bind"]["swp"] - 0.2) < 1e-9
      and abs(row["copa_cap"]["frac"] - 20 / 21) < 1e-9 and row["w69"]["ack_merge"] == "1" and row["w69"]["release_1to1"] == "0", {k: row.get(k) for k in ("law", "ifd_id", "tcount_ratio", "bindx", "bind", "copa_cap")})
rowb = so.row_of("obA", "c2-100", "B", "42", 1, 0, 60, ["x"], [tick(5.0 + k, [P(0, 120)]) for k in range(6)] + [gates], [gates], 0, None)
check("... a B row (no ifd=, rwz=, swp= printed) reads the same infl statistic and T-count, no IFD-ID, and its unread binds are None", rowb["law"]["infl"] == 120 and "ifd_id" not in rowb and rowb["bindx"]["rwz"]["frac"] is None or rowb["bindx"]["rwz"] is None)
os.environ.pop("LD_OB_REG")

# ---- guard.txt lines ---------------------------------------------------------------------------------------------------------------------------------
res = run({"A": rows_for("c2-100", swp=0.9, swp_mass=50, extra={"C": {"ifd_id": viol}}) + rows_for("c8-100")})
L = gd.guard_lines(reg3, res, {"A": rows_for("c2-100")}, registration_ref="x@y", r2=b1.score_r2(twin_rows(0.0), min_twin=5))
txt = "\n".join(L)
check("guard.txt: GUARD-BIND with calls, mass, swept and released; GUARD-BIND copa-cap (REPORTED) beside it; GUARD-FINDING; GUARD-ABS IFD-ID; GUARD-R2; GUARD-SEAT MID; the verdict",
      "GUARD-BIND sweep-horizon-floor stage=A cell=c2-100 class=PIN calls=" in txt and "swept=" in txt and "GUARD-BIND copa-cap stage=A cell=c2-100 arm=B" in txt and "class=REPORTED" in txt
      and "GUARD-FINDING SWEEP-HORIZON-FLOOR-PINNED-ACTING" in txt and "GUARD-ABS IFD-ID stage=A cell=c2-100" in txt and "verdict=DEFECT-DIAGNOSE" in txt and "GUARD-R2 verdict=CLEAR" in txt
      and "GUARD-SEAT MID" in txt and L[-1].startswith("GUARD-VERDICT DEFECT-DIAGNOSE"), txt[-1800:])
L2 = gd.guard_lines(reg2, run(st2, reg=reg2), {"A": rows_for("c2-100", arms="BC")}, registration_ref="x@y")
check("a two-arm guard.txt has no GUARD-SEAT MID and no GUARD-ATTRIBUTION", not any(x.startswith(("GUARD-SEAT MID", "GUARD-ATTRIBUTION")) for x in L2))


# ---- the start-join witness (rel-start-missing, ADR-0089): the client's [START] lines are the change's gauge ----------------------------------------
SJ = "Batch members: start-join: token sj= ran-via start-join ran > 0 direction none on C cells A/c2-100, R/c2-100, P/c2-100, M/c2-100 readouts A/c2-100 coded_share=none inorder_delay=none"
regsj = po.parse_registration(reg_text("- Seat strings: BASE forbid [START] join side= | CAND need [START] join side=\n", members=SJ, mid=False, ext="", bounds="none"))
msj = regsj["members"][0]
check("the start-join member parses: ran-via start-join, on C only, key sj~ran, seat strings as registered",
      msj["law"]["ran_via"] == "start-join" and msj["law"]["ran_key"] == "sj~ran" and msj["law"]["arms"] == ["C"]
      and ("BASE", "forbid", "[START] join side=") in regsj["seat_strings"] and ("CAND", "need", "[START] join side=") in regsj["seat_strings"])
ALLUP = ["[START] join side=c leg=0 attempts=1 t_ms=7", "[START] join side=c leg=1 attempts=1 t_ms=11", "[START] side=c t_ms=10 joined=0,1 unjoined=-", "[DIAG] t=0.5s"]
check("start_witness: an all-up start (both joins at attempt 1, nothing unjoined) ran", b1.start_witness(ALLUP) == {"joined": "0,1", "attempts": {0: 1, 1: 1}, "ran": 1})
check("start_witness: a release (leg 1 joined at attempt 3) or an unjoined leg reads ran 0",
      b1.start_witness(ALLUP[:1] + ["[START] join side=c leg=1 attempts=3 t_ms=4000", "[START] side=c t_ms=2005 joined=0,1 unjoined=-"])["ran"] == 0
      and b1.start_witness(["[START] join side=c leg=0 attempts=1 t_ms=7", "[START] side=c t_ms=2005 joined=0 unjoined=1"])["ran"] == 0)
check("start_witness: BASE prints no [START] line, so the witness is None (never a 0 that would void BASE)", b1.start_witness(["[DIAG] t=0.5s"])["ran"] is None)

reg_fx = po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "rel_start_missing_reg.md"), encoding="utf-8").read())
check("the rel-start-missing fixture parses: identity variant, arms B and C, one start-join member, seat strings on the [START] literal",
      reg_fx["variant"] == "identity" and po.arms(reg_fx) == ("B", "C") and reg_fx["members"][0]["law"]["ran_via"] == "start-join"
      and ("CAND", "need", "[START] join side=") in reg_fx["seat_strings"])

print("ALL OK" if not fails else f"FAILED {fails}")
sys.exit(1 if fails else 0)
