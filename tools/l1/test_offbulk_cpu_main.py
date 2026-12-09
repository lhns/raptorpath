#!/usr/bin/env python3
"""The CPU measurement of main (docs/derivations/reg-cpu-main-measurement.md): the off-Bulk envelope runs a registration of the extra stages D, DB and DR alone (no core, no extension, no law gauge),
`Stage groups:` sets their group count, `Seat strings: none` parses, and cpu_main.py reads their ledgers (reported only). The old registrations parse and plan as before."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import math
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cpu_main as cm  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_offbulk as po  # noqa: E402
import s69c_report as sc  # noqa: E402
import s_offbulk as so  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


REGP = os.path.join(HERE, "fixtures", "offbulk", "cpu_main_reg.md")      # a copy of docs/derivations/reg-cpu-main-measurement.md (the tools tree on the VM has no docs/)
DOCP = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-cpu-main-measurement.md")
OLDP = os.path.join(HERE, "fixtures", "offbulk", "cleanup_cpu_reg.md")
reg = po.parse_registration(open(REGP, encoding="utf-8").read())


def cli(*args, reg_path=REGP):
    env = dict(os.environ, LD_OB_REG=reg_path)
    r = subprocess.run([sys.executable, os.path.join(HERE, "plan_offbulk.py"), *args], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout.strip(), r.stderr[-300:]


check("the fixture is the registration document, byte for byte (where the docs tree is present)", not os.path.exists(DOCP) or open(DOCP, "rb").read() == open(REGP, "rb").read())

# ---- 1. the registration parses ---------------------------------------------------------------------------------------------------------------------------------
check("the doc's block: identity variant, no core stage, no extension, no law, no seat strings, order randomised 7501, exact null",
      reg["variant"] == "identity" and reg["extensions"] == [] and po.core_of(reg) == () and reg["law"] is None and reg["seat_strings"] == [] and reg["order_seed"] == 7501 and reg["null"] == "exact" and reg["members"] == [], reg)
check("Stages: registration stages D, DB, DR, each C against B (arms B and C)", reg["extra_stages"] == ["D", "DB", "DR"] and reg["stage_arms"] == {"D": ("B", "C"), "DB": ("B", "C"), "DR": ("B", "C")}, (reg["extra_stages"], reg["stage_arms"]))
check("`Stage groups: D 36, DB 36, DR 36` parses into reg['stage_groups']", reg["stage_groups"] == {"D": 36, "DB": 36, "DR": 36}, reg["stage_groups"])
check("Sessions: 1 = DB, D, DR with 3 replacements and hard 4.75 h", reg["sessions"] == {"offbulk-1": ["DB", "D", "DR"]} and reg["session_repl"] == {"offbulk-1": 3} and reg["session_hard_h"] == {"offbulk-1": 4.75}, reg["sessions"])
check("stages_of is the registration stages alone (no core stage is required)", po.stages_of(reg) == ["D", "DB", "DR"], po.stages_of(reg))
check("the CPU stages' tables: DB Bulk 600 MB 200 s, D Auto 600 MB 200 s, DR Realtime 100 MB 150 s; diagnostics off on all three, no RWM_* env",
      [po.armspec(reg, s, "c2-100", "B") for s in ("DB", "D", "DR")] == [(600_000_000, 200, "bulk", ["LD_DIAGS=off"]), (600_000_000, 200, "auto", ["LD_DIAGS=off"]), (100_000_000, 150, "realtime", ["LD_DIAGS=off"])],
      [po.armspec(reg, s, "c2-100", "B") for s in ("DB", "D", "DR")])
check("the arm C's spec is B's (the binary alone differs): no arm env; the seats are BASE (B) and CAND (C)", po.armspec(reg, "DR", "c2-100", "C") == po.armspec(reg, "DR", "c2-100", "B") and po.seat_of("B") == "BASE" and po.seat_of("C") == "CAND"
      and po.seats_of_stage("DB", reg) == ("BASE", "CAND") and po.armspec(reg, "D", "c2-100", "K") is None)
check("DR runs the reliable window (rho = 1) as stage R does: no RWM_C_RELIABLE token, the rho witness is required", "RWM_C_RELIABLE=0" not in po.armspec(reg, "DR", "c2-100", "C")[3] and po.STAGE_RHO1["DR"] and po.STAGE_RHO1["DB"] and po.STAGE_RHO1["D"])
check("row prices 80 / 80 / 30", (po.ROW_S["DB"], po.ROW_S["D"], po.ROW_S["DR"]) == (80, 80, 30))

# ---- 2. the numbers the doc quotes, through the verbs the envelope calls ----------------------------------------------------------------------------------------
check("budget-token offbulk-1 prints 15740", cli("budget-token", "offbulk-1")[:2] == (0, "15740"), cli("budget-token", "offbulk-1"))
check("hard-offset offbulk-1 prints 17100 (4.75 h)", cli("hard-offset", "offbulk-1")[:2] == (0, "17100"), cli("hard-offset", "offbulk-1"))
check("stages offbulk-1 prints `db d dr`; stages all the same (no core stage in the rehearsal)", cli("stages", "offbulk-1")[:2] == (0, "db d dr") and cli("stages", "all")[:2] == (0, "db d dr"), (cli("stages", "offbulk-1"), cli("stages", "all")))
check("stage-plan db / d / dr = obDB / obD / obDR; stage-hint DB bulk, D auto, DR realtime",
      [cli("stage-plan", s)[1] for s in ("db", "d", "dr")] == ["obDB", "obD", "obDR"] and [cli("stage-hint", s)[1] for s in ("DB", "D", "DR")] == ["bulk", "auto", "realtime"])
check("stage-seats DB / D / DR: BASE CAND; session-seats BASE CAND (no MID, no KCPU)", all(cli("stage-seats", s)[1] == "BASE CAND" for s in ("DB", "D", "DR")) and cli("session-seats")[1] == "BASE CAND")
check("min-stage: the stage's worst case + 600 s (DB / D 6360, DR 2760)", [cli("min-stage", s)[1] for s in ("DB", "D", "DR")] == ["6360", "6360", "2760"], [cli("min-stage", s) for s in ("DB", "D", "DR")])
check("the arm order and the binary slot come from `order: randomised 7501`", cli("order")[1] == "7501" and "randomised 7501" in cli("order-line")[1])
check("the battery verb armspec obDR c2-100 C prints `100000000 150 realtime LD_DIAGS=off`", cli("armspec", "obDR", "c2-100", "C")[1] == "100000000 150 realtime LD_DIAGS=off", cli("armspec", "obDR", "c2-100", "C"))

# ---- 3. the tables ----------------------------------------------------------------------------------------------------------------------------------------------
tabs = {s: po.table_groups(s, reg) for s in ("DB", "D", "DR")}
check("plan tables: 72 rows each (36 groups x B and C, one cell)", all(len(t) == 72 for t in tabs.values()) and [cli("count", "ob" + s)[1] for s in ("DB", "D", "DR")] == ["72", "72", "72"], {s: len(t) for s, t in tabs.items()})
for s, t in tabs.items():
    groups = {}
    for cell, _, arm, seed, rep, g in t:
        groups.setdefault(g, []).append((arm, seed, rep))
    ok = sorted(groups) == list(range(36)) and all(sorted(a for a, _, _ in v) == ["B", "C"] and len({(sd, rp) for _, sd, rp in v}) == 1 for v in groups.values())
    ok = ok and all(v[0][1] == ("42", "7")[g % 2] and v[0][2] == g // 2 + 1 for g, v in groups.items())
    ok = ok and all([a for a, _, _ in groups[g]] == po.random_order("ob-order", 7501, s, g, "c2-100", ["B", "C"]) for g in groups)
    check(f"stage {s}: every group runs B and C once on seed 42 / 7 alternating, rep = group // 2 + 1, in the randomised order of the seed", ok)
check("the binary slot of each group is a bijection of its arms (ob-slot)", all(sorted(po.slot_map(reg, s, g).values()) == [0, 1] for s in ("DB", "D", "DR") for g in (0, 1, 35)))
check("the smoke table of each stage is one row per arm at c2-100", all([r[2] for r in po.stage_table("ob" + s, reg, smoke=True)] == ["B", "C"] for s in ("DB", "D", "DR")))

# ---- 4. the old registrations are unchanged ---------------------------------------------------------------------------------------------------------------------
old = po.parse_registration(open(OLDP, encoding="utf-8").read())
check("cleanup_cpu_reg.md (no `Stage groups:` line): stage_groups empty, D stays 12 groups, core A R P M kept", old["stage_groups"] == {} and po.stage_groups(old, "D") == 12 and po.core_of(old) == po.CORE and po.stage_groups(old, "TF") == 6, old["stage_groups"])
check("cleanup_cpu_reg.md: stages_of lists core A R P M, then D; D's arms B and C, 12 groups x 2 = 24 rows", po.stages_of(old) == ["A", "R", "P", "M", "D"] and po.stage_arms(old, "D") == ("B", "C") and po.rows_per_stage(old, "D") == 24, po.stages_of(old))
check("`Seat strings: none` parses to no item and a real item still parses", po.parse_seat_strings("Seat strings: none") == [] and po.parse_seat_strings("Seat strings: BASE forbid a,b") == [("BASE", "forbid", "a"), ("BASE", "forbid", "b")])
try:
    po.parse_seat_strings("Seat strings: nobody need x")
    bad_seat = False
except ValueError:
    bad_seat = True
check("a seat-strings item naming no seat is still an error", bad_seat)

# ---- 5. the witnesses and the envelope's host-side steps --------------------------------------------------------------------------------------------------------
good = {"gate_tok": {"cli": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0"}, "srv": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0"}}, "n_diag": 0, "n_hoff": 0, "wr_cli": True, "wr_srv": True}
leak = dict(good, gate_tok={"cli": dict(good["gate_tok"]["cli"], RWM_DIAG="1"), "srv": good["gate_tok"]["srv"]})
for s in ("D", "DB", "DR"):
    check(f"witness_problems {s}: a diagnostics-off row passes; RWM_DIAG=1, a [DIAG] line or a missing window_reliable is a void",
          po.witness_problems(s, "c2-100", "B", good, reg, "new") == [] and [l for l, _ in po.witness_problems(s, "c2-100", "C", leak, reg, "new")] == ["VOID-WITNESS"]
          and [l for l, _ in po.witness_problems(s, "c2-100", "C", dict(good, n_diag=3), reg, "new")] == ["VOID-WITNESS"] and [l for l, _ in po.witness_problems(s, "c2-100", "C", dict(good, wr_cli=None), reg, "new")] == ["VOID-RHO"])
    check(f"smoke_clauses {s}: the two CPU clauses", po.smoke_clauses(s) == ("cpu_cli/GB", "cpu_srv/GB"))
check("the D-stage set is D, DB, DR and the battery's plan ids are known to the table", po.D_STAGES == ("D", "DB", "DR") and all(po.STAGE_OF_PLAN["ob" + s] == s for s in po.D_STAGES))

TMP = tempfile.mkdtemp()


def mkrow(stage, cell, arm, seed, rep, shift=1.0, **kw):
    rng = random.Random(f"{stage}{arm}{seed}{rep}")
    r = {"arm": arm, "cell": cell, "stage": stage, "plan": "ob" + stage, "seed": seed, "rep": rep, "status": "LIVE", "bytes": 100_000_000 if stage == "DR" else 600_000_000, "mbps": 80 + rng.random(),
         "cpu_cli": 20 * shift + rng.random(), "cpu_srv": 25 * shift + rng.random(), "w69": {}, "dnf": None}
    r.update(kw)
    return r


def ledger(stage, shift_c, name=None, extra=(), done=True, skip=()):
    p = os.path.join(TMP, name or stage + ".log")
    with open(p, "w") as f:
        for cell, _, arm, seed, rep, g in po.table_groups(stage, reg):
            if (g, arm) not in skip:
                f.write("P69ROW " + json.dumps(mkrow(stage, cell, arm, seed, rep, shift_c if arm == "C" else 1.0)) + "\n")
        for r in extra:
            f.write("P69ROW " + json.dumps(r) + "\n")
        if done:
            f.write("LD-BATTERY-DONE\n")
    return p


os.environ["LD_OB_REG"] = REGP
lg = {s: ledger(s, 0.95) for s in ("DB", "D", "DR")}
check("the envelope's ledger check (`plan_offbulk.py check obDB`): 72 slots of 72, done", all(cli("check", "ob" + s, lg[s])[0] == 0 for s in lg), [cli("check", "ob" + s, lg[s]) for s in lg])
lg_short = ledger("D", 0.95, "Dshort.log", skip={(5, "C")})
check("a ledger with a slot missing fails the check", cli("check", "obD", lg_short)[0] == 1)
def one_row_ledger(name, row):
    p = os.path.join(TMP, name)
    open(p, "w").write("P69ROW " + json.dumps(row) + "\n")
    return p


check("replacement rule: a witness void at DR or DB is re-run once (`replace`); a CAND crash is a finding and never replaced, a BASE crash is",
      cli("replace", "obDR", one_row_ledger("v.log", mkrow("DR", "c2-100", "C", "42", 1, status="VOID-WITNESS")), "c2-100", "C", "42", "1")[:2] == (0, "void-witness")
      and cli("replace", "obDB", one_row_ledger("v2.log", mkrow("DB", "c2-100", "B", "7", 1, status="VOID-RHO")), "c2-100", "B", "7", "1")[:2] == (0, "void-rho")
      and cli("replace", "obDB", one_row_ledger("c.log", mkrow("DB", "c2-100", "C", "42", 1, status="NO_DATA")), "c2-100", "C", "42", "1")[0] == 1
      and cli("replace", "obDB", one_row_ledger("b.log", mkrow("DB", "c2-100", "B", "42", 1, status="NO_DATA")), "c2-100", "B", "42", "1")[0] == 0)
lg_short_dr = ledger("DR", 0.95, "DRshort.log", skip={(5, "C")})
sm = os.path.join(TMP, "smoke.log")
with open(sm, "w") as f:
    for cell, _, arm, seed, rep in po.stage_table("obDB", reg, smoke=True):
        f.write("P69ROW " + json.dumps(mkrow("DB", cell, arm, seed, rep)) + "\n")
check("the rehearsal's smoke check reads the DB smoke rows (both arms, CPU fields non-null) and passes", so.smoke("obDB", sm, out=lambda *_: None) == 0)
rep_lines = []
so.stage_report("obDR", [lg["DR"]], out=rep_lines.append)
check("the stage report counts the 72 DR rows and fails nothing for a stage outside the family", rep_lines[0].startswith("OBREPORT stage=DR plan=obDR rows=72") and any("OBCELL DR/c2-100 arm=B rows=36" in x for x in rep_lines), rep_lines[:3])

# the guard-session step: a session with these stages alone, --partial, and the full re-score's required-stage check
rc = subprocess.run([sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", REGP, "DB=" + lg["DB"], "D=" + lg["D"], "DR=" + lg["DR"], "--partial"], capture_output=True, text=True)
check("offbulk_guard score --partial over DB, D, DR: rc 0, GUARD-DB / GUARD-DR cpu lines, a partial verdict, no stage required but these", rc.returncode == 0 and "GUARD-STAGES required=D,DB,DR " in rc.stdout and "GUARD-DB cpu_cli/GB" in rc.stdout
      and "GUARD-DR cpu_srv/GB" in rc.stdout and "GUARD-D cpu_cli/GB" in rc.stdout and "GUARD-VERDICT-PARTIAL" in rc.stdout, rc.stdout[-600:] + rc.stderr[-400:])
rc = subprocess.run([sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", REGP, "DB=" + lg["DB"], "D=" + lg["D"], "DR=" + lg["DR"]], capture_output=True, text=True)
check("the host's full re-score of the three ledgers (not partial) reads no missing stage", rc.returncode == 0 and "missing" not in rc.stdout.lower() and "GUARD-VERDICT " in rc.stdout, rc.stdout[-500:] + rc.stderr[-300:])
rc = subprocess.run([sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", REGP, "DB=" + lg["DB"], "D=" + lg["D"], "DR=" + lg_short_dr], capture_output=True, text=True)
check("... and a stage with a short arm is UNSCOREABLE: the registered 36 groups are enforced (35 C rows of DR)", rc.returncode == 0 and "GUARD-VERDICT UNSCOREABLE" in rc.stdout and "rows=36+35" in rc.stdout, rc.stdout[-500:])
check("the d_report tags: GUARD-D unchanged for D, GUARD-DB / GUARD-DR for the new stages", b2.d_report([mkrow("D", "c2-100", a, "42", i) for a in ("B", "C") for i in range(1, 4)])[0].startswith("GUARD-D cpu_cli/GB")
      and b2.d_report([mkrow("DB", "c2-100", a, "42", i) for a in ("B", "C") for i in range(1, 4)], "DB")[0].startswith("GUARD-DB cpu_cli/GB"))
check("the group count under the stub's fast mode still shrinks: min(registered, LD_OB_GROUPS)", (po.N_GROUPS, po.REGISTERED_GROUPS) != (0, 0) and po.stage_groups(reg, "D") == (36 if po.N_GROUPS == po.REGISTERED_GROUPS else min(36, po.N_GROUPS)))

# ---- 6. the reader -----------------------------------------------------------------------------------------------------------------------------------------------
check("binomial helpers: sign test of 10 up / 0 down is 2 x 2^-10; 5 up / 5 down is 1; all ties is None", abs(cm.sign_p([1.1] * 10) - 2 / 1024) < 1e-12 and cm.sign_p([1.1] * 5 + [0.9] * 5) == 1.0 and cm.sign_p([1.0, 1.0]) is None)
check("the median's order-statistic interval: n = 5 none, n = 6 the extremes (coverage 1 - 2/64), n = 36 x(12)..x(25)", cm.median_ci95(list(range(5))) is None and cm.median_ci95(list(range(6))) == (0, 5)
      and cm.median_ci95(list(range(1, 37))) == (12, 25), (cm.median_ci95(list(range(6))), cm.median_ci95(list(range(1, 37)))))
cov = 1 - 2 * cm.binom_cdf(11, 36)
check("... and its exact coverage at n = 36 is >= 95 %", cov >= 0.95 and 1 - 2 * cm.binom_cdf(12, 36) < 0.95, cov)


def run_cm(*specs):
    r = subprocess.run([sys.executable, os.path.join(HERE, "cpu_main.py"), *specs], capture_output=True, text=True)
    return r.returncode, r.stdout.strip().split("\n"), r.stderr[-300:]


# a clean 5 % saving on C at every stage: RESOLVED-DOWN on both clauses
rcm, lines, err = run_cm("DB=" + lg["DB"], "D=" + lg["D"], "DR=" + lg["DR"])
check("cpu_main prints per stage (DB, D, DR in the order given) two clause lines and a goodput line, nothing else", rcm == 0 and len(lines) == 9 and [x.split()[1] for x in lines[::3]] == ["stage=DB", "stage=D", "stage=DR"]
      and all(x.startswith("CPUMAIN stage=") for x in lines) and lines[2].startswith("CPUMAIN stage=DB goodput C_over_B="), (lines, err))
l0 = lines[0]
check("a 5 % saving: n=36+36, r near 0.95, paired median near 0.95, sign_p tiny, an interval below 1, label RESOLVED-DOWN",
      l0.startswith("CPUMAIN stage=DB cpu_cli/GB n=36+36 r=0.9") and abs(float(l0.split(" r=")[1].split()[0]) - 0.95) < 0.02 and abs(float(l0.split("paired_median=")[1].split()[0]) - 0.95) < 0.02
      and " q=" in l0 and "sign_p=0.0000" in l0 and "label=RESOLVED-DOWN" in l0, l0)
check("the interval is [lo,hi] with hi < 1 on the saving", (lambda ci: len(ci) == 2 and float(ci[1]) < 1)(l0.split("ci95=[")[1].split("]")[0].split(",")), l0)
check("no decision, verdict or FIRED word in the output", not any(w in "\n".join(lines) for w in ("VERDICT", "FIRED", "PASS", "FAIL")))
# the exact figures on a synthetic ledger: ratios fixed by construction
rows = []
for g in range(36):
    seed, rep = ("42", "7")[g % 2], g // 2 + 1
    b = 10.0 + 0.01 * g
    rows.append(mkrow("D", "c2-100", "B", seed, rep, cpu_cli=b * 1.0, cpu_srv=b, mbps=100.0, bytes=1_000_000_000))
    rows.append(mkrow("D", "c2-100", "C", seed, rep, cpu_cli=b * 0.9, cpu_srv=b * 1.2, mbps=99.0, bytes=1_000_000_000))
lines = cm.stage_lines("D", rows)
check("exact: C = 0.9 B on cpu_cli per group: r = paired_median = 0.9000, sign_p = 2 x 2^-35, label RESOLVED-DOWN; goodput 0.9900",
      "r=0.9000" in lines[0] and "paired_median=0.9000" in lines[0] and "sign_p=%.4f" % (2 * 2.0 ** -36) in lines[0] and "label=RESOLVED-DOWN" in lines[0] and lines[2] == "CPUMAIN stage=D goodput C_over_B=0.9900", lines)
check("exact: C = 1.2 B on cpu_srv reads RESOLVED-UP", "r=1.2000" in lines[1] and "label=RESOLVED-UP" in lines[1], lines[1])
# a noisy B so that a 1 % shift is below q: UNRESOLVED(q=...)
rng = random.Random(3)
rows = []
for g in range(36):
    seed, rep = ("42", "7")[g % 2], g // 2 + 1
    for arm, sh in (("B", 1.0), ("C", 1.01)):
        rows.append(mkrow("D", "c2-100", arm, seed, rep, cpu_cli=20 * sh * (1 + rng.uniform(-0.2, 0.2)), cpu_srv=25 * sh * (1 + rng.uniform(-0.2, 0.2))))
lines = cm.stage_lines("D", rows)
check("a 1 % shift inside B's own half-split noise reads UNRESOLVED(q=<q>)", all("label=UNRESOLVED(q=0." in x for x in lines[:2]) and all(abs(float(x.split(" r=")[1].split()[0]) - 1) < float(x.split(" q=")[1].split()[0]) for x in lines[:2]), lines)
# q is the B half-split q95 of the registered function, grouped by seed
vb = {"42": [], "7": []}
for r in rows:
    if r["arm"] == "B":
        vb[r["seed"]].append(rw.clause_value(r, "cpu_cli/GB"))
check("q is s69c_report.q95_halfsplits over B's rows by seed (18 per seed: the fixed-seed sample, reproducible)", "q=%.4f" % sc.q95_halfsplits(vb) in lines[0] and sc.q95_halfsplits(vb) == sc.q95_halfsplits(vb) and sc.q95_halfsplits(vb) is not None)
check("q95_halfsplits enumerates exactly up to 10 rows per seed (unchanged) and returns None below 2 rows per seed",
      sc.MAX_SPLITS >= math.comb(10, 5) ** 2 and sc.q95_halfsplits({"42": [1.0], "7": [1.0, 2.0]}) is None)
# replacements supersede their void; DNF and non-LIVE rows are not read; a missing partner drops the pair
rows = []
for g in range(8):
    seed, rep = ("42", "7")[g % 2], g // 2 + 1
    rows.append(mkrow("D", "c2-100", "B", seed, rep, cpu_cli=10.0, cpu_srv=10.0))
    rows.append(mkrow("D", "c2-100", "C", seed, rep, cpu_cli=8.0 if g else 100.0, cpu_srv=10.0, status="VOID-WITNESS" if g == 0 else "LIVE"))
rows.append(mkrow("D", "c2-100", "C", "42", 1, cpu_cli=8.0, cpu_srv=10.0))      # the replacement of slot (42, 1)
rows.append(mkrow("D", "c2-100", "C", "7", 1, dnf=True))
lines = cm.stage_lines("D", rows)
check("a replacement supersedes its void (the C void at group 0 reads 8.0, not 100); a DNF final row drops out of n and of the pairs", "n=8+7 " in lines[0] and "r=0.8000" in lines[0] and "paired_median=0.8000" in lines[0], lines[0])
check("a stage with no C rows reads UNREAD, no crash", cm.stage_lines("D", [r for r in rows if r["arm"] == "B"])[0].endswith("UNREAD"))
check("q is None (label UNRESOLVED(q=None)) when a seed has fewer than 2 B rows", "q=None" in cm.stage_lines("D", [mkrow("D", "c2-100", "B", "42", 1), mkrow("D", "c2-100", "C", "42", 1)])[0] and "UNRESOLVED(q=None)" in cm.stage_lines("D", [mkrow("D", "c2-100", "B", "42", 1), mkrow("D", "c2-100", "C", "42", 1)])[0])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
