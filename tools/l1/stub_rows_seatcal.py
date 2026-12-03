"""Rows of the seat calibration built from the stub driver's logs (stubrun_gen.gen_seatcal) for the host unit tests: stub_row(plan, arm, seed, rep) runs the generator under the arm's seat and parses its logs with
s_seatcal.row_of, with an installs.txt beside it (the envelope's install lines: one good `step=install` line per seat unless the caller passes its own)."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import plan_seatcal as pl  # noqa: E402
import s_seatcal as sc  # noqa: E402

for _s in pl.SEAT_ORDER:      # the parser reads each seat's expected sha from LD_SHA_<SEAT> and its path from LD_BIN_<SEAT>
    os.environ["LD_SHA_" + _s] = pl.PIN_SHA
    os.environ["LD_BIN_" + _s] = f"/x/bin-{_s}/raptorpath"


def install_line(stage, group, attempt, seat, step="install", epoch=1000.0, inode=7, sha=None):
    return f"SEATCAL-INSTALL stage={stage} group={group} attempt={attempt} seat={seat} step={step} path=/x/bin-{seat}/raptorpath sha256={sha or pl.PIN_SHA} inode={inode} epoch={epoch}"


def stub_row(plan_id, arm, seed=None, rep=None, group=0, attempt=1, install_lines=None, extra_env=None, bad=None, cell=pl.CELL, first_gates=None):
    """first_gates: the gates_sha of the stage ledger's first row (written as $outdir/ld.log); the seed and rep default to the group's."""
    st = pl.PLAN_STAGE[plan_id]
    seed = seed or pl.SEEDS[st][group % 2]
    rep = rep or group // 2 + 1
    seat = pl.seat_of(plan_id, arm)
    spec = pl.armspec(plan_id, cell, arm)
    tmp = tempfile.mkdtemp(prefix="sck-")
    outdir = tempfile.mkdtemp(prefix="sck-out-")
    with open(os.path.join(outdir, "installs.txt"), "w", newline="\n") as fh:
        for ln in (install_lines if install_lines is not None else [install_line(st, group, attempt, seat)]):
            fh.write(ln + "\n")
    if first_gates:
        with open(os.path.join(outdir, "ld.log"), "w", newline="\n") as fh:
            fh.write('P69ROW {"gates_sha": "%s"}\n' % first_gates)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("RWM_", "STUB_BAD", "LD_SEATCAL"))}
    env.update({"STUB_TMP": tmp, "LD_PLAN": plan_id, "SEED": str(seed), "RWM_BIN": f"/x/bin-{seat}/raptorpath", "LD_TEST_SEAMS": "0", "RWM_DIAG": "1"})
    for tok in spec[3]:
        k, v = tok.split("=", 1)
        env[k] = v
    env.update(extra_env or {})
    if bad:
        env["STUB_BAD_SEATCAL"] = bad
    drv = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "stubrun_gen.py"), "c2", "c3", spec[2], str(spec[0]), "1", "single"], capture_output=True, text=True, env=env, cwd=HERE)
    assert drv.returncode == 0, drv.stderr[-800:]
    rd = lambda n: open(os.path.join(tmp, n), encoding="utf-8").read().split("\n")      # noqa: E731
    wp = os.path.join(tmp, "rwm-wire.txt")
    return sc.row_of(plan_id, cell, arm, seed, rep, 0, 60, drv.stdout.split("\n"), rd("rwm-c.log"), rd("rwm-s.log"), 0, pl.PIN_SHA, wire=lc.read(wp) if os.path.exists(wp) else None, outdir=outdir)
