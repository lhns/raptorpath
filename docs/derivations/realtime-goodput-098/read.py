"""Readings of the sim_rt098 dumps (realtime-goodput-098.md section 5).

usage: python -I read.py <out dir> [<out dir>...]
Each <out dir> holds dump/<cell>-<seed>.log and r-<cell>.txt (the RT098 lines with virt).
Prints one ROW line per (dir, cell, seed).

The data sender's lines: a [DIAG] whose source total (cum=src/cod/ack) is at or above the running
maximum, and the [HOFF] lines after it (the receiver prints its own, a few source symbols).
In-order delay is the VM's reading (tools/l1/threadp1_parse.py inorder_delay): on each data-sender
tick, t - t_src(ack(t)), t_src inverting the cumulative source curve; mean over ticks with ack > 0.
"""
import bisect
import glob
import os
import re
import statistics as st
import sys

T_RE = re.compile(r"t=([0-9.]+)s")


def fnum(s, key):
    m = re.search(" " + key + r"=([-0-9.]+)", s)
    return float(m.group(1)) if m else float("nan")


def parse(path):
    diag, hoff, prev, data, eb = [], [], 0, True, None
    span = []  # (t, rsat) of the data sender's [SPAN] lines (T-send screen, section 7)
    for ln in open(path, encoding="utf-8", errors="replace"):
        if ln.startswith("[DIAG]"):
            m = re.search(r" cum=(\d+)/(\d+)/(\d+)", ln)
            if not m:
                continue
            s = int(m.group(1))
            data = s >= prev
            if data:
                prev = s
                t = float(T_RE.search(ln).group(1))
                diag.append((t, s, int(m.group(2)), int(m.group(3))))
                e = re.search(r" eb_bursts=(\d+) eb_syms=(\d+) eb_depth=([0-9.]+)", ln)
                if e:
                    eb = (int(e.group(1)), int(e.group(2)), float(e.group(3)))
        elif ln.startswith("[SPAN]") and data:
            m = re.search(r" rsat=([0-9.]+)", ln)
            if m:
                span.append((float(T_RE.search(ln).group(1)), float(m.group(1))))
        elif ln.startswith("[HOFF]") and data:
            i = ln.find(" p0[")
            if i < 0:
                continue
            p = ln[i:]
            hoff.append((float(T_RE.search(ln).group(1)), fnum(p, "hand_bind"), fnum(p, "spare_bind"), fnum(p, "n"), fnum(p, "beta")))
    parse.span = span
    return diag, hoff, eb


def at(diag, t):
    c = [d for d in diag if d[0] <= t + 1e-9]
    return c[-1] if c else (0.0, 0, 0, 0)


def inorder_ms(diag, t0=0.0, t1=1e9):
    T = [d[0] for d in diag]
    S = [d[1] for d in diag]

    def t_src(a):
        i = bisect.bisect_left(S, a)
        if i == 0:
            return T[0]
        if i >= len(S):
            return None
        s0, s1 = S[i - 1], S[i]
        return T[i - 1] + (T[i] - T[i - 1]) * ((a - s0) / (s1 - s0) if s1 > s0 else 0)

    out = []
    for t, _, _, a in diag:
        if a <= 0 or not (t0 <= t <= t1):
            continue
        ts = t_src(a)
        if ts is not None:
            out.append(t - ts)
    return 1e3 * sum(out) / len(out) if out else float("nan")


def med(v):
    v = [x for x in v if x == x]
    return st.median(v) if v else float("nan")


def frame_window(diag):
    """Frame-only window (simframes.py): after the last idle tick past 3 s, to the last growth tick."""
    gap = [i for i in range(1, len(diag)) if diag[i][0] > 3 and diag[i][1] == diag[i - 1][1]]
    i0 = gap[-1] if gap else 0
    return diag[i0][0]


def row(diag, hoff, eb, frames):
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    last = at(diag, end)
    d2, d5 = at(diag, 2.0), at(diag, 5.0)
    ph = lambda a, b: (b[2] - a[2]) / (b[1] - a[1]) if b[1] > a[1] else float("nan")
    h = [x for x in hoff if 2.0 <= x[0] <= end]
    r = {
        "end": end,
        "cs_whole": last[2] / (last[1] + last[2]) if last[1] else float("nan"),
        "cps02": ph((0, 0, 0, 0), d2),
        "cps25": ph(d2, d5),
        "cps5e": ph(d5, last),
        "src2": d2[1],
        "src5": d5[1],
        "rate5e": (last[1] - d5[1]) / (end - 5.0) if end > 5.0 else float("nan"),
        "inorder_ms": inorder_ms(diag),
        "spare_bind": med([x[2] for x in h]),
        "hand_bind": med([x[1] for x in h]),
        "turns": med([x[3] for x in h]),
        "beta": med([x[4] for x in h]),
        "eb_bursts": eb[0] if eb else 0,
        "eb_depth": eb[2] if eb else 0.0,
        "first_cap": next((t for t, v in getattr(parse, "span", []) if v < 1.0), float("nan")),
    }
    if frames:
        f0 = frame_window(diag)
        a = at(diag, f0)
        hf = [x for x in hoff if f0 < x[0] <= end]
        r.update({
            "f0": f0,
            "f_cps": ph(a, last),
            "f_rate_ratio": ((last[1] - a[1]) / ((end - f0) / 0.25)) / (7.58 * frames) if end > f0 else float("nan"),
            "f_spare_bind": med([x[2] for x in hf]),
            "f_hb_pos": sum(x[1] > 0 for x in hf) / max(1, len(hf)),
            "f_inorder_ms": inorder_ms(diag, f0, end),
        })
    return r


def main():
    for d in sys.argv[1:]:
        virt = {}
        for f in glob.glob(os.path.join(d, "r-*.txt")):
            for ln in open(f, encoding="utf-8"):
                m = re.match(r"RT098 (\S+) seed=(\d+) (\S+) virt=([0-9.]+)s", ln)
                if m:
                    virt[(m.group(1), m.group(2))] = (m.group(3), float(m.group(4)))
        for p in sorted(glob.glob(os.path.join(d, "dump", "*.log"))):
            cell, seed = os.path.basename(p)[:-4].rsplit("-", 1)
            k = re.match(r"f(\d+)_", cell)
            diag, hoff, eb = parse(p)
            r = row(diag, hoff, eb, int(k.group(1)) if k else 0)
            oc, v = virt.get((cell, seed), ("?", float("nan")))
            fields = " ".join(f"{a}={b:.4g}" if isinstance(b, float) else f"{a}={b}" for a, b in r.items())
            print(f"ROW dir={os.path.basename(d.rstrip('/'))} cell={cell} seed={seed} outcome={oc} virt={v:.3f} {fields}")


if __name__ == "__main__":
    main()
