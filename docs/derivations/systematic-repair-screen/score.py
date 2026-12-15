"""Score the sim_systematic_screen dumps with U at the preset's delta (tools/l1/uscore.py, branch uscore).

usage: python -I syst_score.py <tools/l1 dir with uscore.py and threadp1_parse.py> <out dir>[@<arm>=<label>] [...]
`dir@S=S03` relabels arm S of that dir as S03 and keeps only that arm (the RWM_GEN_R=0.03 sensitivity run).
Each <out dir> holds dump/<cell>-<hint>-<arm>-<seed>.log and r-*.log (the screen output with the SYST lines).

Per row: goodput g = bytes * 8 / (virt - 0.020 s) Mbit/s (the client starts 20 ms after the sim's t0), g = 0 when the
client did not finish (DNF); delay d = the mean in-order delay of the data sender's [DIAG] ticks
(threadp1_parse.inorder_delay_stats: t - t_src(ack(t)), third cum= field), in ms. The data sender's ticks are the
[DIAG] lines whose source count is at or above the running maximum (read.py of realtime-goodput-098), which drops the
perf server's reply sender (cum=1/0/1).
Also per row: coded share cod/(src+cod) at the last data tick, and whether the ack reached the source total.
"""
import glob
import math
import os
import re
import sys

sys.path.insert(0, sys.argv[1])
import threadp1_parse as tp  # noqa: E402
import uscore  # noqa: E402

DELTA = {"bulk": 0.005, "auto": 0.5, "realtime": 50.0}
CUM = re.compile(r" cum=(\d+)/(\d+)/(\d+)")


def data_ticks(path):
    out, prev = [], 0
    for ln in open(path, encoding="utf-8", errors="replace"):
        if not ln.startswith("[DIAG]"):
            continue
        m = CUM.search(ln)
        if not m:
            continue
        s = int(m.group(1))
        if s >= prev and s > 1:
            prev = s
            out.append(ln.rstrip("\n"))
    return out


def row(path, outcome, virt, nbytes):
    ticks = data_ticks(path)
    st = tp.inorder_delay_stats(ticks)
    last = CUM.search(ticks[-1]).groups() if ticks else ("0", "0", "0")
    src, cod, ack = (int(x) for x in last)
    ok = outcome == "client_ok"
    g = nbytes * 8 / (virt - 0.020) / 1e6 if ok else 0.0
    return {"g": g, "d": None if not st else 1e3 * st["mean"], "n": 0 if not st else st["n"], "src": src, "cod": cod,
            "ack": ack, "cs": cod / (src + cod) if src + cod else float("nan"), "ok": ok}


def main():
    rows = {}
    for d in sys.argv[2:]:
        d, _, remap = d.partition("@")
        src_arm, _, label = remap.partition("=")
        meta = {}
        for f in glob.glob(os.path.join(d, "r-*.log")):
            for ln in open(f, encoding="utf-8"):
                m = re.match(r"SYST (\S+) seed=(\d+) bytes=(\d+) outcome=(\S+) virt=([0-9.]+)s", ln)
                if m:
                    meta[(m.group(1), m.group(2))] = (m.group(4), float(m.group(5)), int(m.group(3)))
        for p in sorted(glob.glob(os.path.join(d, "dump", "*.log"))):
            name, seed = os.path.basename(p)[:-4].rsplit("-", 1)
            if (name, seed) not in meta:
                continue
            oc, v, nb = meta[(name, seed)]
            cell, hint, arm = name.split("-")
            if remap:
                if arm != src_arm:
                    continue
                arm = label
            r = row(p, oc, v, nb)
            rows[(cell, hint, arm, seed)] = r
            print("ROW cell=%s hint=%s arm=%s seed=%s ok=%d g=%.3f d_ms=%s n=%d cs=%.4f src=%d ack=%d virt=%.2f" % (
                cell, hint, arm, seed, r["ok"], r["g"], "-" if r["d"] is None else "%.2f" % r["d"], r["n"], r["cs"], r["src"], r["ack"], v))
    cells = sorted({(c, h) for c, h, _, _ in rows}, key=lambda x: (x[0], list(DELTA).index(x[1])))
    for c, h in cells:
        ent = lambda a: [(s, r["g"], r["d"]) for (cc, hh, aa, s), r in sorted(rows.items()) if (cc, hh, aa) == (c, h, a)]  # noqa: E731
        med = lambda a, k: uscore.median([r[k] for (cc, hh, aa, s), r in rows.items() if (cc, hh, aa) == (c, h, a) and r["ok"] and r[k] is not None])  # noqa: E731
        for a in ("D", "S", "D0", "S03"):
            if ent(a):
                print("MED cell=%s hint=%s arm=%s n=%d dnf=%d g=%s d_ms=%s cs=%s" % (c, h, a, len(ent(a)), sum(1 for _, g, _ in ent(a) if g <= 0),
                      uscore._g(med(a, "g"), 2), uscore._g(med(a, "d"), 2), uscore._g(med(a, "cs"), 4)))
        for base, cand in (("D", "S"), ("D0", "S"), ("D", "D0"), ("D", "S03")):
            if ent(base) and ent(cand):
                print(uscore.line("%s/%s" % (cand, base), "%s-%s" % (c, h), uscore.score(ent(base), ent(cand), DELTA[h])))


if __name__ == "__main__":
    main()
