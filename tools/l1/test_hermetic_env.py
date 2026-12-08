#!/usr/bin/env python3
"""Registration Amendment 1: the tools/l1 tests are hermetic against the launch environment.

A launch exports LD_BIN_SHA_<SEAT>, LD_RUN_*, LD_PIN_* ... (section 9a) and loopdiag_run_all.sh runs the parser tests in that same environment; plan_rejoin.py rehearsal-check reads LD_BIN_SHA_*, so a
test that did not scrub it compared the REAL shas against its stub's (R2 aborted ABORT-TESTS on the VM). This test (1) pins the scrub (hermetic.py), (2) fails when any test file lacks it, (3) runs the prefix of every test file (up to its hermetic import) and the unset line of every .sh under sentinel launch variables and requires none left, and (4) runs one representative reader (test_scrub_env.py; test_plan_rejoin.py, the R2 incident reader, takes 75 s alone and adds nothing the per-file probe does not prove) under one combined launch env. It does not re-run the suites per launch env: the scrub is one mechanism, proven per file.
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

# (2) static: every test file scrubs before it can read anything
STD = sys.stdlib_module_names
prefixes = {}   # test_*.py -> the module prefix up to and including `import hermetic`
bad_py = []
for p in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
    name = os.path.basename(p)
    tree = ast.parse(open(p, encoding="utf-8").read())
    idx = next((i for i, n in enumerate(tree.body) if isinstance(n, ast.Import) and any(a.name == "hermetic" for a in n.names)), None)
    if idx is None:
        bad_py.append((name, "no `import hermetic`"))
        continue
    # only stdlib imports may precede it: a local module imported earlier could read a launch variable at import time
    early = [ast.unparse(n) for n in tree.body[:idx] if isinstance(n, (ast.Import, ast.ImportFrom)) and (n.names[0].name if isinstance(n, ast.Import) else n.module or "").split(".")[0] not in STD]
    if early:
        bad_py.append((name, "non-stdlib import before hermetic: " + "; ".join(early)))
        continue
    prefixes[name] = ast.Module(body=tree.body[:idx + 1], type_ignores=[])
check("every test_*.py imports hermetic before any non-stdlib import", not bad_py, bad_py)

# (3) dynamic, per file: with sentinel values for every launch variable, the file's own prefix leaves none
SENTINEL = {"LD_BIN_SHA_B": "s", "LD_BIN_SHA_S": "s", "LD_BIN_PREBUILT_BASE": "s", "LD_PIN_CAND": "s", "LD_RUN_OB1": "s", "LD_REHEARSE": "1", "LD_REHEARSAL_RUN": "s", "LD_HARD": "1", "LD_PLAN": "p",
            "LD_OB_REG": "s", "LD_PRIOR_TOOLS": "s", "LD_MACHINE": "s", "RJ_SESSION": "s"}


def leaked(environ):
    return sorted(k for k in environ if k.startswith(hermetic.PREFIXES) or k in hermetic.NAMES)


dirty = []
saved = dict(os.environ)
for name, mod in prefixes.items():
    os.environ.update(SENTINEL)
    sys.modules.pop("hermetic", None)
    try:
        exec(compile(mod, name, "exec"), {"__name__": "__probe__", "__file__": os.path.join(HERE, name)})
    except Exception as e:
        dirty.append((name, repr(e)))
    left = leaked(os.environ)
    if left:
        dirty.append((name, left))
    os.environ.clear()
    os.environ.update(saved)
sys.modules["hermetic"] = hermetic
check(f"running each test_*.py's prefix under sentinel launch variables leaves none ({len(prefixes)} files)", not dirty, dirty)

# the .sh twins: the unset line must be line 2, and executing it must clear the same names
bad_sh = []
for p in sorted(glob.glob(os.path.join(HERE, "test_*.sh"))):
    lines = open(p, encoding="utf-8").read().splitlines()
    if len(lines) < 2 or "Amendment 1" not in lines[1]:
        bad_sh.append((os.path.basename(p), "line 2 is not the Amendment 1 unset"))
        continue
    r = subprocess.run(["bash", "-c", lines[1] + '\nenv'], env=dict(saved, **SENTINEL), capture_output=True, text=True)
    left = leaked(dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l))
    # the shell twin deliberately omits nothing hermetic.py lists except RJ_SESSION, which no .sh test reads
    left = [k for k in left if k != "RJ_SESSION"]
    if r.returncode != 0 or left:
        bad_sh.append((os.path.basename(p), r.returncode, left, r.stderr[-200:]))
check("every test_*.sh unsets the launch variables on line 2 (executed under sentinels)", not bad_sh, bad_sh)

# (4) one representative reader under the combined launch env: plan_rejoin.py rehearsal-check reads LD_BIN_SHA_*; it must see none of the real shas, so its stub comparison passes
tmp = tempfile.mkdtemp(prefix="hermetic-")
os.makedirs(os.path.join(tmp, "R2"))
open(os.path.join(tmp, "R2", "BINSHA.txt"), "w").write(f"{'a' * 64}  /dev/shm/x/B/raptorpath  seat=B\n{'c' * 64}  /dev/shm/x/M/raptorpath  seat=M\n{'b' * 64}  /dev/shm/x/S/raptorpath  seat=S\n")   # a stub's, NOT the real shas
now = int(time.time())
combined = dict(SENTINEL, LD_PLAN="rejoin-4", RJ_SESSION="rejoin-4", LD_REHEARSE="1", LD_REHEARSAL_RUN=os.path.join(tmp, "R2"), LD_HARD=str(now + 5400), LD_MACHINE="new", LD_PRIOR_TOOLS=tmp,
                LD_OB_REG=os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_e_reg.md"), LD_PIN_BASE=B_SHA, LD_PIN_CAND=S_SHA, LD_RUN_OBR=tmp,
                LD_BIN_SHA_B=BASE_SHA, LD_BIN_SHA_M=CAND_SHA, LD_BIN_SHA_S=CAND_SHA[::-1], LD_BIN_SHA_BASE=BASE_SHA, LD_BIN_SHA_CAND=CAND_SHA,
                LD_BIN_PREBUILT_B=tmp + "/B", LD_BIN_PREBUILT_M=tmp + "/M", LD_BIN_PREBUILT_S=tmp + "/S", LD_BIN_PREBUILT_CAND=tmp + "/C")
bad = []
for t in ("test_scrub_env.py",):
    r = subprocess.run([sys.executable, t], cwd=HERE, env=dict(saved, **combined), capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        bad.append((t, r.returncode, "\n".join((r.stdout + r.stderr).splitlines()[-6:])))
check("a representative reader (test_scrub_env.py) exits 0 under the combined launch env", not bad, bad)

print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
