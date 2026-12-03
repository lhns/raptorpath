"""Synthetic drive of sgs.decide (not data): every decision line reached both ways, plus the W95 edge cases and the LATE-rate flag.
usage: python -I smoke_sgs.py > smoke_sgs.out   (exit 1 if any expectation fails)
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sgs  # noqa: E402

sgs.NB = 400
assert sgs.DEC == "G7"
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
                nn = s.get("ctl_n", 20)
            sh = s["share"](w) if callable(s["share"]) else s["share"]
            sc = s.get("ctl_scale", 1.0) if w == sgs.CTL else s.get("gp_scale", 1.0)
            hb = s["hb"](w) if "hb" in s else None
            rows = [dict(rate=(rt := 11000 * (1.0 if w == sgs.CTL else gr[w]) * (1 + rnd.gauss(0, 0.004))), post=rt,
                         gp=CTL_GP * sc * (1.0 if w == sgs.CTL else g[w]) * (1 + rnd.gauss(0, 0.004)) * (0.92 if i == 5 else 1.0),
                         share=sh + rnd.gauss(0, 0.003), seed=400 + i, W=w, x={} if hb is None else {"h_hb0": hb}) for i in range(nn)]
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
    W, status, lines, _, _ = sgs.decide(cells, wit, list(glob_fail))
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


G_SH = lambda w: min(0.17, ms(w) * 1.5 + 0.01)
R_CURVE = curve(322)
band = lambda d: {w: R_CURVE[w] + d.get(w, 0.0) for w in sgs.WS}
base = {"M": dict(w95=325, share=ms), "R": dict(w95=322, share=ms), "G": dict(w95=280, share=G_SH), "G7": dict(w95=322, share=ms)}
D2 = "D2 G7 against bbr_rs alone (paired goodput at the same store, W 256-384): "
run("1 predicted outcome", base, [D2 + "NOT SEPARATED", "G7 KEEPS MAIN'S SPILL", "S_G7 - S_M not shown either way", "M KEEPS ITS SPILL",
                                  "D1 G7 against the simulator's main (reported; M carries quinn's b-hat artefact): REPORTED, NO STATEMENT",
                                  "D3 bbr_rs alone against the simulator's main (reported; M carries quinn's b-hat artefact): REPORTED, NO STATEMENT",
                                  "D2 [reported] G against bbr_rs alone"])
run("2 D2 more", dict(base, G7=dict(w95=322, share=ms, gp=band({288: 0.02, 304: 0.02, 320: 0.02, 336: 0.02}))),
    [D2 + "THE GATE (G7) CARRIES MORE THAN bbr_rs ALONE AT THE SAME STORE"])
run("3 D2 less", dict(base, G7=dict(w95=322, share=ms, gp=band({304: -0.02, 320: -0.02}))), [D2 + "THE GATE (G7) CARRIES LESS THAN bbr_rs ALONE AT THE SAME STORE"])
run("4 D2 shown both ways", dict(base, G7=dict(w95=322, share=ms, gp=band({256: 0.02, 288: 0.02, 336: -0.02, 352: -0.02}))), [D2 + "NOT SEPARATED (shown both ways)"])
run("5 D2 one cell only", dict(base, G7=dict(w95=322, share=ms, gp=band({320: 0.02}))), [D2 + "NOT SEPARATED (no two adjacent cells on one side)"])
run("6 spill reduced", dict(base, G7=dict(w95=322, share=G_SH)), ["G7 KEEPS A SPILL, REDUCED"])
run("7 spill removed", dict(base, G7=dict(w95=322, share=0.165)), ["G7 REMOVES THE SPILL"])
run("8 partly reduced", dict(base, G7=dict(w95=322, share=lambda w: ms(w) + (0.03 if w == 320 else 0.0))), ["G7 KEEPS A SPILL, PARTLY REDUCED"])
run("9 spill unresolved", dict(base, G7=dict(w95=322, share=0.150)), ["SPILL NOT RESOLVED"])
run("10 the sign: below main", dict(base, G7=dict(w95=322, share=lambda w: ms(w) - 0.01)), ["G7 KEEPS MAIN'S SPILL", "S_G7 < S_M shown at [256, 288, 320]"])
run("11 G7 arm witness fails", base, [D2 + "NOT DECIDED", "D4 the spill on the gate machine G7 (share deficit at W 256-320): NOT DECIDED"], wit=dict(OKW, G7=(False, "x")))
run("12 global precondition fails", base, [D2 + "NOT DECIDED", "UNSCOREABLE (global"], glob_fail=["witness I"])


def thin_band(c):
    for w in sgs.D2_WS[1:]:
        c[("G7", w)]["gp"] = c[("G7", w)]["gp"][:7]


run("13 D2 short of pairs", base, [D2 + "NOT DECIDED (fewer than two band cells"], mutate=thin_band)


def empty_g_256(c):
    c[("G7", 256)]["gp"] = []


run("14 empty static cell", base, ["G7 UNSCOREABLE (a static cell is empty or void)", "short of pairs: [256]"], mutate=empty_g_256)
run("15 crossing above 768", dict(base, G7=dict(w95=325, share=ms, gp={w: 0.9 for w in sgs.WS})), ["NEEDS-MORE-grid"])


def thin_bracket(c):
    for w in (304, 320):
        c[("M", w)]["gp"] = c[("M", w)]["gp"][:7]


run("16 a deciding cell with n = 7", base, ["M UNSCOREABLE (deciding cells"], mutate=thin_bracket)
redip = dict(base, G7=dict(w95=280, share=ms, gp={512: 0.93}))
run("17 re-dip: the last crossing is scored", redip, ["D2 G7"])
cells = cellset(redip)
W, *_ = sgs.decide(cells, OKW, [])
if not (W["G7"][0] > 448 and W["G7"][1] < 300):
    fails.append(f"17: last {W['G7'][0]} first {W['G7'][1]}")
run("18 below the grid", dict(base, G7=dict(w95=192, share=0.165, gp={w: 0.97 for w in sgs.WS})), ["NEEDS-MORE-grid"])


def thin_share(c):
    c[("G7", 288)]["sh"] = c[("G7", 288)]["sh"][:7]


run("19 a spill share cell with n = 7", base, ["D4 the spill on the gate machine G7 (share deficit at W 256-320): NOT DECIDED (a share cell"], mutate=thin_share)
run("20 the LATE-rate and post-exit readings disagree (on a reported line)", dict(base, G7=dict(w95=280, rate_w95=325, share=ms)),
    ["LATE-RATE DISAGREES", "POST-EXIT-RATE DISAGREES"])
run("21 own control n = 15", dict(base, G7=dict(w95=322, share=ms, ctl_n=15)), ["G7 UNSCOREABLE (own control n 15 < 16)"])
run("22 the spill statement depends on the line", dict(base, G7=dict(w95=322, share=0.142)), ["G7 KEEPS A SPILL, REDUCED", "SENSITIVE TO THE LINE"])
run("23 a plateau difference on a reported line (flagged)", dict(base, G7=dict(w95=322, share=ms, gp_scale=1.01, ctl_scale=1.03), M=dict(w95=322, share=ms)),
    ["PER-CELL GOODPUT CONTRADICTS"])
sgs.DEC = "G"
run("24 G decides (G7 failed its stage 0)", base, ["D2 G against bbr_rs alone", "D2 [reported] G7 against", "D4 the spill on the gate machine G "])
sgs.DEC = "G7"


def runp(name, spec, expect):
    """predictions() on synthetic cells: every registered prediction reached HOLDS and REFUTED."""
    import contextlib
    import io
    cells = cellset(spec)
    W, status, lines, boots, _ = sgs.decide(cells, OKW, [])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sgs.predictions(cells, W, boots, status, lines)
    out = buf.getvalue()
    print(f"== {name}")
    for l in lines[:1] + lines[4:6]:
        print("   " + l[:160])
    print(out.rstrip())
    for p_, res in expect:
        hit = [l for l in out.splitlines() if l.strip().startswith(p_ + " ") and l.rstrip().endswith(res)]
        if not hit:
            fails.append(f"{name}: {p_} not {res}")
            print(f"   !! expected {p_} -> {res}")


hb = lambda h320, h768: (lambda w: h320 if w <= 320 else h768 if w >= 768 else 0.3)
runp("25 predictions HOLD", {"M": dict(w95=325, share=ms), "R": dict(w95=322, share=ms),
                             "G": dict(w95=300, share=G_SH, hb=hb(0.1, 0.7)), "G7": dict(w95=322, share=ms, hb=hb(0.0, 0.6))},
     [("P3c", "HOLDS"), ("P4", "HOLDS"), ("P5", "HOLDS"), ("P6", "HOLDS"), ("P6'", "HOLDS"),
      ("P7 D4", "HOLDS"), ("P8", "HOLDS")])
runp("26 predictions REFUTED", {"M": dict(w95=325, share=ms), "R": dict(w95=280, share=ms),
                                "G": dict(w95=420, share=G_SH, hb=hb(0.5, 0.2)), "G7": dict(w95=250, share=lambda w: ms(w) + 0.05, hb=hb(0.3, 0.6))},
     [("P3c", "REFUTED"), ("P4", "REFUTED"), ("P5", "REFUTED"), ("P6", "REFUTED"), ("P6'", "REFUTED"),
      ("P7 D4", "REFUTED"), ("P8", "REFUTED")])
print(f"== {len(fails)} failed expectations")
for f in fails:
    print("  " + f)
sys.exit(1 if fails else 0)
