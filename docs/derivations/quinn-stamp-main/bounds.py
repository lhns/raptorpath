# quinn-stamp-main B: classify the mark dips of marks.py's output and bound m̂. usage: python -I bounds.py marks.json
# Strata: "69c2 B" = plan 69c2 stage c, arm B (main 3906ac6f, 5 GB rows, designed long: the rate);
#         "other"  = every other stock-BBR c1 row longer than 10.4 s (400 MB rows that ran long, i.e. slow: existence only).
# Dip identification adds the init_cwnd signature: D == 240 000 B exactly (validated by its on-mark/off-mark tick split below).
import json, sys
sys.stdout.reconfigure(encoding="utf-8")
from collections import Counter, defaultdict
INIT, R2 = 240000, 2e-3
R = json.load(open(sys.argv[1]))
# In ProbeRtt window() is W_R whatever the recovery state, so a window that holds an init_cwnd tick was in ProbeRtt at
# init_cwnd; a lower tick in the same window lies outside ProbeRtt (recovery). Such windows are read as init_cwnd.
MASKED = Counter()
for r in R:
    for l in r["legs"].values():
        for key in ("marks", "null"):
            for m in l[key]:
                if "D" not in m: continue
                hit = [t for t in l["init_t"] if m["a"] - 0.35 <= t <= m["a"] + 0.95]
                if hit and m["D"] != INIT:
                    MASKED[key] += 1; m["D"], m["t"] = INIT, hit[0]
def floor4(D): return D % 4 == 0 and 1200 <= D // 4 <= 1500
def case(D): return "init" if D == INIT else "floor" if floor4(D) else "product"
def stratum(r): return ("69c2 B" if "69c2" in r["src"] and "-B-" in r["name"] else "other") + " " + r["cell"]
def caught(m, prev): return m.get("caught") or (m.get("D") == INIT) or (prev is not None and m.get("D") == prev)
S = defaultdict(lambda: dict(rows=set(), legs=0, marks=0, caught=0, nullc=0, nullm=0, cases=Counter(), kap=[], legcase=Counter(),
                             init_on=0, init_off=0, fl_on=0, fl_off=0))
detail = []
for r in R:
    s = S[stratum(r)]
    for i, l in r["legs"].items():
        s["rows"].add(r["src"] + r["name"]); s["legs"] += 1
        prev = None; worst = None
        for m in l["marks"]:
            s["marks"] += 1
            if "D" not in m: continue
            if not caught(m, prev): continue
            prev = m["D"]; s["caught"] += 1
            c = case(m["D"]); s["cases"][c] += 1
            P = m["D"] / 0.75
            k = P / (l["C"] * R2)            # b̂ / C above which m̂ < 2 ms (floor: an upper bound on kappa*)
            kd = P / (l["rate"] * R2) if l.get("rate") else None
            if c != "init": s["kap"].append((k, kd, c, sum(1 for mm in l["marks"] if mm.get("D") == m["D"]) >= 2))
            worst = c if c == "init" or worst is None else ("floor" if c == "floor" and worst != "init" else worst)
            detail.append((stratum(r), r["name"][:34], i, m["t"], m["D"], c, round(k, 4), round(kd, 4) if kd else None))
        if worst: s["legcase"][worst] += 1
        win = [m["a"] for m in l["marks"]]
        def onmark(t): return any(a - 0.35 <= t <= a + 0.95 for a in win)
        lt = [t for t in l["init_t"] if t >= 9.6]; ft = [t for t in l["floor_t"] if t >= 9.6]
        s["init_on"] += sum(map(onmark, lt)); s["init_off"] += len(lt) - sum(map(onmark, lt))
        s["fl_on"] += sum(map(onmark, ft)); s["fl_off"] += len(ft) - sum(map(onmark, ft))
        prevn = None
        for m in l["null"]:
            if "D" not in m: continue
            s["nullm"] += 1
            if caught(m, prevn): s["nullc"] += 1; prevn = m["D"]
