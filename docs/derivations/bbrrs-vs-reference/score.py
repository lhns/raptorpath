#!/usr/bin/env python3
"""Score bbrrs-vs-reference (docs/derivations/bbrrs-vs-reference.md section 2.4-2.6) from BR lines.

usage: score.py <log with BR lines>
"""
import statistics
import sys
from collections import defaultdict


def parse(path):
    rows = []
    for line in open(path, encoding="utf-8", errors="replace"):
        if not line.startswith("BR cell="):
            continue
        d = {}
        for tok in line.split()[1:]:
            k, _, v = tok.partition("=")
            d[k] = v
        for k in ("gp", "gpl", "idle", "minfill", "bl", "bl90", "blmax", "mh", "mh10", "floor", "su", "sux",
                  "ash", "ash95", "asw", "aob", "pbs", "w", "wbdp", "owd", "owd90", "f"):
            d[k] = float(d[k])
        for k in ("seed", "nidle", "pr", "tail", "ge"):
            d[k] = int(d[k])
        d["qal"] = tuple(int(x) for x in d["qal"].split("/"))
        rows.append(d)
    return rows


def med(v):
    v = [x for x in v if x == x]
    return statistics.median(v) if v else float("nan")


def holds(r):
    return r["su"] >= 0.9 and (r["sux"] < 0 or r["sux"] >= 30.0)


