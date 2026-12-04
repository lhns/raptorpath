"""Re-scoring extract of slim rows (sim-c8-honest-inputs.md §5.11): only the fields hi.py, stall2.py and score3.py read.

Usage: python -I extract.py <slim rows dir> <dest dir>
Per -all.log: each client [DIAG] tick (cum= above 100) reduced to t, win, src, cum and, per leg, infl, sout, pl, rtt,
wrtt, wpl_us, scw, in a form the readers' regexes match unchanged; the [C8CONV-S] sp= counters; the seam and gate
echo lines. -drv.out is copied. check: hi.py / stall2.py output on the extract equals that on the slim tree.
"""
import glob
import os
import re
import shutil
import sys

DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*? src=(\d+)sym/s .*?cum=(\d+)/")
LEG = re.compile(r" p(\d):infl=(\d+)/.*? sout=(\d+) .*?pl=([\d.]+) .*?rtt=(\d+)/wrtt=(\d+)/rtp\d+ms.*?wpl_us=(\d+|-) scw=(\d+)")
CONV = re.compile(r"p(\d):sp=(\d+)")
KEEP = ("[PWSEAM]", "[PXSEAM]", "[PTSEAM]", "[FSEAM]", "[FS]", "[SIM]")
HOFF = re.compile(r"RWM_HOFF_GATE=(\S+)")


def reduce(lines):
    client = False
    for l in lines:
        m = DIAG.match(l)
        if m:
            client = int(m.group(5)) > 100
            if client:
                t, o, c, src, cum = m.groups()
                legs = "".join(f" p{i}:infl={a}/ sout={so} pl={pl} rtt={r}/wrtt={wr}/rtp0ms wpl_us={wp} scw={sc}"
                               for i, a, so, pl, r, wr, wp, sc in LEG.findall(l))
                yield f"[DIAG] t={t}s win={o}/{c} src={src}sym/s cum={cum}/{legs}\n"
        elif l.startswith("[C8CONV-S]"):
            if client:
                yield "[C8CONV-S] " + " ".join(f"p{p}:sp={v}" for p, v in CONV.findall(l)) + "\n"
        elif l.startswith("[GATES]"):
            h = HOFF.search(l)
            yield f"[GATES] RWM_HOFF_GATE={h.group(1) if h else '-'}\n"
        elif l.startswith(KEEP):
            yield l


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src, "**", "*-all.log"), recursive=True)):
        with open(f, encoding="utf-8", errors="replace") as fi, open(os.path.join(dst, os.path.basename(f)), "w", encoding="utf-8", newline="\n") as fo:
            fo.writelines(reduce(fi))
        d = f[: -len("-all.log")] + "-drv.out"
        if os.path.exists(d):
            shutil.copy(d, dst)


if __name__ == "__main__":
    main()
