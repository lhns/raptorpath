"""Research 32: the R_FIX screen, scored as registered (written before any row).

usage: python -I fix_read.py <screen dump> <section 22 dump> <section 28 dump> <docs/derivations/realtime-goodput-098 dir>
Self-test first (the screen is not scored unless it passes): this reader's own row() and pairing reproduce
  section 28: run-2 a012 U(0.5) against aN, median over seeds = +0.0270 (+-0.0005)
  section 22: au_b2_P coded share over t >= 2 s = 0.0600 / 0.0589 / 0.0603 for seeds 1 / 42 / 7 (+-0.0002)
Row readings over t >= 2 s to the last source growth: coded share (the [DIAG] cum delta), in-order delay, source rate; r_sent = fired/emissions
from the last [DEBT] line when present; median [PRICE] bind_law over t >= 2 s.
H1 (Realtime, both runs): in >= 2 of 3 seeds |r_sent(P) - r_sent(M)| <= 0.005, io(P) - io(M) <= 0.5 ms, bind_law(P) >= 0.95.
Q1: per Auto run the F arm with the highest median U(0.5) against M (paired by seed), interior or not. Q2: |median U(P) - that| <= 0.01."""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[4])
import read as R

NAME = re.compile(r"(au|rt)_b(\d+)_(\w+)-(\d+)\.log$")


def row(p):
    diag, hoff, eb = R.parse(p)
    end = max((b[0] for a, b in zip(diag, diag[1:]) if b[1] > a[1]), default=0.0)
    a, b = R.at(diag, 2.0), R.at(diag, end)
    debt, bind = None, []
    for ln in open(p, encoding="utf-8", errors="replace"):
        if "[DEBT]" in ln:
            debt = {k: float(m.group(1)) for k in ("emissions", "fired") for m in [re.search(r" " + k + r"=([-0-9.e]+)", ln)] if m}
        elif "[PRICE]" in ln:
            t = R.T_RE.search(ln); m = re.search(r" bind_law=([0-9.]+)", ln)
            if t and m and float(t.group(1)) >= 2.0:
                bind.append(float(m.group(1)))
    dsrc = b[1] - a[1]
    coded = (b[2] - a[2]) / dsrc if dsrc > 0 else float("nan")
    return {"coded": coded, "r": debt["fired"] / debt["emissions"] if debt and debt.get("emissions") else coded,
            "io": R.inorder_ms(diag, 2.0, end), "x": dsrc / max(1e-9, end - 2.0), "bind": st.median(bind) if bind else float("nan")}


def load(d):
    out = {}
    for p in glob.glob(os.path.join(d, "*.log")):
        n = NAME.search(os.path.basename(p))
        if n:
            out[(n.group(1), int(n.group(2)), n.group(3), n.group(4))] = row(p)
    return out


def U(v, ref, delta=0.5):
    return math.log(v["x"] / ref["x"]) - delta * math.log(v["io"] / ref["io"])


def selftest(d22, d28):
    s28, s22 = load(d28), load(d22)
    us = [U(s28[("au", 2, "a012", sd)], s28[("au", 2, "aN", sd)]) for sd in ("42", "7", "1")]
    ok1 = abs(st.median(us) - 0.0270) <= 0.0005
    want = {"1": 0.0600, "42": 0.0589, "7": 0.0603}
    got = {sd: s22[("au", 2, "P", sd)]["coded"] for sd in want}
    ok2 = all(abs(got[sd] - want[sd]) <= 0.0002 for sd in want)
    print(f"SELFTEST section 28 a012 U median {st.median(us):+.4f} (want +0.0270) {'ok' if ok1 else 'FAIL'}; "
          f"section 22 au_b2_P coded {', '.join(f'{k}:{v:.4f}' for k, v in got.items())} {'ok' if ok2 else 'FAIL'}")
    return ok1 and ok2


def main():
    if not selftest(sys.argv[2], sys.argv[3]):
        print("SELFTEST FAILED: the screen is not scored"); return 1
    rows = load(sys.argv[1]); seeds = ("42", "7", "1")
    for run in (2, 8):
        ok = 0
        for sd in seeds:
            m, p = rows.get(("rt", run, "M", sd)), rows.get(("rt", run, "P", sd))
            if not (m and p):
                continue
            hit = abs(p["r"] - m["r"]) <= 0.005 and p["io"] - m["io"] <= 0.5 and p["bind"] >= 0.95; ok += hit
            print(f"FXRT run={run} seed={sd} r_sent M {m['r']:.4f} P {p['r']:.4f} | io M {m['io']:.1f} P {p['io']:.1f} ({p['io'] - m['io']:+.1f}) | bind_law {p['bind']:.3f} | {'ok' if hit else 'MISS'}")
        print(f"FXLINE H1 run={run} {ok}/3 {'HOLDS' if ok >= 2 else 'FAILS'}")
    for run in (2, 8):
        arms = sorted({k[2] for k in rows if k[0] == "au" and k[1] == run and k[2] not in ("M",)})
        med = {}
        for arm in arms:
            us, rs = [], []
            for sd in seeds:
                v, m = rows.get(("au", run, arm, sd)), rows.get(("au", run, "M", sd))
                if v and m:
                    us.append(U(v, m)); rs.append(v["r"])
            if us:
                med[arm] = (st.median(us), st.median(rs), min(us), max(us))
                print(f"FXAU run={run} {arm}: r_sent {st.median(rs):.4f} U(0.5) vs M {st.median(us):+.4f} [{min(us):+.4f}, {max(us):+.4f}]")
        fs = sorted((a for a in med if a.startswith("f")), key=lambda a: med[a][1])
        if fs:
            best = max(fs, key=lambda a: med[a][0]); i = fs.index(best)
            interior = 0 < i < len(fs) - 1
            print(f"FXLINE Q1 run={run} best F arm {best} (r_sent {med[best][1]:.4f}, U {med[best][0]:+.4f}) {'interior' if interior else 'AT THE EDGE of the grid'}")
            if "P" in med:
                q2 = abs(med["P"][0] - med[best][0]) <= 0.01
                print(f"FXLINE Q2 run={run} U(P) {med['P'][0]:+.4f} (r_sent {med['P'][1]:.4f}) vs best {med[best][0]:+.4f} -> {'HOLDS' if q2 else 'FAILS'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
