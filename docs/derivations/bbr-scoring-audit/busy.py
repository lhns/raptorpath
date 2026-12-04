#!/usr/bin/env python3
"""bbr-scoring-audit, task 2 (rule 16 headroom): link busy fraction per leg on the c2 / c8 guard rows.

    python -I docs/derivations/bbr-scoring-audit/busy.py > docs/derivations/bbr-scoring-audit/busy.out

Reads the per-row driver logs inside the committed diag-ld.tgz archives (tarfile, nothing extracted).
busy_x = netem `Sent` bytes on the client's egress qdisc of leg x * 8 / the qdisc's shaped rate, over the row's
transfer time (`mean_s` of the driver's summary). It counts every byte netem sent (headers, repair, resends), so
busy = 1 means the bottleneck never idled. The row time includes connection setup, so busy reads slightly low.
"""
import json
import os
import re
import statistics
import sys
import tarfile

RAW = os.path.join("docs", "l1-raw")
SETS = [("69a G1", os.path.join(RAW, "hoff69", "69a", "g1", "diag-ld.tgz"), ("BASE", "CAND")),
        ("69a G2", os.path.join(RAW, "hoff69", "69a", "g2", "diag-ld.tgz"), ("BASE", "CAND")),
        ("69c1 G3", os.path.join(RAW, "bbrrs69c", "69c1", "g3", "diag-ld.tgz"), ("BASE", "CAND", "Z"))]
NAME = {"69a G1": {"BASE": "B", "CAND": "G (bbr_rs + gate)"}, "69a G2": {"BASE": "B", "CAND": "Z (arms off)"},
        "69c1 G3": {"BASE": "B", "CAND": "R4 (bbr_rs)", "Z": "Z (arms off)"}}
QD = re.compile(r"QDISC cli(\d+):.*?rate (\d+)([MK])bit.*?Sent (\d+) bytes")


def rate_bps(v, u):
    return int(v) * (1e6 if u == "M" else 1e3)


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    print("BUSY (link busy fraction per leg = netem Sent bytes * 8 / shaped rate / row seconds), median [min-max] over the arm's rows")
    for name, path, arms in SETS:
        per = {}
        with tarfile.open(path) as tf:
            for m in tf.getmembers():
                b = os.path.basename(m.name)
                if not b.endswith("-drv.out"):
                    continue
                cell = b.split("@")[0]
                if cell not in ("c2-100", "c8-100"):
                    continue
                arm = b.split("@def-")[1].split("-s")[0]
                if arm not in arms:
                    continue
                txt = tf.extractfile(m).read().decode("utf-8", "replace")
                summ = [json.loads(ln) for ln in txt.splitlines() if ln.startswith("{") and '"summary":true' in ln]
                if not summ or summ[0].get("dnf"):
                    continue
                secs, mbps = summ[0]["mean_s"], summ[0]["mean_mbps"]
                legs = {int(i): rate_bps(v, u) and int(s) * 8 / rate_bps(v, u) / secs for i, v, u, s in QD.findall(txt)}
                per.setdefault((cell, arm), []).append((legs, mbps, secs))
        for (cell, arm), rs in sorted(per.items()):
            parts = []
            for leg in sorted(rs[0][0]):
                v = [r[0][leg] for r in rs if leg in r[0]]
                parts.append(f"leg{leg} {statistics.median(v):.4f} [{min(v):.4f}-{max(v):.4f}]")
            g = [r[1] for r in rs]
            print(f"  {name:<8} {cell} {NAME[name][arm]:<20} n={len(rs):>2}  " + "  ".join(parts) + f"  goodput {statistics.median(g):.2f} Mbit/s")


if __name__ == "__main__":
    main()
