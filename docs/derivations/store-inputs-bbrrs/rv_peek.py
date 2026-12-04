# Reviewer's (Fable) scratch script, copied 2026-12-03 from the review of f1e6a170; run: python -I -X utf8 peek.py <this folder> <docs/l1-raw>
import sys, os
sys.path.insert(0, sys.argv[1])
from rows import load_rows, SESSIONS
root = sys.argv[2]
rows = load_rows(root, {"69b/l": SESSIONS["69b/l"], "69b/p": SESSIONS["69b/p"]})
for r in rows:
    if r["session"] == "69b/l":
        t = r["paths"][0]
        # all re-seeds: tick before, ticks in R, after
        ev = []
        for i in range(1, len(t)):
            if t[i]["qrn"] > t[i-1]["qrn"] or t[i]["mhat"] > t[i-1]["mhat"]:
                ev.append((t[i]["t"], t[i-1]["mode"], t[i]["mode"], t[i-1]["mhat"], t[i]["mhat"], t[i]["qrn"]))
        print(r["session"], r["seed"], r["rep"], "m-hat rises/re-seeds:", ev)
        if r["seed"] == "7" and r["rep"] == "1":
            for i, x in enumerate(t):
                if x["mhat"] > 16000:
                    for y in t[max(0, i-3):i+4]:
                        print("    ", y["t"], y["mode"], "mhat", y["mhat"], "sr", y["sr"], "qmin", y["qmin"], "qrn", y["qrn"], "age", y["qage"])
                    break
    if r["session"] == "69b/p" and r["seed"] == "42" and r["rep"] in ("1", "3"):
        t = r["paths"][0]
        late = [x for x in t if x["t"] >= 10.5]
        print(r["session"], r["seed"], r["rep"], "b-hat trace (changes only, t, bhat/1e6, d(rejAL)):")
        prev = None; out = []
        for i, x in enumerate(t):
            if prev is None or x["bhat"] != prev["bhat"]:
                out.append(f"{x['t']:.2f}:{x['bhat']/1e6:.2f}")
            prev = x
        print("   ", " ".join(out[-40:]))
