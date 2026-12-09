"""Research 25: the given-to-sent check, scored as registered (written before any row).

usage: python -I debt_read.py <dump dir> <docs/derivations/realtime-goodput-098 dir>
Logs: <rt_b8|au_b2>_<M|N>-<seed>.log. The last [DEBT] line of the sender gives the cumulative counters; the [DIAG] pslot delta over
the whole row is compared with `fired`. Row readings over t >= 2 s to the last source growth: coded share, in-order delay, source rate.
G1: |fired - (added - ack_red - nack_red - end)| <= 1 and |fired - pslot_total| <= 1 (M rows).
G2: |(1 - fired/added) - (ack_red + nack_red)/added| <= 0.02 (M rows), and 1 - fired/added >= 0.05 at rt_b8.
G3: fired/added >= 0.97 (N rows).  A line holds in >= 2 of 3 seeds per cell."""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[2])
import read as R

NAME = re.compile(r"(rt_b8|au_b2)_([MN])-(\d+)\.log$")
KEYS = ("added", "emissions", "fired", "ack_red", "nack_red", "clamp", "blocked", "end", "given")


def row(p):
    last, pslot = None, []
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            last = {k: float(m.group(1)) for k in KEYS for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m}
        elif ln.startswith("[DIAG]"):
            m = re.search(r" pslot=(\d+)", ln)
            if m:
                pslot.append(int(m.group(1)))
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    dsrc = b[1] - a[1]
    return {"debt": last, "pslot": (pslot[-1] if pslot else float("nan")), "r": (b[2] - a[2]) / dsrc if dsrc > 0 else float("nan"),
            "io": R.inorder_ms(diag, 2.0, end), "x": dsrc / max(1e-9, end - 2.0)}


def main():
    rows = {}
    for p in glob.glob(os.path.join(sys.argv[1], "**", "*.log"), recursive=True):
        n = NAME.search(os.path.basename(p))
        if n:
            rows[(n.group(1), n.group(2), n.group(3))] = row(p)
    tally = {}
    for (cell, arm, sd), v in sorted(rows.items()):
        d = v["debt"]
        if not d:
            print(f"DBROW {cell} {arm} seed={sd} NO [DEBT] LINE"); continue
        sent = d["fired"] / d["added"] if d["added"] > 0 else float("nan")
        red = (d["ack_red"] + d["nack_red"]) / d["added"] if d["added"] > 0 else float("nan")
        resid = d["fired"] - (d["added"] - d["ack_red"] - d["nack_red"] - d["end"])
        if arm == "M":
            g1 = abs(resid) <= 1 and abs(d["fired"] - v["pslot"]) <= 1
            g2 = abs((1 - sent) - red) <= 0.02 and (cell != "rt_b8" or 1 - sent >= 0.05)
            tally.setdefault(("G1", cell), []).append(g1); tally.setdefault(("G2", cell), []).append(g2)
        else:
            tally.setdefault(("G3", cell), []).append(sent >= 0.97)
        print(f"DBROW {cell} {arm} seed={sd} given={d.get('given', float('nan')):.4f} sent/added={sent:.4f} (ack+nack)/added={red:.4f} clamp/added={d['clamp'] / d['added']:.4f}"
              f" blocked={d['blocked']:.0f} resid={resid:+.1f} fired-pslot={d['fired'] - v['pslot']:+.0f} | coded {v['r']:.4f} io {v['io']:.1f} ms x {v['x']:.0f}")
    for cell in ("rt_b8", "au_b2"):
        for s in ("42", "7", "1"):
            m, n = rows.get((cell, "M", s)), rows.get((cell, "N", s))
            if m and n:
                print(f"DBPAIR {cell} seed={s} N-M: coded {n['r'] - m['r']:+.4f} goodput x {n['x'] / m['x']:.4f} in-order {n['io'] - m['io']:+.1f} ms")
    for (line, cell), oks in sorted(tally.items()):
        print(f"DBLINE {line} {cell} {sum(oks)}/{len(oks)} {'HOLDS' if sum(oks) >= 2 else 'FAILS'}")


if __name__ == "__main__":
    main()