print("=== per stratum (marks = 10 s marks with a full window; caught = dip identified)")
print(f"windows whose lowest tick was below an init_cwnd tick in the same window, read as init_cwnd: {dict(MASKED)}")
for k in sorted(S):
    s = S[k]; kap = sorted(x[0] for x in s["kap"])
    print(f"\n{k}: rows {len(s['rows'])}, path-rows {s['legs']}, marks {s['marks']}, caught {s['caught']}; "
          f"null (a_k + 5 s) caught {s['nullc']} of {s['nullm']}")
    print(f"  ticks at t >= 9.6 s equal to init_cwnd 240000 B: {s['init_on']} in a mark window, {s['init_off']} outside; "
          f"equal to 4*MTU: {s['fl_on']} in, {s['fl_off']} outside (windows cover ~13 % of the time)")
    print(f"  caught dips by case: {dict(s['cases'])}")
    print(f"  path-rows by their lowest case (init < floor < product): {dict(s['legcase'])}")
    if kap:
        n = len(kap)
        print(f"  kappa* = (D/0.75)/(C*2ms) over floor+product dips (n={n}): min {kap[0]:.4f} median {kap[n//2]:.3f} max {kap[-1]:.3f}")
        for th in (0.05, 0.25, 0.5, 1.0, 2.1):
            print(f"    dips with kappa* < {th}: {sum(x < th for x in kap)} of {n}")
        fpk = [x[0] for x in s["kap"] if x[3]]
        print(f"  fingerprinted (D repeats at >= 2 marks of the path-row; the firm count): kappa* < 1 on {sum(v < 1 for v in fpk)} of {len(fpk)}, < 0.05 on {sum(v < 0.05 for v in fpk)}")
        kd = sorted(x[1] for x in s["kap"] if x[1])
        if kd: print(f"  same in units of the leg's delivered wire rate: min {kd[0]:.4f} median {kd[len(kd)//2]:.3f} max {kd[-1]:.3f}")
print("\n=== every caught dip: stratum, row, leg, t, D, case, kappa* (link), kappa* (delivered)")
for d in detail: print("  ", d)

# b̂-free bound (the ratchet): b̂ is raise-only (quinn-bhat §1, Q:bbr/bw_estimation.rs:65-66), so between caught dips
# i < j of one path-row  m̂_j = P_j / b̂_j <= P_j / b̂_i = m̂_i * P_j / P_i.  P_i must be exact (case product);
# P_j may be an upper bound (floor: (D+1)/0.75; init: 1.333 B).  With m̂_i <= M_UP = 2.24 ms (the highest bbr_rs
# lifetime minimum at c1, quinn-rttmin §3; quinn's minimum is at or below it on 108 of 108 path-rows),
# m̂_j <= M_UP * P_j / P_i, and m̂_j < 2 ms whenever P_j / P_i < 2 / 2.24.
M_UP = 2.24e-3
def pairs(dips):
    best = None
    for a in range(len(dips)):
        if case(dips[a]["D"]) != "product": continue
        Pi = dips[a]["D"] / 0.75
        for b in range(a + 1, len(dips)):
            Dj = dips[b]["D"]; ratio = (1.333 if Dj == INIT else (Dj + 1) / 0.75) / Pi
            if best is None or ratio < best[0]: best = (ratio, dips[a]["t"], dips[a]["D"], dips[b]["t"], Dj)
    return best
print("\n=== b̂-free ratchet bound: per path-row, the largest fall of P = b̂·m̂ from a product dip to any later caught dip")
T = defaultdict(lambda: Counter())
for r in R:
    st = stratum(r)
    for i, l in r["legs"].items():
        prev = None; dips = []
        for m in l["marks"]:
            if "D" not in m or not caught(m, prev): continue
            prev = m["D"]; dips.append(m)
        best = pairs(dips)
        prevn = None; nd = []
        for m in l["null"]:
            if "D" in m and caught(m, prevn): prevn = m["D"]; nd.append(m)
        nb = pairs(nd)
        T[st]["null: path-rows with a pair"] += nb is not None
        T[st]["null: pair falls below 0.893"] += nb is not None and nb[0] < 2 / 2.24
        T[st]["null: falls to init"] += nb is not None and nb[4] == INIT
        T[st]["path-rows"] += 1
        if best is None: T[st]["no product dip followed by a caught dip"] += 1; continue
        T[st]["with a pair"] += 1
        mj = M_UP * best[0]
        if best[4] == INIT: T[st]["m̂_j = 0 us (init after a product dip)"] += 1
        elif mj < 2e-3: T[st]["m̂_j < 2 ms (P fell by > 2/2.24)"] += 1
        else: T[st]["not shown (P_j/P_i >= 0.893)"] += 1
        if mj < 1e-3: T[st]["  of which m̂_j < 1 ms"] += 1
        if st.startswith("69c2"): print(f"   {st} {r['name'][:34]} leg {i}: P fell x{best[0]:.4g} ({best[2]} B at {best[1]} s -> {best[4]} B at {best[3]} s); m̂ <= {mj*1e6:.3g} us")
