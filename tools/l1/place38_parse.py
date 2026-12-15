#!/usr/bin/env python3
"""Parser and scorer for THE PLACE-WIRE BATTERY (docs/status.md §38 with amendments 1-3; paper §5.7): the wire-clocked
placement base `RWM_PLACE_WIRE=1` (WIRE) against the same binary with the gate unset (MAIN), at the default store law
(c1s, c2 controls; c1d, c8 no-regression) and at static caps where MAIN reproduces the idle-leg lock-out (c1d 1536,
c8 192 / 256 / 512). Derived from threadpd_parse.py (§21's pass rule through l1ab.py).

    place38_parse.py row   <cell> <arm> <seed> <rep> <rc> <wall_s> <drv> <cli> <srv> [cotenant] [sha]   (env P38_STORE=def|<n>)
    place38_parse.py check|smoke <ledger>
    place38_parse.py score <ledger>
    place38_parse.py plan [smoke]            (`cell store arm seed rep` per line; the battery's source)
    place38_parse.py plan41 [smoke] | check41 <ledger> | smoke41 <ledger> | score41 <ledger>
        status §41: §38's battery unchanged plus the arm BASE (main's own binary, 4926822, built fresh) at c1s-400 and
        c1d-400 default. BASE never reaches the ladder; it gets its own gate (MAIN against BASE, WITHIN on every §21
        clause), printed beside it, plus the matched-speed CPU/GB and the per-row contention readouts.

Interpretations the spec leaves open (listed in the harness report):
  * the [LAG] clauses score E = p99 - min_us at RWM_RTOBS=1 (§28/§32's form of §21's [LAG] p99 clause); raw p99 is reported;
  * "[SUMCAP] eng absent or 0" and "win= denominator == n" are witnessed at the static cells only (the default law engages);
  * MAIN rows must show `wpl_us=-` and, when an [ETA] sender line is present, ref_fl/w_cold/w_mv `-` with w_n = w_calls = 0
    (the engine prints the counters as integers, not `-`);
  * cell order within a block is the table order with c8-192 before c8-256 and c8-512.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import stage3_parse as sp  # noqa: E402
import storelaw_parse as sl  # noqa: E402  (regexes only)
from l1ab import (  # noqa: E402
    sel, vals, per_byte, reading, spread_rel, blockers, mmm, MIN_LIVE, WITNESS_FAIL_LIMIT,
)
from threadp1_parse import rtp_floor, inorder_delay_stats, last_tick_s  # noqa: E402
from threadpd_parse import lag_E, lag_max  # noqa: E402

for _a in ("MAIN", "WIRE", "BASE", "CAND"):
    sp.ARM_SPEC[_a] = ("window", "Rlc", "bulk", "ACTIVE")
ARMS = ["MAIN", "WIRE"]                                  # the ladder's arms; BASE (status §41) never enters it

# (cell, store) in a block's order; store "def" = the shipped default law.
CELLS38 = [("c1s-400", "def"), ("c2-100", "def"), ("c1d-400", "def"), ("c8-100", "def"),
           ("c1d-400", "1536"), ("c8-100", "192"), ("c8-100", "256"), ("c8-100", "512")]
CONTROLS = [("c1s-400", "def"), ("c2-100", "def")]
DEFAULTS = [("c1d-400", "def"), ("c8-100", "def")]
STATIC = [c for c in CELLS38 if c[1] != "def"]
BLOCKS38 = [("42", 1), ("7", 1), ("42", 2), ("7", 2), ("42", 3), ("7", 3)]        # rep-major, as §32
SMOKE38 = [("c8-100", "256", "MAIN", "42", 1), ("c8-100", "256", "WIRE", "42", 1)]
EXPECT_ROWS38 = len(CELLS38) * len(ARMS) * len(BLOCKS38)
# ── status §41 ──
BASE_CELLS = [("c1s-400", "def"), ("c1d-400", "def")]
SMOKE41 = SMOKE38 + [("c1s-400", "def", "BASE", "42", 1)]        # DECISION (reported): a BASE row in the smoke
EXPECT_ROWS41 = EXPECT_ROWS38 + len(BASE_CELLS) * len(BLOCKS38)  # n = 6 per BASE cell: 108 (the pre-registration says 24 / 120)
MATCH_BAND = 0.03
# ── status §41b: BASE n = 12, MAIN n = 6, WIRE n = 6 per cell, c1s and c1d default only ──
EXPECT_ROWS41B = len(BASE_CELLS) * (12 + 6 + 6)                    # 48
SMOKE41B = [("c1s-400", "def", "BASE", "42", 1), ("c1s-400", "def", "MAIN", "42", 1)]   # one row per binary
ARMS41B = ["BASE", "MAIN", "BASE", "WIRE"]                         # the pattern, rotated by group (g mod 4)
# ── status 47: the guard on the merge candidate (plan 41c): BASE = main 4926822, CAND = the candidate, c1s / c1d / c2 / c8 default ──
GUARD_CELLS = [("c1s-400", "def"), ("c1d-400", "def"), ("c2-100", "def"), ("c8-100", "def")]
EXPECT_ROWS41C = len(GUARD_CELLS) * (12 + 12)                      # 96: BASE n = 12 and CAND n = 12 per cell (the registered design)
SMOKE41C = [("c1s-400", "def", "BASE", "42", 1), ("c1s-400", "def", "CAND", "42", 1)]   # one row per binary
BLOCKS41C = [(sd, rp) for rp in range(1, 7) for sd in ("42", "7")]   # 12 groups, rep-major, seed 42 before 7: 6 + 6 per seed per arm
# ── status 48b: the bbr_rs battery (plan 48): the guard's 96 rows at §48's long sizes, cells in the order c2, c1s, c8, c1d; smoke = CAND then BASE at c8 ──
CELLS48 = [("c2-100", "def"), ("c1s-400", "def"), ("c8-100", "def"), ("c1d-400", "def")]
BYTES48 = {"c1s-400": 5000000000, "c1d-400": 5000000000, "c2-100": 600000000, "c8-100": 600000000}   # §48 Step 1 sizes (the cell names keep their scenario)
SMOKE48 = [("c8-100", "def", "CAND", "42", 1), ("c8-100", "def", "BASE", "42", 1)]    # unscored check rows (§48b item 4)
# ── status 41d: the merge guard v2 (plan 41d) = plan 41c's design and order, clause set v2; c2 / c8 rows carry 600 MB (§48b's sizes), c1s / c1d keep the guard size ──
BYTES41D = {c: BYTES48[c] for c in ("c2-100", "c8-100")}          # the loopdiag_battery.sh copy is p41d_bytes (test_guard_v2.py asserts they agree)
TIMEOUT41D = {"c2-100": 200, "c8-100": 200}                       # RWM_PERF_TIMEOUT_S of those rows (§48b's); c1 rows keep plan 41c's 150
SMOKE41D = SMOKE41C + [("c8-100", "def", "CAND", "42", 1)]        # + one 600 MB row: the in-order delay instrument must read end to end before the battery
S3_REL = {"c1s-400": {"gp": 0.049, "cpu": 0.024}, "c1d-400": {"gp": 0.056, "cpu": 0.065},
          "c2-100": {"gp": 0.014, "cpu": 0.063}, "c8-100": {"gp": 0.040, "cpu": 0.116}}
DNF_THRESHOLD = 0.20
FEED_BAND = 1.3
LOCK_SHARE, LOCK_RATIO = 0.10, 3.0
ONE_LEG_SHARE = 0.05
SHARE_ABS, SHARE_BAND = 0.03, 2.0
WPL_TOL_US, WPL_FRAC = 1000, 0.95
WARM_S = 1.0
# Gates the simplification stages delete from the engine: a `[GATES]` line without them reads as "off", never as a witness failure
# (RWM_POOL_ANCHOR is the only one of them a row witness reads, in stage3_parse.make_row via absent_off). Any gate that still
# exists keeps its strict witness (RWM_PLACE_WIRE, RWM_STORE, ...), and a deleted gate that is still PRESENT must still read 0.
GATES_ABSENT_IS_OFF = ("RWM_PLAIN_RS", "RWM_HONEST_CAP", "RWM_HONEST_K", "RWM_POOL_ANCHOR", "RWM_THREE_TERM", "RWM_COMPOSED_CAP",
                       "RWM_HOLDDOWN_Q", "RWM_REFRESH_FLOOR_US", "RWM_DERIVED_SWEEP", "RWM_REPAIR_WAIT", "RWM_PROACTIVE_PACER", "RWM_REASM_BDP")
ABORT_TOKENS = ("ABORT-LOCK", "ABORT-CRLF", "ABORT-SHA", "ABORT-BIN", "ABORT-SENTINEL-UNWRITABLE", "ABORT-SMOKE")


def key(cell, store):
    return f"{cell}@{store}"


def plan38(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order: six blocks (rep-major), cells in table order, the two arms rotated
    by block (MAIN first on even blocks)."""
    if smoke:
        return list(SMOKE38)
    out = []
    for b, (seed, rep) in enumerate(BLOCKS38):
        for cell, store in CELLS38:
            arms = ARMS if b % 2 == 0 else ARMS[::-1]
            out += [(cell, store, a, seed, rep) for a in arms]
    return out


def base_position(b):
    """DECISION (reported): where BASE sits among the two ladder arms in block b. MAIN and WIRE keep §38's order (MAIN
    first on even blocks), so the plan minus BASE is plan38() exactly; BASE takes position b mod 3 (front, middle, back),
    twice each over the six blocks."""
    return b % 3


def plan41(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order: plan38() plus BASE at BASE_CELLS."""
    if smoke:
        return list(SMOKE41)
    out = []
    for b, (seed, rep) in enumerate(BLOCKS38):
        for cell, store in CELLS38:
            arms = list(ARMS if b % 2 == 0 else ARMS[::-1])
            if (cell, store) in BASE_CELLS:
                arms.insert(base_position(b), "BASE")
            out += [(cell, store, a, seed, rep) for a in arms]
    return out


def plan41c(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 47, the registered design: BASE 12 and CAND 12 at every cell, one interleaved session,
    6 + 6 per seed per arm). Twelve groups (seed, rep), rep-major, seed 42 before 7; per group and cell the pair BASE, CAND (even groups) or CAND,
    BASE (odd groups), so each arm leads half the groups; cells in table order c1s, c1d, c2, c8 inside a group."""
    if smoke:
        return list(SMOKE41C)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS41C):
        for cell, store in GUARD_CELLS:
            for a in (["BASE", "CAND"] if g % 2 == 0 else ["CAND", "BASE"]):
                out.append((cell, store, a, seed, rep))
    return out


def plan41d(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 41d): plan 41c's 96 rows in plan 41c's order (the sizes and the clause set differ, not the design);
    the smoke is plan 41c's two rows plus one 600 MB CAND row at c8."""
    return list(SMOKE41D) if smoke else plan41c()


def plan48(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 48b): plan 41c's twelve groups and pair rotation (BASE,CAND on even groups, CAND,BASE on odd),
    cells in the order c2, c1s, c8, c1d; the smoke is one CAND row then one BASE row at c8."""
    if smoke:
        return list(SMOKE48)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS41C):
        for cell, store in CELLS48:
            for a in (["BASE", "CAND"] if g % 2 == 0 else ["CAND", "BASE"]):
                out.append((cell, store, a, seed, rep))
    return out


# ── status 52: the c8 recovery levers (plan 52), REPORTED ONLY, after the guard. c8-100 at 600 MB; BASE / CAND / W0 / W05 / WDER, n = 6 each (seeds 42, 7 x 3 reps) ──
REPORT_CELL52 = "c8-100"
BYTES52 = 600000000
ARMS52 = ("BASE", "CAND", "W0", "W05", "WDER")
# The three diagnostic arms run BASE's binary: W0 = RWM_PLACE_WDIV=0, W05 = RWM_PLACE_WDIV=0.5, WDER = RWM_PLACE_WDIV_DERIVED=1 (nothing else set).
W_ARMS = {"W0": ("0", None), "W05": ("0.5", None), "WDER": (None, "1")}       # arm -> (RWM_PLACE_WDIV value, RWM_PLACE_WDIV_DERIVED value)
BLOCKS52 = [(sd, rp) for rp in range(1, 4) for sd in ("42", "7")]               # 6 groups, rep-major, seed 42 before 7
EXPECT_ROWS52 = len(ARMS52) * len(BLOCKS52)                                    # 30
SMOKE52 = [(REPORT_CELL52, "def", a, "42", 1) for a in ("W0", "W05", "WDER")]   # unscored witness rows: one per env arm (BASE / CAND witnesses ride the guard's smoke)
for _a in W_ARMS:
    sp.ARM_SPEC[_a] = ("window", "Rlc", "bulk", "ACTIVE")


def plan52(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 52): six groups (seed, rep), rep-major, seed 42 before 7; inside a group the five arms in a
    rotation (group g starts at arm g mod 5), so every arm leads and none always follows the same neighbour."""
    if smoke:
        return list(SMOKE52)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS52):
        k = g % len(ARMS52)
        out += [(REPORT_CELL52, "def", a, seed, rep) for a in ARMS52[k:] + ARMS52[:k]]
    return out


# ── status 53: stale gap reports under lever B (plan 53), REPORTED ONLY, no guard. Two blocks in one ledger, each rotated per group. ──
# c8-100 at 600 MB: BASE, CAND, CANDS (CAND + RWM_RECOV_SNAPVER=1), BASES (BASE + RWM_RECOV_SNAPVER=1), CW0 (CAND + RWM_PLACE_WDIV=0), n = 6 each.
# c1d-400 at 5 GB (section 48's size): BASE 12, CAND 12, CANDS 6.
CELL53_C8, CELL53_C1D = REPORT_CELL52, "c1d-400"
BYTES53 = {CELL53_C8: BYTES52, CELL53_C1D: 5000000000}
ARMS53_C8 = ("BASE", "CAND", "CANDS", "BASES", "CW0")
ARMS53_C1D = ("BASE", "CAND", "CANDS")
ARMS53 = ARMS53_C8
# arm -> (binary: BASE | CAND, RWM_RECOV_SNAPVER value or None, RWM_PLACE_WDIV value or None); the battery's arm table is the shell copy (test_snap53 asserts it).
ARM_ENV53 = {"BASE": ("BASE", None, None), "CAND": ("CAND", None, None), "CANDS": ("CAND", "1", None), "BASES": ("BASE", "1", None), "CW0": ("CAND", None, "0")}
CANDS_REPS = (1, 3, 5)                                             # the c1d groups that carry a CANDS row: 3 per seed
SMOKE53 = [(CELL53_C8, "def", a, "42", 1) for a in ARMS53_C8] + [(CELL53_C1D, "def", a, "42", 1) for a in ARMS53_C1D]
for _a in ("CANDS", "BASES", "CW0"):
    sp.ARM_SPEC[_a] = ("window", "Rlc", "bulk", "ACTIVE")
