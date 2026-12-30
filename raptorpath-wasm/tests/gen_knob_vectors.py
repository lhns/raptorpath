"""Generate tests/knob_vectors.txt from the offline simulation's law functions.

The model's laws (src/knobs.rs) and the toy (tools/toy/toy2.py on toy-stage3-knobs) cannot share
code, so they share vectors (plan docs/derivations/visualizer-three-knobs-plan.md section 5.3).

Usage (outside the toy directory; the toy imports numpy):
    git show github/toy-stage3-knobs:tools/toy/toy.py  > DIR/toy.py
    git show github/toy-stage3-knobs:tools/toy/toy2.py > DIR/toy2.py
    python -I raptorpath-wasm/tests/gen_knob_vectors.py --toy-dir DIR --toy-sha SHA [--check]

Line format: `<rust_name> <arg>... -> <result> <source>`. An f64 is its 16-hex big-endian bit pattern,
a bool is 0 or 1. `toy` rows come from the toy's own function; `formula` rows from the derivation's
formula where the toy has no single function (L6 is event-structured there). Since stage 3d (e17b4c64)
the one-way term comes from the toy too (Sim.o_fwd). `#` starts a comment.
"""
import argparse
import difflib
import math
import os
import struct
import sys
import types

KNOB_LAW_REVISION = "17 (Revision 3)"
INF = math.inf
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knob_vectors.txt")


def hx(x):
    return struct.pack(">d", float(x)).hex()


def b(v):
    return "1" if v else "0"


def around(x):
    """x and its two IEEE neighbours (the exact-equality corners)."""
    return [math.nextafter(x, -INF), x, math.nextafter(x, INF)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--toy-dir", required=True)
    ap.add_argument("--toy-sha", required=True)
    ap.add_argument("--check", action="store_true", help="only print the diff against the committed file")
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.toy_dir))
    import toy2  # noqa: E402

    # The hold grid (s): the old named points of the superseded lifetime T, nudged by 1 and 2 %, kept as
    # values of H. The T laws (L1, the dequeue rule, its ack timeout R, L3's within-T) left the model
    # when T was superseded (owner 2026-12-30; docs/results/viz-lambda-scope.md section 5 item 3).
    GRID = [0.01] + [0.4 * (1 + s * k) for k in (0.0, 0.01, 0.02) for s in ((1,) if k == 0 else (-1, 1))] \
        + [2.0, 1e6, INF]
    rows = []

    def row(name, args, res, src):
        rows.append(f"{name} {' '.join(hx(x) for x in args)} -> {res} {src}")

    for H in GRID + [0.0, 0.02 * 0.98, 0.02, 0.02 * 1.02]:
        for td in (0.1, 1.0):
            for tf in (0.2, 1.01, INF):
                # Paper §3.8.1: the floor term is F, no floor hold H_f.
                row("release_at", [td, H, tf], hx(min(td + H, tf)), "formula")
                row("released_by_hold", [td, H, tf], b(td + H <= tf), "formula")

    # Revision 3 (three-knobs.md 17.1): the one-way term ô is the toy's method Sim.o_fwd (srtt of the
    # resend path - RTprop/2), evaluated on a stub carrying its inputs. L2 (resend_admissible), protected
    # and its d(s) (trigger_delay) left the model with the delivery price lambda (viz-lambda-scope step 7).
    for srtt in (0.05, 0.08, 0.142):
        for rp in (0.05, 0.08, 0.098):
            stub = types.SimpleNamespace(srtt_p=lambda p, v=srtt: v, rtt=rp)
            row("one_way_fwd", [srtt, rp], hx(toy2.Sim.o_fwd(stub)), "toy")

    text = "\n".join([
        "# Three-knob law vectors (raptorpath-wasm/tests/gen_knob_vectors.py). Do not edit by hand.",
        f"# toy: toy-stage3-knobs {a.toy_sha} (tools/toy/toy2.py)",
        f"# KNOB_LAW_REVISION: {KNOB_LAW_REVISION}",
        "# format: <rust_name> <args as 16-hex f64 bits, or 0/1 for a bool> -> <result> <toy|formula>",
    ] + rows) + "\n"
    old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
    diff = list(difflib.unified_diff(old.splitlines(), text.splitlines(), "committed", "generated", lineterm=""))
    if diff:
        print("\n".join(diff[:200]))
        print(f"# {len(diff)} diff lines")
    else:
        print("# no change against the committed file")
    if not a.check:
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"# wrote {len(rows)} vectors to {OUT}")
    return 1 if (a.check and diff) else 0


if __name__ == "__main__":
    sys.exit(main())
