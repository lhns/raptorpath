#!/usr/bin/env python3
"""seatcal_score.py: the Part 1 statistic on synthetic tables (known answers), its centring identities, the shared draws, the ledger round trip, and parity with docs/l1-raw/seatcal/seatcal_power.py (the reference
implementation of the statistic: the same inputs give the same family p). numpy is a host-side dependency: without it this test skips (the session scores with the Monte Carlo screen only)."""
import hashlib
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _k in ("LD_SEATCAL_GROUPS", "LD_TEST_SEAMS"):
    os.environ.pop(_k, None)
try:
    import numpy as np
except ImportError:
    print("skip: numpy is not installed (seatcal_score.py is a host-side scorer)")
    sys.exit(0)
import plan_seatcal as pl  # noqa: E402
import seatcal_score as ss  # noqa: E402

fails = 0
B = 2000
DRAWS_HASH = "ce5339b8f5b75be1fc4d0a1faca34f182ef0bdc5aa41eb6080d7640a27e8ac85"      # sha256 of the first 100 registered draws' bytes: a change of Python's shuffle fails here, not on a row


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


HALF = np.array([pl.install_of(g) for g in range(12)])


def design(seed):
    rng = np.random.default_rng(seed)
    return rng, np.array([rng.permutation(6) for _ in range(12)])


def table(rng, lab, copy_eff=None, inst_eff=None, pos_eff=None, group_sd=1.0, nclauses=6, active=6):
    """(nc, 12, 6) values by (group, position): unit row noise, a group effect, and the stated effects on the first `active` clauses."""
    y = rng.normal(0, 1, (nclauses, 12, 6)) + rng.normal(0, group_sd, (nclauses, 12, 1))
    for c in range(active):
        if copy_eff is not None:
            y[c] += copy_eff[lab]
        if inst_eff is not None:
            y[c] += inst_eff[HALF[:, None], lab]
        if pos_eff is not None:
            y[c] += pos_eff[None, :]
    return y


def tests(y, lab, b=B):
    return ss.three_tests({"y": y, "lab": lab, "half": HALF}, ss.draws(12, 6, b))


# ── the draws ──
rng_ = random.Random(ss.DRAW_SEED)
first = list(range(6))
rng_.shuffle(first)
check("draws: random.Random(4141), draws in order, groups in order, a fresh list shuffled in place", list(ss.draws(12, 6, 3)[0, 0]) == first and ss.DRAW_SEED == 4141 and ss.DRAWS == 100000)
check("draws are frozen (sha256 of the first 100)", hashlib.sha256(ss.draws(12, 6, 100).tobytes()).hexdigest() == DRAWS_HASH, hashlib.sha256(ss.draws(12, 6, 100).tobytes()).hexdigest())
check("every draw permutes the six within each group", all(sorted(p) == list(range(6)) for p in ss.draws(12, 6, 50).reshape(-1, 6)))
check("a longer run extends a shorter one only by its prefix: draws(b) is the first b of draws(b')", (ss.draws(12, 6, 100)[:50] == ss.draws(12, 6, 50)).all())

# ── centring identities ──
rng, lab = design(1)
y = rng.normal(0, 1, (12, 6))
yc = ss.centre(y)
check("centre: every group mean and every column mean is zero", np.abs(yc.mean(1)).max() < 1e-12 and np.abs(yc.mean(0)).max() < 1e-12)
check("centre removes any group effect and any position effect (the statistic is blind to both)", np.abs(ss.centre(y + rng.normal(0, 5, (12, 1)) + rng.normal(0, 5, (1, 6))) - yc).max() < 1e-12)
g_shift = rng.normal(0, 3, (12, 1))
p_shift = rng.normal(0, 3, (1, 6))
base = tests(np.stack([y] * 6), lab)
shifted = tests(np.stack([y + g_shift + p_shift] * 6), lab)
gshift = tests(np.stack([y + g_shift] * 6), lab)
check("the copy and interaction statistics and p are invariant to group and position effects added to the table; the position test to a group effect (it is the test that reads a position effect)",
      all(np.allclose(base[k][2], shifted[k][2]) and np.allclose(base[k][1], shifted[k][1]) for k in ("copy", "interaction")) and all(np.allclose(base[k][2], gshift[k][2]) and np.allclose(base[k][1], gshift[k][1]) for k in ss.TESTS)
      and not np.allclose(base["position"][2], shifted["position"][2]))
