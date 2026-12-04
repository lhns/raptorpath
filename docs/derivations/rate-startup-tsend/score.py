"""Score the T-send sim screen as registered (rate-startup-tsend.md §5).

python -I score.py sim-screen.out   (the test's RTS lines)
"""
import re
import statistics
import sys

rows = {}
for ln in open(sys.argv[1], encoding="utf-8"):
    if not ln.startswith("RTS ") or "CHILD FAILED" in ln:
        continue
    p = ln.split()
    name, ts, seed = p[1], int(p[2].split("=")[1]), int(p[3].split("=")[1])
    d = {"outcome": p[4]}
    for k, v in re.findall(r"(\S+?)=(\S+)", ln):
        d[k] = v
    def num(k):
        return float(d[k].rstrip("s"))
    rows[(name, ts, seed)] = {
        "outcome": p[4], "virt": num("virt"), "first_cap": num("first_cap"), "x_first": num("x_first"),
        "nocap": d["nocap<3.5"] == "true", "cap_share": num("cap_share"), "h_floor": num("h_floor"),
        "cap_bound": num("cap_bound"), "cs02": num("cs02"), "cs05": num("cs05"), "cs5e": num("cs5e"),
        "cs_all": num("cs_all"), "src2": num("src2"), "src5": num("src5"), "sb": num("spare_bind"),
    }

seeds = sorted({k[2] for k in rows}, key=lambda s: [42, 7, 1].index(s) if s in (42, 7, 1) else 99)
cells = ["rt_g", "rt_ng", "au_g", "au_ng", "rt_main", "bulk_main"]


def g(c, t, s):
    return rows.get((c, t, s))


def verdict(ok):
    return "held" if ok else "FAILED"


out = []
w = out.append
w("# T-send sim screen, scored as registered (rate-startup-tsend.md §5)")
w("")
w("| cell | seed | tsend | outcome | virt s | first cap s | x̂ there | cap share | H floor | cap-bound [0.5,3.5) | cod/src 0-2 | 0-5 | 5-end | all | src@2 | src@5 | spare_bind |")
w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for c in cells:
    for s in seeds:
        for t in (0, 1):
            r = g(c, t, s)
            if r:
                w(f"| {c} | {s} | {t} | {r['outcome']} | {r['virt']:.3f} | {r['first_cap']:.2f} | {r['x_first']:.0f} | {r['cap_share']:.3f} | {r['h_floor']:.3f} | {r['cap_bound']:.3f} | {r['cs02']:.4f} | {r['cs05']:.4f} | {r['cs5e']:.4f} | {r['cs_all']:.4f} | {r['src2']:.0f} | {r['src5']:.0f} | {r['sb']:.3f} |")
w("")
w("| # | reading | per seed | verdict |")
w("|---|---|---|---|")


def per_seed(cs, fn, arms=(0, 1)):
    res, oks = [], []
    for c in cs:
        for s in seeds:
            rr = [g(c, t, s) for t in arms]
            if any(x is None for x in rr):
                continue
            ok, txt = fn(*rr)
            res.append(f"{c}/{s}: {txt}")
            oks.append(ok)
    return oks, "; ".join(res)


rtau = ["rt_g", "rt_ng", "au_g", "au_ng"]
oks, txt = per_seed(rtau, lambda r: (r["nocap"], f"{r['nocap']}"), arms=(0,))
w(f"| P0 | off: rsat = 1.0 for t < 3.5 s | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(rtau + ["rt_main"], lambda r: (r["first_cap"] <= 0.5 + 1e-9 and r["x_first"] > 0, f"{r['first_cap']:.2f}s x{r['x_first']:.0f}"), arms=(1,))
w(f"| P1a | on: first rsat < 1 at t ≤ 0.5 s, x̂ > 0 | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(rtau + ["rt_main"], lambda r: (r["cap_share"] >= 0.9, f"{r['cap_share']:.3f}"), arms=(1,))
w(f"| P1b | on: rsat < 1 on ≥ 0.9 of ticks 0.5 s..end | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(rtau + ["rt_main"], lambda r: (r["h_floor"] >= 0.9, f"{r['h_floor']:.3f}"), arms=(1,))
w(f"| P1c | on: H floor binds on ≥ 0.9 of those ticks | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["rt_g"], lambda a, b: (b["cs05"] < a["cs05"], f"{a['cs05']:.4f} → {b['cs05']:.4f}"))
w(f"| P2a | rt_g cod/src[0,5) lower on | {txt} | {verdict(all(oks) and oks)} |")
red = [g("rt_g", 0, s)["cs05"] - g("rt_g", 1, s)["cs05"] for s in seeds if g("rt_g", 0, s) and g("rt_g", 1, s)]
m = statistics.median(red) if red else float("nan")
w(f"| P2b | rt_g median reduction ≥ 0.02 | {m:.4f} | {verdict(m >= 0.02)} |")
oks, txt = per_seed(["rt_g"], lambda a, b: (abs(b["cs05"] - b["cs5e"]) <= abs(a["cs05"] - a["cs5e"]) + 0.01, f"E {a['cs05'] - a['cs5e']:+.4f} → {b['cs05'] - b['cs5e']:+.4f}"))
w(f"| P2c | rt_g \\|E_on\\| ≤ \\|E_off\\| + 0.01 | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["rt_g", "rt_ng", "rt_main"], lambda a, b: (b["cap_bound"] <= 0.05, f"{a['cap_bound']:.3f} → {b['cap_bound']:.3f}"))
w(f"| P2d | cap-bound share [0.5,3.5) ≤ 0.05 on | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["rt_ng", "rt_main", "au_ng"], lambda a, b: (b["cs05"] <= a["cs05"] + 0.005, f"{a['cs05']:.4f} → {b['cs05']:.4f}"))
w(f"| P2e | cod/src[0,5) not up by > 0.005 | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["au_g"], lambda a, b: (abs(b["cs05"] - a["cs05"]) <= 0.01 and a["sb"] >= 0.9 and b["sb"] >= 0.9, f"{a['cs05']:.4f} → {b['cs05']:.4f}, sb {a['sb']:.3f}/{b['sb']:.3f}"))
w(f"| P2f | au_g invisible (\\|Δ\\| ≤ 0.01, spare_bind ≥ 0.9) | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["bulk_main"], lambda a, b: (abs(b["virt"] / a["virt"] - 1) <= 0.005 and abs(b["cs_all"] - a["cs_all"]) <= 0.005, f"virt {b['virt'] / a['virt']:.4f}, Δcs {b['cs_all'] - a['cs_all']:+.4f}"))
w(f"| P3 | bulk_main \\|virt ratio − 1\\| ≤ 0.005, \\|Δcod/src\\| ≤ 0.005 | {txt} | {verdict(all(oks) and oks)} |")
oks, txt = per_seed(["rt_g"], lambda a, b: (b["virt"] <= a["virt"], f"goodput ratio {a['virt'] / b['virt']:.4f}"))
w(f"| P4 | rt_g goodput not lower on, ≥ 2 of 3 seeds | {txt} | {verdict(sum(oks) >= 2)} |")
w("")
w("Reported (no prediction): goodput of rt_g against rt_main (100 MB / virt), per seed")
for s in seeds:
    a, b, m0, m1 = g("rt_g", 0, s), g("rt_g", 1, s), g("rt_main", 0, s), g("rt_main", 1, s)
    if a and b and m0 and m1:
        w(f"- seed {s}: G off / main off {m0['virt'] / a['virt']:.4f}; G on / main off {m0['virt'] / b['virt']:.4f}; G on / main on {m1['virt'] / b['virt']:.4f}")
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(out))
