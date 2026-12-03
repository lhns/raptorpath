"""Main's arm (quinn BBR, 69c g3 BASE) beside the bbr_rs arm (CAND) on c1: what the stored rows can say about the
latched rtt.min() on main, which they never print.

Usage: python -I main_arm.py <extracted-root> > main_arm.out
(1) quinn's window qcwnd per path from [DIAG], t >= 1.5 s (past start-up's first ticks): per path-row minimum,
    and every tick below 250 kB (about the c1 BDP: 1 Gbit/s x 2 ms) with the path's congestion-event count qce.
(2) client cores (sum of [THR] os cores, xfer phase) per arm: the load that §3 links to the early stamp.
"""
import sys, os, re, glob
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
PAT = re.compile(r" p(\d):infl=(?:(?! p\d:infl=).)*? qcwnd=(\d+) qce=(\d+)")


def q(v, x):
    v = sorted(v)
    return v[min(len(v) - 1, int(x * len(v)))]


for cell in ("c1s-400", "c1d-400"):
    for arm in ("BASE", "CAND"):
        mins, cores, low = [], [], []
        for f in sorted(glob.glob(os.path.join(ROOT, "g3", "diag-ld", f"{cell}@def-{arm}-*-c.log"))):
            ser, c = {}, 0.0
            for line in open(f, errors="replace"):
                if line.startswith("[DIAG] t="):
                    t = float(re.match(r"\[DIAG\] t=([\d.]+)s", line).group(1))
                    for p, w, ce in PAT.findall(line):
                        ser.setdefault(int(p), []).append((t, int(w), int(ce)))
                elif line.startswith("[THR] os") and "phase=xfer" in line:
                    c += float(re.search(r"cores=([\d.]+)", line).group(1))
            cores.append(c)
            for p, s in sorted(ser.items()):
                late = [x for x in s if x[0] >= 1.5]
                if late:
                    mins.append(min(w for _, w, _ in late))
                    last_t = s[-1][0]
                    low += [f"{os.path.basename(f)[len(cell) + 5:-6]} p{p} t={t:.1f}s qcwnd={w} qce={ce}"
                            f"{' (last tick)' if t == last_t else ''}" for t, w, ce in late if w < 250_000]
        print(f"{cell} {arm}: path-rows {len(mins)}, min qcwnd at t >= 1.5 s (kB) min/median/max "
              f"{min(mins) / 1000:.1f}/{q(mins, .5) / 1000:.0f}/{max(mins) / 1000:.0f}; "
              f"client cores min/median/max {min(cores):.2f}/{q(cores, .5):.2f}/{max(cores):.2f}")
        for x in low:
            print(f"  below 250 kB: {x}")