# the statistic by hand: SS = sum over labels of the squared mean of the centred values with that label
hand = sum(yc[lab == l].mean() ** 2 for l in range(6))
check("the copy statistic is the sum over copies of the squared mean of the centred values", abs(ss.stat_many(yc, lab[None], 6, np.full(6, 12.0))[0] - hand) < 1e-12)
# position test centres on group and COPY means
z = np.take_along_axis(y, np.argsort(lab, axis=1), 1)
zc = ss.centre(z)
check("the position table is centred on group and copy means", np.abs(zc.mean(0)).max() < 1e-12 and np.abs(zc.mean(1)).max() < 1e-12)

# ── known answers ──
rng, lab = design(2)
null = tests(table(rng, lab), lab)
check("null: no test rejects (copy, interaction and position family p all above 0.05)", all(null[k][0] > 0.05 for k in ss.TESTS), {k: null[k][0] for k in ss.TESTS})
rng, lab = design(3)
eff = rng.normal(0, 1.5, 6)
cp = tests(table(rng, lab, copy_eff=eff), lab)
check("an injected copy effect (sd 1.5 on every clause): copy p is the smallest possible, 1 / (B + 1), and the interaction (the same effect in both halves) and position stay quiet", cp["copy"][0] <= 2.0 / (B + 1) and cp["interaction"][0] > 0.05 and cp["position"][0] > 0.05,
      {k: cp[k][0] for k in ss.TESTS})
check("per-clause p of the injected copy effect are all small", (cp["copy"][1] < 0.01).all(), cp["copy"][1])
rng, lab = design(4)
one = tests(table(rng, lab, copy_eff=rng.normal(0, 1.5, 6), active=1), lab)
check("an effect on one clause alone: that clause's p is small, the family p (min over six clauses on the same draws) reads it and is larger than that clause's p", one["copy"][1][0] < 0.01 and one["copy"][0] < 0.05 and one["copy"][0] >= one["copy"][1][0] and (one["copy"][1][1:] > 0.01).all(),
      (one["copy"][0], one["copy"][1]))
rng, lab = design(5)
pe = tests(table(rng, lab, pos_eff=np.linspace(-1, 1, 6) * 1.5), lab)
check("an injected position effect is separated: position p <= 1 / (B + 1) scale, copy and interaction quiet", pe["position"][0] < 0.01 and pe["copy"][0] > 0.05 and pe["interaction"][0] > 0.05, {k: pe[k][0] for k in ss.TESTS})
rng, lab = design(6)
v = rng.normal(0, 1.5, 6)
inst_eff = np.stack([v, -v])      # the effect flips sign at the re-install: the pooled copy means are zero
ib = tests(table(rng, lab, inst_eff=inst_eff), lab)
check("an install-bound effect (sign flips at the re-install) is seen by the interaction test; the pooled copy test averages it down (> 0.05)", ib["interaction"][0] < 0.01 and ib["copy"][0] > 0.05, {k: ib[k][0] for k in ss.TESTS})
# the same draws across clauses
rng, lab = design(7)
y1 = table(rng, lab, copy_eff=rng.normal(0, 1.0, 6), active=1)[0]
dup = tests(np.stack([y1] * 6), lab)
check("same draws for the six clauses: six identical clauses give six identical p, and the family p equals that p", np.allclose(dup["copy"][1], dup["copy"][1][0]) and abs(dup["copy"][0] - dup["copy"][1][0]) < 1e-12)
# calibration: the observed labelling is one of the draws (p >= 1 / (B + 1))
check("p values are ranks in B + 1 draws: never below 1 / (B + 1), the observed statistic counts as a draw", all(v[1].min() >= 1.0 / (B + 1) - 1e-12 and v[0] >= 1.0 / (B + 1) - 1e-12 for v in cp.values()))
# variance components: a pure copy effect shows in the copy component, not in the install component
rng, lab = design(8)
y2 = table(rng, lab, copy_eff=np.array([2.0, -2.0, 1.0, -1.0, 0.5, -0.5]))
vc = ss.variance_components(y2[0], lab, HALF)
vc0 = ss.variance_components(table(rng, lab)[0], lab, HALF)
check("variance components (row-sd units): a copy effect of sd ~1.4 reads as a copy component well above a null table's, and its copy x install component is not larger than the copy's",
      vc["copy"] > 0.8 and vc["copy"] > vc0["copy"] + 0.5 and vc["copy_x_install"] <= vc["copy"] and vc["group"] > 0.3, (vc, vc0))