def main():
    rows = parse(sys.argv[1])
    by = defaultdict(list)
    for r in rows:
        by[(r["cell"], r["arm"])].append(r)
    cells = ["C2", "C2L", "C2W", "C2J0", "C2G1", "L1", "L1L", "AL90", "AL50"]
    arms = ["full", "ref", "quinn", "textbook", "allrev"]
    print("== per cell and arm (medians over runs) ==")
    print("cell arm n idling idle gpl bl bl90 mh mh10 floor su hold ash ash95 asw aob wbdp owd owd90 pr")
    for c in cells:
        for a in arms:
            v = by.get((c, a))
            if not v:
                continue
            print(
                f"{c} {a} n={len(v)} idling={sum(r['nidle'] > 0 for r in v)} idle={med([r['idle'] for r in v]):.4f}"
                f" gpl={med([r['gpl'] for r in v]):.4f} bl={med([r['bl'] for r in v]):.4f} bl90={med([r['bl90'] for r in v]):.4f}"
                f" mh={med([r['mh'] for r in v]):.3f} mh10={med([r['mh10'] for r in v]):.3f} floor={v[0]['floor']:.1f}"
                f" su={med([r['su'] for r in v]):.3f} hold={sum(holds(r) for r in v)}"
                f" ash={med([r['ash'] for r in v]):.4f} ash95={med([r['ash95'] for r in v]):.4f} asw={med([r['asw'] for r in v]):.4f}"
                f" aob={med([r['aob'] for r in v]):.3f} wbdp={med([r['wbdp'] for r in v]):.3f}"
                f" owd={med([r['owd'] for r in v]):.2f} owd90={med([r['owd90'] for r in v]):.2f} pr={med([r['pr'] for r in v]):.0f}"
            )
    g = lambda c, a: by.get((c, a), [])

    print("\n== wiring witness (C2: allrev vs quinn, same seed) ==")
    q = {r["seed"]: r for r in g("C2", "quinn")}
    wit_ok = True
    for r in sorted(g("C2", "allrev"), key=lambda r: r["seed"]):
        o = q.get(r["seed"])
        if not o:
            print(f"seed {r['seed']}: no quinn row")
            wit_ok = False
            continue
        db = abs(r["bl"] / o["bl"] - 1)
        dg = abs(r["gpl"] / o["gpl"] - 1)
        ok = db <= 0.05 and dg <= 0.01
        wit_ok &= ok
        print(f"seed {r['seed']}: bl {r['bl']:.4f} vs {o['bl']:.4f} ({db:.3%}); gpl {r['gpl']:.4f} vs {o['gpl']:.4f} ({dg:.3%}) {'ok' if ok else 'FAIL'}")
    print("WITNESS", "PASS" if wit_ok and g("C2", "allrev") else "FAIL (decisions flagged)")

    print("\n== S1 c2 idle ==")
    k = lambda a, cs: sum(r["nidle"] > 0 for c in cs for r in g(c, a))
    cs = ["C2", "C2L"]
    kf, kr = k("full", cs), k("ref", cs)
    print(f"C2+C2L idling runs: full {kf}/{sum(len(g(c, 'full')) for c in cs)}, ref {kr}/{sum(len(g(c, 'ref')) for c in cs)},"
          f" quinn {k('quinn', cs)}, textbook {k('textbook', cs)}")
    print(f"C2W idling runs: full {k('full', ['C2W'])}/{len(g('C2W', 'full'))}, ref {k('ref', ['C2W'])}, quinn {k('quinn', ['C2W'])}, textbook {k('textbook', ['C2W'])}")
    if kf < 1:
        cs = ["C2W"]
        kf, kr = k("full", cs), k("ref", cs)
        if kf < 4:
            cs = None
    if cs is None:
        s1 = "NOT DECIDED"
    else:
        wr = med([r["wbdp"] for c in cs for r in g(c, "ref")])
        owr = med([r["owd"] for c in cs for r in g(c, "ref")])
        owf = med([r["owd"] for c in cs for r in g(c, "full")])
        controlled = wr <= 3 and owr <= owf + 5
        if kr >= kf:
            s1 = "ENVIRONMENT"
        elif kr == 0 and kf >= 2:
            s1 = "OURS" if controlled else "BLOAT"
        else:
            s1 = "PARTLY OURS"
        print(f"decided on {cs}: k_full {kf}, k_ref {kr}; ref W/BDP {wr:.3f}, owd ref {owr:.2f} vs full {owf:.2f} ms")
    print("S1", s1)

    print("\n== S2 start-up held when app-limited ==")
    s2s = []
    for c in ["AL90", "AL50"]:
        hf = sum(holds(r) for r in g(c, "full"))
        hr = sum(holds(r) for r in g(c, "ref"))
        wit = all(r["qal"][0] > 0 and r["qal"][1] > 0 for r in g(c, "full")) and g(c, "full")
        print(f"{c}: holds full {hf}/{len(g(c, 'full'))}, ref {hr}/{len(g(c, 'ref'))}, quinn {sum(holds(r) for r in g(c, 'quinn'))}, textbook {sum(holds(r) for r in g(c, 'textbook'))}; full qal witness {'ok' if wit else 'FAIL'}")
        if hf < 12:
            s2s.append("NO HOLD (full)")
        elif hr <= 4:
            s2s.append("OURS")
        elif hr >= 12:
            s2s.append("ENVIRONMENT")
        else:
            s2s.append("SPLIT")
    decided = [x for x in s2s if x != "NO HOLD (full)"]
    if not decided:
        s2 = "NOT SHOWN"
    elif "OURS" in decided:
        s2 = "OURS"
    elif all(x == "ENVIRONMENT" for x in decided):
        s2 = "ENVIRONMENT"
    else:
        s2 = "SPLIT"
    print("S2", s2, s2s)

    print("\n== S3 b-hat over-read ==")
    o = lambda c, a: med([r["bl"] for r in g(c, a)]) - 1
    of, orf, of0 = o("C2", "full"), o("C2", "ref"), o("C2J0", "full")
    print(f"C2: o_full {of:+.4f}, o_ref {orf:+.4f}, o_quinn {o('C2', 'quinn'):+.4f}, o_textbook {o('C2', 'textbook'):+.4f}")
    print(f"C2J0: o_full {of0:+.4f}, o_ref {o('C2J0', 'ref'):+.4f}, o_textbook {o('C2J0', 'textbook'):+.4f}")
    print(f"C2G1 (reported): o_full {o('C2G1', 'full'):+.4f}, o_ref {o('C2G1', 'ref'):+.4f}, o_quinn {o('C2G1', 'quinn'):+.4f}, o_textbook {o('C2G1', 'textbook'):+.4f}")
    print(f"L1 (reported): o_full {o('L1', 'full'):+.4f}, o_ref {o('L1', 'ref'):+.4f}, o_textbook {o('L1', 'textbook'):+.4f}")
    if not (of > 0.02 and of0 <= 0.02):
        s3 = "NOT SHOWN"
    elif orf >= of - 0.01:
        s3 = "CLEARED (window-law additions)"
    elif orf < of - 0.02:
        s3 = "OURS (window-law path)"
    else:
        s3 = "UNRESOLVED"
    print("S3", s3)

    print("\n== S4 ack-height share (gauge) ==")
    for c in cells:
        print(c, " ".join(f"{a}={med([r['ash'] for r in g(c, a)]):.4f}/{med([r['ash95'] for r in g(c, a)]):.4f}" for a in arms[:4] if g(c, a)))

    env = s1 == "ENVIRONMENT" and s2 == "ENVIRONMENT" and s3.startswith("CLEARED")
    ours = s1 == "OURS" and s2 == "OURS" and s3.startswith("OURS")
    print("\nROUTE", "inputs and store fixes" if env else ("strip back toward the reference" if ours else "per symptom"),
          f"(S1 {s1}; S2 {s2}; S3 {s3}; witness {'PASS' if wit_ok else 'FAIL'})")


if __name__ == "__main__":
    main()
