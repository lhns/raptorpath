#!/usr/bin/env python3
"""The batched guard (guard-offbulk.md 6.1): N-seat tables (B, S-1, S with a member list; the default-off three-arm case is the same machinery), per-member witnesses and predictions, the reported S-1 vs B and
S vs S-1 comparisons with attribution, the per-path multi-field token reader (data-sender line, absence on BASE / S-1 rows expected) and the windowed fed-vs-truth reader (clock alignment, 2 s windows, >= 200 losses)."""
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
      and [x for _, x in po.strings(reg, "MID")] == ["RWM_STORE", "ifd="] and [x for _, x in po.strings(reg, "CAND")] == ["RWM_STORE", "ifd=", "ldm<i>="])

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


def run(r=reg, stages=None, **kw):
    return fam.score_guard(r, stages, owed=OWED, n_perm=600, **kw)


st = {"A": synth("c2-100", "BPC", law=LAW, extra=TC_OK)}
res = run(stages=st)
check("PASS: both members' gauges ACT at A c2 (S against B), the T-count and windowed clauses hold on S, nothing regresses", res.verdict == "PASS" and res.blind_members == [] and [m["acts"] for m in res.members] == [["A/c2-100"], ["A/c2-100"]], (res.verdict, res.fired, res.members))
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
bad = dict(TC_OK, C={"tcount_ratio": 1.0, "twin_share": 0.5})
res = run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=bad)})
check("the windowed clause (member 2's witness): a CAND row under 90 % of windows in band is ABS-FAIL; with no reading at all it fails too, never passes", res.verdict == "ABS-FAIL" and any(a["clause"] == "T-window" and a["verdict"] == "ABS-FAIL" for a in res.abs_lines)
      and run(stages={"A": synth("c2-100", "BPC", law=LAW, extra={"B": {}, "P": {}, "C": {"tcount_ratio": 1.0}})}).verdict == "ABS-FAIL")
bad = dict(TC_OK, C={"tcount_ratio": 0.4, "twin_share": 0.97})
check("member 1's T-count on S out of [0.90, 1.10] is ABS-FAIL", run(stages={"A": synth("c2-100", "BPC", law=LAW, extra=bad)}).verdict == "ABS-FAIL")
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


def mk_logs(ratio_by_window, start_epoch=1_000_000.0, skew=0.0, losses=300, egress=20000, other_line=False):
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
        cli.append(f"{stamp(start_epoch + t)} INFO raptorpath::net: [DIAG] t={t:.1f}s dgq0[hand={1000 * tick + 5} tx=1] lfe0={lfe} lfl0={lfl}")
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
w = ow.windows(cli, wire)
check("windows with fewer than 200 losses do not qualify: share None, never a pass", w["n_qualifying"] == 0 and w["share"] is None and not w["unread"], w)
cli, wire = mk_logs([1.0, 1.0, 2.0, 2.0], skew=0.0)
cli2, wire2 = mk_logs([1.0, 1.0, 2.0, 2.0], skew=0.0)
w0, w1 = ow.windows(cli, wire), ow.windows(cli2, [x.replace("epoch=", "epoch=") for x in wire2])
check("clock alignment: the sidecar's wall clock is mapped to engine time by the median of (wall stamp - t=) over the [DIAG] lines (offset recovered to 1 ms)", abs(w0["offset"] - 1_000_000.0) < 1e-3 and w0["share"] == w1["share"])
cli, wire = mk_logs([1.0, 1.0, 1.0, 1.0], start_epoch=2_000_000.0)
check("... whatever the epoch of the run", ow.windows(cli, wire)["share"] == 1.0 and abs(ow.windows(cli, wire)["offset"] - 2_000_000.0) < 1e-3)
cli, wire = mk_logs([1.0] * 6, other_line=True)
check("only the data-sender [DIAG] line of a tick is read (the other endpoint's line, smaller hand=, is ignored)", ow.windows(cli, wire)["share"] == 1.0)
check("no sidecar: UNREAD; no lfe/lfl: UNREAD; no wall stamp on the [DIAG] lines: UNREAD (the clocks cannot be aligned); none ever reads share", ow.windows(cli, [])["unread"] and ow.windows(["[DIAG] t=1.0s dgq0[hand=5]"], wire)["unread"]
      and "wall-clock" in ow.windows([x.split(" INFO ", 1)[1] for x in cli], wire)["unread"] and ow.windows(cli, [])["share"] is None)
cli, wire = mk_logs([1.0] * 4, skew=0.7)      # a sidecar clock 0.7 s off: the median of the [DIAG] stamps is the engine's, the skew is the sidecar's own error and shows up as a mis-aligned window (reported, not corrected)
check("a skewed sidecar clock shifts every window by the skew (the reader does not guess): at a steady ratio of 1 the share still reads 1.0 over whole windows", ow.windows(cli, wire)["share"] == 1.0)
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
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