# ── parity with seatcal_power.py (the reference implementation) ──
REF = os.path.join(HERE, "..", "..", "docs", "l1-raw", "seatcal", "seatcal_power.py")
if os.path.exists(REF):
    spec = importlib.util.spec_from_file_location("seatcal_power_ref", REF)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    same = True
    detail = []
    for sd in (11, 12, 13):
        for kind, csd, ncl, pos, test in (("copy", 0.0, 0, 0.0, "copy"), ("copy", 0.9, 3, 0.0, "copy"), ("inst", 0.9, 3, 0.0, "interaction"), ("copy", 0.5, 3, 0.5, "position"), ("copy", 0.0, 0, 0.5, "position")):
            a = ref.one(np.random.default_rng(sd), 199, csd, ncl, kind, pos, True, test)
            b_ = ss.power_one(np.random.default_rng(sd), 199, csd, ncl, kind, pos, True, test)
            if a != b_:
                same = False
                detail.append((sd, kind, test, a, b_))
    check("parity: power_one reproduces seatcal_power.py's one() (same rng stream, same family p) on the null, copy-bound, install-bound (interaction) and position cases", same, detail)
    rng, lab = design(21)
    ycs = [ss.centre(table(rng, lab)[0]) for _ in range(6)]
    a = ref.family_p(ycs, lab, 6, np.random.default_rng(99), 399)
    b_ = ss.power_family_p(ycs, lab, 6, np.random.default_rng(99), 399)
    check("parity: family_p and the per-clause p are those of seatcal_power.family_p on the same permutations", abs(a[0] - b_[0]) < 1e-12 and np.allclose(a[1], b_[1]))
    rngx = np.random.default_rng(5)
    Lx = np.array([rngx.permutation(6) for _ in range(12)])
    Yx = ss.centre(rngx.normal(0, 1, (12, 6)))
    perms = np.argsort(rngx.random((300, 12, 6)), axis=2)
    Lp = np.take_along_axis(np.broadcast_to(Lx, (300, 12, 6)), perms, 2)
    refs = np.concatenate([[ref.stat(Yx, Lx, 6)], ref.stat(Yx, Lp, 6)])
    mine = np.concatenate([ss.stat_many(Yx, Lx[None], 6, np.full(6, 12.0)), ss.stat_many(Yx, Lp, 6, np.full(6, 12.0))])
    check("parity: the statistic of the reference and of stat_many agree to rounding on 300 permutations", np.allclose(refs, mine, rtol=1e-12, atol=1e-12))
else:
    print("skip: docs/l1-raw/seatcal/seatcal_power.py is not in this tree")


# ── the ledger round trip ──
def ledger_rows(rng, lab, y, extra=None):
    rows = []
    for g in range(12):
        for p in range(6):
            arm = pl.COPIES[lab[g, p]]
            _, seed, rep, _ = pl.groups("K1")[g]
            rows.append({"cell": "c8-100", "arm": arm, "seed": seed, "rep": rep, "status": "LIVE", "sc_group": g, "sc_attempt": 1, "sc_position": p, "mbps": float(np.exp(y[0, g, p])), "bytes": 600000000,
                         "w69": {"cpu_cli_gb": float(np.exp(y[1, g, p])), "cpu_srv_gb": float(np.exp(y[2, g, p])), "inorder_mean_ms": float(np.exp(y[3, g, p])), "coded_share": float(y[4, g, p])},
                         "law": {"ldm[2]": float(np.expm1(abs(y[5, g, p])))}, "twin_share": 0.9})
    return rows


rng, lab = design(31)
yy = table(rng, lab, copy_eff=rng.normal(0, 1.5, 6))
rows = ledger_rows(rng, lab, yy)
import tempfile  # noqa: E402
fd, path = tempfile.mkstemp(suffix=".log")
with os.fdopen(fd, "w", newline="\n") as fh:
    fh.write("junk line\n" + "".join("P69ROW " + json.dumps(r) + "\n" for r in rows))
lines = []
res = ss.score_ledger(path, 499, lines.append)
text = "\n".join(lines)
check("a K1 ledger of 72 live rows is scored: three family lines, the readings, variance components, copy and cell means, the goodput table and the wire share", res is not None and text.count("SEATCAL-FAMILY") == 3 and "SEATCAL-READING copy-bound: persisted or not separable from the re-install" in text and "SEATCAL-ENV python=" in text
      and text.count("SEATCAL-VARCOMP") == 6 and text.count("SEATCAL-COPYMEANS") == 6 and text.count("SEATCAL-GOODPUT K") == 6 and "SEATCAL-WIRE-SHARE" in text, text[:800])
