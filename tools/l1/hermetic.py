"""Import first in every test_*.py: removes the launch environment a test does not own.

A launch (loopdiag_run_all.sh) runs the parser tests inside its own environment (LD_BIN_SHA_<SEAT>, LD_BIN_PREBUILT_<SEAT>, LD_PIN_*, LD_RUN_*, LD_REHEARSE, LD_REHEARSAL_RUN, LD_HARD, LD_PLAN, LD_OB_REG,
LD_PRIOR_TOOLS, LD_MACHINE): a test that reads a variable it did not set (plan_rejoin.py rehearsal-check reads LD_BIN_SHA_*) then compares the REAL shas against its stub's. Registration Amendment 1: the tests run
hermetically; a test that wants one of these passes it explicitly to its own subprocess. test_hermetic_env.py proves it under each launch env of the registration and fails when a test file lacks this import."""
import os

PREFIXES = ("LD_BIN_SHA_", "LD_BIN_PREBUILT_", "LD_PIN_", "LD_RUN_", "LD_REHEARS")
NAMES = ("LD_HARD", "LD_PLAN", "LD_OB_REG", "LD_PRIOR_TOOLS", "LD_MACHINE", "RJ_SESSION")


def scrub(environ=None):
    """Delete the launch variables from `environ` (default os.environ); returns the names removed."""
    env = os.environ if environ is None else environ
    gone = sorted(k for k in env if k.startswith(PREFIXES) or k in NAMES)
    for k in gone:
        del env[k]
    return gone


scrub()
