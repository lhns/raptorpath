"""Synthetic smoke test of score3.py (sim-c8-honest-inputs.md §5.9): every verdict and decision line is reached.

Usage: python -I smoke3.py > smoke3.out
Builds synthetic rows (no simulator) with a chosen W95 and share offset per arm, replaces score3.load and the R/I
witnesses, and prints the verdict and decision lines of each scenario. Not data: a check that the scorer's branches
are reachable and read only the arms they name.
"""
import contextlib
import io
import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score3  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
SEEDS = range(201, 211)


def rows(arm, w, w95, dshare, noise, rnd, n=10, pt=None, fixed=False, win=False, xon=False, slope=0.0015):
    out = []
    for i, seed in enumerate(list(SEEDS)[:n]):
        g = 1.0 if w == 2048 else min(1.0, max(0.75, 0.95 + (w - w95) * slope))
        sm = 0.0 if w == 2048 else max(0.0, 0.08 + (w - 320) * 0.0006)
        out.append(dict(
            seed=seed, stall=None, capw=1.0, gp=100.0 * g + rnd.gauss(0, noise), share=sm + dshare + rnd.gauss(0, 0.002),
            s=[22.0, 48.0], io=[0.9 if fixed else 0.4, 1.0], k=[1.07 if fixed else 0.5, 1.3], a1=15.0, x1=0.1, I=[170.0, 20.0],
            pw=(5, 5, 3, 3) if win else (0, 5, 0, 3), px=(1, 2, 5, 3, 3) if xon else (0, 0, 0, 0, 0),
            pt=pt, hoff="0"))
    return out


def build(spec, broken=(), short=()):
    rnd = random.Random(5)
    cells = {}
    for a in score3.ARMS:
        w95, dsh, noise = spec[a][:3]
        slope = spec[a][3] if len(spec[a]) > 3 else 0.0015
        for w in score3.WS + (2048, "dyn"):
            n = short.get((a, w), 10) if isinstance(short, dict) else (7 if (a, w) in short else 10)
            v = [] if w == "dyn" else rows(a, w, w95, dsh, noise, rnd, n, score3.TEMP[a], a in score3.FIXED, a in score3.WIN_ON, a in score3.X_ON, slope)
            if a in broken:
                for r in v:
                    r["pt"] = 0.99
            cells[(a, w)] = {"sh": v, "gp": list(v)}
    return lambda dirs: ({}, {}, [], cells, set())


BASE = {"M": (320, 0.0, 0.3), "MW": (289, 0.03, 0.3), "F": (318, 0.005, 0.3), "FW": (316, 0.01, 0.3), "FWX": (280, 0.03, 0.3),
        "MWT30": (250, 0.06, 0.3), "MWT60": (300, 0.08, 0.3), "FWXT30": (255, 0.05, 0.3), "FWXT60": (260, 0.07, 0.3)}


def scen(name, change=None, broken=(), short=()):
    spec = dict(BASE)
    spec.update(change or {})
    score3.load = build(spec, broken, short)
    score3.witness_r = lambda: (True, "synthetic")
    score3.witness_i = lambda args: (True, "synthetic")
    score3.NB = 300
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            score3.score(["synthetic"])
        except SystemExit:
            pass
    keep = [l for l in buf.getvalue().splitlines() if (" -> " in l and " r = " in l) or l.startswith("  D")]
    print(f"### {name}")
    print("\n".join(keep))
    txt = "\n".join(keep)
    # consistency: LAW BEYOND only on the FWX machine, and never beside INPUTS SUFFICE or a form that holds all of it
    bad = [l for l in keep if "MW machine" in l and "LAW BEYOND" in l]
    if "LAW BEYOND" in txt and ("INPUTS SUFFICE" in txt or "holds all of the queue" in txt):
        bad.append("LAW BEYOND printed beside INPUTS SUFFICE or a form holding all of the queue")
    print("CONSISTENCY " + ("FAIL: " + "; ".join(bad) if bad else "ok"))


