"""Build the round-2 scoring tree of sim-c8-honest-inputs.md §7 from the committed extracts (place-load-law.md §7).

Usage: python -I mktree.py <empty output dir>
Unpacks ../sim-c8-honest-inputs/r2-extract.txz rows/, drops FW's W 256 rows of seeds 201-210 and 221-224 (the
VOID cell §7 replaced), and adds r7-extract.txz rows/ (seeds 231-240). The result is the tree reg7.out scored;
cells4.py, decomp4.py and floor4.py read it. Prints the sha256 of both extracts and the row count.
"""
import hashlib
import os
import re
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "sim-c8-honest-inputs")
DROP = re.compile(r"c8-100@def-FWW256-s2(0[1-9]|10|2[1-4])-r1-a1-")


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    if os.listdir(out):
        sys.exit(f"{out} is not empty")
    n = 0
    for name in ("r2-extract.txz", "r7-extract.txz"):
        p = os.path.join(SRC, name)
        print(name, hashlib.sha256(open(p, "rb").read()).hexdigest())
        with tarfile.open(p, "r:xz") as t:
            for m in t.getmembers():
                base = os.path.basename(m.name)
                if not m.isfile() or "/rows/" not in "/" + m.name.replace("\\", "/") or (name.startswith("r2") and DROP.match(base)):
                    continue
                with t.extractfile(m) as f, open(os.path.join(out, base), "wb") as g:
                    g.write(f.read())
                n += 1
    print("rows files:", n)


if __name__ == "__main__":
    main()
