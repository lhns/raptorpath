"""Round-1 leg stall survival (leg-liveness.md §3.3), from the full logs in sim-c8-honest-inputs/reg-rows-*.tgz.
Static rows W <= 448 only; stalls starting at t >= 6 s. Seed 101's start-up source stall (5.8 s) can still enter the
'all' counts; the near-mark counts (used in leg-liveness.md) do not hold it.
Usage: [LEG=0] [V=1] python -I stall_r1.py <reg-rows-F> <reg-rows-FW> <reg-rows-M> <reg-rows-MW>"""
# leg-i stall episodes: maximal runs of client [DIAG] ticks where quinn's cumulative sent count on the leg
# grows by <= 4 per tick (PTO pairs only; normal ticks send hundreds) while qcwnd < 9000 (the ProbeRtt floor).
# Prints stall-duration survival counts, split by whether the stall starts within 1 s after a 10k+0.2 s mark.
import glob, re, sys, os
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*?src=(\d+)sym/s")
LEGRE = lambda i: re.compile(r" p%d:infl=\d+/.*?qcwnd=(\d+) qce=\d+ qlp=(\d+)/(\d+)" % i)
leg = int(os.environ.get("LEG", "0")); PR = LEGRE(leg)
TH = [0.25, 0.5, 1, 2, 4, 6, 8, 12, 14, 20]
WN = re.compile(r"W(\d+)-s\d+-r1")
cnt = Counter(); cntm = Counter(); rows = 0; marks = 0
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "*-all.log"))):
        wm = WN.search(os.path.basename(f))
        if not wm or int(wm.group(1)) > 448: continue
        tk = []
        for x in open(f, encoding="utf-8", errors="replace"):
            m = DIAG.match(x); p = PR.search(x) if m else None
            if m and p: tk.append((float(m.group(1)), int(m.group(2)), int(p.group(1)), int(p.group(3))))
        act = [t for t, s, q, n in tk if s > 0]
        if not act: continue
        end = act[-1]; rows += 1
        marks += sum(1 for k in range(1, 20) if 10 * k + 0.2 < end)
        i = 1
        while i < len(tk):
            if tk[i][3] - tk[i-1][3] <= 4 and tk[i][2] < 9000 and 6 <= tk[i][0] <= end:
                j = i
                while j + 1 < len(tk) and tk[j+1][3] - tk[j][3] <= 4 and tk[j+1][2] < 9000: j += 1
                t0 = tk[i-1][0]; dur = tk[j][0] - t0
                nm = (t0 - 0.2) % 10 < 1.0 or (t0 - 0.2) % 10 > 9.9
                if dur >= 6 and os.environ.get("V"): print(os.path.basename(f)[12:-12], f"t0={t0} dur={dur:.1f} end={end}")
                for th in TH:
                    if dur >= th - 1e-9:
                        cnt[th] += 1
                        if nm: cntm[th] += 1
                i = j + 1
            else:
                i += 1
print(f"leg {leg} rows {rows} marks {marks} stall>=T all: {dict(cnt)} near-mark: {dict(cntm)}")
