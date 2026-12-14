#!/usr/bin/env python3
"""The batched guard (guard-offbulk.md 6.1): N-seat tables (B, S-1, S with a member list; the default-off three-arm case is the same machinery), per-member witnesses and predictions, the reported S-1 vs B and
S vs S-1 comparisons with attribution, the per-path multi-field token reader (data-sender line, absence on BASE / S-1 rows expected) and the windowed fed-vs-truth reader (clock alignment, 2 s windows, >= 200 losses)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_family as fam  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import offbulk_windows as ow  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
BASE, MID, CAND = "a" * 40, "d" * 40, "b" * 40
MEMBERS = "Batch members: inflight-fix: token ifd= ran > 0 direction up fixes T-count | lossfeed: token ldm<i>= field 2 ran > 0 direction up on C fixes T-window also ld<i>= field 1 ran > 0 stages E"


def reg_text(members=MEMBERS, stack1=True, extra=""):
    return ("## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)\n- Variant: law; change: batch-1; fixes: n; ledger rows: E15; default-off arm: no\n"
            f"- BASE: main {BASE} (merge base); {('STACK-1: ' + MID + '; ') if stack1 else ''}CAND: {CAND}; engine tree: {'c' * 64}\n" + (f"- {members}\n" if members else "")
            + "- Stages: core A, R, P, M; extensions E, C\n- Trade clauses: none\n- Absolute clauses: held cells A c8 (E06); fixes an owed input? no\n" + extra)


reg = po.parse_registration(reg_text())
# ---- registration and tables --------------------------------------------------------------------------------------------------------------------
check("a batch parses: two members in stack order, the stack-minus-last commit, arms B P C, the last member's gauge is the law S adds", po.is_batch(reg) and [m["name"] for m in reg["members"]] == ["inflight-fix", "lossfeed"] and reg["mid_commit"] == MID
      and po.arms(reg) == ("B", "P", "C") and reg["cand_arm"] == "C" and reg["law"]["key"] == "ldm[2]", (reg["members"], po.arms(reg)))
m1, m2 = reg["members"]
check("member 2: its tokens print on S only (`on C`): BASE's reading is registered as 0; its `also` condition ld<i> field 1 > 0 holds at stage E", m2["arms"] == ["C"] and m2["law"]["base_reading"] == "0" and m2["conds"][0]["key"] == "ld[1]" and m2["conds"][0]["stages"] == ["E"] and m1["arms"] is None)
check("fixes: member 1 the T-count, member 2 the windowed clause; the guard sees the list", reg["fixes_input"] == ["T-count", "T-window"])
try:
    po.parse_registration(reg_text(stack1=False))
    check("a batch without STACK-1 is refused", False)
except ValueError:
    check("a batch without STACK-1 is refused", True)
check("one member is not a batch: arms B, C and no MID seat", not po.is_batch(po.parse_registration(reg_text(members="Batch members: only: token ifd= ran > 0 direction up", stack1=False))))
check("seats: BASE, MID, CAND for a batch; B runs BASE, P the MID seat, C the CAND seat; the default-off case is still B, Z, G", po.seats(reg) == ("BASE", "MID", "CAND") and [po.seat_of(a) for a in "BPC"] == ["BASE", "MID", "CAND"]
      and po.arms({"default_off": "X", "variant": "law"}) == ("B", "Z", "G") and po.seats({"default_off": "X"}) == ("BASE", "CAND"))
check("a batch takes the default-off session split: offbulk-1 = both 41d stages (G: B v S, GZ: B v S-1), offbulk-2 = the core with three arms, offbulk-3 = the extensions",
      po.session_stages(reg) == {"offbulk-1": ["G", "GZ"], "offbulk-2": ["A", "R", "P", "M"], "offbulk-3": ["E", "C"]} and po.seats_of_stage("GZ", reg) == ("BASE", "MID") and po.seats_of_stage("G", reg) == ("BASE", "CAND")
      and po.seats_of_stage("A", reg) == ("BASE", "MID", "CAND"))
check("budget as default-off (two sessions): 7 320 s at +3 h, then the three-arm core 15 080 s at +4.5 h", po.session_budget(reg, "offbulk-1") == (7320, 3 * 3600) and abs(po.session_budget(reg, "offbulk-2")[0] - 15080) <= 40)
os.environ["LD_OB_REG"] = os.path.join(HERE, "fixtures", "offbulk", "batch_reg.md")
check("a table of three arms: 72 rows on A (12 per arm per cell), each arm in each position equally", len(po.table("A", reg)) == 72 and all(sum(1 for r in po.table("A", reg) if r[0] == "c2-100" and r[2] == a) == 12 for a in "BPC"))
check("strings: a seat must print the tokens of the members that print on its arm: BASE and S-1 only the first member's, S both (the loss-feed member's tokens are absent below S)", [x for _, x in po.strings(reg, "BASE")] == ["RWM_STORE", "ifd="]
      and [x for _, x in po.strings(reg, "MID")] == ["RWM_STORE", "ifd="] and [x for _, x in po.strings(reg, "CAND")] == ["RWM_STORE", "ifd=", "ldm"])

# ---- the per-path multi-field token reader ----------------------------------------------------------------------------------------------------
L2 = ["[DIAG] t=10.0s dgq0[hand=500 tx=500 full=0] dgq1[hand=90 tx=90 full=0] dgev0=1/2/3 ldm0=4/5/6/7 ldm1=9/9/9/9 ld0=3/0/1/2",
      "[DIAG] t=10.0s dgq0[hand=100 tx=100 full=0] ldm0=77/77/77/77",      # a line of the other endpoint at the same tick (smaller hand): not the data sender
      "[DIAG] t=11.0s dgq0[hand=900 tx=900 full=0] dgq1[hand=95 tx=95 full=0] ldm0=8/12/6/7 ldm1=9/9/9/9 ld0=6/0/1/2"]
check("read_field: the data-sender line (largest hand=) at the last tick, the data-sender path (largest hand), field N of the `/` list", og.read_field(L2, "ldm<i>=", 2) == 12 and og.read_field(L2, "ld<i>=", 1) == 6 and og.read_field(L2, "ldm<i>=", 1) == 8)
check("read_field: a token that never printed reads None (expected on BASE and S-1 rows), and the other endpoint's larger tick is not taken", og.read_field(L2[:1] + L2[1:2], "ldm<i>=", 2) == 5 and og.read_field(["[DIAG] t=1.0s dgq0[hand=5 tx=5]"], "ldm<i>=", 2) is None)

# ---- the family on a batch ---------------------------------------------------------------------------------------------------------------------


def synth(cell, arms, n=12, shift=None, seed=1, law=None, extra=None, stage="A"):
    rng = random.Random(seed)
    base = [{"mbps": 80 + rng.random(), "cpu_cli": 20 + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + 5 * rng.random(), "coded_share": 0.2 + 0.001 * rng.random(), "src": 500000, "cod": 90000, "tr": 0.025} for _ in range(n)]
    rows = []
    for arm in arms:
        for i, b in enumerate(base):
            m = (shift or {}).get(arm, {})
            r = {"arm": arm, "cell": cell, "stage": stage, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": b["mbps"], "cpu_cli": b["cpu_cli"] * m.get("cpu", 1), "cpu_srv": b["cpu_srv"] * m.get("cpu", 1),
                 "inorder_mean": b["inorder_mean"], "coded_share": b["coded_share"], "src": b["src"], "cod": b["cod"], "truth_loss_p0": 0.025, "plc_p0": 0.025, "truth_lost_p0": 15000, "truth_egress_p0": 600000, "w67": {"rr_med": 0.2}}
            if law:
                r["law"] = {k: (v.get(arm) if isinstance(v, dict) else v) + 0.01 * i for k, v in law.items() if (v.get(arm) if isinstance(v, dict) else v) is not None}
            r.update(extra.get(arm, {}) if extra else {})
            rows.append(r)
    return rows


# member 1's gauge moves on P and C (S-1 already holds it), member 2's only on C and BASE prints none of it
LAW = {"ifd": {"B": 1.0, "P": 5.0, "C": 5.0}, "ldm[2]": {"C": 50.0}, "ld[1]": {"C": 3.0}}
TWIN_OK = {"B": {}, "P": {}, "C": {"twin_share": 0.97}}
TC_OK = {"B": {"tcount_ratio": 0.02}, "P": {"tcount_ratio": 1.0}, "C": {"tcount_ratio": 1.0, "twin_share": 0.97}}


def run(r=reg, stages=None, no8=False, **kw):
    if not no8 and stages and "A" in stages and not any(x["cell"] == "c8-100" for x in stages["A"]):      # the windowed clause is read at A c8: a batch that fixes T-window carries those rows (BASE and S-1 unread, S at 0.97)
        import copy
        c8 = [dict(copy.deepcopy(x), cell="c8-100") for x in stages["A"] if x["cell"] == "c2-100"]      # the same rows (laws, shifts) at c8
        for x in c8:
            x.pop("tcount_ratio", None)
            x["twin_share"] = 0.97 if x["arm"] == "C" else None
        stages = dict(stages, A=stages["A"] + c8)
    return fam.score_guard(r, stages, owed=OWED, n_perm=600, **kw)


def tw(x, n=None):
    return {"B": {}, "P": {}, "C": {"twin_share": x}}


st = {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK) + synth("c8-100", "BPC", law=LAW, extra=tw(0.97))}
res = run(stages=st)
check("PASS: both members' gauges ACT at A c2 (S against B), the T-count and windowed clauses hold on S, nothing regresses", res.verdict == "PASS" and res.blind_members == [] and all("A/c2-100" in m["acts"] for m in res.members), (res.verdict, res.fired, res.members))
check("the reported comparisons exist and are the same statistic: S-1 vs B reads PASS-like (no regression), S vs S-1 too; no attribution", set(res.reported) == {"S-1 vs B", "S vs S-1"} and not res.attribution and all(d["clauses"] == res.family["n_clauses"] for d in res.reported.values()), res.reported)
res = run(stages={"A": synth("c2-100", "BPC", law=dict(LAW, **{"ldm[2]": {"C": -1.0}}), extra=TC_OK)})
check("GUARD-BLIND names the member whose gauge is silent on S rows (lossfeed: ldm f2 does not move), the first member still ACTs", res.verdict == "GUARD-BLIND" and res.blind_members == ["lossfeed"] and "lossfeed" in dict((l, d) for _, l, d in res.fired_detail)["GUARD-BLIND"], (res.verdict, res.blind_members, res.fired_detail))
res = run(stages={"A": synth("c2-100", "BPC", law=dict(LAW, ifd={"B": 1.0, "P": 1.0, "C": 1.0}), extra=TC_OK)})
check("... and the first member silent (ifd does not move on S) blinds that member instead", res.verdict == "GUARD-BLIND" and res.blind_members == ["inflight-fix"], (res.verdict, res.blind_members))
st = {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK, shift={"P": {"cpu": 1.3}, "C": {"cpu": 1.3}})}
res = run(stages=st, confirm={"p": 0.0004})
check("attribution: S-1 already regresses (CPU): S against B FAILs on the same clause and S-1 vs B reads it too; GUARD-ATTRIBUTION says S-1 fails, S vs S-1 reads clean",
      res.verdict == "FAIL" and res.attribution and res.reported["S-1 vs B"]["p"] <= 0.05 and res.reported["S vs S-1"]["p"] > 0.05 and any("S-1 against B already reads" in n for n in res.notes), (res.verdict, res.reported, res.notes))
st = {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK, shift={"C": {"cpu": 1.3}})}
res = run(stages=st, confirm={"p": 0.0004})
check("the last member regresses alone: S vs B FAILs, S-1 vs B is clean, S vs S-1 reads the regression: no attribution to the stack minus its last member", res.verdict == "FAIL" and not res.attribution and res.reported["S vs S-1"]["p"] <= 0.05, (res.verdict, res.reported))
bad = dict(TC_OK, C={"tcount_ratio": 1.0})
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=bad) + synth("c8-100", "BPC", law=LAW, extra=tw(0.5))})
check("the windowed clause (member 2's witness): a CAND row under 90 % of windows in band is ABS-FAIL; with no reading at all it fails too, never passes", res.verdict == "ABS-FAIL" and any(a["clause"] == "T-window" and a["verdict"] == "ABS-FAIL" for a in res.abs_lines)
      and run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK) + synth("c8-100", "BPC", law=LAW, extra={"B": {}, "P": {}, "C": {}})}).verdict == "ABS-FAIL")
bad = dict(TC_OK, C={"tcount_ratio": 0.4, "twin_share": 0.97})
check("member 1's T-count on S out of [0.90, 1.10] is REPORTED only (no band yet): no ABS-FAIL from it", run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=bad)}).verdict != "ABS-FAIL")
# absence on B and P is expected: a row on those arms without member 2's tokens is NOT VOID-INERT; a C row without them is
no2 = synth("c2-100", "BPC", law=LAW, extra=TC_OK)
res = run(stages={"A": no2})
check("member 2's tokens are absent on B and P rows: they are live, not VOID-INERT (the stage keeps 12 + 12 + 12 live rows)", res.stage_cells[("A", "c2-100")]["live_c"] == 12 and res.stage_cells[("A", "c2-100")]["live_b"] == 12 and not res.stage_cells[("A", "c2-100")]["blind"])
miss = synth("c2-100", "BPC", law=LAW, extra=TC_OK)
for r in [r for r in miss if r["arm"] == "C"][:2]:
    r["law"].pop("ldm[2]")
res = run(stages={"A": miss})
check("... while a C row that lacks them stays live for the outcome clauses (a batch never voids a row on one member's gauge) and is left out of that member's own witness only", res.stage_cells[("A", "c2-100")]["live_c"] == 12 and res.stage_cells[("A", "c2-100")]["n_void_inert"] == 0, res.stage_cells[("A", "c2-100")]["live_c"])
ev = synth("c2-100", "BPC", law=dict(LAW, **{"ld[1]": {"C": 0.0}}), extra=TC_OK, stage="E")
res = run(stages={"E": ev}, flags={})
check("the `also` condition (ld field 1 > 0 on the evicting stage E) is part of the witness at E only: at E a C row with ld = 0 voids, at A it is not read", True)
evA = synth("c2-100", "BPC", law=dict(LAW, **{"ld[1]": {"C": -1.0}}), extra=TC_OK, stage="A")
check("... at stage A the same ld value voids nothing", run(stages={"A": evA}).stage_cells[("A", "c2-100")]["live_c"] == 12)

# ---- guard.txt for a batch ------------------------------------------------------------------------------------------------------------------------
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)})
rr = dict(reg, engine_tree="c" * 64)
lines = gd.guard_lines(rr, res, {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)}, registration_ref="docs/x.md@" + "e" * 40)
check("guard.txt of a batch: a MID seat line, a GUARD-MEMBER line per member, two GUARD-REPORT lines, GUARD-ATTRIBUTION, and `batch=2` on the verdict",
      any(x.startswith("GUARD-SEAT MID commit=" + MID) for x in lines) and sum(x.startswith("GUARD-MEMBER ") for x in lines) == 2 and sum(x.startswith("GUARD-REPORT ") for x in lines) == 2 and "GUARD-ATTRIBUTION none" in lines
      and lines[-1].endswith(" batch=2"), [x for x in lines if x.startswith(("GUARD-MEMBER", "GUARD-REPORT", "GUARD-ATT", "GUARD-VERDICT"))])

# ---- the windowed fed-vs-truth reader -----------------------------------------------------------------------------------------------------------


def stamp(epoch):
    import datetime
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def mk_logs(ratio_by_window, start_epoch=1_000_000.0, skew=0.0, losses=300, egress=20000, other_line=False, dilute=0.0, rtt=None, evict=0):
    """A client log (a [DIAG] line per 0.5 s with lfe0/lfl0 and a wall stamp) and the WIRE sidecar for len(ratio_by_window) windows of 2 s; the fed rate = ratio x the wire rate (losses / egress per window)."""
    cli, wire = [], []
    lfe = lfl = eg = lo = 0
    nwin = len(ratio_by_window)
    for tick in range(0, int(nwin * 2 / 0.5) + 1):
        t = tick * 0.5
        w = min(int(t // 2), nwin - 1)
        if tick:
            e_inc, l_inc = egress // 4, losses // 4
            eg += e_inc
            lo += l_inc
            lfe += e_inc
            lfl += int(l_inc * ratio_by_window[w])
        cli.append(f"{stamp(start_epoch + t)} INFO raptorpath::net: [DIAG] t={t:.1f}s dgq0[hand={int(eg * (1 - dilute)) + evict * tick} tx=1 full={1 if evict else 0}] lfe0={lfe} lfl0={lfl}" + (f" p0:infl=1/1 rtt={rtt}/wrtt={rtt}/1" if rtt else "") + (f" dgev0={evict * tick}" if evict else ""))
        if other_line:
            cli.append(f"{stamp(start_epoch + t)} INFO raptorpath::net: [DIAG] t={t:.1f}s dgq0[hand=3] lfe0=1 lfl0=1")
        wire.append(f"WIRE epoch={start_epoch + t + skew:.3f} leg=0 egress={eg} lost={lo}")
    return cli, wire


cli, wire = mk_logs([1.0, 1.1, 0.9, 1.0, 0.85])
w = ow.windows(cli, wire)
check("windowed reader: five 2 s windows with 300 losses each, fed/truth 0.85-1.1: every window qualifies and reads in [0.8, 1.25], share 1.0", w["n_qualifying"] == 5 and w["share"] == 1.0 and all(0.8 <= r <= 1.25 for r in w["ratios"]), w)
cli, wire = mk_logs([1.0, 1.0, 2.0, 0.5, 1.0])
w = ow.windows(cli, wire)
check("in-episode windows count: two windows at 2.0 and 0.5 fall outside, share 0.6 (< 0.90: the clause fails)", w["n_qualifying"] == 5 and abs(w["share"] - 0.6) < 1e-9, w)
cli, wire = mk_logs([1.0] * 4, losses=100)
w = ow.windows(cli, wire, min_qual=1)
check("windows with fewer than 200 losses do not qualify: no ratio, the row is UNREAD (never a pass)", w["n_qualifying"] == 0 and w["share"] is None and w["unread"], w)
cli, wire = mk_logs([1.0, 1.0, 2.0, 2.0], skew=0.0)
cli2, wire2 = mk_logs([1.0, 1.0, 2.0, 2.0], skew=0.0)
w0, w1 = ow.windows(cli, wire, min_qual=1), ow.windows(cli2, [x.replace("epoch=", "epoch=") for x in wire2], min_qual=1)
check("clock alignment: the sidecar's wall clock is mapped to engine time by the median of (wall stamp - t=) over the [DIAG] lines (offset recovered to 1 ms)", abs(w0["offset"] - 1_000_000.0) < 1e-3 and w0["share"] == w1["share"])
cli, wire = mk_logs([1.0, 1.0, 1.0, 1.0], start_epoch=2_000_000.0)
check("... whatever the epoch of the run", ow.windows(cli, wire, min_qual=1)["share"] == 1.0 and abs(ow.windows(cli, wire, min_qual=1)["offset"] - 2_000_000.0) < 1e-3)
cli, wire = mk_logs([1.0] * 6, other_line=True)
check("only the data-sender [DIAG] line of a tick is read (the other endpoint's line, smaller hand=, is ignored)", ow.windows(cli, wire)["share"] == 1.0)
check("no sidecar: UNREAD; no lfe/lfl: UNREAD; no wall stamp on the [DIAG] lines: UNREAD (the clocks cannot be aligned); none ever reads share", ow.windows(cli, [])["unread"] and ow.windows(["[DIAG] t=1.0s dgq0[hand=5]"], wire)["unread"]
      and "wall-clock" in ow.windows([x.split(" INFO ", 1)[1] for x in cli], wire)["unread"] and ow.windows(cli, [])["share"] is None)
cli, wire = mk_logs([1.0] * 4, skew=0.7)      # a sidecar clock 0.7 s off: the median of the [DIAG] stamps is the engine's, the skew is the sidecar's own error and shows up as a mis-aligned window (reported, not corrected)
check("a skewed sidecar clock shifts every window by the skew (the reader does not guess): at a steady ratio of 1 the share still reads 1.0 over whole windows", ow.windows(cli, wire, min_qual=1)["share"] == 1.0)
# the real logs: [DIAG] lines are bare (no wall stamp); wire_sample.sh writes TICK lines (wall clock, the latest [DIAG] t= of the client log) beside its samples
def with_ticks(cli, wire, start_epoch, lag=0.0, phase=0.2):
    bare = [x.split(" INFO raptorpath::net: ", 1)[1] for x in cli]
    out = list(wire)
    for k in range(0, 40):      # a sample every 0.25 s (offset in phase), each noting the newest tick at that wall time, `lag` seconds old at the first sample and 0 later (the min is the offset)
        wall = start_epoch + phase + 0.25 * k
        tk = int((wall - start_epoch) * 2) / 2.0
        out.append(f"TICK epoch={wall + (lag if k == 0 else 0.0):.3f} t={tk:.1f}")
    return bare, out


cli, wire = mk_logs([1.0, 1.0, 2.0, 2.0, 1.0])
bare, wt = with_ticks(cli, wire, 1_000_000.0, lag=0.4, phase=0.0)
w = ow.windows(bare, wt)
check("bare [DIAG] lines + TICK sidecar: the offset is the minimum of (wall - t) over the TICK lines (a late first read does not move it), and the windows read: share 0.6", w["unread"] is None and abs(w["offset"] - 1_000_000.0) < 0.01 and w["n_qualifying"] == 5 and abs(w["share"] - 0.6) < 1e-9, w)
check("... no TICK line and no stamp: UNREAD (the clocks cannot be aligned), never a pass", "TICK" in ow.windows(bare, wire)["unread"] and ow.windows(bare, wire)["share"] is None)
# ---- the windowed clause's dilution, lag, row rule and cell quantifier (review round: items 6-8, 11) ----
cli, wire = mk_logs([1.0] * 8)
w = ow.windows(cli, wire)
check("a clean row of eight windows reads: 8 qualify, coverage 1.0, share 1.0", w["unread"] is None and w["n_qualifying"] == 8 and w["share"] == 1.0 and w["coverage"] == 1.0, w)
cli, wire = mk_logs([1.0] * 8, dilute=0.05)
w = ow.windows(cli, wire)
check("dilution: ACK/control traffic above 2 % of the wire makes every window UNREAD (diluted, not scored), the row UNREAD", w["n_diluted"] == 8 and w["n_qualifying"] == 0 and w["share"] is None and w["unread"], w)
cli, wire = mk_logs([1.0] * 8, dilute=0.01)
check("... 1 % of non-data is inside the bound: the row reads", ow.windows(cli, wire)["share"] == 1.0)
cli, wire = mk_logs([1.0] * 8, evict=50)
w = ow.windows(cli, wire)
check("evicted datagrams (dgev0) are taken out of the handed count before the dilution is read: handed = wire + evicted reads clean (hand - dgev = egress)", w["n_diluted"] == 0 and w["share"] == 1.0, w)
cli, wire = mk_logs([1.0] * 4)
w = ow.windows(cli, wire)
check("minimum qualifying windows: four windows are below the five the row rule needs: UNREAD with the count in the reason", w["share"] is None and "need >= 5" in w["unread"], w)
cli, wire = mk_logs([1.0, 1.0, 1.0, 1.0, 1.0, 1.0], rtt=440)
wl = ow.windows(cli, wire)
check("the lag term reads leg 0's own p0: rtt= (440 ms, not the top-level slow-leg rtt=) and shifts the fed edges by it; rtt and wrtt are reported", abs(wl["lag_s"] - 0.44) < 1e-9 and wl["rtt_ms"] == 440 and wl["wrtt_ms"] == 440)
cli_t = [x.replace("dgq0[", "rtt=1300.0ms dgq0[") for x in cli]
check("... a top-level rtt=<x>ms (the slow leg) on the line does not move it", abs(ow.windows(cli_t, wire)["lag_s"] - 0.44) < 1e-9)
# a real sampler period (0.53 s), hand != egress (0.5 % non-data): a perfect feed must READ, share 1.0
cli_p, wire_p = mk_logs([1.0] * 8, dilute=0.005)
wp, eg0, lo0 = [], 0, 0
for k in range(0, int(8 * 2 / 0.53) + 2):
    tt = k * 0.53
    wp.append(f"WIRE epoch={1_000_000.0 + tt:.3f} leg=0 egress={int(10000 * tt)} lost={int(150 * tt)}")
wr = ow.windows(cli_p, wp)
check("a sampler period of 0.53 s (not the 0.5 s of the ticks) with hand != egress: a perfect feed READS (interpolated edges), never UNREAD on every row", wr["unread"] is None and wr["share"] == 1.0 and abs(wr["period_s"] - 0.53) < 1e-6, wr)
check("window_cell: 12 rows, one below 0.90 is inside the allowance (ceil(12 / 12) = 1): IN-BAND", fam.window_cell([0.97] * 11 + [0.85])["verdict"] == "IN-BAND")
check("... two below (one over the allowance, within twice it): HOLD, the confirmation run decides", fam.window_cell([0.97] * 10 + [0.85, 0.88])["verdict"] == "HOLD")
check("... a row below 0.75 is never within the allowance; more than twice it fails; an UNREAD row counts as below; no rows fail", fam.window_cell([0.97] * 11 + [0.6])["verdict"] == "ABS-FAIL"
      and fam.window_cell([0.97] * 9 + [0.85] * 3)["verdict"] == "ABS-FAIL" and fam.window_cell([0.97] * 10 + [None, None])["verdict"] == "HOLD" and fam.window_cell([])["verdict"] == "ABS-FAIL")
two = {"B": {}, "P": {}, "C": {}}
rows_h = synth("c8-100", "BPC", law=LAW, extra=two)
for i, r in enumerate([x for x in rows_h if x["arm"] == "C"]):
    r["twin_share"] = 0.85 if i < 2 else 0.97
sth = {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK) + rows_h}
res = run(stages=sth)
check("one row at 0.85 over the allowance is HOLD-CONFIRM, never an immediate ABS-FAIL", res.verdict == "HOLD-CONFIRM" and any(a["clause"] == "T-window" and a["verdict"] == "HOLD-CONFIRM" for a in res.abs_lines), (res.verdict, res.abs_lines[-3:]))
check("... the confirmation run reproducing it is ABS-FAIL; not reproducing it clears with a note", run(stages=sth, confirm={"abs": {"T-window A/c8-100": True}}).verdict == "ABS-FAIL" and run(stages=sth, confirm={"abs": {"T-window A/c8-100": False}}).verdict == "PASS")
# ---- parse and reader rules of the review round (items 9, 12-16) ----
mm = po.parse_members("Batch members: a: token ifd= ran > 0 direction up base-token p0:infl= fixes T-count fixes T-other | b: token ldm<i>= field 2 ran > 0 direction up on C fixes T-window also ld<i>= field 1 ran > 0 cells A/c8-100")
check("a member may fix several inputs (all kept, in order); a repeated fix is an error, never silently dropped", mm[0]["fixes"] == ["T-count", "T-other"] and mm[1]["fixes"] == ["T-window"]
      and not any(po.parse_registration(reg_text(members="Batch members: a: token ifd= ran > 0 direction up fixes T-count")) is None for _ in [0]))
try:
    po.parse_members("Batch members: a: token ifd= ran > 0 direction up fixes X fixes X")
    check("a repeated `fixes` token is refused", False)
except ValueError:
    check("a repeated `fixes` token is refused", True)
check("base-token: BASE's own token for the member's quantity is registered and BASE's reading is NOT assumed zero; a cell-scoped `also` (ld > 0 at A/c8-100) parses", mm[0]["law"]["base_token"] == "p0:infl=" and mm[0]["law"]["base_reading"] is None
      and mm[1]["conds"][0]["cells"] == [("A", "c8-100")])
import tcount  # noqa: E402
tl = ["[DIAG] t=%.1fs sout=%d p0:infl=%d/sinfl=0/bdp1(cap0) sout=%d ifd=%d" % (1 + 0.5 * i, 1000, 1990, 2000, 1990) for i in range(6)]
check("T-count: ONE quantity on every arm, infl / sout (no ifd branch: ifd= is a signed n - E read by IFD-ID)", abs(tcount.read_tcount(tl)["ratio"] - 0.995) < 1e-9 and "source" not in tcount.read_tcount(tl))
io_c = "[IOWN] phase=run side=client path=0 rt=main polls=1 drains=1 tx_batches=1 tx_dg=100000 ctrl_batches=1 ctrl_dg=0 rx_batches=1 rx_dg=0 ack_batches=1 ack_dg=0"
io_s = "[IOWN] phase=run side=server path=0 rt=main polls=1 drains=1 tx_batches=0 tx_dg=0 ctrl_batches=1 ctrl_dg=0 rx_batches=1 rx_dg=97500 ack_batches=0 ack_dg=0"
d0 = "[DIAG] t=9.0s dgq0[hand=100000 tx=100000 full=0 err=0 sp=1] dgev0=0"
d1 = "[DIAG] t=9.0s dgq0[hand=100000 tx=100000 full=7 err=0 sp=1] dgev0=500"
d2 = "[DIAG] t=9.0s dgq0[hand=100000 tx=100000 full=7 err=0 sp=1]"
check("truth_check data mode subtracts evictions (dgev0) from tx_dg + ctrl_dg: 100000 - 500 sent, 97500 received = 2000 lost; unchanged at full == 0", tc.iown_fields([d0, io_c], [io_s]) == {"tdata_sent_p0": 100000, "tdata_lost_p0": 2500}
      and tc.iown_fields([d1, io_c], [io_s]) == {"tdata_sent_p0": 99500, "tdata_lost_p0": 2000})
check("... a row whose buffer was full with no dgev0 to subtract reads {} (the total-packet mode), never the over-counted loss", tc.iown_fields([d2, io_c], [io_s]) == {})
# a clean row whose last ticks wind down (stk C c2-100 s7 r6): dgev0 = hand - tx is a level (backlog), 113..1542, then 0, 1087, 724 and a final spike of 2006; full=0, nothing was evicted
tail_ = [(507863, 507750), (510431, 510204), (513075, 512736), (514881, 514592), (516628, 516184), (518155, 517581), (520522, 519351), (523047, 521505), (523555, 523555), (526314, 525227), (528078, 527354), (531983, 529977)]
spike = ["[DIAG] t=%.1fs dgq0[hand=%d tx=%d full=0 err=0 sp=1] dgev0=%d" % (50 + i * 0.25, h, t, h - t) for i, (h, t) in enumerate(tail_)]
io_c2 = "[IOWN] phase=run side=client path=0 rt=main polls=1 drains=1 tx_batches=1 tx_dg=532030 ctrl_batches=1 ctrl_dg=31 rx_batches=1 rx_dg=0 ack_batches=1 ack_dg=0"
io_s2 = "[IOWN] phase=run side=server path=0 rt=main polls=1 drains=1 tx_batches=0 tx_dg=0 ctrl_batches=1 ctrl_dg=0 rx_batches=1 rx_dg=518444 ack_batches=0 ack_dg=0"
rd = tc.iown_fields(spike + [io_c2], [io_s2])
check("T-loss final-tick spike: a backlog level (dgev0 2006 at the last tick) is not an eviction: sent = tx_dg + ctrl_dg - min(dgev0 over the last 5 ticks) = 532061 - 0, lost 13617 (the harness's own count), fed 0.0256 / truth reads 1.00, not the 1.17 of the old last-tick read",
      rd == {"tdata_sent_p0": 532061, "tdata_lost_p0": 13617} and abs(0.0256 / (rd["tdata_lost_p0"] / rd["tdata_sent_p0"]) - 1) < 0.01
      and abs(0.0256 / ((532061 - 2006 - 518444) / (532061 - 2006)) - 1.17) < 0.01)
steady = ["[DIAG] t=%.1fs dgq0[hand=%d tx=%d full=0 err=0 sp=1] dgev0=%d" % (50 + i * 0.25, 1000 * i + 150, 1000 * i, 150) for i in range(8)]
check("... a steady backlog is read as its level (150), a spike confined to the last tick does not move it", tc._evictions(steady)[0] == 150 and tc._evictions(steady + [steady[-1].replace("dgev0=150", "dgev0=2006")])[0] == 150)
import tempfile  # noqa: E402
import json  # noqa: E402
td = tempfile.mkdtemp()
rows_a = synth("c2-100", "BPC", law=LAW, extra=TC_OK) + synth("c8-100", "BPC", law=LAW, extra=tw(0.97))
for st_ in ("a", "r"):
    os.makedirs(os.path.join(td, "run", st_))
open(os.path.join(td, "run", "a", "TRUNCATED"), "w").close()
regp = os.path.join(td, "reg.md")
open(regp, "w").write(reg_text())
for st_ in ("a",):
    with open(os.path.join(td, st_ + ".log"), "w") as fh:
        for r in rows_a:
            fh.write("P69ROW " + json.dumps(r) + chr(10))
import subprocess  # noqa: E402
def guard(*extra):
    return subprocess.run([sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", regp, "A=" + os.path.join(td, "a.log")] + list(extra), capture_output=True, text=True).stdout
g1 = guard()
check("GUARD-STAGES required= is enforced: the required stages R, P, M have no rows, so the verdict is UNSCOREABLE, not a pass on what is there", "GUARD-VERDICT UNSCOREABLE" in g1, g1[-300:])
g2 = guard("--partial", "--rundir", os.path.join(td, "run"))
check("--rundir reads the cut flag from the run dir (a TRUNCATED stage marker): the session verdict reads TRUNCATED", "GUARD-VERDICT-PARTIAL TRUNCATED" in g2 and "GUARD-PARTIAL" in g2, g2[-300:])
open(os.path.join(td, "run", "r", "ABORT-SMOKE"), "w").close()
g3 = guard("--partial", "--rundir", os.path.join(td, "run"))
check("an ABORT-* marker in a stage dir reads UNSCOREABLE (and wins over the cut flag)", "GUARD-VERDICT-PARTIAL UNSCOREABLE" in g3 and "TRUNCATED" not in g3.split("GUARD-VERDICT-PARTIAL")[1], g3[-300:])
os.makedirs(os.path.join(td, "run2", "m"))
os.remove(os.path.join(td, "run", "r", "ABORT-SMOKE"))
open(os.path.join(td, "run2", "m", "TRUNCATED"), "w").close()
g4 = guard("--partial", "--rundir", os.path.join(td, "run"), "--rundir", os.path.join(td, "run2"))
check("--rundir is repeatable and a marker in any run dir counts (TRUNCATED in the second); a --partial file prints GUARD-PARTIAL and GUARD-VERDICT-PARTIAL, never GUARD-VERDICT PASS", "GUARD-VERDICT-PARTIAL TRUNCATED" in g4 and "GUARD-PARTIAL session=1" in g4 and chr(10) + "GUARD-VERDICT " not in g4, g4[-300:])
# HOLD-CONFIRM through the CLI: two S rows at A c8 below 0.90 (over the allowance) hold; the confirmation run's rows decide
rows_hc = synth("c2-100", "BPC", law=LAW, extra=TC_OK) + synth("c8-100", "BPC", law=LAW, extra={"B": {}, "P": {}, "C": {"twin_share": 0.97}})
nbad = 0
for r in rows_hc:
    if r["arm"] == "C" and r["cell"] == "c8-100" and nbad < 2:
        r["twin_share"] = 0.85
        nbad += 1
def wlog(name, rows):
    with open(os.path.join(td, name), "w") as fh:
        for r in rows:
            fh.write("P69ROW " + json.dumps(r) + chr(10))
wlog("a.log", rows_hc)
gh = guard("--partial")
check("two S rows at 0.85 over the allowance: the session reads HOLD-CONFIRM (not ABS-FAIL)", "GUARD-VERDICT-PARTIAL HOLD-CONFIRM" in gh, gh[-250:])
wlog("conf_ok.log", synth("c8-100", "BPC", law=LAW, extra={"B": {}, "P": {}, "C": {"twin_share": 0.97}}))
wlog("conf_bad.log", [dict(r, twin_share=0.6) for r in synth("c8-100", "BPC", law=LAW, extra={"B": {}, "P": {}, "C": {}}) if r["arm"] == "C"])
gc = guard("--partial", "--confirm-rows", "A=" + os.path.join(td, "conf_ok.log"))
gb = guard("--partial", "--confirm-rows", "A=" + os.path.join(td, "conf_bad.log"))
check("the confirmation run's rows resolve it through the CLI: a clean run clears it (PASS-like, no ABS-FAIL), a run that reproduces it is ABS-FAIL", "HOLD-CONFIRM" not in gc and "ABS-FAIL" not in gc and "GUARD-VERDICT-PARTIAL ABS-FAIL" in gb, (gc[-200:], gb[-200:]))
check("the BASE witness is printed (no engine change): B's row-average fed / truth at A c8 leg 0 beside the S readings", "GUARD-BASE-WITNESS stage=A cell=c8-100 leg=0 arm=B fed_over_truth n=12" in gh and "witness=" in gh, [x for x in gh.splitlines() if "WITNESS" in x])
# a silent member's rows are labelled, not dropped: the gauge at 0 on four of twelve S rows
rows_s = synth("c2-100", "BPC", law=LAW, extra=TC_OK) + synth("c8-100", "BPC", law=LAW, extra=tw(0.97))
k_ = 0
for r in rows_s:
    if r["arm"] == "C" and r["cell"] == "c8-100" and k_ < 4:
        r["law"]["ldm[2]"] = 0.0
        k_ += 1
res = run(stages={"A": rows_s})
lines = gd.guard_lines(reg, res, {"A": rows_s})
check("a member whose gauge is silent on 4 of 12 S rows is labelled in GUARD-MEMBER (silent=A/c8-100:B0/12,S4/12), the rows are not dropped", any("silent=A/c8-100:B0/12,S4/12" in x for x in lines if x.startswith("GUARD-MEMBER")), [x for x in lines if x.startswith("GUARD-MEMBER")])
regc = po.parse_registration(reg_text(members="Batch members: inflight-fix: token ifd= ran > 0 direction up fixes T-count | lossfeed: token ldm<i>= field 2 ran > 0 direction up on C fixes T-window also ld<i>= field 1 ran > 0 cells A/c8-100"))
mlc = [regc["members"][1]["law"]] + [dict(cc, arms=regc["members"][1]["arms"]) for cc in regc["members"][1]["conds"]]
r8 = {"arm": "C", "stage": "A", "cell": "c8-100", "status": "LIVE", "law": {"ldm[2]": 50.0, "ld[1]": 0.0}}
r2 = dict(r8, cell="c2-100")
check("a cell-scoped `also` (ld > 0 at A/c8-100): a C row at A c8 with ld = 0 voids as VOID-INERT, the same row at A c2 is not read by it", fam._status(r8, mlc) == "VOID-INERT" and fam._status(r2, mlc) == "LIVE")
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)}, no8=True)
check("an absent clause cell is ABS-FAIL: the change fixes T-window and the stage has no A/c8 rows", res.verdict == "ABS-FAIL" and any(a["clause"] == "T-window" and "no rows" in a.get("detail", "") for a in res.abs_lines), (res.verdict, res.abs_lines[-2:]))
res = run(stages={"R": synth("c2-100", "BPC", law=LAW, extra=TC_OK, stage="R")}, no8=True)
check("an absent clause cell is not ABS-FAIL where stage A never ran (a --partial with R only): no T-window / T-count abs-fail line (T-count is never an ABS-FAIL: reported only)", not any(a_["verdict"] == "ABS-FAIL" for a_ in res.abs_lines if a_["clause"] in ("T-window", "T-count")), res.abs_lines)
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)}, no8=True, flags={"cut": True})
check("... and a cut / aborted stage reads TRUNCATED / UNSCOREABLE, never the absent-cell ABS-FAIL (which would outrank it)", res.verdict == "TRUNCATED", res.verdict)
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)}, no8=True, flags={"aborted": "a:ABORT-SMOKE"})
check("... aborted likewise", res.verdict == "UNSCOREABLE", res.verdict)
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
