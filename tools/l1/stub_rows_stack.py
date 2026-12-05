"""Rows of the stack session built from the stub driver's logs (stubrun_gen.gen_stack) for the host unit tests: stub_row(plan, cell, arm, seed, rep) runs the generator under the arm's seat and env and parses its logs with s_stack.row_of."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_stack as ps  # noqa: E402
import s_stack as sk  # noqa: E402

ARGS = {"c1s-400": ("c1", "c1", "single"), "c1d-400": ("c1", "c1", "dual"), "c2-100": ("c2", "c2", "single"), "c8-100": ("c2", "c3", "single")}


for _s in ps.SEATS:      # the parser reads each seat's expected sha from LD_SHA_<SEAT>
    os.environ["LD_SHA_" + _s] = ps.PIN_SHA[_s]


def stub_row(plan_id, cell, arm, seed="42", rep=1, extra_env=None, bad=None):
    spec = ps.armspec(plan_id, cell, arm)
    tmp = tempfile.mkdtemp(prefix="stk-")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("RWM_", "STUB_BAD"))}
    env.update({"STUB_TMP": tmp, "LD_PLAN": plan_id, "SEED": str(seed), "RWM_BIN": f"/x/bin-{ps.seat_of(plan_id, arm)}/raptorpath", "LD_TEST_SEAMS": "0"})
    env.update({"RWM_QUIC_CC": "bbr", "RWM_HOFF_GATE": "0"})      # the stack plans are the `legacy` machine (ADR-0086): the battery pins it under the arm env, as the stub engine's flipped default would otherwise answer
    for tok in spec[3]:
        if tok.startswith("LD_"):
            if tok == ps.DIAGS_OFF:
                env["RWM_DIAG"] = "0"
            continue
        k, v = tok.split("=", 1)
        env[k] = v
    env["RWM_DIAG"] = "1"
    if arm in ps.DIAG_OFF_ARMS:
        env["RWM_DIAG"] = "0"
    env.update({"LD_SHA_" + s: ps.PIN_SHA[s] for s in ps.SEATS})
    env.update(extra_env or {})
    if bad:
        env["STUB_BAD_STACK"] = bad
    ca, cb, mode = ARGS[cell]
    drv = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "stubrun_gen.py"), ca, cb, spec[2], str(spec[0]), "1", mode], capture_output=True, text=True, env=env, cwd=HERE)
    assert drv.returncode == 0, drv.stderr[-800:]
    rd = lambda n: open(os.path.join(tmp, n), encoding="utf-8").read().split("\n")      # noqa: E731
    return sk.row_of(plan_id, cell, arm, seed, rep, 0, 60, drv.stdout.split("\n"), rd("rwm-c.log"), rd("rwm-s.log"), 0, ps.PIN_SHA.get(ps.seat_of(plan_id, arm)))
