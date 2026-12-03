"""Synthetic drive of sgs.decide (not data): every decision line reached both ways, plus the W95 edge cases and the LATE-rate flag.
usage: python -I smoke_sgs.py > smoke_sgs.out   (exit 1 if any expectation fails)
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgs  # noqa: E402

sgs.NB = 400
CTL_GP = 106.0


def curve(w95):
    """gp/ctl by W: rises linearly from 0.75 at W 192 to 0.95 at w95, then to 1.0 at W 768."""
    out = {}
    for w in sgs.WS:
        if w <= w95:
            out[w] = 0.75 + 0.20 * (w - 192) / max(1, w95 - 192)
        else:
            out[w] = min(1.0, 0.95 + 0.05 * (w - w95) / max(1, 768 - w95))
    return out


def cellset(spec, seed=1):
    """spec[arm] = dict(w95=…, share={W: s} or a constant, n=…, gp=override {W: gp/ctl})."""
    rnd = random.Random(seed)
    cells = {}
    for a in sgs.ARMS:
        s = spec[a]
        g = curve(s["w95"]) if "w95" in s else {}
        g.update(s.get("gp", {}))
        gr = curve(s["rate_w95"]) if "rate_w95" in s else g
        for w in sgs.WS + (sgs.CTL,):
            nn = s.get("n", {}).get(w, 12) if isinstance(s.get("n"), dict) else 12
            if w == sgs.CTL:
                nn = 20
            sh = s["share"](w) if callable(s["share"]) else s["share"]
            rows = [dict(rate=11000 * (1.0 if w == sgs.CTL else gr[w]) * (1 + rnd.gauss(0, 0.004)), gp=CTL_GP * (1.0 if w == sgs.CTL else g[w]) * (1 + rnd.gauss(0, 0.004)),
                         share=sh + rnd.gauss(0, 0.003), seed=400 + i, W=w, x={}) for i in range(nn)]
            cells[(a, w)] = {"gp": rows, "sh": rows}
    return cells


M_SHARE = {192: 0.007, 224: 0.014, 256: 0.032, 288: 0.059, 304: 0.072, 320: 0.084, 336: 0.096, 352: 0.105, 384: 0.116,
           448: 0.125, 512: 0.13, 640: 0.135, 768: 0.136, 2048: 0.14}
ms = lambda w: M_SHARE[w]
OKW = {a: (True, "") for a in sgs.ARMS}
fails = []


def run(name, spec, expect, wit=OKW, glob_fail=(), mutate=None):
    cells = cellset(spec)
    if mutate:
        mutate(cells)
    W, status, lines, _, _, _ = sgs.decide(cells, wit, list(glob_fail))
    text = "\n".join(lines)
    print(f"== {name}")
    for a in sgs.ARMS:
        print(f"   {a}: W95 {W[a][0]:.1f} (first {W[a][1]:.1f}) {status[a]}")
    for l in lines:
        print("   " + l)
    for e in expect:
        if e not in text and not any(e in s for s in status.values()):
            fails.append(f"{name}: missing '{e}'")
            print(f"   !! expected '{e}'")


base = {"M": dict(w95=325, share=ms), "R": dict(w95=322, share=ms), "G": dict(w95=280, share=lambda w: min(0.17, ms(w) * 1.5 + 0.01))}
run("1 predicted outcome", base, ["THE GATE MACHINE NEEDS LESS STORE THAN MAIN", "THE GATE, NOT bbr_rs ALONE", "D3 bbr_rs alone against main: NOT SEPARATED",
                                  "G KEEPS A SPILL, REDUCED", "M KEEPS ITS SPILL"])
run("2 gate needs more", dict(base, G=dict(w95=380, share=ms)), ["THE GATE MACHINE NEEDS MORE STORE THAN MAIN", "THE GATE ADDS STORE OVER bbr_rs ALONE", "G KEEPS MAIN'S SPILL"])
run("3 gate removes the spill", dict(base, G=dict(w95=250, share=0.165)), ["G REMOVES THE SPILL"])
run("4 partly reduced", dict(base, G=dict(w95=300, share=lambda w: ms(w) + (0.03 if w == 320 else 0.0))), ["G KEEPS A SPILL, PARTLY REDUCED"])
run("5 spill unresolved", dict(base, G=dict(w95=300, share=0.150)), ["SPILL NOT RESOLVED"])
run("6 bbr_rs alone needs less", dict(base, R=dict(w95=290, share=ms)), ["bbr_rs ALONE NEEDS LESS STORE THAN MAIN", "D2 the gate against bbr_rs alone (attribution): NOT SEPARATED"])
run("7 G arm witness fails", base, ["D1 gate machine against main (store at main's rate): NOT DECIDED (G UNSCOREABLE (arm witness))", "D4 the spill on the gate machine (share deficit at W 256-320): NOT DECIDED"],
    wit=dict(OKW, G=(False, "x")))
run("8 global precondition fails", base, ["NOT DECIDED (G UNSCOREABLE (global: witness I)", "UNSCOREABLE (global"], glob_fail=["witness I"])


def empty_g_256(c):
    c[("G", 256)]["gp"] = []


run("9 empty static cell", base, ["G UNSCOREABLE (a static cell is empty or void)"], mutate=empty_g_256)
run("10 crossing above 768", dict(base, G=dict(w95=325, share=ms, gp={w: 0.9 for w in sgs.WS})), ["NEEDS-MORE-grid"])


def thin_bracket(c):
    for w in (304, 320):
        c[("M", w)]["gp"] = c[("M", w)]["gp"][:7]


run("11 a deciding cell with n = 7", base, ["M UNSCOREABLE (deciding cells"], mutate=thin_bracket)
redip = dict(base, G=dict(w95=280, share=lambda w: min(0.17, ms(w) * 1.5 + 0.01), gp={512: 0.93}))
run("12 re-dip: the last crossing is scored", redip, ["THE GATE MACHINE NEEDS"])
cells = cellset(redip)
W, *_ = sgs.decide(cells, OKW, [])
if not (W["G"][0] > 448 and W["G"][1] < 300):
    fails.append(f"12: last {W['G'][0]} first {W['G'][1]}")
run("13 below the grid", dict(base, G=dict(w95=192, share=0.165, gp={w: 0.97 for w in sgs.WS})), ["NEEDS-MORE-grid"])


def thin_share(c):
    c[("G", 288)]["sh"] = c[("G", 288)]["sh"][:7]


run("14 a spill share cell with n = 7", base, ["D4 the spill on the gate machine (share deficit at W 256-320): NOT DECIDED (a share cell"], mutate=thin_share)
run("15 the LATE-rate reading disagrees", dict(base, G=dict(w95=280, rate_w95=325, share=lambda w: min(0.17, ms(w) * 1.5 + 0.01))),
    ["THE GATE MACHINE NEEDS LESS STORE THAN MAIN", "LATE-RATE DISAGREES"])
print(f"== {len(fails)} failed expectations")
for f in fails:
    print("  " + f)
sys.exit(1 if fails else 0)
