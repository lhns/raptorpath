"""Real-format fixture for score3.py (sim-c8-honest-inputs.md §5.10): NOT a result.

Usage: python -I fixture3.py <round-1 slim rows dir> <fixture dir>
Copies round 1's slim rows into the round-2 layout so that score3.py runs end to end on real files (hi.py, stall2.py,
the witnesses, the bootstrap): the nine round-2 arms are filled from round 1's arms (FWX and FWXT* from FW, MWT* from
MW), the new cells W 272 / 304 / 336 are copies of W 256 / 288 / 320 (their win=O/C rewritten to the new W), and each -all.log gets the round-2 echo lines
([PXSEAM], [PTSEAM] with the arm's T, [GATES] ... RWM_HOFF_GATE=0). Seeds stay 101-108, so most cells have n < 8.
"""
import glob
import os
import re
import shutil
import sys

SRC_ARM = {"M": "M", "MW": "MW", "F": "F", "FW": "FW", "FWX": "FW", "MWT30": "MW", "MWT60": "MW", "FWXT30": "FW", "FWXT60": "FW"}
TEMP = {"MWT30": 0.3, "MWT60": 0.6, "FWXT30": 0.3, "FWXT60": 0.6}
X_ON = {"FWX", "FWXT30", "FWXT60"}
SRC_W = {"272": "256", "304": "288", "336": "320"}
NAME = re.compile(r"c8-100@def-(.+)W(\d+|dyn)-s(\d+)-r1-a1-(all\.log|drv\.out)$")


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    files = {}
    for f in glob.glob(os.path.join(src, "**", "c8-100@def-*"), recursive=True):
        m = NAME.search(os.path.basename(f))
        if m:
            files[(m.group(1), m.group(2), m.group(3), m.group(4))] = f
    n = 0
    for arm, sa in SRC_ARM.items():
        for w in ("192", "224", "256", "272", "288", "304", "320", "336", "384", "448", "2048", "dyn"):
            if arm not in ("M", "MW", "F", "FW", "FWX") and w == "dyn":
                continue
            for (a, sw, seed, kind), f in files.items():
                if a != sa or sw != SRC_W.get(w, w):
                    continue
                out = os.path.join(dst, f"c8-100@def-{arm}W{w}-s{seed}-r1-a1-{kind}")
                if kind == "drv.out":
                    shutil.copy(f, out)
                    continue
                with open(f, encoding="utf-8", errors="replace") as fi, open(out, "w", encoding="utf-8", newline="\n") as fo:
                    body = fi.read()
                    if w in SRC_W:   # a cloned cell: its [DIAG] win=O/C reads the source W; rewrite C so the static-store witness reads this cell's W
                        body = re.sub(rf"(win=\d+/){SRC_W[w]}(?!\d)", rf"\g<1>{w}", body)
                    fo.write(body)
                    fo.write(f"[PXSEAM] on={int(arm in X_ON)} p0={'900/1000' if arm in X_ON else '0/0'} p1={'500/1000' if arm in X_ON else '0/0'} p2=0/0 p3=0/0\n")
                    fo.write(f"[PTSEAM] t={TEMP.get(arm, 0.15)}\n")
                    fo.write("[GATES] RWM_UNIFIED=1 RWM_HOFF_GATE=0 RWM_PERF_RATE_MBIT=unset\n")
                n += 1
    print(f"fixture rows: {n}")


if __name__ == "__main__":
    main()
