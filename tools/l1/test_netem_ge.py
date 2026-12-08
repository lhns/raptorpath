#!/usr/bin/env python3
"""netem_ge.py against the VM: the drop indices after the blackout's restore, measured engine-free on the VM (coordinator 2026-12-08, scratchpad rj/nt_out.txt:
`post_lost_k_from_first_rx`, the k-th skb after the `tc qdisc change` that carries the seed), for seeds 534, 859 and 366. Also pins the model's parameters to lib.sh's c2 line."""
import hermetic  # noqa: F401
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netem_ge as ng  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        fails += 1


VM = {534: [8, 14, 15, 16, 17, 129, 130, 163, 214, 215, 216, 381, 382, 386, 387, 409, 410, 411, 412, 492, 493, 573, 574],
      859: [345, 346, 347, 348, 349, 359, 360, 515, 516, 524, 525, 526, 527, 555, 571, 572, 575],
      366: [4, 14, 65, 166, 167, 168, 169, 170, 171, 185, 346, 467, 468, 492, 493, 494, 580, 581, 582]}
N_VM = 590      # the VM run observed about 600 skbs after the restore (3 200 sent, 2 000 inside the blackout); compare below its last index
for seed, want in VM.items():
    got = ng.drops(seed, N_VM)
    check(f"seed {seed}: the model's drops after a change equal the VM's after the restore ({len(want)} indices)", got == want, (got[:30], want[:30]))
c2 = re.search(r"c2\|wifi\)\s+echo \"(\S+) (\S+) +(\S+) +(\S+) +(\S+)\"", open(os.path.join(HERE, "lib.sh")).read())
check("the model's p and r are lib.sh's c2 gemodel (1.3 %, 50 %)", c2 is not None and abs(float(c2.group(4)) / 100 - ng.P_GOOD_TO_BAD) < 1e-12 and abs(float(c2.group(5)) / 100 - ng.R_BAD_TO_GOOD) < 1e-12, c2.groups() if c2 else None)
check("a seed with no early drop reads [] over the first 60 (859)", ng.drops(859, 60) == [])
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
