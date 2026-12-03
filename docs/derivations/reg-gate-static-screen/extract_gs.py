"""Storage extract of the grid rows (reg-gate-static-screen.md §9): per -all.log only the lines sgs.py, hi.py, stall2.py and
st0.py read, unchanged: the client [DIAG] ticks (cum= above 100), [C8CONV-S], [HOFF] (both endpoints; st0 picks the
client), [QCC], [GATES], [FSCC] and the [FS]/[SIM]/seam lines; -drv.out copied. check: sgs.py score and rows on the
extract equal reg.out and rows.out. usage: python -I extract_gs.py <rows dir> <dest dir>"""
import glob
import os
import re
import shutil
import sys

DIAG = re.compile(r"^\[DIAG\] t=[\d.]+s .*?cum=(\d+)/")
KEEP = ("[C8CONV-S]", "[HOFF]", "[QCC]", "[GATES]", "[FSCC]", "[FS]", "[SIM]", "[PWSEAM]", "[PXSEAM]", "[PTSEAM]", "[FSEAM]")


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "*-all.log"))):
        client = False
        with open(f, encoding="utf-8", errors="replace") as fi, open(os.path.join(dst, os.path.basename(f)), "w", encoding="utf-8", newline="\n") as fo:
            for l in fi:
                m = DIAG.match(l)
                if m:
                    client = int(m.group(1)) > 100
                    if client:
                        fo.write(l)
                elif l.startswith("[C8CONV-S]"):
                    if client:
                        fo.write(l)
                elif l.startswith(KEEP):
                    fo.write(l)
        d = f[: -len("-all.log")] + "-drv.out"
        if os.path.exists(d):
            shutil.copy(d, dst)


if __name__ == "__main__":
    main()
