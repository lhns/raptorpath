"""Copy the rows hi.py reads into a slim tree for the committed tars (sim-c8-honest-inputs.md §2.8).

Usage: python -I slim.py <rows dir> <dest dir>
Per row: the -all.log reduced to the lines hi.py / score.py read: the client sender's [DIAG] ticks (cum= above 100)
and the [C8CONV-S] line that follows each, plus [PWSEAM], [PXSEAM], [PTSEAM], [GATES] (round 2), [FSEAM], [FS], [SIM]; and the -drv.out unchanged. hi.py reads the slim tree exactly as the full one.
"""
import glob
import os
import re
import shutil
import sys

KEEP = ("[PWSEAM]", "[PXSEAM]", "[PTSEAM]", "[GATES]", "[FSEAM]", "[FS]", "[SIM]")
CUM = re.compile(r"^\[DIAG\] t=.*? cum=(\d+)/")


def keep(lines):
    client = False
    for l in lines:
        m = CUM.match(l)
        if m:
            client = int(m.group(1)) > 100
            if client:
                yield l
        elif l.startswith("[C8CONV-S]"):
            if client:
                yield l
        elif l.startswith(KEEP):
            yield l
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
for f in sorted(glob.glob(os.path.join(src, "*-all.log"))):
    with open(f, errors="replace") as fi, open(os.path.join(dst, os.path.basename(f)), "w", newline="\n") as fo:
        fo.writelines(keep(fi))
    d = f[: -len("-all.log")] + "-drv.out"
    if os.path.exists(d):
        shutil.copy(d, dst)
