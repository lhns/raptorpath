# quinn-stamp-main B, same-session control: quinn's rtt.min() (qmin_us) and bbr_rs's m̂ (qrt_us) on plan 69c2's
# R4 (bbr_rs) rows, the 5 GB c1 rows run beside the B (main) rows of marks.py. Read in memory.
# usage: python -I qcc69c2.py <docs/l1-raw/bbrrs69c/69c2/c/diag-ld.tgz>
import re, sys, tarfile
sys.stdout.reconfigure(encoding="utf-8")
Q = re.compile(r" p(\d+):qm=\w+ qrt_us=(\d+) .*? qmin_us=(\d+) ")
TT = re.compile(r"^\[QCC\] t=([\d.]+)s")
FLOOR = 2000
rows = []
with tarfile.open(sys.argv[1]) as tf:
    for m in sorted(tf, key=lambda m: m.name):
        if not (m.name.endswith("-c.log") and "-R4-" in m.name): continue
        ser = {}
        for x in tf.extractfile(m).read().decode("utf-8", "replace").splitlines():
            mt = TT.match(x)
            if not mt: continue
            t = float(mt.group(1))
            for leg, qrt, qmin in Q.findall(x): ser.setdefault(int(leg), []).append((t, int(qrt), int(qmin)))
        for leg, s in sorted(ser.items()):
            first_sub = next((t for t, _, q in s if q < FLOOR), None)
            at10 = [q for t, _, q in s if t <= 10.0]
            rows.append((m.name.split("/")[-1][:30], leg, s[-1][0], s[-1][2], min(q for _, q, _ in s), at10[-1] if at10 else None,
                         first_sub, sum(1 for a, b in zip(s, s[1:]) if b[2] > a[2])))
print("row, leg, last t, final qmin_us, lowest qrt_us, qmin at t<=10 s, first t with qmin < 2000, qmin rises")
for r in rows: print("  ", r)
for cell in ("c1d", "c1s"):
    R = [r for r in rows if r[0].startswith(cell)]
    fq = sorted(r[3] for r in R); lq = sorted(r[4] for r in R); q10 = sorted(r[5] for r in R if r[5] is not None)
    n10 = sum(1 for r in R if r[5] is not None and r[5] < FLOOR)
    print(f"{cell}: path-rows {len(R)}; final qmin < 2 ms on {sum(q < FLOOR for q in fq)}, = 0 on {sum(q == 0 for q in fq)}; "
          f"final qmin min/median/max {fq[0]}/{fq[len(fq)//2]}/{fq[-1]} us; qmin < 2 ms by t = 10 s on {n10}; "
          f"lowest qrt min/max {lq[0]}/{lq[-1]} us (< 2 ms: {sum(q < FLOOR for q in lq)}); qmin rises {sum(r[7] for r in R)}")
