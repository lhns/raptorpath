"""Post-hoc check (store-inputs-bbrrs.md §6.3, §6.4): does b-hat fall on app-limited rows, and how many samples are
rejected as app-limited per tick? python -I -X utf8 alcheck.py <docs/l1-raw>"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I drops the script dir; rows.py is ours
from rows import load_rows  # noqa: E402

rows = load_rows(sys.argv[1])
print("path-row | LATE ticks | b-hat falls / rises / equal | ticks with rejected-AL rise | rejected per s | b med/first-LATE")
for r in rows:
    sel = (r["session"] in ("69b/p", "69b/l") or (r["session"] == "69c2/c" and r["cell"] == "c1s")
           or (r["session"] == "69b/k" and r["cell"] == "c2"))
    if not sel:
        continue
    for k, t in sorted(r["paths"].items()):
        last = t[-1]["t"]
        idx = [i for i, x in enumerate(t) if 10.5 <= x["t"] <= last - 2.0 and i > 0]
        if not idx:
            continue
        fall = sum(1 for i in idx if t[i]["bhat"] < t[i - 1]["bhat"])
        rise = sum(1 for i in idx if t[i]["bhat"] > t[i - 1]["bhat"])
        rej = sum(1 for i in idx if t[i]["al"][2] > t[i - 1]["al"][2])
        span = t[idx[-1]]["t"] - t[idx[0] - 1]["t"]
        rps = (t[idx[-1]]["al"][2] - t[idx[0] - 1]["al"][2]) / span if span else float("nan")
        b0 = t[idx[0]]["bhat"]
        print(f"{r['session']} {r['cellname']} {r['arm']} s{r['seed']} r{r['rep']} p{k} src={r['drv']['offered']} | {len(idx)} | "
              f"{fall} / {rise} / {len(idx) - fall - rise} | {rej} | {rps:.1f} | first LATE b {b0}, last {t[idx[-1]]['bhat']}")
