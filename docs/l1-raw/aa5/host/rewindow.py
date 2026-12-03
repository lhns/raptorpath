import sys, os
T, RUN = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_windows as ow
rows = rw.load_rows(os.path.join(RUN, "ld.log"))
D = os.path.join(RUN, "diag-ld")
diff = 0; n = 0
for r in rows:
    if r["cell"] != "c8-100": continue
    pre = os.path.join(D, f"c8-100@def-{r['arm']}-s{r['seed']}-r{r['rep']}-a1")
    cli = open(pre + "-c.log", encoding="utf-8", errors="replace").read().splitlines()
    wire = open(pre + "-wire.txt", encoding="utf-8", errors="replace").read().splitlines()
    tw = ow.windows(cli, wire)
    tw2 = ow.windows(cli, wire, lag_s=min(ow.LAG_MAX_S, tw["wrtt_ms"] / 1000.0))
    same = (tw["share"], tw["n_qualifying"], tw["n_windows"], tw["n_diluted"], tw2["share"]) == (r["twin_share"], r["twin_nq"], r["twin_nw"], r["twin_ndil"], r["twin_share_wrtt"])
    n += 1; diff += not same
    if not same: print("DIFF", r["arm"], r["seed"], r["rep"], tw["share"], r["twin_share"], tw2["share"], r["twin_share_wrtt"])
print(f"host re-read of {n} c8 rows from c.log + wire.txt: {n-diff} equal the ledger's twin fields, {diff} differ")
