"""VM rows of the stack session (session 2 ledgers: <root>/{r,a}/diag-ld/*-c.log) through read.py.
usage: python -I vmread.py <dir of read.py> <session-2 root> r a"""
import sys, glob, os, re, statistics as st
sys.path.insert(0, sys.argv[1])
import read as R
root = sys.argv[2]
for stage in sys.argv[3:]:
    rows = {}
    for p in sorted(glob.glob(f"{root}/{stage}/diag-ld/c2-100@def-*-c.log")):
        arm = re.search(r"@def-([A-Z0-9]+)-s", p).group(1)
        diag, hoff, eb = R.parse(p)
        rows.setdefault(arm, []).append(R.row(diag, hoff, eb, 0))
    for arm, rs in rows.items():
        keys = ["cs_whole", "cps02", "cps25", "cps5e", "src2", "src5", "rate5e", "inorder_ms", "spare_bind", "hand_bind", "turns", "beta", "eb_bursts", "eb_depth", "end"]
        print(f"VM {stage} {arm} n={len(rs)} " + " ".join(f"{k}={st.median([r[k] for r in rs]):.4g}" for k in keys))
