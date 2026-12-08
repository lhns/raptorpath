#!/usr/bin/env python3
"""Registration Amendment 1: the tools/l1 tests are hermetic against the launch environment.

A launch exports LD_BIN_SHA_<SEAT>, LD_RUN_*, LD_PIN_* ... (section 9a) and loopdiag_run_all.sh runs the parser tests in that same environment; plan_rejoin.py rehearsal-check reads LD_BIN_SHA_*, so a
test that did not scrub it compared the REAL shas against its stub's (R2 aborted ABORT-TESTS on the VM). This test (1) pins the scrub (hermetic.py), (2) fails when any test file lacks it, and (3) runs the
parser-test step of each plan under EACH of section 9a's five launch environments, exported with the real shas and dummy run dirs: all must exit 0.
Run: python3 test_hermetic_env.py"""
import hermetic  # noqa: F401  (Amendment 1)
import ast
import glob
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:1500]) if not ok else ""), flush=True)
    if not ok:
        fails += 1


# the registered shas (section 9a): the rehearsal R1's real binaries; the build sources are B accbe909 and S 17c10fbe
BASE_SHA = "c83829e6a836164e154cf5562932e5a77bd20046aa3ef7282f35d089b024ffda"
CAND_SHA = "bcfcf1fb4d9ec1caeb3746e58012fef76442f3993e0604290e361269e1b4cab1"
B_SHA, S_SHA = "accbe909aa9820ae9366d287c2c62941aeb38636", "17c10fbeaad4aa678aa2d70cc5500796243a0724"

# (1) the scrub itself
env = {"LD_BIN_SHA_B": "x", "LD_BIN_SHA_S": "x", "LD_BIN_PREBUILT_BASE": "x", "LD_PIN_CAND": "x", "LD_RUN_OB1": "x", "LD_RUN_OBR": "x", "LD_REHEARSE": "1", "LD_REHEARSAL_RUN": "x", "LD_HARD": "1", "LD_PLAN": "p",
       "LD_OB_REG": "x", "LD_PRIOR_TOOLS": "x", "LD_MACHINE": "new", "LD_TEST_SEAMS": "1", "PATH": "/bin", "RWM_X": "1"}
gone = hermetic.scrub(env)
check("hermetic.scrub removes every launch variable and nothing else", sorted(env) == ["LD_TEST_SEAMS", "PATH", "RWM_X"] and len(gone) == 13, (sorted(env), gone))
check("importing hermetic scrubbed this process's own environment", not [k for k in os.environ if k.startswith(hermetic.PREFIXES) or k in hermetic.NAMES])

# (2) every test file carries the scrub
miss = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(HERE, "test_*.py"))) if "import hermetic" not in open(p, encoding="utf-8").read()]
check("every test_*.py imports hermetic (no test can read a launch variable it did not set)", not miss, miss)
miss_sh = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(HERE, "test_*.sh"))) if "Amendment 1" not in open(p, encoding="utf-8").read()]
check("every test_*.sh unsets the launch variables", not miss_sh, miss_sh)
for p in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
    ast.parse(open(p, encoding="utf-8").read())

# (3) the parser-test step of each plan, under each launch env
tmp = tempfile.mkdtemp(prefix="hermetic-")
dirs = {k: os.path.join(tmp, k) for k in ("R1", "R2", "RA", "tools")}
for d in dirs.values():
    os.makedirs(d)
