# Copied from the reviewer's (Fable) check of bbr-scoring-audit 73c59c95; run from the repo root: python -I docs/derivations/bbr-scoring-audit/a5_alt.py .
"""Reviewer check (post hoc, stored rows): decompose in-order delay D against the loaded loop E, the wire RTT W and the queue-free top Rtop.
A5-alt: D - E_slow <= min(b,2) * E_slow (paper 5.3's deadline D = min(b RTT, 2 RTT) with RTT = est.rtt(), read here as the echo RTT E)."""
import os, re, sys, tarfile, statistics
wt = sys.argv[1]; os.chdir(wt)
sys.path.insert(0, os.path.join(wt, "docs", "derivations", "bbr-scoring-audit"))
import absolute as ab
med = statistics.median
for name, d, arms, cells, bd in ab.SETS:
    led = ab.rows_of(os.path.join(d, "ld.log"))
    acc = {}
    with tarfile.open(os.path.join(d, "diag-ld.tgz")) as tf:
        mem = {os.path.basename(m.name): m for m in tf.getmembers()}
        for b, m in mem.items():
            if not b.endswith("-c.log"): continue
            cell = b.split("@")[0]
            if cell not in cells: continue
            arm = b.split("@def-")[1].split("-s")[0]
            if arm not in arms: continue
            sd, rp = re.search(r"-s(\d+)-r(\d+)-", b).groups()
            drv = mem.get(b.replace("-c.log", "-drv.out"))
            rtop, rd = ab.row_read(tf.extractfile(m).read().decode("utf-8", "replace"), tf.extractfile(drv).read().decode("utf-8", "replace") if drv else "")
            r = led.get((cell, arm, sd, int(rp)))
            D = r.get("inorder_mean") if r else None
            if D is None or not rd: continue
            x = max(rd, key=lambda k: rd[k]["E"] or 0)
            E, W = rd[x]["E"], rd[x]["W"]
            acc.setdefault((cell, arms[arm]), []).append((D, E, W, rtop.get(x), rd[x]["Bq"]))
    for (cell, arm), rs in sorted(acc.items()):
        n = len(rs)
        ok = sum(1 for D, E, W, R, B in rs if D - E <= min(bd, 2.0) * E)
        print(f"{name:<24} {cell} {arm:<3} n={n:>2} D {med([r[0] for r in rs]):7.0f}  E {med([r[1] for r in rs]):5.0f}  W {med([r[2] for r in rs]):5.0f}  Rtop {rs[0][3]}  "
              f"E/Rtop {med([r[1]/r[3] for r in rs]):5.2f}  W/Rtop {med([r[2]/r[3] for r in rs]):5.2f}  (D-E) {med([r[0]-r[1] for r in rs]):7.0f} [{min(r[0]-r[1] for r in rs):.0f}..{max(r[0]-r[1] for r in rs):.0f}]  "
              f"(D-E)/E {med([(r[0]-r[1])/r[1] for r in rs]):5.2f} max {max((r[0]-r[1])/r[1] for r in rs):5.2f} vs b {min(bd,2.0)}  A5-alt inside {ok}/{n}")