scen("1 base: MW PARTIAL, F/FW LEAVES, FWX REMOVES, MW T arms REMOVE")
scen("2 FW removes: INPUTS SUFFICE, D4 moot", {"FW": (280, 0.03, 0.3)})
scen("3 FWX and every T arm leave: NOT THE FORM, NOT T EITHER", {"FWX": (318, 0.005, 0.3), "FWXT30": (317, 0.005, 0.3), "FWXT60": (318, 0.005, 0.3), "MW": (318, 0.005, 0.3), "MWT30": (318, 0.005, 0.3), "MWT60": (317, 0.005, 0.3)})
scen("4 FWX leaves, a hotter T removes: LAW BEYOND, positive control met", {"FWX": (318, 0.005, 0.3)})
scen("5 FWX's T echo wrong: FWX UNSCOREABLE, D4/D5/D6 NOT DECIDED", broken=("FWX",))
scen("6 M's T echo wrong: everything UNSCOREABLE", broken=("M",))
scen("7 FWX moves the store but not the split: OUTSIDE-SET", {"FWX": (280, 0.0, 0.3)})
scen("8 a deciding FWX cell has n = 7: FWX UNSCOREABLE", short=(("FWX", 272), ("FWX", 288)))
scen("9 FW PARTIAL, FWX REMOVES: LOAD-TERM FORM (beyond the inputs)", {"FW": (300, 0.02, 0.3)})
scen("10 FW PARTIAL, FWX LEAVES: OUTSIDE THE REGISTERED SET", {"FW": (300, 0.02, 0.3), "FWX": (318, 0.005, 0.3)})
scen("11 FWX too noisy: NEEDS-MORE-power", {"FWX": (300, 0.02, 25.0)})
scen("12 FWX off the grid: NEEDS-MORE-grid", {"FWX": (150, 0.05, 0.3)})
scen("13 FW PARTIAL, FWX PARTIAL and lower: LOAD-TERM FORM (beyond the inputs)", {"FW": (305, 0.02, 0.3), "FWX": (293, 0.025, 0.3)})
scen("14 FW PARTIAL, FWX PARTIAL, not separated: FORM NOT SHOWN", {"FW": (298, 0.02, 0.3), "FWX": (298, 0.02, 0.3)})
scen("15 an FWX static cell empty: FWX UNSCOREABLE (W95 undefined)", short={("FWX", 336): 0})
scen("16 FWX crosses between 448 and 2048: NEEDS-MORE-grid", {"FWX": (500, 0.0, 0.3)})
scen("18 FW LEAVES, FWX PARTIAL but not below FW: FORM NOT SHOWN", {"FW": (318, 0.005, 3.0), "FWX": (304, 0.02, 0.3)})
scen("19 FWX LEAVES, FWXT30 REMOVES, FWXT60 unscoreable: positive control still fires", {"FWX": (318, 0.005, 0.3)}, broken=("FWXT60",))
scen("20 FWX PARTIAL, hot arms REMOVE but not wholly below FWX: HOTTER T NOT SEPARATED", {"FWX": (296, 0.02, 6.0), "FWXT30": (284, 0.05, 0.3), "FWXT60": (285, 0.05, 0.3)})

# 17: the verdict rule itself on intervals the synthetic rows do not easily produce (score3.classify, §5.5 rules 3-7)
print("### 17 classify table (r, lo, hi, mech, W95) -> verdict")
for args, want in [((0.75, 0.25, 1.1, True, 285.0), "NEEDS-MORE-power"), ((0.75, 0.35, 1.1, True, 285.0), "REMOVES"),
                   ((0.75, 0.35, 0.9, True, 320.0), "PARTIAL"), ((0.5, 0.1, 0.9, True, 300.0), "PARTIAL"),
                   ((0.5, -0.1, 0.9, True, 300.0), "NEEDS-MORE-power"), ((0.2, -0.3, 0.6, True, 310.0), "LEAVES"),
                   ((0.2, -0.3, 0.8, True, 310.0), "NEEDS-MORE-power"), ((0.5, 0.1, 0.9, False, 300.0), "OUTSIDE-SET")]:
    got = score3.classify(*args)[0]
    print(f"  {args} -> {got} ({'ok' if got == want else 'FAIL, expected ' + want})")