open(os.path.join(dirs["R2"], "BINSHA.txt"), "w").write(f"{'a' * 64}  /dev/shm/x/B/raptorpath  seat=B\n{'c' * 64}  /dev/shm/x/M/raptorpath  seat=M\n{'b' * 64}  /dev/shm/x/S/raptorpath  seat=S\n")   # a stub's, NOT the real shas
now = int(time.time())
fix_a = os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_reg.md")
fix_e = os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_e_reg.md")
prebuilt_ob = {"LD_BIN_PREBUILT_BASE": dirs["R1"] + "/binsob/BASE-raptorpath", "LD_BIN_SHA_BASE": BASE_SHA, "LD_BIN_PREBUILT_CAND": dirs["R1"] + "/binsob/CAND-raptorpath", "LD_BIN_SHA_CAND": CAND_SHA}
RJ_B_SHA, RJ_M_SHA, RJ_S_SHA = BASE_SHA, "648c900d99dd6eec608067808a1ea6b2d214beba4dcf66bd986fffc5ec11fc02", "4d7bfbed689f57a250b09471a2122ffdceb009aa0f4971431283cfe13d5e7dc5"      # rejoin-3 seats B / M / S (the built VM binaries; B is c83829e6...)
prebuilt_rj = {"LD_BIN_PREBUILT_M": dirs["R1"] + "/binsob/MID-raptorpath", "LD_BIN_SHA_M": RJ_M_SHA, "LD_BIN_PREBUILT_B": dirs["R1"] + "/binsob/BASE-raptorpath", "LD_BIN_SHA_B": RJ_B_SHA, "LD_BIN_PREBUILT_S": dirs["R1"] + "/binsob/CAND-raptorpath", "LD_BIN_SHA_S": RJ_S_SHA}
common = {"LD_MACHINE": "new", "LD_PRIOR_TOOLS": dirs["tools"]}
ENVS = {
    "R1 core rehearsal": dict(common, LD_PLAN="offbulk-1", LD_REHEARSE="1", LD_OB_REG=fix_e, LD_PIN_BASE=B_SHA, LD_PIN_CAND=S_SHA, LD_HARD=str(now + 7200)),
    "R2 rejoin-3 rehearsal": dict(common, LD_PLAN="rejoin-3", LD_REHEARSE="1", LD_HARD=str(now + 8400), **prebuilt_rj),
    "A session": dict(common, LD_PLAN="offbulk-1", LD_OB_REG=fix_a, LD_RUN_OBR=dirs["R1"], LD_PIN_BASE=B_SHA, LD_PIN_CAND=S_SHA, LD_HARD=str(now + 16200), **prebuilt_ob),
    "E session": dict(common, LD_PLAN="offbulk-2", LD_OB_REG=fix_e, LD_RUN_OBR=dirs["R1"], LD_RUN_OB1=dirs["RA"], LD_HARD=str(now + 16200), **prebuilt_ob),
    "B session": dict(common, LD_PLAN="rejoin-3", LD_REHEARSAL_RUN=dirs["R2"], LD_HARD=str(now + 16800), **prebuilt_rj),
    "rejoin-4 rehearsal": dict(common, LD_PLAN="rejoin-4", RJ_SESSION="rejoin-4", LD_REHEARSE="1", LD_HARD=str(now + 5400), **prebuilt_rj),      # registration 3: run_all exports RJ_SESSION
    "rejoin-4 session": dict(common, LD_PLAN="rejoin-4", RJ_SESSION="rejoin-4", LD_REHEARSAL_RUN=dirs["R2"], LD_HARD=str(now + 5400), **prebuilt_rj),
    "rejoin-5 rehearsal": dict(common, LD_PLAN="rejoin-5", RJ_SESSION="rejoin-5", LD_REHEARSE="1", LD_HARD=str(now + 5400), **prebuilt_rj),      # the rejoin-handshake rtt0 session: as rejoin-4
    "rejoin-5 session": dict(common, LD_PLAN="rejoin-5", RJ_SESSION="rejoin-5", LD_REHEARSAL_RUN=dirs["R2"], LD_HARD=str(now + 5400), **prebuilt_rj),
    "brake-dial rehearsal": dict(common, LD_PLAN="brake-dial-1", LD_REHEARSE="1", LD_HARD=str(now + 6000), **prebuilt_rj),      # reg-brake-dial.md: seats B / P / S (the launch variables are what matters here)
    "brake-dial session": dict(common, LD_PLAN="brake-dial-1", LD_REHEARSAL_RUN=dirs["R2"], LD_HARD=str(now + 15600), **prebuilt_rj),
    "vm-knee rehearsal": dict(common, LD_PLAN="vm-knee-1", LD_REHEARSE="1", LD_HARD=str(now + 5400), **prebuilt_rj),      # vm-knee-plan.md: one seat T (the launch variables are what matters here)
    "vm-knee session": dict(common, LD_PLAN="vm-knee-1", LD_REHEARSAL_RUN=dirs["R2"], LD_HARD=str(now + 6000), **prebuilt_rj),
}
# the parser-test steps of loopdiag_run_all.sh: PRJ (rejoin) and P69 with OB=1 (off-Bulk), as it runs them (the python ones; the .sh ones are pinned by the static check above)
RJ_TESTS = ["test_plan_rejoin.py", "test_s_rejoin.py", "test_s_rejoin_r.py", "test_s_rejoin_t.py", "test_blackout_inject.py", "test_s_rejoin_reg3.py", "test_s_rejoin_reg_hs.py", "test_netem_ge.py"]
BD_TESTS = ["test_plan_brake_dial.py", "test_s_brake_dial.py"]      # the brake-dial guard (PBD) runs these two
KN_TESTS = ["test_plan_vm_knee.py", "test_s_vm_knee.py"]      # the vm-knee session (PKN) runs these two
OB_TESTS = ("test_l1common.py test_pool54.py test_guard_v2.py test_bbr48_parse.py test_place38_parse.py test_s67.py test_s68.py test_plan69.py test_plan69c.py "
            "test_exact_null.py test_offbulk_options.py test_plan_offbulk.py test_offbulk.py test_offbulk_dry.py test_truth_check.py test_guard_stages.py test_s_offbulk.py test_offbulk_batch.py "
            "test_offbulk_rejoin.py test_scrub_env.py").split()
for label, e in ENVS.items():
    tests = RJ_TESTS if "rejoin" in e["LD_PLAN"] else (BD_TESTS if "brake-dial" in e["LD_PLAN"] else (KN_TESTS if "vm-knee" in e["LD_PLAN"] else OB_TESTS))
    bad = []
    full = dict(os.environ, **e)
    for t in tests:
        r = subprocess.run([sys.executable, t], cwd=HERE, env=full, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            bad.append((t, r.returncode, "\n".join((r.stdout + r.stderr).splitlines()[-6:])))
    check(f"{label}: the parser-test step ({len(tests)} tests) exits 0 with 0 FAIL under the launch env", not bad, bad)

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
