"""Read sim_gate_turn_size child dumps: data-sender lines only (as the test's read()).
usage: python -I simread.py <dump dir> <cell-seed> [from_s] [k]"""
import re, sys, statistics as st

d, name = sys.argv[1], sys.argv[2]
from_s = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
k = float(sys.argv[4]) if len(sys.argv) > 4 else None
lines = open(f"{d}/{name}.log", encoding="utf-8").read().splitlines()
data, prev = True, 0.0
diag, hoff, acct, succ = [], [], [], []
f = lambda l, key: (m := re.search(r"[ \[]" + re.escape(key) + r"=([-0-9.]+|inf)", l)) and float(m.group(1))
for l in lines:
    t = re.match(r"\[(DIAG|HOFF)\] t=([0-9.]+)s", l)
    if l.startswith("[DIAG]"):
        c = re.search(r" cum=(\d+)/(\d+)/(\d+)", l)
        s = float(c.group(1))
        data = s >= prev
        if data:
            prev = s
            diag.append((float(t.group(2)), s, float(c.group(2))))
    elif l.startswith("[HOFF]") and data:
        p = l[l.find(" p0["):]
        hoff.append((float(t.group(2)), f(p, "n"), f(p, "hand_bind"), f(p, "spare_bind"), f(p, "beta"), f(p, "app_limited")))
    elif l.startswith("[ACCT]") and l.endswith("final=1"):
        acct.append(l)
    elif l.startswith("[SUCC]") and l.endswith("final=1"):
        succ.append(l)
end = max((a[0] for a, b in zip(diag[1:], diag) if a[1] > b[1]), default=0)
late = [h for h in hoff if from_s <= h[0] <= end]
med = lambda v: st.median(v) if v else float("nan")
print(f"{name}: end of sending {end:.2f}s, late sending ticks {len(late)}")
if late:
    print(f"  turns/tick {med([h[1] for h in late]):.0f}  hand_bind {med([h[2] for h in late]):.3f} (>0 on {sum(h[2] > 0 for h in late)/len(late):.2f})"
          f"  spare_bind {med([h[3] for h in late]):.3f}  beta p50 {med([h[4] for h in late]):.1f}  app_limited {med([h[5] for h in late]):.3f}")
ld = [x for x in diag if from_s <= x[0] <= end]
if len(ld) > 1:
    # total over duration: [DIAG] prints t to 0.1 s, so per-interval rates alternate 0.2/0.3 s
    rate = (ld[-1][1] - ld[0][1]) / ((ld[-1][0] - ld[0][0]) / 0.25)
    cs = (ld[-1][2] - ld[0][2]) / (ld[-1][1] - ld[0][1])
    print(f"  source per 0.25 s tick (mean) {rate:.0f}" + (f" (offered 7.58k = {7.58*k:.0f}, ratio {rate/(7.58*k):.2f})" if k else "") + f"  cod/src {cs:.3f}")
for a in acct:
    if " S_sent=1 " not in a:
        print("  " + " ".join(x for x in a.split() if x.split("=")[0] in ("reliable", "S_sent", "A", "H", "E", "O_serv", "O_strand", "inert_sweeps", "sweeps", "oldest_unchanged_max", "O_hwm", "cap_at_hwm", "bud", "clamp_evals", "clamp_excl")))
for s_ in succ:
    if " res=0 " not in s_:
        print("  receiver " + " ".join(x for x in s_.split() if x.split("=")[0] in ("det", "res", "rep_n", "aban_n", "open")))
