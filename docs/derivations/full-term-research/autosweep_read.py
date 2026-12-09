"""Research 27: the Auto d(r) cap sweep, scored as registered (written before any row).

usage: python -I autosweep_read.py <dump dir> <docs/derivations/realtime-goodput-098 dir> [<section 22 dump dir with au_b*_M rows>]
Logs: au_b<run>_<arm>-<seed>.log, arm in a002 a004 a006 a008 a010 a012 aN.
Per row: r_sent = fired / emissions from the last [DEBT] line (cumulative), phi = (ack_red + nack_red) / added; in-order delay and source
rate over t >= 2 s to the last source growth; aN's [PRICE] dcurve medians over t >= 2 s.
Model Δd(cap) = dcurve_aN(r_sent(cap)) - dcurve_aN(r_sent(aN)), linear interpolation in r (clamped to the grid).
A1 / A2: per seed >= 4 of 6 caps with |model - measured| <= max(1 ms, 0.3 |measured|); holds in >= 2 of 3 seeds.
A3: per seed, the smallest cap's measured Δd has the model's sign and 0.5 <= measured / model <= 2; holds in >= 2 of 3 per run.
Reported: phi per arm, paired U(0.5) against aN and against the section 22 latched M row of the same run and seed, and the least-squares
scale k (measured ~ k * model) per run."""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import read as R

CAPS = {"a002": 0.02, "a004": 0.04, "a006": 0.06, "a008": 0.08, "a010": 0.10, "a012": 0.12}
NAME = re.compile(r"au_b(\d+)_(a\d+|aN|M)-(\d+)\.log$")


def row(p):
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    debt, curve = None, {}
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            debt = {k: float(m.group(1)) for k in ("added", "emissions", "fired", "ack_red", "nack_red")
                    for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m}
        elif "[PRICE]" in ln:
            t = R.T_RE.search(ln)
            x = re.search(r" dcurve=(\S+)", ln)
            if t and x and 2.0 <= float(t.group(1)) <= end:
                for kv in x.group(1).split(","):
                    rr, dd = kv.split(":"); curve.setdefault(float(rr), []).append(float(dd))
    dsrc = b[1] - a[1]
    out = {"io": R.inorder_ms(diag, 2.0, end), "x": dsrc / max(1e-9, end - 2.0), "curve": {k: R.med(v) for k, v in sorted(curve.items())}}
    if debt and debt.get("emissions", 0) > 0:
        out["r"] = debt["fired"] / debt["emissions"]
        out["phi"] = (debt["ack_red"] + debt["nack_red"]) / debt["added"] if debt["added"] > 0 else float("nan")
    else:
        out["r"], out["phi"] = (b[2] - a[2]) / dsrc if dsrc > 0 else float("nan"), float("nan")
    return out


def interp(curve, r):
    ks = sorted(curve)
    if not ks:
        return float("nan")
    r = min(max(r, ks[0]), ks[-1])
    for lo, hi in zip(ks, ks[1:]):
        if lo <= r <= hi:
            return curve[lo] + (curve[hi] - curve[lo]) * (r - lo) / (hi - lo)
    return curve[ks[0]]


def load(d):
    rows = {}
    for p in glob.glob(os.path.join(d, "**", "*.log"), recursive=True):
        n = NAME.search(os.path.basename(p))
        if n:
            rows[(int(n.group(1)), n.group(2), n.group(3))] = row(p)
    return rows


def main():
    rows = load(sys.argv[1]); ref = load(sys.argv[3]) if len(sys.argv) > 3 else {}
    for run in sorted({k[0] for k in rows}):
        seeds = sorted({k[2] for k in rows if k[0] == run})
        a12, a3, num, den = 0, 0, 0.0, 0.0
        for sd in seeds:
            un = rows.get((run, "aN", sd))
            if not un:
                continue
            ok, first = 0, None
            for arm, c in CAPS.items():
                cr = rows.get((run, arm, sd))
                if not cr:
                    continue
                mod = interp(un["curve"], cr["r"]) - interp(un["curve"], un["r"]); mea = cr["io"] - un["io"]
                hit = abs(mod - mea) <= max(1.0, 0.3 * abs(mea)); ok += hit
                num += mod * mea; den += mod * mod
                if first is None:
                    first = (mod, mea)
                u = math.log(cr["x"] / un["x"]) - 0.5 * math.log(cr["io"] / un["io"])
                m = ref.get((run, "M", sd))
                um = (math.log(cr["x"] / m["x"]) - 0.5 * math.log(cr["io"] / m["io"])) if m else float("nan")
                print(f"ASROW run={run} seed={sd} {arm} cap={c} r_sent={cr['r']:.4f} phi={cr['phi']:.3f} io={cr['io']:.1f} x={cr['x']:.0f}"
                      f" | model Δd {mod:+.2f} measured Δd {mea:+.2f} {'ok' if hit else 'MISS'} | U(0.5) vs aN {u:+.4f} vs latched M {um:+.4f}")
            a12 += ok >= 4
            if first:
                mod, mea = first
                a3 += mod != 0 and (mod > 0) == (mea > 0) and 0.5 <= mea / mod <= 2.0
            print(f"ASUNC run={run} seed={sd} aN r_sent={un['r']:.4f} phi={un['phi']:.3f} io={un['io']:.1f} x={un['x']:.0f} dcurve={un['curve']}")
        print(f"ASLINE {'A1' if run < 8 else 'A2'} run={run} {a12}/{len(seeds)} {'HOLDS' if a12 >= 2 else 'FAILS'}")
        print(f"ASLINE A3 run={run} {a3}/{len(seeds)} {'HOLDS' if a3 >= 2 else 'FAILS'}")
        print(f"ASFIT run={run} least-squares k (measured = k * model) = {num / den if den else float('nan'):.3f}")


if __name__ == "__main__":
    main()