for st in sorted(T): print(f"  {st}: {dict(T[st])}")

# Strict variant: a wrong identification can fake a fall (a recovery tick taken for W_R overstates P_i or understates
# P_j). So both ends must carry the ProbeRtt fingerprint: D == init_cwnd (grid-locked, above), or the exact value D
# recurring at two or more mark windows of the same path-row (a ratchet x a lifetime minimum repeats one value;
# a recovery window does not repeat to the byte).
print("\n=== strict ratchet bound (both dips fingerprinted: init_cwnd, or the exact D at >= 2 marks of the path-row)")
T2 = defaultdict(lambda: Counter()); ex = []
for r in R:
    st = stratum(r)
    for i, l in r["legs"].items():
        Ds = Counter(m["D"] for m in l["marks"] if "D" in m)
        fp = [m for m in l["marks"] if "D" in m and (m["D"] == INIT or Ds[m["D"]] >= 2)]
        # keep one entry per distinct value, first occurrence for the earlier end
        best = None
        for a in range(len(fp)):
            if case(fp[a]["D"]) != "product": continue
            Pi = fp[a]["D"] / 0.75
            for b in range(a + 1, len(fp)):
                Dj = fp[b]["D"]; ratio = (1.333 if Dj == INIT else (Dj + 1) / 0.75) / Pi
                if best is None or ratio < best[0]: best = (ratio, fp[a]["t"], fp[a]["D"], fp[b]["t"], Dj)
        T2[st]["path-rows"] += 1
        if best is None: T2[st]["no fingerprinted pair"] += 1; continue
        mj = M_UP * best[0]
        if best[4] == INIT: T2[st]["m̂ = 0 us"] += 1
        elif mj < 1e-3: T2[st]["m̂ < 1 ms"] += 1
        elif mj < 2e-3: T2[st]["1 <= m̂ < 2 ms"] += 1
        else: T2[st]["not shown"] += 1
        if st.startswith("69c2"): ex.append(f"   {st} {r['name'][:34]} leg {i}: P x{best[0]:.4g} ({best[2]} B at {best[1]} s -> {best[4]} B at {best[3]} s); m̂ <= {mj*1e6:.3g} us")
for e in ex: print(e)
for st in sorted(T2): print(f"  {st}: {dict(T2[st])}")

# Latch check: m̂ is a lifetime minimum and b̂ is raise-only, so once floor(0.75·b̂·m̂) = 0 it stays 0 if that is
# m̂ = 0, and every later ProbeRtt window is init_cwnd. Per path-row, the mark windows after the first on-mark
# init_cwnd tick: how many hold an init_cwnd tick (from the full tick list, so a lower recovery tick cannot mask it).
print("\n=== latch check: mark windows after a path-row's first on-mark init_cwnd tick that hold / lack an init_cwnd tick")
LC = defaultdict(lambda: Counter()); lack = []
for r in R:
    st = stratum(r)
    for i, l in r["legs"].items():
        win = [m["a"] for m in l["marks"]]
        on = [t for t in l["init_t"] if any(a - 0.35 <= t <= a + 0.95 for a in win)]
        if not on: continue
        LC[st]["path-rows latched"] += 1
        first = min(on)
        for m in l["marks"]:
            a = m["a"]
            if a - 0.35 <= first: continue
            has = any(a - 0.35 <= t <= a + 0.95 for t in l["init_t"])
            LC[st]["hold" if has else "lack"] += 1
            if not has: lack.append((st, r["name"][:34], i, a, m.get("t"), m.get("D")))
for st in sorted(LC): print(f"  {st}: {dict(LC[st])}")
print("  windows lacking it (stratum, row, leg, window start, lowest tick t, D):")
for x in lack: print("   ", x)