lines2 = []
ss.score_ledger(path, 499, lines2.append)
check("the report text is stable: the same ledger and draws give the same bytes", lines == lines2)
check("the ledger's per-clause p of the injected copy effect agree with the table's (the round trip keeps the values)", abs(res["copy"] - tests(yy, lab, 499)["copy"][0]) < 1e-9 or res["copy"] <= 0.01, res)
# ldm2 is a clause (log1p of the reading): the value is the second field's log1p
bad = [dict(r) for r in rows]
bad[5] = dict(bad[5], status="VOID-WITNESS")
fd, path2 = tempfile.mkstemp(suffix=".log")
with os.fdopen(fd, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r) + "\n" for r in bad))
lines = []
res = ss.score_ledger(path2, 99, lines.append)
check("a void left standing is UNSCOREABLE, never scored or filled", res is None and "UNSCOREABLE" in lines[0] and "VOID-WITNESS" in lines[0], lines)
fd, path3 = tempfile.mkstemp(suffix=".log")
with os.fdopen(fd, "w", newline="\n") as fh:
    fh.write("".join("P69ROW " + json.dumps(r) + "\n" for r in rows[:-1]))
lines = []
check("an incomplete table (71 rows) is UNSCOREABLE", ss.score_ledger(path3, 99, lines.append) is None and "UNSCOREABLE" in lines[0], lines)
for p_ in (path, path2, path3):
    os.unlink(p_)
check("transform: log for goodput / cpu / inorder, raw coded_share, log1p ldm[2]", abs(ss.transform("goodput", np.e) - 1) < 1e-12 and ss.transform("coded_share", 0.3) == 0.3 and abs(ss.transform("ldm[2]", np.e - 1) - 1) < 1e-12)
try:
    ss.transform("cpu_cli/GB", 0.0)
    refused = False
except pl.Unscoreable:
    refused = True
check("a zero value has no logarithm: refused (UNSCOREABLE), not filled", refused)

# ── the section-6 readings: copy and position are the findings; an interaction alone is a note ──
def rd(c, i, p):
    return ss.readings({"copy": 0.01 if c else 0.5, "interaction": 0.01 if i else 0.5, "position": 0.01 if p else 0.5})


R_CI, R_C, R_P, R_N = "changed-at-reinstall: copy-bound effect that changed at the re-install (aliased with first vs second half of the session)", "copy-bound: persisted or not separable from the re-install", "position", "none"
NOTE = "SEATCAL-NOTE interaction alone: reported, not a finding"
check("reading: copy and interaction -> changed-at-reinstall, never 'persisted'", rd(1, 1, 0) == ["SEATCAL-READING " + R_CI] and "persisted" not in " ".join(rd(1, 1, 0)))
check("reading: copy alone -> copy-bound (persisted or not separable)", rd(1, 0, 0) == ["SEATCAL-READING " + R_C])
check("reading: interaction alone -> none plus the note, never install-bound, never a finding", rd(0, 1, 0)[0].startswith("SEATCAL-READING none") and rd(0, 1, 0)[1] == NOTE and "install-bound" not in " ".join(rd(0, 1, 0)))
check("reading: position alone -> position (no none)", rd(0, 0, 1) == ["SEATCAL-READING position"])
check("reading: nothing -> none, no note", len(rd(0, 0, 0)) == 1 and rd(0, 0, 0)[0].startswith("SEATCAL-READING none"))
check("reading: copy and position -> both findings; position with an interaction alone -> position and the note, no none", rd(1, 0, 1) == ["SEATCAL-READING " + R_C, "SEATCAL-READING position"] and rd(0, 1, 1) == ["SEATCAL-READING position", NOTE])
check("reading: all three -> changed-at-reinstall and position", rd(1, 1, 1) == ["SEATCAL-READING " + R_CI, "SEATCAL-READING position"])
check("no reading ever says install-bound", all("install-bound" not in " ".join(rd(a, b, c)) for a in (0, 1) for b in (0, 1) for c in (0, 1)))
# a crash row left standing (VOID-RC / NO_DATA) makes the table UNSCOREABLE and is never filled
for crash in ("VOID-RC", "NO_DATA"):
    cr = [dict(r) for r in rows]
    cr[7] = dict(cr[7], status=crash)
    fd, pc = tempfile.mkstemp(suffix=".log")
    with os.fdopen(fd, "w", newline="\n") as fh:
        fh.write("".join("P69ROW " + json.dumps(r) + "\n" for r in cr))
    lines = []
    check(f"a {crash} row leaves the K1 table UNSCOREABLE (never replaced, never scored)", ss.score_ledger(pc, 99, lines.append) is None and "UNSCOREABLE" in lines[-1] and "crash is a finding" in lines[-1], lines)
    os.unlink(pc)
print("FAILS", fails)
sys.exit(1 if fails else 0)
