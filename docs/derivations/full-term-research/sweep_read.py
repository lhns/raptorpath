"""Research 23: the Realtime cap sweep, scored as registered (written before any row).

usage: python -I sweep_read.py <dump dir> <docs/derivations/realtime-goodput-098 dir>
Logs: rt_b<run>_<arm>-<seed>.log, arm in c010 c015 c020 c0225 c025 c0275 c030 cN P.
Per row over t >= 2 s to the last source growth: coded share r (Δcod/Δsrc), proactive share (Δpslot/Δsrc, [DIAG] mpr pslot=),
in-order delay io (read.inorder_ms), source rate; from [PRICE]: medians of r_law, r_eff, dlaw and each dcurve point.
K1 / K2: per seed, model Δd(c) = cN's median dcurve(c) - cN's median dlaw; measured Δd(c) = io(cap) - io(cN);
a cap matches if |model - measured| <= max(1 ms, 0.3 |measured|); a seed passes with >= 5 of 7; the line holds in >= 2 of 3 seeds.
K3 (run 8): model Δd(0.25) - model Δd(r_law) <= 0.5 ms (that is dcurve(0.25) - dlaw) and measured io(c025) - io(cN) <= 0.5 ms, >= 2 of 3.
Reported: realised against given (caps and P), the local slope and delta_0.98 = 0.0041 / Δln d(0.005), Δln d(0.005) from the
measured slope between c025 and cN scaled to 0.005 of r."""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import read as R

CAPS = {"c010": 0.10, "c015": 0.15, "c020": 0.20, "c0225": 0.225, "c025": 0.25, "c0275": 0.275, "c030": 0.30}
NAME = re.compile(r"rt_b(\d+)_(c\d+|cN|P)-(\d+)\.log$")


def row(p):
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    ps, pr = [], {"r_law": [], "r_eff": [], "dlaw": []}
    curve = {}
    for ln in open(p, encoding="utf-8", errors="replace"):
        m = R.T_RE.search(ln)
        if not m or not 2.0 <= float(m.group(1)) <= end:
            continue
        if ln.startswith("[DIAG]"):
            x = re.search(r" pslot=(\d+)", ln); c = re.search(r" cum=(\d+)/", ln)
            if x and c:
                ps.append((int(c.group(1)), int(x.group(1))))
        elif "[PRICE]" in ln:
            for k in pr:
                x = re.search(r" " + k + r"=([-0-9.e]+)", ln)
                if x:
                    pr[k].append(float(x.group(1)))
            x = re.search(r" dcurve=(\S+)", ln)
            if x:
                for kv in x.group(1).split(","):
                    rr, dd = kv.split(":"); curve.setdefault(float(rr), []).append(float(dd))
    dsrc = b[1] - a[1]
    r_pro = (ps[-1][1] - ps[0][1]) / (ps[-1][0] - ps[0][0]) if len(ps) >= 2 and ps[-1][0] > ps[0][0] else float("nan")
    return {"r": (b[2] - a[2]) / dsrc if dsrc > 0 else float("nan"), "r_pro": r_pro, "io": R.inorder_ms(diag, 2.0, end),
            "x": dsrc / max(1e-9, end - 2.0), **{k: R.med(v) for k, v in pr.items()}, "curve": {k: R.med(v) for k, v in curve.items()}}


def main():
    rows = {}
    for p in glob.glob(os.path.join(sys.argv[1], "**", "*.log"), recursive=True):
        n = NAME.search(os.path.basename(p))
        if n:
            rows[(int(n.group(1)), n.group(2), n.group(3))] = row(p)
    for run in sorted({k[0] for k in rows}):
        seeds = sorted({k[2] for k in rows if k[0] == run})
        passes, k3 = 0, 0
        for sd in seeds:
            un = rows.get((run, "cN", sd))
            if not un:
                continue
            ok = 0
            for arm, c in CAPS.items():
                cr = rows.get((run, arm, sd))
                if not cr or c not in un["curve"]:
                    continue
                mod = un["curve"][c] - un["dlaw"]; mea = cr["io"] - un["io"]
                hit = abs(mod - mea) <= max(1.0, 0.3 * abs(mea)); ok += hit
                print(f"SWROW run={run} seed={sd} {arm} cap={c} r={cr['r']:.4f} r_pro={cr['r_pro']:.4f} (given {min(c, un['r_law']):.4f}) io={cr['io']:.1f}"
                      f" x={cr['x']:.0f} | model Δd {mod:+.2f} measured Δd {mea:+.2f} {'ok' if hit else 'MISS'}")
            passes += ok >= 5
            c25 = rows.get((run, "c025", sd))
            if c25 and 0.25 in un["curve"]:
                m3 = un["curve"][0.25] - un["dlaw"]; d3 = c25["io"] - un["io"]
                k3 += (m3 <= 0.5) and (d3 <= 0.5)
                dr = un["r"] - c25["r"]
                dlnd = math.log(c25["io"] / un["io"]) * (0.005 / dr) if dr > 0 else float("nan")
                print(f"SWSLOPE run={run} seed={sd} uncapped r={un['r']:.4f} io={un['io']:.1f} r_law={un['r_law']:.4f} | c025 r={c25['r']:.4f} io={c25['io']:.1f}"
                      f" | model d(0.25)-dlaw {m3:+.2f} ms | dln d per 0.005 {dlnd:.5f} -> delta_0.98 {0.0041 / dlnd if dlnd and dlnd > 0 else float('inf'):.2f}")
            p_ = rows.get((run, "P", sd))
            if p_:
                print(f"SWGAP run={run} seed={sd} P realised r={p_['r']:.4f} r_pro={p_['r_pro']:.4f} against r_eff {p_['r_eff']:.4f} (gap {p_['r_eff'] - p_['r']:+.4f}); io={p_['io']:.1f} x={p_['x']:.0f}")
        line = "K1" if run >= 8 else "K2"
        print(f"SWLINE {line} run={run} {passes}/{len(seeds)} {'HOLDS' if passes >= 2 else 'FAILS'}")
        if run >= 8:
            print(f"SWLINE K3 run={run} {k3}/{len(seeds)} {'HOLDS' if k3 >= 2 else 'FAILS'}")


if __name__ == "__main__":
    main()