# ── status 54: the store-budget block (plan 54b), REPORTED ONLY. c8-100 at 600 MB; B2048 / B1024 / B640 on the BASE seat (cand54 = main + the snapshot-order law) and
# L2048 / L1024 / L640 on the CAND seat (levb54 = cand54 + lever B), RWM_STORE_PATH_POOL = default / 1024 / 640; n = 6 per arm, rotated per group, no replacement. ──
CELL54B = REPORT_CELL52
ARMS54B = ("B2048", "B1024", "B640", "L2048", "L1024", "L640")
# arm -> (binary seat BASE | CAND, the requested RWM_STORE_PATH_POOL); the controls set nothing (the default 2048). The battery's arm table is the shell copy (test_pool54 asserts it).
ARM_POOL54 = {"B2048": ("BASE", 2048), "B1024": ("BASE", 1024), "B640": ("BASE", 640), "L2048": ("CAND", 2048), "L1024": ("CAND", 1024), "L640": ("CAND", 640)}
SMOKE54B = [(CELL54B, "def", a, "42", 1) for a in ARMS54B]
for _a in ARMS54B:
    sp.ARM_SPEC[_a] = ("window", "Rlc", "bulk", "ACTIVE")
# the binary family whose witnesses apply to an arm: W0 / W05 / WDER / BASES run BASE's binary, CANDS / CW0 run CAND's; the block's B* arms are the BASE seat, L* the CAND seat
AFAM = {**{a: "BASE" for a in W_ARMS}, "BASES": "BASE", "CANDS": "CAND", "CW0": "CAND", **{a: v[0] for a, v in ARM_POOL54.items()}}


def _rotate(arms, g):
    k = g % len(arms)
    return list(arms[k:]) + list(arms[:k])


def plan53(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 53): the c8 block (plan 52's six groups, the five arms rotated by group) then the c1d block (plan 41c's twelve
    groups, rep-major, seed 42 before 7; each group holds BASE and CAND, plus CANDS where rep is in CANDS_REPS, rotated by group)."""
    if smoke:
        return list(SMOKE53)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS52):
        out += [(CELL53_C8, "def", a, seed, rep) for a in _rotate(ARMS53_C8, g)]
    for g, (seed, rep) in enumerate(BLOCKS41C):
        arms = ARMS53_C1D if rep in CANDS_REPS else ARMS53_C1D[:2]
        out += [(CELL53_C1D, "def", a, seed, rep) for a in _rotate(arms, g)]
    return out


def expect_rows53():
    return len(plan53())


def plan54b(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 54, the block): six groups (seed, rep), rep-major, seed 42 before 7; inside a group the six arms in a rotation
    (group g starts at arm g mod 6), so every arm leads once and no arm always follows the same neighbour. 36 rows, no replacement."""
    if smoke:
        return list(SMOKE54B)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS52):
        out += [(CELL54B, "def", a, seed, rep) for a in _rotate(ARMS54B, g)]
    return out


def expect_rows54b():
    return len(plan54b())


# ── status 56: the store-pool sweep (plan 56), REPORTED ONLY, no build, ONE seat (current main is both the pin and the candidate). Three cells in blocks c8 -> c2 -> c1s, each
# a Latin-square rotation of its pools per replicate (replicate k: seed 42 for even k, 7 for odd; rep = k + 1), then the one RWM_SUCC_DUMP row. Arm "P<pool>" sets
# RWM_STORE_PATH_POOL=<pool> (nothing at the shipped 2048); "P<pool>D" is the same pool plus RWM_SUCC_DUMP=1. pool56_score.py reads these constants. ──
CELLS56 = ("c8-100", "c2-100", "c1s-400")
POOLS56 = {"c8-100": (640, 384, 256, 160, 112, 80), "c2-100": (2048, 384, 256, 192, 160, 128), "c1s-400": (2048, 512, 1024, 768, 384)}
CONTROL56 = {"c8-100": 640, "c2-100": 2048, "c1s-400": 2048}               # the c8 control is the pool of section 54b's B640; c2 / c1s the shipped pool
N56 = {"c8-100": {p: 4 for p in POOLS56["c8-100"]}, "c2-100": {p: 3 for p in POOLS56["c2-100"]},
       "c1s-400": {2048: 9, 512: 9, 1024: 3, 768: 3, 384: 3}}
NLIVE56 = {"c8-100": 2, "c2-100": 1, "c1s-400": 1}                          # live paths = the ceiling's N: the realised cap is max(N * pool, floor)
BYTES56 = {"c8-100": 600000000, "c2-100": 600000000, "c1s-400": 5000000000}
DUMP_ARM56, DUMP_CELL56, DUMP_REP56, DUMP_MIN_RECORDS56 = "P640D", "c8-100", 5, 100000
REPS_CAP56 = None                                                            # test_stubrun's fast mode caps the replicates per cell (None = the registered design)
SMOKE56 = [(c, "def", "P%d" % min(POOLS56[c]), "42", 1) for c in CELLS56] + [(DUMP_CELL56, "def", DUMP_ARM56, "42", 1)]
for _c in CELLS56:
    for _p in POOLS56[_c]:
        sp.ARM_SPEC["P%d" % _p] = ("window", "Rlc", "bulk", "ACTIVE")
        AFAM["P%d" % _p] = "CAND"
sp.ARM_SPEC[DUMP_ARM56] = ("window", "Rlc", "bulk", "ACTIVE")
AFAM[DUMP_ARM56] = "CAND"


def arm_pool56(arm):
    """-> (pool, dump) of an arm name `P<pool>` / `P<pool>D`; (None, False) for any other."""
    m = re.fullmatch(r"P(\d+)(D?)", arm or "")
    return (int(m.group(1)), m.group(2) == "D") if m else (None, False)


def plan56(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 56): per cell, replicate k = 0.. holds every pool with n > k, rotated by k (a cyclic Latin square), seed 42 / 7 alternating;
    the pools with the larger n (c1s 2048 and 512) therefore take the extra replicates at the block's end, rotated; the SUCC_DUMP row last. 70 rows. A VOID pool echo or a short dump
    is replaced once by the battery (replace56), which adds a row to the ledger, not to this table."""
    if smoke:
        return list(SMOKE56)
    out = []
    for cell in CELLS56:
        nmax = max(N56[cell].values())
        for k in range(nmax if REPS_CAP56 is None else min(nmax, REPS_CAP56)):
            act = ["P%d" % p for p in POOLS56[cell] if N56[cell][p] > k]
            j = k % len(act)
            out += [(cell, "def", a, "42" if k % 2 == 0 else "7", k + 1) for a in act[j:] + act[:j]]
    out.append((DUMP_CELL56, "def", DUMP_ARM56, "42", DUMP_REP56))
    return out


def expect_rows56():
    return len(plan56())


def is_pool_void56(row):
    """A VOID by the pool witness (the [GATES] echo or pool_per_path disagrees with the request): the only echo failure the plan replaces."""
    return any(x.startswith(("gate-pool", "pool_per_path")) for x in row.get("problems") or [])


def replace56(ledger, cell, arm, seed, rep):
    """Battery helper (`place38_parse.py replace56 <ledger> <cell> <arm> <seed> <rep>`): prints the reason ('pool-echo' / 'dump-short') and returns 0 iff the slot's rows so far are
    exactly one and that row is replaceable (status 56: VOID pool echo, or the SUCC_DUMP row under DUMP_MIN_RECORDS56 records); prints nothing and returns 1 otherwise (once only)."""
    rows, _ = rows_of([ledger])
    mine = [r for r in rows if (r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep"))) == (cell, arm, str(seed), str(rep))]
    if len(mine) != 1:
        return 1
    r = mine[0]
    if is_pool_void56(r):
        print("pool-echo")
        return 0
    if arm_pool56(arm)[1] and r.get("status") != "VOID-ONDISK" and ((r.get("succdump") or {}).get("records") or 0) < DUMP_MIN_RECORDS56:
        print("dump-short")
        return 0
    return 1


def row_problems56(arm, cell, cli, srv, sha=None, sha_cand=None):
    """Plan 56's row witnesses: the pool on both ends (a reduced pool echoing 2048 is a failure; the shipped 2048 arms echo 2048), the dump gate (RWM_SUCC_DUMP=1 on both ends of
    the dump arm and nowhere else), and the one seat's binary (LD_SHA)."""
    import pool54_score
    pool, dump = arm_pool56(arm)
    if pool is None or pool not in POOLS56.get(cell, ()):
        return [f"unknown-arm-{arm}-at-{cell}"]
    p = []
    for side, lines in (("cli", cli), ("srv", srv)):
        tok, info = pool_echo56(lines)
        if tok != str(pool):
            p.append(f"gate-pool-{side}={tok} (want {pool})")
        if side == "cli" and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
        if side == "srv" and info is not None and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
        g = lc.gate_tok(lines, "RWM_SUCC_DUMP")
        if (dump and g != "1") or (not dump and g not in (None, "0")):
            p.append(f"gate-succ-dump-{side}={g} (want {'1' if dump else 'absent or 0'})")
    return p + pool54_score.sha_problems("CAND", sha, sha_cand, None)


def pool_echo56(lines):
    import pool54_score
    return pool54_score.pool_of(lines)


def succdump_stats(lines):
    """The raw successor dump of a log: {records: sum of the `[SUCCDUMP] n=` batches, bytes: the lines' size, capped: the `[SUCCDUMP-CAP] dumped=` value or None}."""
    rec = byt = 0
    capped = None
    for ln in lines or []:
        m = re.search(r"\[SUCCDUMP\] n=(\d+) d=", ln)
        if m:
            rec += int(m.group(1))
            byt += len(ln.encode("utf-8", "replace")) + 1
        m = re.search(r"\[SUCCDUMP-CAP\] dumped=(\d+)", ln)
        if m:
            capped = int(m.group(1))
    return {"records": rec, "bytes": byt, "capped": capped}


# ── status 57a / 57b: the emission-burst block at c1s (plan 57a) and the c1d pool sweep (plan 57b), REPORTED ONLY, no build, ONE seat (plan 56's shape). pool57_score.py reads these. ──
# 57a arm tokens are hyphen-free (the arm rides in file names and ledger headers); pool57_score.LABEL57A gives the registered display names B64-512 / B64-448 / B256-512.
CELL57A, CELL57B = "c1s-400", "c1d-400"
ARM57A = {"B64_512": (512, 64), "B64_448": (448, 64), "B256_512": (512, 256)}      # arm -> (RWM_STORE_PATH_POOL, RWM_EMIT_BURST); both are set on every 57a row
ORDER57A = ("B64_512", "B64_448", "B256_512")
CONTROL57A, TEST57A = "B64_512", "B256_512"
N57A = 21
# 57b: arm P<pool> is the per-path pool (the shipped 2048 sets nothing); W = 2 x pool at np = 2. The registered W list is 4096 (control) 1536 1024 768 512 384.
POOLS57B = (2048, 768, 512, 384, 256, 192)
CONTROL57B = 2048
N57B = 5
BURST57B = 64                                                          # RWM_EMIT_BURST is not varied in 57b: the [GATES] echo must read the shipped 64 on both ends
NLIVE57 = {"c1s-400": 1, "c1d-400": 2}
BYTES57 = {"c1s-400": 5000000000, "c1d-400": 5000000000}
REPS_CAP57 = None                                                      # test_stubrun's fast mode caps the replicates (None = the registered design)
SMOKE57A = [(CELL57A, "def", "B256_512", "42", 1)]
SMOKE57B = [(CELL57B, "def", "P192", "42", 1), (CELL57B, "def", "P2048", "42", 1)]
for _a in ARM57A:
    sp.ARM_SPEC[_a] = ("window", "Rlc", "bulk", "ACTIVE")
    AFAM[_a] = "CAND"
for _p in POOLS57B:
    sp.ARM_SPEC["P%d" % _p] = ("window", "Rlc", "bulk", "ACTIVE")
    AFAM["P%d" % _p] = "CAND"


def arm_knobs57(plan, arm):
    """-> (pool, burst) an arm requests under plan 57a / 57b; (None, None) for an arm the plan does not run."""
    if plan == "57a":
        return ARM57A.get(arm, (None, None))
    pool = arm_pool56(arm)[0] if not arm_pool56(arm)[1] else None
    return (pool, BURST57B) if pool in POOLS57B else (None, None)


def plan57a(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 57a): n = 21 replicates, each holding the three arms rotated by the replicate (a cyclic Latin square), seed 42 / 7 alternating
    (rep = k + 1). 63 rows."""
    if smoke:
        return list(SMOKE57A)
    out = []
    for k in range(N57A if REPS_CAP57 is None else min(N57A, REPS_CAP57)):
        j = k % len(ORDER57A)
        out += [(CELL57A, "def", a, "42" if k % 2 == 0 else "7", k + 1) for a in ORDER57A[j:] + ORDER57A[:j]]
    return out


def plan57b(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 57b): n = 5 replicates of the six pools (control first), rotated by the replicate, seed 42 / 7 alternating. 30 rows."""
    if smoke:
        return list(SMOKE57B)
    arms = ["P%d" % p for p in POOLS57B]
    out = []
    for k in range(N57B if REPS_CAP57 is None else min(N57B, REPS_CAP57)):
        j = k % len(arms)
        out += [(CELL57B, "def", a, "42" if k % 2 == 0 else "7", k + 1) for a in arms[j:] + arms[:j]]
    return out


def plan57(plan, smoke=False):
    return plan57a(smoke) if plan == "57a" else plan57b(smoke)


def expect_rows57(plan):
    return len(plan57(plan))


def echo57_problems(plan, arm, cell, cli, srv, sha=None, sha_cand=None):
    """Plan 57's row witnesses: the pool AND the burst in [GATES] on both ends (a reduced pool echoing 2048 or a burst echoing 64 on the test arm is a failure), pool_per_path as plan 56,
    no successor dump, and the one seat's binary."""
    import pool54_score
    pool, burst = arm_knobs57(plan, arm)
    if pool is None:
        return [f"unknown-arm-{arm}-at-{cell}"]
    p = []
    for side, lines in (("cli", cli), ("srv", srv)):
        tok, info = pool_echo56(lines)
        if tok != str(pool):
            p.append(f"gate-pool-{side}={tok} (want {pool})")
        if side == "cli" and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
        if side == "srv" and info is not None and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
        g = lc.gate_tok(lines, "RWM_EMIT_BURST")
        if g != str(burst):
            p.append(f"gate-burst-{side}={g} (want {burst})")
        g = lc.gate_tok(lines, "RWM_SUCC_DUMP")
        if g not in (None, "0"):
            p.append(f"gate-succ-dump-{side}={g} (want absent or 0)")
    return p + pool54_score.sha_problems("CAND", sha, sha_cand, None)


def is_echo_void57(row):
    """A VOID by the pool or burst witness: the only failure plan 57 replaces (once)."""
    return any(x.startswith(("gate-pool", "pool_per_path", "gate-burst")) for x in row.get("problems") or [])


def replace57(ledger, cell, arm, seed, rep):
    """Battery helper (`place38_parse.py replace57 <ledger> <cell> <arm> <seed> <rep>`): prints 'echo' and returns 0 iff the slot's rows so far are exactly one and that row is VOID by the
    pool / burst echo (status 57a: otherwise VOID and replaced once); returns 1 (prints nothing) otherwise."""
    rows, _ = rows_of([ledger])
    mine = [r for r in rows if (r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep"))) == (cell, arm, str(seed), str(rep))]
    if len(mine) == 1 and is_echo_void57(mine[0]):
        print("echo")
        return 0
    return 1


def check57(plan, path):
    """rc 0 iff the battery finished and the ledger holds a row for every slot of the plan's table (a replaced slot has two rows, only the first of which is VOID)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    n = expect_rows57(plan)
    slots = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan57(plan)}
    ok = "LD-BATTERY-DONE" in t and slots == want
    print(f"CHECK{plan.upper()} done={'LD-BATTERY-DONE' in t} slots={len(slots & want)}/{n} rows={len(rows)} extra={len(slots - want)}")
    return 0 if ok else 1


# ── status 59: the evicting-seat m-bar readout (plan 59), REPORTED ONLY, no build, ONE seat (plan 56 / 57's shape). mbar59_score.py reads these. ──
# c2-100 at 600 MB, arm EVICT = the Realtime hint with NO --window-reliable (RWM_C_RELIABLE=0 in perf_rwm_c.sh) on the shipped-default unified machine (RWM_UNIFIED defaults on: nothing set), n = 5 (seeds 42 / 7 / 42 / 7 / 42). There is no c3 cell:
# the L1 cells are c1s / c1d / c2 / c8 (c8 = c2 + c3 on TWO paths); a single-path c3 cell would be new and unsized (20 Mbit: 600 MB is 240 s before repair overhead).
CELL59, ARM59 = "c2-100", "EVICT"
BYTES59 = {"c2-100": 600000000}
SEEDS59 = ("42", "7", "42", "7", "42")
N59 = len(SEEDS59)
REPS_CAP59 = None                                                      # test_stubrun's fast mode caps the replicates (None = the registered design)
SMOKE59 = [(CELL59, "def", ARM59, "42", 1)]
sp.ARM_SPEC[ARM59] = ("window", "Rlc", "realtime", "ACTIVE")
AFAM[ARM59] = "CAND"                                                   # the one seat is the candidate binary (LD_SHA)
# The evicting seat's liveness (the [GATES] RWM_UNIFIED_SHED token, where a build still prints it, is not enough: it was echoed on a reliable row too; shed_on = !reliable, and it is never echoed as a token).
EVICT_PREFIX59 = ("evict-", "gate-unified")
SHED_ECHO59 = "unified overload shedding ACTIVE ("             # the sender's echo (net/mod.rs); the receiver's reads "... ACTIVE at receiver" and is reported, not required
RELIABLE_ECHO59 = "reliable window mode (retain until acked)"
REALTIME_ECHO59 = "RWM_UNIFIED: Realtime rides the RLC span machine"


def plan59(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status 59): n = 5 replicates of the one arm, seed 42 / 7 / 42 / 7 / 42. A replaced slot (replace59) adds a ledger row, not a table row."""
    if smoke:
        return list(SMOKE59)
    return [(CELL59, "def", ARM59, SEEDS59[k], k + 1) for k in range(N59 if REPS_CAP59 is None else min(N59, REPS_CAP59))]


def expect_rows59():
    return len(plan59())


def evict_problems59(cli, srv, sha=None, sha_cand=None):
    """Plan 59's row witnesses: the evicting seat armed on the sender (its echo, the shed gauge on [SPAN], RWM_UNIFIED=1 and RWM_UNIFIED_SHED=1 on both ends) and NOT the reliable window,
    the Realtime span-machine echo on both ends, and the one seat's binary. The evict-* / gate-unified problems VOID the row and are replaced once (replace59)."""
    import pool54_score
    p = []
    if not any(SHED_ECHO59 in ln for ln in cli):
        p.append("evict-sender-shed-echo-missing")
    if any(RELIABLE_ECHO59 in ln for ln in cli) or any(RELIABLE_ECHO59 in ln for ln in srv):
        p.append("evict-reliable-echo-present")
    if not any(" shed=" in ln and "[SPAN]" in ln for ln in cli):
        p.append("evict-no-shed-gauge-on-span")
    for side, lines in (("cli", cli), ("srv", srv)):
        for g in ("RWM_UNIFIED", "RWM_UNIFIED_SHED"):
            v = lc.gate_tok(lines, g)
            # The tokens were deleted from the engine (untangle U6; always on): a build without them reads absent = 1,
            # a BASE seat that still prints them must read 1.
            if v not in (None, "1"):
                p.append(f"gate-unified-{g}-{side}={v} (want 1)")
        if not any(REALTIME_ECHO59 in ln for ln in lines):
            p.append(f"no-realtime-echo-{side}")
    return p + pool54_score.sha_problems("CAND", sha, sha_cand, None)


def is_evict_problem59(x):
    return x.startswith(EVICT_PREFIX59)


def is_evict_void59(row):
    """A VOID by the liveness witnesses: the only failure plan 59 replaces (once)."""
    return any(is_evict_problem59(x) for x in row.get("problems") or [])


def replace59(ledger, cell, arm, seed, rep):
    """Battery helper (`place38_parse.py replace59 <ledger> <cell> <arm> <seed> <rep>`): prints 'evict-liveness' and returns 0 iff the slot's rows so far are exactly one and that row is VOID
    by the evicting-seat liveness witnesses; returns 1 (prints nothing) otherwise (once only)."""
    rows, _ = rows_of([ledger])
    mine = [r for r in rows if (r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep"))) == (cell, arm, str(seed), str(rep))]
    if len(mine) == 1 and is_evict_void59(mine[0]):
        print("evict-liveness")
        return 0
    return 1


def check59(path):
    """rc 0 iff the battery finished and the ledger holds a row for every slot of the table (a replaced slot has two rows, only the first of which is VOID)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    slots = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan59()}
    ok = "LD-BATTERY-DONE" in t and slots == want
    print(f"CHECK59 done={'LD-BATTERY-DONE' in t} slots={len(slots & want)}/{expect_rows59()} rows={len(rows)} extra={len(slots - want)}")
    return 0 if ok else 1


# ── status 60: the store law's gauge session (plans 60a / 60b), tables and witnesses in plan60.py, readouts in s60_score.py. The arms G<W> / C<W> (bulk) ride the candidate binary family;
# EVICT (plan 59's evicting seat, registered above) is shared. ──
import plan60  # noqa: E402  (plan60 imports this module lazily, inside functions)
for _a60 in plan60.all_arms():
    sp.ARM_SPEC.setdefault(_a60, ("window", "Rlc", "realtime" if _a60 == plan60.EVICT_ARM else "bulk", "ACTIVE"))
    AFAM.setdefault(_a60, "CAND")
# ── status 70 (plan 70a): P<pool> / RP<pool> at c8-100 on main's one binary (stage C withdrawn) (tables and witnesses in plan70.py, readouts in s70_score.py) ──
import plan70  # noqa: E402
for _a70 in plan70.all_arms():
    sp.ARM_SPEC.setdefault(_a70, ("window", "Rlc", "bulk", "ACTIVE"))
    AFAM.setdefault(_a70, "CAND")
# ── status 64 (F2's merge guard): stage R's arms RB (BASE's binary) and RC (CAND's), Realtime; the witnesses and labels are plan64.py's ──
import plan64  # noqa: E402
for _a64 in plan64.ARMS_R:
    sp.ARM_SPEC.setdefault(_a64, ("window", "Rlc", "realtime", "ACTIVE"))
    AFAM.setdefault(_a64, plan64.SEAT_OF[_a64])
# ── status 61: the c3 sweep (plans 61a / 61b), tables and witnesses in plan61.py, readouts in s61_score.py. The arms G<W> (bulk) ride the candidate binary family. ──
import plan61  # noqa: E402
for _a61 in plan61.all_arms():
    sp.ARM_SPEC.setdefault(_a61, ("window", "Rlc", "bulk", "ACTIVE"))
    AFAM.setdefault(_a61, "CAND")
# ── status 62: c3 at jitter 0 (plans 62r0 / 62a), tables and witnesses in plan62.py, readouts in s62_score.py. The arms G<W> / D<W> (bulk) ride the candidate binary family; the cell c3j0-25 is c3's shape with
# the jitter removed (lib.sh scenario c3j0), registered here beside stage3_parse's cells (its own CELLS list stays the historical one). ──
import plan62  # noqa: E402
for _a62 in plan62.all_arms():
    sp.ARM_SPEC.setdefault(_a62, ("window", "Rlc", "bulk", "ACTIVE"))
    AFAM.setdefault(_a62, "CAND")
sp.CELL_SPEC.setdefault(plan62.C3J0, ("c3j0", "c3j0", "single", 25000000))
sp.N_LEGS.setdefault(plan62.C3J0, 1)

# ── status 51, block E (plan 51e): PL / PM / U, the evicting seat with the spare-clamp gauge, paced (tables and witnesses in plan51e.py, readouts in s51e_score.py) ──
import plan51e  # noqa: E402
for _a51e in plan51e.all_arms():
    sp.ARM_SPEC.setdefault(_a51e, ("window", "Rlc", "realtime", "ACTIVE"))
    AFAM.setdefault(_a51e, "CAND")
# ── status 63 (F2 first contact): CONTROL rows (C<arm>) run the BASE seat's binary, CAND rows (F<arm>) the candidate's; the arm definitions are plan 51e's (plan63.py) ──
import plan63  # noqa: E402
for _a63 in plan63.all_arms():
    sp.ARM_SPEC.setdefault(_a63, ("window", "Rlc", "realtime", "ACTIVE"))
    AFAM.setdefault(_a63, "BASE" if _a63.startswith("C") else "CAND")
# ── status 68 (the hand-off gate, step 1): arms <B|R|G><cell code> (plan68.py); B runs the BASE seat's binary, R / G the CAND seat's; the carrier hint is the cell's ──
import plan68  # noqa: E402
for _a68 in plan68.all_arms():
    sp.ARM_SPEC.setdefault(_a68, ("window", "Rlc", plan68.arm_hint(_a68), "ACTIVE"))
    AFAM.setdefault(_a68, plan68.seat_of(_a68))
# ── status 51, block 51 (plan 51): H-B .. I4 (plan51.py's arm names); each arm's carrier hint is its ARM_SPEC[arm][2] (the pipe-echo witness), the 4th field is the estimator-cadence echo ──
import plan51  # noqa: E402
for _a51 in plan51.all_arms():
    sp.ARM_SPEC.setdefault(_a51, ("window", "Rlc", plan51.arm_hint(_a51), "ACTIVE"))
    AFAM.setdefault(_a51, "CAND")


def snapver_problems(arm, cli, srv):
    """Plan 53 witness: `RWM_RECOV_SNAPVER=<0|1>` is always echoed by a plan-53 binary, so an ABSENT token is a failure, not "off". CANDS / BASES read 1 on both ends, every other arm 0."""
    want = "1" if ARM_ENV53.get(arm, (None, None, None))[1] == "1" else "0"
    p = []
    for side, lines in (("cli", cli), ("srv", srv)):
        v = lc.gate_tok(lines, "RWM_RECOV_SNAPVER")
        if v != want:
            p.append(f"gate-snapver-{side}={v} (want {want})")
    return p


def wdiv_problems(arm, cli, srv):
    """Witnesses of the placement-diversity diagnostics (status 52), on both endpoints' last `[GATES]` line: `RWM_PLACE_WDIV=<v>` is echoed only when set (so BASE,
    CAND and WDER must NOT carry it; W0 must read 0 and W05 0.5, numerically: the engine prints 0 and 0.5), `RWM_PLACE_WDIV_DERIVED` reads 1 on WDER and is
    absent or 0 on every other arm. A binary that predates the gate has neither token: fine for the arms that want it off."""
    want_w, want_d = {**W_ARMS, "CW0": ("0", None)}.get(arm, (None, None))      # CW0 (status 53) = CAND's binary with RWM_PLACE_WDIV=0
    p = []
    for side, lines in (("cli", cli), ("srv", srv)):
        w, d = lc.gate_tok(lines, "RWM_PLACE_WDIV"), lc.gate_tok(lines, "RWM_PLACE_WDIV_DERIVED")
        if want_w is None:
            if w is not None:
                p.append(f"gate-wdiv-{side}={w} on {arm} (want absent)")
        else:
            try:
                ok = w is not None and float(w) == float(want_w)
            except ValueError:
                ok = False
            if not ok:
                p.append(f"gate-wdiv-{side}={w} (want {want_w})")
        if want_d == "1":
            if d != "1":
                p.append(f"gate-wdiv-derived-{side}={d} (want 1)")
        elif d not in (None, "0"):
            p.append(f"gate-wdiv-derived-{side}={d} on {arm} (want absent or 0)")
    return p


def plan41b(smoke=False):
    """[(cell, store, arm, seed, rep)] in run order (status §41b). Six groups, one per (seed, rep) of the 3 reps x 2 seeds; per
    group and cell four rows in the pattern BASE, MAIN, BASE, WIRE rotated by g mod 4 (so each arm meets each position). MAIN and
    WIRE run (seed, rep); the group's two BASE rows run (seed, rep) and (seed, rep + 3), so BASE covers 6 reps x 2 seeds."""
    if smoke:
        return list(SMOKE41B)
    out = []
    for g, (seed, rep) in enumerate(BLOCKS38):
        for cell, store in BASE_CELLS:
            k = g % 4
            nb = 0
            for a in ARMS41B[k:] + ARMS41B[:k]:
                r = rep
                if a == "BASE":
                    r, nb = (rep if nb == 0 else rep + 3), nb + 1
                out.append((cell, store, a, seed, r))
    return out


# ── readers ───────────────────────────────────────────────────────────────
_DIAG_T = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
_LEG = re.compile(r"\bp(\d+):infl=(\d+)/.*?rtt=(\d+)/wrtt=(\d+)/(?:.*?\bwpl_us=(\S+))?")
_ETA = re.compile(r"\[ETA\] site=sender .*?\bcold_r=(\S+) cold_ge=(\S+) .*?ref_fl=(\S+) w_cold=(\S+) (?:w_mv=(\S+) )?w_n=(\d+) w_calls=(\d+)")
_ETA_P = re.compile(r"\bp(\d+):n=\S+ drop=\S+ tau_us=\S+ e_p50=(\S+) e_p90=(\S+)")


def diag_lines(cli):
    """[(t, {leg: (infl, rtt_ms, wrtt_ms, wpl_us|None)})] for the client's [DIAG] lines that carry leg blocks. The
    leg blocks are split at ` p<i>:infl=` so a field of one leg is never read from the next."""
    out = []
    for ln in cli or []:
        m = _DIAG_T.match(ln)
        if not m:
            continue
        parts = re.split(r"(?= p\d+:infl=)", ln)
        legs = {}
        for part in parts[1:]:
            g = _LEG.search(part)
            if g:
                wpl = g.group(5)
                legs[int(g.group(1))] = (int(g.group(2)), int(g.group(3)), int(g.group(4)),
                                         int(wpl) if (wpl or "").isdigit() else None)
        if legs:
            out.append((float(m.group(1)), legs))
    return out


# ── status 47: per-path quinn cwnd against the cell's true BDP (a reported witness, never a void) ──
# BDP per leg = link rate x RTprop, RTprop = 2 x the scenario's one-way delay (lib.sh scenario table, no jitter, no queue):
#   c1 1 Gbit x 2 ms = 250 000 B;  c2 100 Mbit x 10 ms = 125 000 B;  c3 20 Mbit x 40 ms = 100 000 B.
# So c1s / c1d: 250 000 per leg; c2: 125 000; c8 (c2 + c3 legs): 125 000 and 100 000.
SCEN_LINK = {"c1": (1e9, 1), "c2": (1e8, 5), "c3": (2e7, 20)}      # rate bit/s, one-way ms
SCEN_LINK["c3j0"] = SCEN_LINK["c3"]                                  # status 62: c3 with the jitter removed (the same rate and delay)


def bdp_bytes(cell):
    """Per-leg BDP in bytes for a cell of stage3_parse.CELL_SPEC."""
    ca, cb, mode, _ = sp.CELL_SPEC[cell]
    legs = [ca, cb] if mode == "dual" else [ca]
    return [int(SCEN_LINK[s][0] / 8 * 2 * SCEN_LINK[s][1] / 1000) for s in legs]


_QCWND = re.compile(r"\bqcwnd=(\d+)")


def qcwnd_below_bdp(cli, cell):
    """The share of the measured run's [DIAG] lines (after the warm-up line, t >= 1 s) whose per-path `qcwnd` is below the cell's BDP:
    {"bdp": [...], "n": lines, "per_leg": [share...], "any": share of lines with at least one leg below}; None without data."""
    lines = list(cli or [])
    idx = [i for i, ln in enumerate(lines) if '"warmup":true' in ln]
    if idx:
        lines = lines[idx[-1] + 1:]
    try:
        bdp = bdp_bytes(cell)
    except KeyError:
        return None
    n, below, anyb = 0, [0] * len(bdp), 0
    for ln in lines:
        m = _DIAG_T.match(ln)
        if not m or float(m.group(1)) < WARM_S:
            continue
        cw = {}
        for part in re.split(r"(?= p\d+:infl=)", ln)[1:]:
            g, q = re.match(r" p(\d+):", part), _QCWND.search(part)
            if g and q:
                cw[int(g.group(1))] = int(q.group(1))
        if len(cw) < len(bdp):
            continue
        n += 1
        flags = [cw[i] < bdp[i] for i in range(len(bdp))]
        for i, f in enumerate(flags):
            below[i] += f
        anyb += any(flags)
    if not n:
        return None
    return {"bdp": bdp, "n": n, "per_leg": [b / n for b in below], "any": anyb / n}


def qcwnd_report(rows, arms, cells, out):
    """Reported only: per cell and arm the median [min-max] of the share of lines with qcwnd below the BDP, per leg and for any leg."""
    out("QCWND-BELOW-BDP (reported only): share of [DIAG] lines (measured run, t >= 1 s) whose per-path qcwnd < the cell's BDP; BDP per leg = link x 2 x one-way delay")
    for cell, store in cells:
        bd = bdp_bytes(cell)
        out(f"  {cell}@{store}: BDP per leg = {bd} B")
        for a in arms:
            rs = [r for r in rows if r["cell"] == cell and r["store"] == store and r["arm"] == a and r["status"] == "LIVE" and r.get("qcwnd_below")]
            if not rs:
                continue
            for i in range(len(bd)):
                v = [r["qcwnd_below"]["per_leg"][i] for r in rs]
                out(f"    {a:<5} leg{i}: share below {med_mm(v, 3)}")
            out(f"    {a:<5} any leg: share below {med_mm([r['qcwnd_below']['any'] for r in rs], 3)}")


def eta_last(cli):
    """The last `[ETA] site=sender` line -> {cold_r, cold_ge, ref_fl, w_cold, w_mv, w_n, w_calls, e_p50, e_p90}; None if absent."""
    last = None
    for ln in cli or []:
        if "[ETA] site=sender" in ln:
            last = ln
    if last is None:
        return None
    m = _ETA.search(last)
    if not m:
        return None
    # The promoted tree (status 41b, ADR-0073) prints `ref_fl= w_cold= w_n= w_calls=` with no `w_mv=` (it compared against the
    # deleted base): w_mv is then None. Both forms parse, so the committed 38 / 41 / 41b ledgers still score.
    d = {"cold_r": m.group(1), "cold_ge": m.group(2), "ref_fl": m.group(3), "w_cold": m.group(4), "w_mv": m.group(5),
         "w_n": int(m.group(6)), "w_calls": int(m.group(7)), "e_p50": {}, "e_p90": {}}
    for p in _ETA_P.finditer(last):
        d["e_p50"][int(p.group(1))], d["e_p90"][int(p.group(1))] = p.group(2), p.group(3)
    return d


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def lock_analysis(diag, shares):
    """Per leg: LOCKED iff the [TRUTH] egress share < 10 % and the median post-warm-up [DIAG] rtt >= 3 x the median wrtt
    (§38). -> {leg: {share, rtt_med, wrtt_med, locked}}"""
    out = {}
    legs = sorted({i for _, L in diag for i in L})
    for i in legs:
        post = [L[i] for t, L in diag if t >= WARM_S and i in L]
        rtt = lc.med([x[1] for x in post]) if post else None
        wrtt = lc.med([x[2] for x in post]) if post else None
        sh = shares.get(i)
        out[i] = {"share": sh, "rtt_med": rtt, "wrtt_med": wrtt,
                  "locked": bool(sh is not None and sh < LOCK_SHARE and rtt is not None and rtt >= LOCK_RATIO * max(wrtt, 1))}
    return out


def first_burst(diag, leg):
    """The first [DIAG] line that carries both legs: the leg's in-flight share and rtt, wrtt (the trigger's reading)."""
    for t, L in diag:
        if len(L) >= 2 and leg in L:
            tot = sum(v[0] for v in L.values())
            return {"t": t, "infl_share": (L[leg][0] / tot) if tot else None, "rtt": L[leg][1], "wrtt": L[leg][2]}
    return None


def idle_decay(diag):
    """Per leg, over post-warm-up lines with infl == 0: the largest wpl_us and the value one second later (nearest line
    within 0.2 s), reported only. -> {leg: {t, wpl_us, later}}"""
    out = {}
    post = [(t, L) for t, L in diag if t >= WARM_S]
    for i in sorted({i for _, L in post for i in L}):
        cand = [(L[i][3], t) for t, L in post if i in L and L[i][0] == 0 and L[i][3] is not None]
        if not cand:
            continue
        w, t0 = max(cand)
        later = [(abs(t - (t0 + 1.0)), L[i][3]) for t, L in post if i in L and L[i][3] is not None and abs(t - (t0 + 1.0)) < 0.2]
        out[i] = {"t": t0, "wpl_us": w, "later": min(later)[1] if later else None}
    return out


# ── ROW ───────────────────────────────────────────────────────────────────
def base_promoted():
    """BASE is main's binary. Main before `85c2295` (the historical pin 4926822) has no wire gauges; any later main
    (LD_BASE_SHA set to another sha, status 49 / 48b) carries the ADR-0073 promotion and prints them, like CAND."""
    if os.environ.get("LD_PLAN") in ("64", "65", "68", "68r", "68s", "68t", "68u", "68v"):
        # Status 68: BASE is main plus the [HOFF] gauge commit (4b245251), after the promotion; its seat is pinned by binary sha (LD_BIN_SHA_CONTROL), so the plan-68 rehearsal's BASE smoke row read WITNESS-FAIL (wire-gauges-on-BK2) without this.
        # Status 64 / 65 stage R: BASE is main before F2, i.e. AFTER the ADR-0073 promotion, by construction (their seats are pinned by binary sha, not by LD_BASE_SHA). Plan 64's launch happened to carry LD_BASE_SHA (main at launch);
        # plan 65 has none (a stage-R-only launch on prebuilt binaries), so without this line the historical-pin default read the promoted BASE's wire gauges as a violation (WITNESS-FAIL on every RB row).
        return True
    return not (os.environ.get("LD_BASE_SHA") or "4926822").startswith("4926822")   # empty = unset (run_all passes it through sudo)


def make_row(cell, arm, seed, rep, rc, wall_s, drv, cli, srv, cotenant=0, sha=None, store=None):
    store = store or os.environ.get("P38_STORE", "def")
    row = sp.make_row(cell, arm, seed, rep, rc, wall_s, drv, cli, srv, cotenant, absent_off=True)
    row["gates_absent"] = sorted(g for g in GATES_ABSENT_IS_OFF if lc.gate_tok(cli, g) is None or lc.gate_tok(srv, g) is None)
    row["bin_sha"], row["store"] = sha, store
    if os.environ.get("LD_ROW_BYTES"):
        row["bytes"] = int(os.environ["LD_ROW_BYTES"])           # plan 48: the row's own size (CPU/GB, scorer)
    nleg = sp.N_LEGS[cell]
    row["gate_wire_cli"], row["gate_wire_srv"] = lc.gate_tok(cli, "RWM_PLACE_WIRE"), lc.gate_tok(srv, "RWM_PLACE_WIRE")
    row["gate_wdiv_cli"], row["gate_wdiv_srv"] = lc.gate_tok(cli, "RWM_PLACE_WDIV"), lc.gate_tok(srv, "RWM_PLACE_WDIV")
    row["gate_wdiv_derived_cli"], row["gate_wdiv_derived_srv"] = lc.gate_tok(cli, "RWM_PLACE_WDIV_DERIVED"), lc.gate_tok(srv, "RWM_PLACE_WDIV_DERIVED")
    row["gate_snapver_cli"], row["gate_snapver_srv"] = lc.gate_tok(cli, "RWM_RECOV_SNAPVER"), lc.gate_tok(srv, "RWM_RECOV_SNAPVER")      # status 53
    row["gate_pool_cli"], row["gate_pool_srv"] = lc.gate_tok(cli, "RWM_STORE_PATH_POOL"), lc.gate_tok(srv, "RWM_STORE_PATH_POOL")        # status 54: the store knob's echo
    row["pool_info_cli"], row["pool_info_srv"] = (re.findall(r"pool_per_path=(\d+)", "\n".join(cli)) or [None])[-1], (re.findall(r"pool_per_path=(\d+)", "\n".join(srv)) or [None])[-1]
    afam = AFAM.get(arm, arm)                          # W0 / W05 / WDER / BASES run BASE's binary, CANDS / CW0 run CAND's: that family's witnesses apply to them
    row["gate_store"] = lc.gate_tok(cli, "RWM_STORE")
    cap = [m for m in (sl._SUMCAP.search(ln) for ln in cli) if m]
    row["sumcap_eng"] = int(cap[-1].group(2)) if cap else None
    dens = []
    for ln in cli:
        mt = sl._T.search(ln)
        if mt and float(mt.group(1)) >= WARM_S:
            mw = sl._WIN.search(ln)
            if mw:
                dens.append(int(mw.group(2)))
    row["win_den_min"], row["win_den_max"], row["win_n"] = (min(dens), max(dens), len(dens)) if dens else (None, None, 0)
    diag = diag_lines(cli)
    truth = lc.truth(drv)
    egress = {i: (truth.get(i) or {}).get("egress_dgrams") for i in range(nleg)}
    tot = sum(v for v in egress.values() if v)
    shares = {i: (v / tot if (v is not None and tot) else None) for i, v in egress.items()}
    row["shares"] = [shares[i] for i in range(nleg)]
    lk = lock_analysis(diag, shares)
    row["legs"] = [lk.get(i) for i in range(nleg)]
    row["locked"] = any(v["locked"] for v in lk.values())
    row["one_leg"] = nleg > 1 and (row["locked"] or any((s is not None and s < ONE_LEG_SHARE) for s in shares.values()))
    row["first_burst"] = first_burst(diag, nleg - 1) if nleg > 1 else None
    row["idle_decay"] = idle_decay(diag) if arm == "WIRE" else {}
    eta = eta_last(cli)
    row["eta"] = eta
    row["rtt_wrtt_med"] = [(lk.get(i) or {}).get("rtt_med") for i in range(nleg)]
    for i, v in rtp_floor(cli).items():
        row["rtp_floor_p%d" % i] = v
    for side, lines, win in (("cli", cli, "run=1"), ("srv", srv, "obj=1")):
        p99, mn, e = lag_E(lines, win)
        row[f"{side}_lag_p99_us"], row[f"{side}_lag_min_us"], row[f"{side}_lag_E"] = p99, mn, e
        row[f"{side}_lag_max_us"] = lag_max(lines, win)
    post = [(t, L) for t, L in diag if t >= WARM_S]
    row["qcwnd_below"] = qcwnd_below_bdp(cli, cell)
    # ── witnesses (a row is void otherwise) ──
    p = []
    want = "1" if arm == "WIRE" else "0"
    promoted = row["gate_wire_cli"] is None and row["gate_wire_srv"] is None
    if arm == "MAIN" and promoted:
        pass        # the gate is gone (promotion, ADR-0073): an absent token means "promoted", not a failed witness
    elif afam in ("BASE", "CAND"):
        # Main's own binary (BASE, §41) and the promoted build (CAND, §46) have no RWM_PLACE_WIRE: the token must be absent.
        if row["gate_wire_cli"] is not None or row["gate_wire_srv"] is not None:
            p.append(f"gate-place-wire={row['gate_wire_cli']}/{row['gate_wire_srv']} on {arm} (want absent)")
    elif row["gate_wire_cli"] != want or row["gate_wire_srv"] != want:
        p.append(f"gate-place-wire={row['gate_wire_cli']}/{row['gate_wire_srv']} (want {want})")
    if store == "def":
        if row["gate_store"] != "unset":
            p.append(f"gate-store={row['gate_store']} (want unset)")
    else:
        if row["gate_store"] != store:
            p.append(f"gate-store={row['gate_store']} (want {store})")
        if row["sumcap_eng"]:
            p.append(f"sumcap-eng={row['sumcap_eng']}")
        if row["win_n"] < 2:
            p.append(f"win-windows={row['win_n']}")
        elif row["win_den_min"] != int(store) or row["win_den_max"] != int(store):
            p.append(f"win-den-not-n={row['win_den_min']}..{row['win_den_max']}")
    if arm == "WIRE":
        if eta is None:
            p.append("no-eta-sender-line")
        elif eta["w_calls"] <= 0:
            p.append(f"w_calls={eta['w_calls']}")
        if nleg > 1:
            nums = [all(L[i][3] is not None for i in range(nleg) if i in L) and len(L) >= nleg for _, L in post]
            if not post or not all(nums):
                p.append("wpl_us-not-numeric-on-every-leg")
            else:
                close = sum(1 for _, L in post if all(abs(L[i][3] - 1000 * L[i][2]) <= WPL_TOL_US for i in range(nleg)))
                row["wpl_close_frac"] = close / len(post)
                if close / len(post) < WPL_FRAC:
                    p.append(f"wpl-within-1ms-of-wrtt={close}/{len(post)}")
            if eta is not None and eta["w_mv"] is not None and not (_f(eta["w_mv"]) or 0) > 0:
                p.append(f"w_mv={eta['w_mv']}")
    elif afam == "CAND" or (arm == "MAIN" and promoted) or (afam == "BASE" and base_promoted()):
        pass        # the promoted build prints wpl_us and the bind gauges always: reported, not a witness
    else:
        if any(L[i][3] is not None for _, L in diag for i in L):
            p.append(f"wpl_us-numeric-on-{arm}")
        if eta is not None and (eta["w_n"] or eta["w_calls"] or any(eta[k] != "-" for k in ("ref_fl", "w_cold", "w_mv"))):
            p.append(f"wire-gauges-on-{arm}")
    if os.environ.get("LD_PLAN") == "48":
        import bbr48_score          # lazy: bbr48_score imports this module
        row["b48"], p48 = bbr48_score.row_readouts(cli, srv, cell, arm)
        p.extend(p48)
    # Status 52: the placement-diversity env of each arm must be echoed as registered, on EVERY plan (BASE / CAND rows must not carry it).
    p.extend(wdiv_problems(arm, cli, srv))
    v2_void = None
    if os.environ.get("LD_PLAN") == "41d" and cell in BYTES41D:
        # Status 41d: the in-order delay readouts of a 600 MB row (c2 / c8). A completed row with under MIN_TICK_S of ticks, or with no usable tick, is VOID
        # (replaceable, re-run once); a DNF or a crash keeps its worst rank (below), so a candidate that dies early gets no free re-run.
        import place41b_score
        st = inorder_delay_stats(cli)
        row["inorder_mean"] = st["mean"] * 1e3 if st else None
        row["inorder_p95"] = st["p95"] * 1e3 if st else None             # reported only: quantised at the 250 ms tick, never scored
        row["inorder_n"] = st["n"] if st else 0
        row["tick_span_s"] = last_tick_s(cli)
        if row["tick_span_s"] < place41b_score.MIN_TICK_S:
            v2_void = f"short-row last-tick={row['tick_span_s']}s (< {place41b_score.MIN_TICK_S:g} s)"
        elif st is None:
            v2_void = "no-inorder-delay-tick"
    if os.environ.get("LD_PLAN") == "52":
        import tail52_score         # lazy: tail52_score imports this module only on its ledger side
        try:
            row["t52"] = tail52_score.row_metrics(cli, srv, drv, row.get("bytes"))
        except Exception as e:      # a reported readout never voids a row
            row["t52"], row["t52_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "53":
        p.extend(snapver_problems(arm, cli, srv))
        import snap53_score         # lazy, like tail52_score
        try:
            row["t53"] = snap53_score.row_metrics(cli, srv, drv, row.get("bytes"))
        except Exception as e:      # a reported readout never voids a row
            row["t53"], row["t53_error"] = None, f"{type(e).__name__}: {e}"
    w54 = []
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS54") == "1":
        # Status 54: the guard is plan 41d unchanged plus three liveness witnesses (bin_sha, the c8 hn collapse, [SNAPV] pt_st + tt_st = 0). Like the v2 VOID rule they never
        # apply to a DNF row, which keeps its worst rank.
        import pool54_score
        w54, row["w54"] = pool54_score.guard_witness(arm, cell, cli, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE"))
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS64") == "1":
        # Status 64, stage G: the F2 row witnesses (CAND: the reading and its failures; BASE: f2_void, expected None) and the seat's binary; the F2-FAIL status precedence is applied at the end (plan64.g_status).
        p.extend(plan64.g_row(row, arm, cli, srv, drv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE")))
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS67") in ("g1", "g2"):
        # Status 67, stage G1 / G2: plan 41d plus the seat's row witnesses (g1: the c8 gauge prints on S1 and on no B0 row; g2: pslot on S2, taper = 0, rr = 0 on every row); S06-FAIL (taper > 0 on an S2 row) is never replaced (s67_score.g_status).
        import s67_score
        p.extend(s67_score.g_row(row, arm, cli, srv, drv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE"), os.environ["LD_WITNESS67"]))
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS69") in ("g1", "g2", "g3"):
        # Status 69, stages G1 / G2: plan 41d plus the controller / gate / inert / null-clause witnesses (the 41d status stays WITNESS-FAIL; the registered label rides in row["void69"]); fs_over > 0 is row["stop69"], never a void.
        import s69_score
        p.extend(s69_score.g_row(row, arm, cli, srv, drv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE"), os.environ["LD_WITNESS69"]))
    if os.environ.get("LD_PLAN") in ("64", "65"):      # plan 65 is plan 64's stage R (status 65)
        # Status 64, stage R (Realtime at rho = 1): the pipe-echo witness, rho on both ends, the seat's binary and the F2 reading; the labels are applied at the end (plan64.rt_status).
        p.extend(plan64.rt_row(row, arm, cli, srv, drv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE")))
    if os.environ.get("LD_PLAN") == "54b":
        # Status 54, the block: the pool witness on both ends and the binary seat void a row; the readouts are reported only.
        import pool54_score
        p.extend(pool54_score.row_problems54b(arm, cli, srv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE")))
        row["sha_checked"] = pool54_score.sha_checked(ARM_POOL54.get(arm, (None,))[0], sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE"))
        try:
            row["t54"] = pool54_score.row_metrics(cli, srv, drv, row.get("bytes"), ARM_POOL54.get(arm, (None, None))[1])
        except Exception as e:      # a reported readout never voids a row
            row["t54"], row["t54_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "56":
        # Status 56, the sweep: the pool / dump witnesses and the seat's binary void a row (the pool echo is replaced once, by the battery); the readouts are reported only.
        import pool56_score
        p.extend(row_problems56(arm, cell, cli, srv, sha, os.environ.get("LD_SHA")))
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        row["succdump"] = {"cli": succdump_stats(cli), "srv": succdump_stats(srv)}
        row["succdump"].update({k: max(row["succdump"]["cli"][k] or 0, row["succdump"]["srv"][k] or 0) for k in ("records", "bytes")})
        try:
            row["t56"] = pool56_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm_pool56(arm)[0])
        except Exception as e:      # a reported readout never voids a row
            row["t56"], row["t56_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") in ("57a", "57b"):
        # Status 57a / 57b: the pool and burst echo (replaced once) and the seat's binary void a row; the readouts (pool56_score's t56 + pool57_score's t57) are reported only.
        import pool57_score
        plan57_ = os.environ["LD_PLAN"]
        p.extend(echo57_problems(plan57_, arm, cell, cli, srv, sha, os.environ.get("LD_SHA")))
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t56"], row["t57"] = pool57_score.row_metrics57(cli, srv, drv, row.get("bytes"), cell, arm_knobs57(plan57_, arm)[0])
        except Exception as e:      # a reported readout never voids a row
            row["t56"], row["t57"], row["t57_error"] = None, None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "59":
        # Status 59, the evicting seat: the liveness witnesses and the seat's binary void a row (replaced once, by the battery); the readouts are reported only. A Realtime row never prints the
        # reliable-window line stage3_parse's WIN_LINE asks for: it is cleared when both [PIPE] echoes read window / Rlc / realtime AND both ends echo the Realtime span machine (storelaw_parse's rule).
        import mbar59_score
        p.extend(evict_problems59(cli, srv, sha, os.environ.get("LD_SHA")))
        if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t59"] = mbar59_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, row.get("mbps"))
        except Exception as e:      # a reported readout never voids a row
            row["t59"], row["t59_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") in ("60a", "60b"):
        # Status 60: the RWM_SLAW / RWM_DIAG echo on both ends, the pool echo, the evicting seat's liveness and the seat's binary void a row (replaced once, by the battery); the gauge's readouts
        # (s60_score.row_metrics) are reported / scored later and never void a row. An EVICT row is Realtime and never prints the reliable-window line (as plan 59 above).
        import s60_score
        p.extend(plan60.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA")))
        if arm == plan60.EVICT_ARM and (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t60"] = s60_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"))
        except Exception as e:      # a reported readout never voids a row
            row["t60"], row["t60_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "70a":
        # Status 70: the [GATES] / controller / [FWDENV] witnesses and the seat's binary void a row (re-run once at the end of its stage, by the battery); the readouts (s70_score.row_metrics) never void a row.
        import s70_score
        p.extend(plan70.row_problems(cell, arm, cli, srv, drv, sha, os.environ.get("LD_SHA")))
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t70"] = s70_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"), row.get("cpu_cli"), row.get("cpu_srv"), row.get("seconds"))
        except Exception as e:      # a reported readout never voids a row
            row["t70"], row["t70_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") in ("61a", "61b"):
        # Status 61: the echo witnesses of plan 60 at the c3 / c2 cells (plan61.row_problems) void a row (replaced once, by the battery); the readouts (t60 = s60_score.row_metrics, t61 = s61_score.row_extras)
        # are scored later and never void a row.
        import s60_score
        import s61_score
        p.extend(plan61.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA")))
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t60"] = s60_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"))
        except Exception as e:      # a reported readout never voids a row
            row["t60"], row["t60_error"] = None, f"{type(e).__name__}: {e}"
        try:
            row["t61"] = s61_score.row_extras(cli, srv, drv, cell)
        except Exception as e:
            row["t61"], row["t61_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") in ("62r0", "62a"):
        # Status 62: plan 61's echo witnesses at the c3j0 cell (plan62.row_problems, the dump gate included) void a row (replaced once, by the battery); the readouts are t60 (s60_score.row_metrics; a D arm
        # reads as its G arm: the dump changes nothing the gauge sees), t61 (s61_score.row_extras) and t62 (the live-netem witness and the RTT dump's coverage): scored later, never a void.
        import s60_score
        import s61_score
        import s62_score
        p.extend(plan62.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA")))
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        for key, fn in (("t60", lambda: s60_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, "G" + arm[1:] if arm[:1] == "D" else arm, row.get("mbps"))),
                        ("t61", lambda: s61_score.row_extras(cli, srv, drv, cell)), ("t62", lambda: s62_score.row_extras(cli, srv, drv, cell))):
            try:
                row[key] = fn()
            except Exception as e:      # a reported readout never voids a row
                row[key], row[key + "_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "51":
        # Status 51 block 51: the two-sided RWM_DELTA / RWM_DIAG echo, the emission-batching echo, the symbol-size and [CHI] witnesses and the one seat's binary void a row (replaced once, by the battery); a completed row
        # with its last tick before 30 s is VOID-SHORT (also replaced once); a DNF is kept and ranked worst. The readouts (s51_score.row_metrics) are reported / scored later and never void a row.
        import s51_score
        p.extend(plan51.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA"), row.get("bytes"), bool(row.get("dnf"))))
        if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")      # the HR arm (Realtime at rho = 1): a Realtime row never prints the reliable-window line (plan 59's rule, as plans 51e / 64 apply it); the §65 rows read WITNESS-FAIL on it without this
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        row["tick_span_s"] = last_tick_s(cli)
        if not row.get("dnf") and int(rc) == 0 and row["tick_span_s"] < plan51.MIN_ROW_S:
            v2_void = f"short-row last-tick={row['tick_span_s']}s (< {plan51.MIN_ROW_S:g} s)"
        try:
            row["t51"] = s51_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"))
        except Exception as e:      # a reported readout never voids a row
            row["t51"], row["t51_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "51e":
        # Status 51 block E: plan 59's liveness + RWM_SLAW / RWM_DIAG on both ends, the one seat's binary, the pacing witness (pace-*, section 5.2) and the gauge witnesses (spc-*, section 6.2) void a row (replaced once,
        # by the battery); the readouts (s51e_score.row_metrics) are reported only. A Realtime row never prints the reliable-window line (as plan 59 above).
        import s51e_score
        p.extend(plan51e.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA"), drv))
        if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA"))
        try:
            row["t51e"] = s51e_score.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"))
        except Exception as e:      # a reported readout never voids a row
            row["t51e"], row["t51e_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") == "63":
        # Status 63: only the seat's binary can void a row (plan63.row_problems); the F2 counters, the [SYMSZ] echoes and the warm-up outcome are READINGS (CONTROL is expected to fail: no VOID-F2 here).
        p.extend(plan63.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE")))
        if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA")) and bool(os.environ.get("LD_SHA_BASE"))
        try:
            row["t63"] = plan63.row_metrics(cli, srv, drv)
        except Exception as e:      # a reported readout never voids a row
            row["t63"], row["t63_error"] = None, f"{type(e).__name__}: {e}"
    if os.environ.get("LD_PLAN") in ("68", "68r", "68s", "68t", "68u", "68v"):
        # Status 68: only the seat's binary (and a paced cell's pacing echo) can void a row (plan68.row_problems); the gate token, the [HOFF] gauges and every readout are READINGS (s68_report.py): a failing GATE row is STOP68, never a void.
        import s68_report
        p.extend(plan68.row_problems(cell, arm, cli, srv, sha, os.environ.get("LD_SHA"), os.environ.get("LD_SHA_BASE")))
        if (row.get("pipe_cli") == ["window", "Rlc", "realtime"] and row.get("pipe_srv") == ["window", "Rlc", "realtime"]
                and any(REALTIME_ECHO59 in ln for ln in cli) and any(REALTIME_ECHO59 in ln for ln in srv) and "window-line-missing-on-window" in row["problems"]):
            row["problems"].remove("window-line-missing-on-window")
            if row["status"] == "WITNESS-FAIL" and not row["problems"]:
                row["status"] = "LIVE"
        row["sha_checked"] = bool(sha) and bool(os.environ.get("LD_SHA")) and bool(os.environ.get("LD_SHA_BASE"))
        try:
            row["t68"] = s68_report.row_metrics(cli, srv, drv, row.get("bytes"), cell, arm, row.get("mbps"), row=row)
        except Exception as e:      # a reported readout never voids a row
            row["t68"], row["t68_error"] = None, f"{type(e).__name__}: {e}"
    f2_why = lc.f2_void(list(cli) + list(srv) + list(drv)) if os.environ.get("LD_PLAN") in ("51", "51e") else None
    row["problems"].extend(p)
    if p and row["status"] == "LIVE":
        row["status"] = "WITNESS-FAIL"
    if f2_why and row["status"] in ("LIVE", "WITNESS-FAIL", "NO_DATA"):
        # F2 design section 8 step 9: a fail-closed tunnel voids its row (VOID-F2), it never reads as a DNF datum. Not an echo problem, so the battery does not replace it (the failure is deterministic).
        row["status"] = "VOID-F2"
        row["problems"].append("f2:" + f2_why)
    if v2_void and row["status"] == "LIVE" and not row.get("dnf"):
        row["status"] = "VOID-SHORT"
        row["problems"].append(v2_void)
    if w54 and row["status"] == "LIVE" and not row.get("dnf"):
        row["status"] = "WITNESS-FAIL"
        row["problems"].extend(w54)
    if os.environ.get("LD_PLAN") == "70a":
        plan70.final_status(row, cli)      # VOID-DNF / VOID-LEGDROP on a row the common rules left LIVE
    if os.environ.get("LD_ONDISK", "0") == "1":
        row["status"] = "VOID-ONDISK"
    if "_rt" in row:
        plan64.rt_status(row)
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS64") == "1":
        plan64.g_status(row)
    if os.environ.get("LD_PLAN") == "41d" and os.environ.get("LD_WITNESS67") in ("g1", "g2"):
        import s67_score
        s67_score.g_status(row)
    io = os.environ.get("LD_IO_FULL10")
    try:
        row["io_full10"] = float(io) if io not in (None, "") else None
    except ValueError:
        row["io_full10"] = None
    row["io_high"] = row["io_full10"] is not None and row["io_full10"] >= 20.0
    # §41: the per-row contention covariates, sampled by the battery before and after the invocation (never a void).
    for k, env in (("procs_before", "LD_PROCS_B"), ("procs_after", "LD_PROCS_A"), ("io_before", "LD_IO_B"), ("io_after", "LD_IO_A")):
        try:
            row[k] = float(os.environ[env])
        except (KeyError, ValueError):
            row[k] = None
    return row


# ── LEDGER ────────────────────────────────────────────────────────────────
def rows_of(paths):
    rows, tokens = [], []
    for path in paths:
        for ln in lc.read(path):
            if ln.startswith("P38ROW "):
                try:
                    rows.append(json.loads(ln[len("P38ROW "):]))
                except ValueError:
                    tokens.append("MALFORMED-P38ROW")
            for t in ABORT_TOKENS:
                if ln.startswith(t):
                    tokens.append(t)
    return rows, tokens


fmt = sp.fmt


def cell_rows(live, cell, store, arm):
    return [r for r in live if r["cell"] == cell and r["store"] == store and r["arm"] == arm]


def med_mm(v, nd=3):
    v = [x for x in v if x is not None]
    if not v:
        return "-"
    return f"{lc.med(v):.{nd}f} [{min(v):.{nd}f}-{max(v):.{nd}f}] n={len(v)}"


def clause_readings(xs, rs, cell, out, tag, name="WIRE", ref="MAIN"):
    """§21's pass rule of the WIRE rows `xs` against MAIN rows `rs` at one (cell, store): the readings and the list of
    WORSE clauses (feed moved and the DNF excess included)."""
    rel = S3_REL[cell]
    c = {}
    c["goodput"] = reading(vals(xs, "mbps"), vals(rs, "mbps"), rel["gp"], True, name, ref)
    c["cpu_cli/GB"] = reading(per_byte(xs, "cpu_cli"), per_byte(rs, "cpu_cli"), rel["cpu"], False, name, ref)
    c["cpu_srv/GB"] = reading(per_byte(xs, "cpu_srv"), per_byte(rs, "cpu_srv"), rel["cpu"], False, name, ref)
    for side in ("cli", "srv"):
        k = f"{side}_lag_E"
        rv = vals(rs, k)
        c[f"lag_E_{side}"] = reading(vals(xs, k), rv, spread_rel(rv), False, name, ref)
    feed_bad, feed_unread = [], []
    for i in range(sp.N_LEGS[cell]):
        k = "rtp_floor_p%d" % i
        rv = vals(rs, k)
        c[f"rtp_floor_p{i}"] = reading(vals(xs, k), rv, spread_rel(rv), False, name, ref)
        fk = "feed_ratio_p%d" % i
        fx, fr = lc.med(vals(xs, fk)), lc.med(vals(rs, fk))
        if fx is None or fr is None:
            feed_unread.append(i)
        elif not (fr / FEED_BAND <= fx <= fr * FEED_BAND):
            feed_bad.append(i)
        out(f"    FEED {tag} p{i} plc/truth {name}={fmt(fx, 3)} {ref}={fmt(fr, 3)} -> "
            + ("UNREAD" if fx is None or fr is None else ("SAME" if i not in feed_bad else "FEED-MOVED")))
    dr = (sum(1 for r in rs if r["dnf"]) / len(rs)) if rs else None
    dx = (sum(1 for r in xs if r["dnf"]) / len(xs)) if xs else None
    dnf_bad = dr is not None and dx is not None and dx - dr > DNF_THRESHOLD
    for k, (rd, det) in c.items():
        out(f"    CLAUSE {tag} {k}: {rd} {det}")
    worse = [k for k, (rd, _) in c.items() if rd == "WORSE"] + [f"feed_p{i}" for i in feed_bad] + (["dnf"] if dnf_bad else [])
    return c, worse, feed_unread


def share_clause(xs, rs, band):
    """SHARE-PRESERVED: the WIRE rows' median slow/second-leg share against the median of MAIN's non-LOCKED rows.
    -> (state, detail): state PRESERVED / MISSED / REPORTED (fewer than 2 non-LOCKED MAIN rows) / UNREAD"""
    ms = [r["shares"][-1] for r in rs if not r["locked"] and r["shares"][-1] is not None]
    ws = [r["shares"][-1] for r in xs if r["shares"][-1] is not None]
    if not ws:
        return "UNREAD", "WIRE has no share"
    wm = lc.med(ws)
    if len(ms) < 2:
        return "REPORTED", f"WIRE median {wm:.3f}; MAIN non-LOCKED rows {len(ms)} < 2: not gated"
    mm = lc.med(ms)
    ok = abs(wm - mm) <= SHARE_ABS or (band and mm > 0 and mm / SHARE_BAND <= wm <= mm * SHARE_BAND)
    return ("PRESERVED" if ok else "MISSED"), (f"WIRE median {wm:.3f} vs MAIN non-LOCKED median {mm:.3f} (n={len(ms)}); "
                                                f"{'|d| <= %.2f' % SHARE_ABS}{' or within [1/2, 2] x' if band else ''}")


# ── status §41: the BASE gate, matched-speed CPU/GB, contention (reported beside the ladder, never part of it) ──
def base_gate(live, out):
    """BASE gate: MAIN (the new binary, RWM_PLACE_WIRE unset) against BASE (main's own binary) must read WITHIN on every
    §21 clause at both BASE cells. Literal: TREND-* and BETTER are not WITHIN, VACUOUS / UNREAD are not a pass.
    -> (state, {cell@store: [non-passing items]}) with state PASS / FAIL / UNREADABLE (< MIN_LIVE rows in either arm)."""
    per, state = {}, "PASS"
    for cell, store in BASE_CELLS:
        k = key(cell, store)
        ms, bs = cell_rows(live, cell, store, "MAIN"), cell_rows(live, cell, store, "BASE")
        out(f"[BASE-GATE {k}]  live MAIN={len(ms)} BASE={len(bs)}")
        if len(ms) < MIN_LIVE or len(bs) < MIN_LIVE:
            per[k] = [f"< {MIN_LIVE} live rows (MAIN {len(ms)}, BASE {len(bs)})"]
            state = "UNREADABLE" if state == "PASS" else state
            out(f"  BASE-GATE {k}: UNREADABLE {per[k][0]}")
            continue
        c, worse, feed_unread = clause_readings(ms, bs, cell, out, "BASE-GATE " + k, "MAIN", "BASE")
        bad = [f"{n}={rd}" for n, (rd, _) in c.items() if rd != "WITHIN"]
        bad += [w for w in worse if w.startswith("feed_") or w == "dnf"]
        bad += [f"feed_p{i}=UNREAD" for i in feed_unread]
        per[k] = bad
        out(f"  BASE-GATE {k}: {'PASS' if not bad else 'FAIL ' + ', '.join(bad)}")
        if bad:
            state = "FAIL"
    return state, per


def matched_speed(live, out):
    """Reported: client / server CPU per GB of WIRE and MAIN rows within +-3 % of the pooled (WIRE + MAIN) median goodput
    at each cell; BASE rows in the same window are printed beside them where the cell has them."""
    for cell, store in CELLS38:
        k = key(cell, store)
        pool = [r for r in live if (r["cell"], r["store"]) == (cell, store) and r["arm"] in ARMS and r.get("mbps") is not None]
        med = lc.med([r["mbps"] for r in pool])
        if med is None:
            out(f"MATCHED-SPEED {k}: no rows")
            continue
        lo, hi = med * (1 - MATCH_BAND), med * (1 + MATCH_BAND)
        out(f"MATCHED-SPEED {k}: pooled WIRE+MAIN median goodput {med:.1f} Mbit/s (n={len(pool)}); window [{lo:.1f}, {hi:.1f}]")
        sel_ = {a: [r for r in cell_rows(live, cell, store, a) if r.get("mbps") is not None and lo <= r["mbps"] <= hi]
                for a in ("MAIN", "WIRE", "BASE")}
        for a in ("MAIN", "WIRE", "BASE"):
            if a == "BASE" and not cell_rows(live, cell, store, "BASE"):
                continue
            out(f"  {a}: n={len(sel_[a])} of {len(cell_rows(live, cell, store, a))}  goodput {mmm(vals(sel_[a], 'mbps'), 1)}  "
                f"client CPU/GB {mmm(per_byte(sel_[a], 'cpu_cli'))}  server CPU/GB {mmm(per_byte(sel_[a], 'cpu_srv'))}")
        for lab, kk in (("client", "cpu_cli"), ("server", "cpu_srv")):
            mx, mr = lc.med(per_byte(sel_["WIRE"], kk)), lc.med(per_byte(sel_["MAIN"], kk))
            out(f"  {lab} CPU/GB WIRE vs MAIN at matched speed: "
                + (f"{100 * (mx / mr - 1):+.1f} % (WIRE {mx:.3f}, MAIN {mr:.3f}; n={len(sel_['WIRE'])}/{len(sel_['MAIN'])})" if mx and mr else "not readable"))


def contention(live_or_all, out):
    """Reported: every c1s row's procs_running and io `full avg10`, before and after the invocation."""
    out("CONTENTION c1s-400@def, every row (status or not): arm seed rep status mbps | procs_running before/after | io full avg10 before/after")
    rs = sorted([r for r in live_or_all if r["cell"] == "c1s-400" and r["store"] == "def"],
                key=lambda r: (r["arm"], r["seed"], r["rep"]))
    for r in rs:
        out(f"  {r['arm']} s{r['seed']} r{r['rep']} {r['status']} mbps={fmt(r.get('mbps'), 1)} | procs_running {fmt(r.get('procs_before'), 0)}/{fmt(r.get('procs_after'), 0)}"
            f" | io {fmt(r.get('io_before'), 2)}/{fmt(r.get('io_after'), 2)}")


def score(paths, out=print, plan41=False):
    rows, tokens = rows_of(paths)
    live = [r for r in rows if r["status"] == "LIVE"]
    aborted = sorted({t for t in tokens if t in ABORT_TOKENS})
    if plan41:
        out("PLACE-WIRE BATTERY (status §41 = §38 + arm BASE) SCORE: MAIN = RWM_PLACE_WIRE unset, WIRE = RWM_PLACE_WIRE=1, one binary; "
            "BASE = main's own binary (4926822), reported beside the ladder")
    else:
        out("PLACE-WIRE BATTERY (status §38) SCORE: MAIN = RWM_PLACE_WIRE unset, WIRE = RWM_PLACE_WIRE=1, one binary")
    out(f"ROWS {len(rows)}/{EXPECT_ROWS41 if plan41 else EXPECT_ROWS38}; ABORT-TOKENS {' '.join(aborted) or 'none'}")
    out("STATUS-TABLE (every invocation row)")
    for st in ("LIVE", "NO_DATA", "VOID-RC", "VOID-COTENANT", "VOID-ONDISK", "CONTAMINATED", "WITNESS-FAIL"):
        out(f"  {st:<13} {sum(1 for r in rows if r['status'] == st)}")
    for r in rows:
        if r["status"] != "LIVE" or r.get("io_high"):
            out(f"  NONLIVE {r['cell']}@{r['store']} {r['arm']} s{r['seed']} rep{r['rep']} {r['status']} rc={r['rc']} "
                f"{' '.join(r['problems'])} io_full10={r.get('io_full10')}")
    out("")
    out("PER-ROW: cell@store arm seed rep status mbps share(slow/2nd) LOCKED one_leg rtt/wrtt(med per leg) w_mv w_calls")
    for r in sorted(rows, key=lambda r: ([k for k in CELLS38].index((r["cell"], r["store"])) if (r["cell"], r["store"]) in CELLS38 else 99,
                                          r["arm"], r["seed"], r["rep"])):
        e = r.get("eta") or {}
        out(f"  {key(r['cell'], r['store'])} {r['arm']} s{r['seed']} r{r['rep']} {r['status']} mbps={fmt(r.get('mbps'), 1)} "
            f"share={'/'.join(fmt(s, 3) for s in r.get('shares') or [])} locked={int(bool(r.get('locked')))} "
            f"one_leg={int(bool(r.get('one_leg')))} rtt/wrtt={'/'.join(fmt(x, 0) for x in r.get('rtt_wrtt_med') or [])} "
            f"w_mv={e.get('w_mv', '-')} w_calls={e.get('w_calls', '-')}")
    out("")
    res = {"cells": {}}
    unsc = []
    clause_by = {}
    for cell, store in CELLS38:
        k = key(cell, store)
        xs, rs = cell_rows(live, cell, store, "WIRE"), cell_rows(live, cell, store, "MAIN")
        out(f"[{k}]  live MAIN={len(rs)} WIRE={len(xs)}")
        if len(xs) < MIN_LIVE or len(rs) < MIN_LIVE:
            unsc.append(k)
        c, worse, feed_unread = clause_readings(xs, rs, cell, out, k)
        clause_by[k] = {"readings": {n: rd for n, (rd, _) in c.items()}, "worse": worse}
        nl = lambda a: sum(1 for r in a if r["locked"])  # noqa: E731
        out(f"  LOCKED MAIN {nl(rs)}/{len(rs)}  WIRE {nl(xs)}/{len(xs)}")
        out(f"  goodput MAIN {med_mm([r.get('mbps') for r in rs], 1)}  WIRE {med_mm([r.get('mbps') for r in xs], 1)}")
        if sp.N_LEGS[cell] > 1:
            out(f"  share (slow/second leg, egress) MAIN {med_mm([r['shares'][-1] for r in rs])}  WIRE {med_mm([r['shares'][-1] for r in xs])}")
        out(f"  worse={'+'.join(worse) or '-'}")
        out(f"  REPORT [LAG] raw p99 cli MAIN {mmm(vals(rs, 'cli_lag_p99_us'), 0)} WIRE {mmm(vals(xs, 'cli_lag_p99_us'), 0)}; "
            f"srv MAIN {mmm(vals(rs, 'srv_lag_p99_us'), 0)} WIRE {mmm(vals(xs, 'srv_lag_p99_us'), 0)}")
        out(f"  REPORT gauges WIRE w_cold={med_mm([_f((r.get('eta') or {}).get('w_cold')) for r in xs], 4)} "
            f"w_mv={med_mm([_f((r.get('eta') or {}).get('w_mv')) for r in xs], 4)} ref_fl={med_mm([_f((r.get('eta') or {}).get('ref_fl')) for r in xs], 4)} "
            f"cold_ge={med_mm([_f((r.get('eta') or {}).get('cold_ge')) for r in xs], 4)} cold_r={med_mm([_f((r.get('eta') or {}).get('cold_r')) for r in xs], 4)} "
            f"w_n={med_mm([(r.get('eta') or {}).get('w_n') for r in xs], 0)} w_calls={med_mm([(r.get('eta') or {}).get('w_calls') for r in xs], 0)}")
        for a, rr in (("MAIN", rs), ("WIRE", xs)):
            for leg in range(sp.N_LEGS[cell]):
                out(f"  REPORT [ETA] e_p50/e_p90 {a} p{leg}: "
                    f"{med_mm([_f(((r.get('eta') or {}).get('e_p50') or {}).get(str(leg), ((r.get('eta') or {}).get('e_p50') or {}).get(leg))) for r in rr], 0)} / "
                    f"{med_mm([_f(((r.get('eta') or {}).get('e_p90') or {}).get(str(leg), ((r.get('eta') or {}).get('e_p90') or {}).get(leg))) for r in rr], 0)}")
        if store != "def" and sp.N_LEGS[cell] > 1:
            for a, rr in (("MAIN", rs), ("WIRE", xs)):
                fb = [r["first_burst"] for r in rr if r.get("first_burst")]
                out(f"  FIRST-BURST {a} (first [DIAG] line with both legs, t ~ 0.3 s) slow/second leg in-flight share "
                    f"{med_mm([f['infl_share'] for f in fb])}  rtt/wrtt {med_mm([(f['rtt'] / max(f['wrtt'], 1)) for f in fb], 2)}")
        dec = [(r['idle_decay']) for r in xs if r.get("idle_decay")]
        if dec:
            for leg in sorted({int(i) for d in dec for i in d}):
                seq = [d.get(str(leg), d.get(leg)) for d in dec if d.get(str(leg), d.get(leg))]
                out(f"  REPORT idle-leg w-hat decay WIRE p{leg}: largest wpl_us on infl=0 {med_mm([s['wpl_us'] for s in seq], 0)}; "
                    f"1 s later {med_mm([s['later'] for s in seq], 0)}")
        res["cells"][k] = {"locked_main": nl(rs), "locked_wire": nl(xs), "n_main": len(rs), "n_wire": len(xs),
                           "worse": worse, "readings": clause_by[k]["readings"]}
    out("")
    # the stated c1d cost and the c8 gain, stratified (reported)
    for cell, store in (("c1d-400", "1536"), ("c1d-400", "def")):
        k = key(cell, store)
        xs, rs = cell_rows(live, cell, store, "WIRE"), cell_rows(live, cell, store, "MAIN")
        one = [r for r in rs if r["one_leg"]]
        two = [r for r in rs if not r["one_leg"]]
        mx, mr = lc.med(vals(xs, "mbps")), lc.med(vals(rs, "mbps"))
        pc = (100 * (mx / mr - 1)) if (mx and mr) else None
        out(f"c1d COST at {k}: WIRE - MAIN goodput {fmt(pc, 1)} % of MAIN's median (WIRE [{fmt(min(vals(xs, 'mbps')), 1) if vals(xs, 'mbps') else '-'}"
            f"-{fmt(max(vals(xs, 'mbps')), 1) if vals(xs, 'mbps') else '-'}] MAIN [{fmt(min(vals(rs, 'mbps')), 1) if vals(rs, 'mbps') else '-'}"
            f"-{fmt(max(vals(rs, 'mbps')), 1) if vals(rs, 'mbps') else '-'}])")
        for name, ref in (("MAIN two-leg rows", two), ("MAIN one-leg rows", one)):
            if ref and xs:
                rd, det = reading(vals(xs, "mbps"), vals(ref, "mbps"), S3_REL[cell]["gp"], True, "WIRE")
                out(f"  stratified: WIRE vs {name} (n={len(ref)}): {rd} {det}")
            else:
                out(f"  stratified: WIRE vs {name}: n={len(ref)} (not readable)")
    for store in ("192", "256", "512"):
        k = key("c8-100", store)
        xs, rs = cell_rows(live, "c8-100", store, "WIRE"), cell_rows(live, "c8-100", store, "MAIN")
        for name, ref in (("MAIN LOCKED rows", [r for r in rs if r["locked"]]), ("MAIN fresh rows", [r for r in rs if not r["locked"]])):
            if ref and xs:
                rd, det = reading(vals(xs, "mbps"), vals(ref, "mbps"), S3_REL["c8-100"]["gp"], True, "WIRE")
                out(f"c8 GAIN at {k}: WIRE vs {name} (n={len(ref)}): {rd} {det}")
            else:
                out(f"c8 GAIN at {k}: WIRE vs {name}: n={len(ref)} (not readable)")
    out("")
    # ── the ladder, in precedence order ──
    verdict, notes = None, []
    if aborted or unsc:
        verdict = "UNSCOREABLE (" + "; ".join(([f"abort {','.join(aborted)}"] if aborted else [])
                                              + ([f"< {MIN_LIVE} live rows in either arm at {','.join(unsc)}"] if unsc else [])) + ")"
    reproduced, not_repro = [], []
    for cell, store in STATIC:
        k = key(cell, store)
        (reproduced if res["cells"][k]["locked_main"] >= 2 else not_repro).append(k)
        out(f"REPRODUCTION {k}: MAIN LOCKED {res['cells'][k]['locked_main']}/{res['cells'][k]['n_main']} -> "
            f"{'reproduced' if k in reproduced else 'NOT reproduced'}")
    if verdict is None and not reproduced:
        verdict = "NOT-REPRODUCED"
    elif not_repro:
        notes.append("NOT-REPRODUCED-AT(" + ",".join(not_repro) + ")")
    reg = []
    if verdict is None:
        for cell, store in CONTROLS + DEFAULTS:
            k = key(cell, store)
            # Amendment 4: §21's goodput clause at c1d default decides CURED vs CURED-AT-COST only (exempt here).
            worse = [w for w in res["cells"][k]["worse"] if not (k == key("c1d-400", "def") and w == "goodput")]
            if worse:
                reg.append(k)
                out(f"REGRESSES? {k}: §21 clause(s) WORSE: {','.join(worse)}")
        for cell, store in CONTROLS:
            k = key(cell, store)
            wm = [_f((r.get("eta") or {}).get("w_mv")) for r in cell_rows(live, cell, store, "WIRE")]
            if any(x not in (None, 0.0) for x in wm):
                reg.append(k)
                out(f"REGRESSES? {k}: w_mv != 0 at a control: {wm}")
        for store, band in (("def", False), ("192", True)):
            k = key("c8-100", store)
            st, det = share_clause(cell_rows(live, "c8-100", store, "WIRE"), cell_rows(live, "c8-100", store, "MAIN"), band)
            out(f"SHARE-PRESERVED {k}: {st} ({det})")
            if st == "MISSED":
                reg.append(k)
        for cell, store in STATIC:
            k = key(cell, store)
            if cell == "c8-100" and k in reproduced and clause_by[k]["readings"].get("goodput") == "WORSE":
                reg.append(k)
                out(f"REGRESSES? {k}: goodput WORSE at a reproduced c8 static cell")
        if reg:
            verdict = "REGRESSES-AT(" + ",".join(sorted(set(reg))) + ")"
    if verdict is None:
        locked_wire = [k for k in reproduced if res["cells"][k]["locked_wire"] > 0]
        for k in locked_wire:
            out(f"NOT-CURED? {k}: {res['cells'][k]['locked_wire']} WIRE row(s) LOCKED")
        if locked_wire:
            verdict = "NOT-CURED"
    if verdict is None:
        xs, rs = cell_rows(live, "c1d-400", "def", "WIRE"), cell_rows(live, "c1d-400", "def", "MAIN")
        gp = clause_by[key("c1d-400", "def")]["readings"].get("goodput")
        mx, mr = lc.med(vals(xs, "mbps")), lc.med(vals(rs, "mbps"))
        pc = (100 * (mx / mr - 1)) if (mx and mr) else None
        if gp in ("WORSE", "TREND-WORSE"):
            verdict = f"CURED-AT-COST({fmt(pc, 1)} %)"
        else:
            verdict = "CURED"
        out(f"COST at c1d-400@def: goodput clause {gp}, WIRE - MAIN {fmt(pc, 1)} %")
    if notes:
        verdict += " [" + "; ".join(notes) + "]"
    out("VERDICT " + verdict)
    res["verdict"], res["reproduced"], res["unscoreable"] = verdict, reproduced, unsc
    if plan41:
        out("")
        out("=== beside the ladder (status §41; none of this enters the verdict) ===")
        state, per = base_gate(live, out)
        out(f"BASE-GATE {state}" + ("" if state == "PASS" else " (the new binary does not reach main even switched off, whatever the ladder says)"
                                    if state == "FAIL" else ""))
        res["base_gate"], res["base_gate_items"] = state, per
        out("")
        matched_speed(live, out)
        out("")
        contention(rows, out)
    out("RESULT " + json.dumps(res, sort_keys=True, default=str))
    return verdict


# ── the replacement rule of the plan-41c guard (status 47) ──
# A slot (cell, arm, seed, rep) voided by a WITNESS (not a DNF, not a crash) is re-run once at the end of the battery with the same slot key; the
# replacement row takes the slot. DNF rows (LIVE, dnf true) and crash rows (VOID-RC, NO_DATA) are never replaced: they are the worst rank.
# At most MAX_REPLACEMENTS slots may be replaced in a session; more voided slots than that is NO VERDICT (and no replacement runs).
REPLACEABLE = ("WITNESS-FAIL", "CONTAMINATED", "VOID-COTENANT", "VOID-ONDISK", "VOID-SHORT")      # VOID-SHORT: guard v2's short 600 MB row (status 41d)
MAX_REPLACEMENTS = 4


def _slot(r):
    return (r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))


def apply_replacements(rows):
    """Ledger rows (ld.log then repl.log) -> (the rows to score, info). The first row of a slot is the original; a later row of the same slot is
    a replacement ONLY if the original was voided by a witness, otherwise it is ignored and named. info: replaced [(slot, original status,
    replacement status)], ignored [(slot, status)], void_slots, too_many, n_slots, n_extra."""
    first, extras, order = {}, {}, []
    for r in rows:
        k = _slot(r)
        if k not in first:
            first[k] = r
            order.append(k)
        else:
            extras.setdefault(k, []).append(r)
    out_rows, replaced, ignored, void_slots = [], [], [], []
    for k in order:
        o = first[k]
        ex = extras.get(k, [])
        if o["status"] in REPLACEABLE:
            void_slots.append(k)
            if ex:
                out_rows.append(ex[0])
                replaced.append((k, o["status"], ex[0]["status"]))
                ignored += [(k, x["status"]) for x in ex[1:]]
            else:
                out_rows.append(o)
        else:
            out_rows.append(o)
            ignored += [(k, x["status"]) for x in ex]
    return out_rows, {"replaced": replaced, "ignored": ignored, "void_slots": void_slots, "too_many": len(void_slots) > MAX_REPLACEMENTS,
                      "n_slots": len(order), "n_extra": sum(len(v) for v in extras.values())}


def replacements41c(path):
    """The slots voided by a witness in a ledger (ld.log), as `cell store arm seed rep` lines; rc 3 (nothing printed) if more than MAX_REPLACEMENTS."""
    rows, _ = rows_of([path])
    _, info = apply_replacements(rows)
    if info["too_many"]:
        print(f"TOO-MANY {len(info['void_slots'])} voided slots (more than {MAX_REPLACEMENTS}): no replacement runs, the guard reads NO VERDICT", file=sys.stderr)
        return 3
    for (cell, arm, seed, rep) in info["void_slots"]:
        print(f"{cell} def {arm} {seed} {rep}")
    return 0


def score41c(paths, out=print):
    """Status 47: the merge-candidate guard (rank-minp; BASE n = 12 and CAND n = 12 at c1s, c1d, c2, c8 default), no WIRE arm, the design MANDATORY
    (a cell short of its design reads `NO VERDICT, re-run`, never PASS); with the tail line and the qcwnd-below-BDP witness (reported only)."""
    return _score_guard(paths, out, "v1")


def score41d(paths, out=print):
    """Status 41d: the same guard with the clause set v2 (rtp_floor reported only; inorder_delay_mean scored at c2 / c8 on 600 MB rows; a short or
    instrument-less c2 / c8 row is VOID, never a neutral fill) and its own gate name, GATE-41d."""
    return _score_guard(paths, out, "v2")


def _score_guard(paths, out, clause_set, rows_fn=None):
    import place41b_score
    v2 = clause_set != "v1"
    rows_all, tokens = (rows_fn or rows_of)(paths)
    rows, rinfo = apply_replacements(rows_all)
    aborted = sorted({t for t in tokens if t in ABORT_TOKENS})
    if v2:
        out(f"MERGE-CANDIDATE GUARD v2 (status 41b rule, status 41d clause set v2; c2 / c8 rows at 600 MB): BASE = main {os.environ.get('LD_BASE_SHA', '4926822')[:8]} (n = 12 per cell), CAND = the merge-candidate build (n = 12 per cell)")
    else:
        out(f"MERGE-CANDIDATE GUARD (status 41b rule, status 47 harness): BASE = main {os.environ.get('LD_BASE_SHA', '4926822')[:8]} (n = 12 per cell), CAND = the merge-candidate build (n = 12 per cell)")
    extra = f" (+{rinfo['n_extra']} replacement row{'s' if rinfo['n_extra'] != 1 else ''} in the ledger)" if rinfo["n_extra"] else ""
    out(f"ROWS {rinfo['n_slots']}/{EXPECT_ROWS41C}{extra}; ABORT-TOKENS {' '.join(aborted) or 'none'}")
    out("STATUS-TABLE (every invocation row)")
    for st in ("LIVE", "NO_DATA", "VOID-RC", "VOID-COTENANT", "VOID-ONDISK", "CONTAMINATED", "WITNESS-FAIL") + (("VOID-SHORT",) if v2 else ()):
        out(f"  {st:<13} {sum(1 for r in rows if r['status'] == st)}")
    for r in rows_all:
        if r["status"] != "LIVE" or r.get("io_high"):
            out(f"  NONLIVE {r['cell']}@{r['store']} {r['arm']} s{r['seed']} rep{r['rep']} {r['status']} rc={r['rc']} "
                f"{' '.join(r['problems'])} io_full10={r.get('io_full10')}")
    out("")
    sl = lambda k: f"{k[0]} {k[1]} s{k[2]} r{k[3]}"  # noqa: E731
    out(f"REPLACED SLOTS: {len(rinfo['replaced'])} of at most {MAX_REPLACEMENTS} (slots voided by a witness: {len(rinfo['void_slots'])})"
        + ("" if rinfo["replaced"] else " - none"))
    for k, o, n in rinfo["replaced"]:
        out(f"  {sl(k)} {o} -> {n}")
    unrep = [k for k in rinfo["void_slots"] if k not in {x[0] for x in rinfo["replaced"]}]
    if unrep:
        out("  voided and NOT replaced: " + ", ".join(sl(k) for k in unrep))
    for k, st in rinfo["ignored"]:
        out(f"  IGNORED EXTRA ROW {sl(k)} (status {st}): the slot's first row is not voided by a witness (LIVE, DNF or crash), so it is never replaced")
    reason = (f"more than {MAX_REPLACEMENTS} voided slots ({len(rinfo['void_slots'])}): beyond the replacement cap" if rinfo["too_many"] else None)
    if v2:
        # A LIVE long-cell row without a usable in-order mean would be a neutral rank fill of the new clause: never a PASS (the row parser voids such a row first).
        fills = place41b_score.long_row_problems(rows, clause_set)
        if fills:
            reason = (reason + "; " if reason else "") + f"{len(fills)} c2 / c8 row(s) without 30 s of ticks or an in-order delay mean: " + ", ".join(fills[:6])
    res = place41b_score.report_guard(rows, out, place41b_score.GUARD_DESIGN, no_verdict_reason=reason, clause_set=clause_set)
    out("")
    if v2:
        place41b_score.reported_only_lines(rows, out, clause_set)
        out("")
    qcwnd_report(rows, ("BASE", "CAND"), GUARD_CELLS, out)
    out("")
    contention(rows, out)
    if aborted:
        out("VERDICT UNSCOREABLE (abort " + ",".join(aborted) + ")")
    elif res["gate"] == "NO VERDICT":
        out("VERDICT NO VERDICT, re-run (" + (reason or "the design is incomplete: a voided or missing slot") + ")")
    else:
        out(f"VERDICT GATE-41{'d' if v2 else 'c'} {res['gate']}")
    # The verdict is complete and flushed BEFORE anything else: the resolution table is a separate, host-side command (below) and can never
    # withhold or alter it.
    sys.stdout.flush()
    out("RESOLUTION (reported only) is NOT computed here. On the host, from the kept ledger, re-runnable and seeded:  "
        f"python3 tools/l1/place38_parse.py resolution41{'d' if v2 else 'c'} {' '.join(paths)}")
    sys.stdout.flush()
    return res


def resolution41d(paths, out=print, seed=None, **kw):
    """Status 41d, host side: resolution41c for the clause set v2 (needs a plan-41d ledger: the rows carry inorder_mean)."""
    return resolution41c(paths, out, seed, clause_set="v2", **kw)


def resolution41c(paths, out=print, seed=None, clause_set="v1", **kw):
    """Status 47, host side: the session resolution of the merge-candidate guard, recomputed from the kept ledger's BASE rows. Reported only;
    seeded (the same ledger and seed give the same table); a separate command, so it cannot touch the verdict that score41c has already printed."""
    import place41b_score
    rows, _ = rows_of(paths)
    rows, _info = apply_replacements(rows)
    given = seed is not None
    seed = seed if given else place41b_score.RES_SEED_DEFAULT
    out(f"SESSION RESOLUTION of the status-41{'c' if clause_set == 'v1' else 'd'} guard from {len(rows)} ledger slots ({' '.join(paths)}), seed {seed} ({'given' if given else 'default'})")
    sr = place41b_score.resolution_report(rows, out, seed=seed, **({"clause_set": clause_set} if clause_set != "v1" else {}), **kw)
    sys.stdout.flush()
    return sr


def score41b(paths, out=print):
    """Status §41b: the status table and the c1s contention covariates, then the A/A-calibrated guard (place41b_score.py)."""
    import place41b_score
    rows, tokens = rows_of(paths)
    aborted = sorted({t for t in tokens if t in ABORT_TOKENS})
    out("PLACE-WIRE GATE-OFF GUARD (status §41b): BASE = main 4926822 (n = 12 per cell), MAIN = diag36 gate off, WIRE = RWM_PLACE_WIRE=1 (reported only)")
    out(f"ROWS {len(rows)}/{EXPECT_ROWS41B}; ABORT-TOKENS {' '.join(aborted) or 'none'}")
    out("STATUS-TABLE (every invocation row)")
    for st in ("LIVE", "NO_DATA", "VOID-RC", "VOID-COTENANT", "VOID-ONDISK", "CONTAMINATED", "WITNESS-FAIL"):
        out(f"  {st:<13} {sum(1 for r in rows if r['status'] == st)}")
    for r in rows:
        if r["status"] != "LIVE" or r.get("io_high"):
            out(f"  NONLIVE {r['cell']}@{r['store']} {r['arm']} s{r['seed']} rep{r['rep']} {r['status']} rc={r['rc']} "
                f"{' '.join(r['problems'])} io_full10={r.get('io_full10')}")
    out("")
    res = place41b_score.report(rows, out)
    out("")
    contention(rows, out)
    out("VERDICT " + ("UNSCOREABLE (abort " + ",".join(aborted) + ")" if aborted else f"GATE-41b {res['gate']}"))
    return res


def check(path, plan41=False, plan41b=False, plan41c=False):
    rows, tokens = rows_of([path])
    t = open(path, errors="replace").read()
    want = EXPECT_ROWS41C if plan41c else EXPECT_ROWS41B if plan41b else EXPECT_ROWS41 if plan41 else EXPECT_ROWS38
    ok = "LD-BATTERY-DONE" in t and len(rows) == want
    print(f"CHECK{'41c' if plan41c else '41b' if plan41b else '41' if plan41 else '38'} done={'LD-BATTERY-DONE' in t} rows={len(rows)}/{want}")
    return 0 if ok else 1


def smoke(path, plan41=False, plan41b=False, plan41c=False, plan41d=False):
    """rc 0 iff both smoke rows (MAIN and WIRE at c8-100@256) are LIVE with the gauges the scorer reads and WIRE has w_calls > 0.
    Plan 41 adds one BASE row (c1s-400 default): LIVE with the one-leg clause inputs."""
    rows, _ = rows_of([path])
    bad = []
    got = {(r["cell"], r["store"], r["arm"]): r for r in rows}
    for cell, store, arm, _, _ in (SMOKE41D if plan41d else SMOKE41C if plan41c else SMOKE41B if plan41b else SMOKE41 if plan41 else SMOKE38):
        r = got.get((cell, store, arm))
        if r is None:
            bad.append(f"{arm}: no row")
            continue
        miss = [] if r["status"] == "LIVE" else [r["status"]]
        legs = range(sp.N_LEGS[cell])
        for k in ["cpu_cli", "cpu_srv", "mbps", "cli_lag_E", "srv_lag_E"] + [f"feed_ratio_p{i}" for i in legs] + [f"rtp_floor_p{i}" for i in legs]:
            if r.get(k) is None:
                miss.append(f"no-{k}")
        if plan41d and cell in BYTES41D:      # status 41d: the 600 MB row must carry its size and the in-order delay readout end to end
            if r.get("bytes") != BYTES41D[cell]:
                miss.append(f"bytes={r.get('bytes')} (want {BYTES41D[cell]})")
            if r.get("inorder_mean") is None or (r.get("tick_span_s") or 0.0) < 30.0:
                miss.append(f"no-inorder-mean (last tick {r.get('tick_span_s')} s)")
        if arm == "WIRE" and not ((r.get("eta") or {}).get("w_calls") or 0) > 0:
            miss.append("w_calls=0")
        e = r.get("eta") or {}
        print(f"SMOKE38 {cell}@{store} {arm}: status={r['status']} mbps={r.get('mbps')} share={r.get('shares')} locked={r.get('locked')} "
              f"w_mv={e.get('w_mv')} w_calls={e.get('w_calls')} w_cold={e.get('w_cold')} {' '.join(r['problems'] + miss)}")
        if miss:
            bad.append(f"{arm}: {miss}")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad))
        return 1
    print("SMOKE-PASS")
    return 0


def check52(path):
    """rc 0 iff the reported block's battery finished and the ledger holds its EXPECT_ROWS52 rows (a count check; the block is never scored)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    ok = "LD-BATTERY-DONE" in t and len(rows) == EXPECT_ROWS52
    print(f"CHECK52 done={'LD-BATTERY-DONE' in t} rows={len(rows)}/{EXPECT_ROWS52}")
    return 0 if ok else 1


def check53(path):
    """rc 0 iff the reported session's battery finished and the ledger holds its rows (a count check; nothing is scored)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    n = expect_rows53()
    ok = "LD-BATTERY-DONE" in t and len(rows) == n
    print(f"CHECK53 done={'LD-BATTERY-DONE' in t} rows={len(rows)}/{n}")
    return 0 if ok else 1


def check54b(path):
    """rc 0 iff the block's battery finished and the ledger holds its 36 rows (a count check; nothing is scored)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    n = expect_rows54b()
    ok = "LD-BATTERY-DONE" in t and len(rows) == n
    print(f"CHECK54B done={'LD-BATTERY-DONE' in t} rows={len(rows)}/{n}")
    return 0 if ok else 1


def check56(path):
    """rc 0 iff the sweep's battery finished and the ledger holds a row for every slot of the table (70; a replaced slot has two rows, only the first of which is VOID)."""
    rows, _ = rows_of([path])
    t = open(path, errors="replace").read()
    n = expect_rows56()
    slots = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    want = {(c, a, sd, str(rp)) for c, _, a, sd, rp in plan56()}
    ok = "LD-BATTERY-DONE" in t and slots == want
    print(f"CHECK56 done={'LD-BATTERY-DONE' in t} slots={len(slots & want)}/{n} rows={len(rows)} extra={len(slots - want)}")
    return 0 if ok else 1


def smoke52(path):
    """rc 0 iff the three unscored env rows (W0, W05, WDER at c8-100) are LIVE (their witnesses hold: the arm's env is in the [GATES] echo) and carry the readouts
    the reported scorer needs, `cx_leg=` included (all three run BASE's binary, which must carry the diagnostic); otherwise ABORT-SMOKE."""
    rows, _ = rows_of([path])
    got = {(r["cell"], r["arm"]): r for r in rows}
    bad = []
    for cell, store, arm, _, _ in SMOKE52:
        r = got.get((cell, arm))
        if r is None:
            bad.append(f"{arm}: no row")
            continue
        miss = [] if r["status"] == "LIVE" else [r["status"]]
        t = r.get("t52")
        if not t:
            miss.append("no-t52" + (f"({r['t52_error']})" if r.get("t52_error") else ""))
        else:
            for k in ("goodput_mbps", "tail_s", "H0", "lag_end", "send_leg1_share", "retx_per_gb", "rx_dup", "cpu_cli_s_per_gb"):
                if t.get(k) is None:
                    miss.append(f"no-{k}")
            for pth in ("0", "1"):
                h = (t.get("hold") or {}).get(pth) or (t.get("hold") or {}).get(int(pth)) or {}
                if h.get("age_p50_us") is None or h.get("cx_p50_us") is None:
                    miss.append(f"no-hold-p{pth}")
                if h.get("cx_leg") is None:
                    miss.append(f"no-cx_leg-p{pth}")
            if not t.get("kbins"):
                miss.append("no-K-bins")
        print(f"SMOKE52 {cell} {arm}: status={r['status']} mbps={r.get('mbps')} wdiv={r.get('gate_wdiv_cli')}/{r.get('gate_wdiv_srv')} "
              f"derived={r.get('gate_wdiv_derived_cli')}/{r.get('gate_wdiv_derived_srv')} {' '.join(r['problems'] + miss)}")
        if miss:
            bad.append(f"{arm}: {miss}")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad))
        return 1
    print("SMOKE-PASS")
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "row":
        cell, arm, seed, rep, rc, wall, drv, cli, srv = a[:9]
        cot = int(a[9]) if len(a) > 9 else 0
        sha = a[10] if len(a) > 10 else None
        print("P38ROW " + json.dumps(make_row(cell, arm, seed, rep, rc, wall, lc.read(drv), lc.read(cli), lc.read(srv), cot, sha), sort_keys=True))
        return 0
    if cmd == "plan":
        for c, s, ar, seed, rep in plan38(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s} {ar} {seed} {rep}")
        return 0
    if cmd == "plan41":
        for c, s, ar, seed, rep in plan41(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s} {ar} {seed} {rep}")
        return 0
    if cmd == "plan41b":
        for c, s, ar, seed, rep in plan41b(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s} {ar} {seed} {rep}")
        return 0
    if cmd == "replacements41c":
        return replacements41c(a[0])
    if cmd == "resolution41c":
        seed = int(a[a.index("--seed") + 1]) if "--seed" in a else None
        paths = [x for i, x in enumerate(a) if x != "--seed" and (i == 0 or a[i - 1] != "--seed")]
        resolution41c(paths, seed=seed)
        return 0
    if cmd == "resolution41d":
        seed = int(a[a.index("--seed") + 1]) if "--seed" in a else None
        paths = [x for i, x in enumerate(a) if x != "--seed" and (i == 0 or a[i - 1] != "--seed")]
        resolution41d(paths, seed=seed)
        return 0
    if cmd == "plan41c":
        for c, s, ar, seed, rep in plan41c(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s} {ar} {seed} {rep}")
        return 0
    if cmd == "plan41d":
        for c, s, ar, seed, rep in plan41d(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s} {ar} {seed} {rep}")
        return 0
    if cmd == "check41d":
        return check(a[0], plan41c=True)
    if cmd == "smoke41d":
        return smoke(a[0], plan41c=True, plan41d=True)
    if cmd == "score41d":
        score41d(a)
        return 0
    if cmd == "plan52":
        for c, s_, ar, seed, rep in plan52(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "plan53":
        for c, s_, ar, seed, rep in plan53(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "check53":
        return check53(a[0])
    if cmd == "plan54b":
        for c, s_, ar, seed, rep in plan54b(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "check54b":
        return check54b(a[0])
    if cmd == "plan56":
        for c, s_, ar, seed, rep in plan56(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "replace56":
        return replace56(*a[:5])
    if cmd in ("plan57a", "plan57b"):
        for c, s_, ar, seed, rep in plan57(cmd[-3:], smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "replace57":
        return replace57(*a[:5])
    if cmd in ("check57a", "check57b"):
        return check57(cmd[-3:], a[0])
    if cmd == "check56":
        return check56(a[0])
    if cmd == "plan59":
        for c, s_, ar, seed, rep in plan59(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "replace59":
        return replace59(*a[:5])
    if cmd == "check59":
        return check59(a[0])
    if cmd == "check52":
        return check52(a[0])
    if cmd == "smoke52":
        return smoke52(a[0])
    if cmd == "plan48":
        for c, s_, ar, seed, rep in plan48(smoke=bool(a) and a[0] == "smoke"):
            print(f"{c} {s_} {ar} {seed} {rep}")
        return 0
    if cmd == "check41c":
        return check(a[0], plan41c=True)
    if cmd == "smoke41c":
        return smoke(a[0], plan41c=True)
    if cmd == "score41c":
        score41c(a)
        return 0
    if cmd == "check41b":
        return check(a[0], plan41b=True)
    if cmd == "smoke41b":
        return smoke(a[0], plan41b=True)
    if cmd == "score41b":
        score41b(a)
        return 0
    if cmd == "check":
        return check(a[0])
    if cmd == "check41":
        return check(a[0], plan41=True)
    if cmd == "smoke":
        return smoke(a[0])
    if cmd == "smoke41":
        return smoke(a[0], plan41=True)
    if cmd == "score":
        score(a)
        return 0
    if cmd == "score41":
        score(a, plan41=True)
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
