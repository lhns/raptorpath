"""Why F > O on the pinned Auto rows of plan 69b stage a (auto-store-identity.md).

usage (repo root): python3 -I docs/derivations/auto-store-identity/autoid.py [--rows]

Reads the committed archives only: 69b stage a (hint=auto; arms B = BASE dd0655d1, Z; G skipped as in the review),
and the Bulk controls 69b stage k and 69a g2 (same BASE binary). Per row, reread.py's PLAT window, plus per [DIAG]
tick the fields that split quinn's datagrams by what they carry:

  sp_x    [C8CONV-S] p<x>:sp=   cumulative FIRST source placements on leg x  (emit_source.rs, c8c_src_placed)
  on_x    [DIAG] fp/on p<x>:../on  cumulative targeted retransmits sent on leg x
  hand_x  [DIAG] dgq<x>[hand=]   datagrams handed to quinn on leg x (every kind)
  sout_x  [DIAG] p<x>: sout=     store seqs charged to leg x (percap_out; charged in lockstep with sent_store insert)
  cum     [DIAG] cum=src/cod/ack  cumulative source / CODED repair / acked

Witnesses (absolute, every tick of every row): sum_x sout_x == win numerator; sum_x sp_x == cum src;
sum_x on_x == retx. Window identity: sum_x d(hand_x) == d(src) + d(cod) + d(retx) (+ the handoffs not metered).
Coded datagrams on leg x per tick: c_x = d(hand_x) - d(sp_x) - d(on_x).

Corrected occupancy: F_s = F - F_c, F_c = sum_k sum_x c_x,k * E_x,k / T (coded datagrams hold no store slot).
Corrected originals rate per leg: d(sp_x)/T (the law's r_x - on_x). The delay law (law.py) is then re-run on the
corrected inputs; nothing is fitted.
Second correction: F_s weighted on quinn tx, and holes include local drops (dgq full: the send buffer is full at the
handoff and quinn drops a queued datagram), their source share taken from the leg's handoff mix.
"""
import os, re, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "c8-delay-law"))
import reread, law, waits  # noqa: E402

RAW = os.path.join(HERE, "..", "..", "l1-raw", "hoff69")
SETS = [("69b-a", "69b/a/diag-ld.tgz", "auto"), ("69b-k", "69b/k/diag-ld.tgz", "bulk"), ("69a-g2", "69a/g2/diag-ld.tgz", "bulk")]
SP = re.compile(r" p(\d):sp=(\d+) ")
SOUT = re.compile(r" p(\d):infl=\S+ sout=(\d+) ")
CUM3 = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
FPON = re.compile(r" fp/on((?: p\d:\d+/\d+)+)\]")
RETX = re.compile(r"\bretx=(\d+)")
FULL = re.compile(r"\bdgq(\d)\[hand=\d+ tx=\d+ full=(\d+) ")
SREL =re.compile(r" srel=(\d+)/\d+ gate=(\d+)")


def per_tick(cli):
    """Per [DIAG] tick (same filter as waits.ticks): sp, on, sout per leg, cum src/cod, retx, hint-free."""
    out, cur = [], None
    for ln in cli:
        if ln.startswith("[DIAG]"):
            if not (waits.T.search(ln) and waits.CUM.search(ln)):
                cur = None
                continue
            c = CUM3.search(ln)
            f = FPON.search(ln)
            cur = {"src": int(c[1]), "cod": int(c[2]), "retx": int(RETX.search(ln)[1]),
                   "on": {int(a): int(b) for a, _, b in re.findall(r"p(\d):(\d+)/(\d+)", f[1])} if f else {},
                   "sout": {int(a): int(b) for a, b in SOUT.findall(ln)}, "sp": None,
                   "srel": tuple(map(int, SREL.search(ln).groups())) if SREL.search(ln) else None,
                   "full": {int(a): int(b) for a, b in FULL.findall(ln)}}
            out.append(cur)
        elif ln.startswith("[C8CONV-S]") and cur is not None and cur["sp"] is None:
            cur["sp"] = {int(a): int(b) for a, b in SP.findall(ln + " ")}
    return out


KV = re.compile(r"(\w+)=([-\d.]+)")


def server(srv):
    """The receiver's final [RFA] and [SUCC] (hole fills by coded vs source; holes closed by the original vs repair)."""
    out = {}
    for tag in ("[RFA]", "[SUCC]"):
        hit = [x for x in srv if x.startswith(tag)]
        if hit:
            out.update({f"{tag[1:-1]}.{k}": float(v) for k, v in KV.findall(hit[-1]) if v not in ("-",)})
    return out


def analyse(v):
    o = reread.row(v)
    tk = waits.ticks(v["c"])
    px = per_tick(v["c"])
    assert len(px) == len(tk)
    # witnesses over every tick of the row
    w = {"sout": 0, "sp": 0, "on": 0, "n": 0}
    for k, x in enumerate(tk):
        y = px[k]
        w["n"] += 1
        # sout is released by SACK marks only (mod.rs 2266-2273); win= is retained - gate (mod.rs 2302-2308), and
        # gate >= |SACK marks| (srel): so sum sout = win + gate - srel
        if x["store"] is not None and y["srel"] and sum(y["sout"].values()) == x["store"] + y["srel"][1] - y["srel"][0]:
            w["sout"] += 1
        if y["sp"] is not None and sum(y["sp"].values()) == y["src"]:
            w["sp"] += 1
        if sum(y["on"].values()) == y["retx"]:
            w["on"] += 1
    # PLAT window, same tick set and same T as reread.window
    D = waits.inorder(tk)
    last = tk[-1]["sent"]
    src = [k for k, x in enumerate(tk) if D[k] is not None and x["sent"] < last and x["cap"] and x["infl"] is not None]
    tend = tk[src[-1]]["t"]
    idx = [k for k in src if 25.0 <= tk[k]["t"] <= tend - 2.0]
    a, b = idx[0], idx[-1]
    T = tk[b]["t"] - tk[a - 1]["t"]
    Fc = {0: 0.0, 1: 0.0}
    Fct = {0: 0.0, 1: 0.0}  # the same, the coded share applied to quinn's tx delta instead of the handoff delta
    Fs = {0: 0.0, 1: 0.0}   # first source placements only
    Fst = {0: 0.0, 1: 0.0}  # the same, the source share applied to quinn's tx delta

    n = {k: {0: 0, 1: 0} for k in ("c", "s", "on", "hand", "tx")}
    for k in idx:
        x, y, px1, px0 = tk[k], tk[k - 1], px[k], px[k - 1]
        if px1["sp"] is None or px0["sp"] is None:
            continue
        for i in (0, 1):
            L1, L0 = x["leg"].get(i, {}), y["leg"].get(i, {})
            if not ("tx" in L1 and "tx" in L0 and "E" in L1):
                continue
            dh = (L1["tx"] + L1.get("B", 0)) - (L0["tx"] + L0.get("B", 0))  # hand = tx + B
            ds = px1["sp"].get(i, 0) - px0["sp"].get(i, 0)
            don = px1["on"].get(i, 0) - px0["on"].get(i, 0)
            c = dh - ds - don
            Fc[i] += c * L1["E"] / 1e3
            Fct[i] += ((L1["tx"] - L0["tx"]) * c / dh if dh > 0 else 0.0) * L1["E"] / 1e3
            Fs[i] += ds * L1["E"] / 1e3
            Fst[i] += ((L1["tx"] - L0["tx"]) * ds / dh if dh > 0 else 0.0) * L1["E"] / 1e3
            for key, val in (("c", c), ("s", ds), ("on", don), ("hand", dh), ("tx", L1["tx"] - L0["tx"])):
                n[key][i] += val
    r = {"T": T, "w": w, "o": o}
    r["dsrc"] = px[b]["src"] - px[a - 1]["src"]
    r["dcod"] = px[b]["cod"] - px[a - 1]["cod"]
    r["dretx"] = px[b]["retx"] - px[a - 1]["retx"]
    r["n"] = n
    r["Fc"] = (Fc[0] + Fc[1]) / T
    r["Fc_x"] = {i: Fc[i] / T for i in (0, 1)}
    r["Fct"] = (Fct[0] + Fct[1]) / T
    r["Fsrc"] = (Fs[0] + Fs[1]) / T
    r["Fsrc_tx"] = (Fst[0] + Fst[1]) / T
    r["Fsrc1"] = Fs[1] / T
    r["dB"] = sum((tk[b]["leg"][i].get("B", 0) - tk[a - 1]["leg"][i].get("B", 0)) * tk[b]["leg"][i]["E"] / 1e3 for i in (0, 1)) / T
    r["DmE1"] = o["PLAT.D"] - o["PLAT.E1"]
    r["DmEmax"] = o["PLAT.D"] - o["PLAT.Emax"]
    r["srv"] = server(v.get("s", []))
    r["sout"] = {i: st.fmean(px[k]["sout"].get(i, 0) for k in idx) for i in (0, 1)}
    # corrected inputs for law.predict
    oc = dict(o)
    oc["PLAT.F"] = o["PLAT.F"] - r["Fc"]
    oc["PLAT.room"] = o["PLAT.O"] - oc["PLAT.F"]
    for i in (0, 1):
        oc[f"PLAT.r{i}"] = (n["s"][i] + n["on"][i]) / T  # law's originals = r_x - on_x = source placements
        oc[f"PLAT.F{i}"] = o[f"PLAT.F{i}"] - r["Fc_x"][i]
    r["oc"] = oc
    # Local drops: quinn's datagram send buffer is full at the handoff (`full`, io_owner.rs:1367-1370) and
    # send_datagram then drops the oldest queued datagram; hand - tx grows by the same count. An evicted
    # source never reaches the wire, so it is a hole that [TRUTH] wire loss does not count. Its share of the
    # evictions is taken as the leg's source share of handoffs.
    r["ev"], r["evh"], r["ev_src"] = {}, {}, {}
    for i in (0, 1):
        r["ev"][i] = (px[b]["full"].get(i, 0) - px[a - 1]["full"].get(i, 0)) / T
        L1, L0 = tk[b]["leg"].get(i, {}), tk[a - 1]["leg"].get(i, {})
        r["evh"][i] = (L1.get("B", 0) - L0.get("B", 0)) / T
        r["ev_src"][i] = r["ev"][i] * (n["s"][i] / n["hand"][i] if n["hand"][i] > 0 else 0.0)
    # second correction: F weighted on quinn tx (evicted datagrams make no round trip), coded removed;
    # holes = wire-lost originals + evicted originals
    o2 = dict(oc)
    o2["PLAT.F"] = o["PLAT.F"] - r["Fct"]
    o2["PLAT.room"] = o["PLAT.O"] - o2["PLAT.F"]
    for i in (0, 1):
        orig = n["s"][i] / T
        if orig > 0:
            o2[f"p{i}"] = ((orig - r["ev_src"][i]) * o[f"p{i}"] + r["ev_src"][i]) / orig
    r["o2"] = o2
    r["p_cor2"] = law.predict(o2, "PLAT")
    r["p_raw"] = law.predict(o, "PLAT")
    r["p_cor"] = law.predict(oc, "PLAT")
    return r


def fmt(v, d=3):
    return "-" if v is None else (f"{v:.{d}f}" if abs(v) < 100 else f"{v:.0f}")


def main():
    allr = {}
    for lab, arc, hint in SETS:
        rows = reread.load(os.path.join(RAW, arc), "diag-ld/")
        for (arm, seed, rep), v in sorted(rows.items()):
            if arm == "G" or "c" not in v:
                continue
            allr[(lab, arm, seed, rep)] = (hint, analyse(v))
    print("== witnesses (ticks passing / ticks): sum sout == win + gate - srel; sum sp == cum src; sum on == retx")
    bad = 0
    for k, (h, r) in allr.items():
        w = r["w"]
        ok = w["sout"] == w["n"] and w["sp"] == w["n"] and w["on"] == w["n"]
        bad += not ok
        if not ok or "--rows" in sys.argv:
            print(" ".join(map(str, k)), h, f"sout {w['sout']}/{w['n']} sp {w['sp']}/{w['n']} on {w['on']}/{w['n']}")
    print(f"rows failing a witness: {bad} of {len(allr)}")
    print("\n== PLAT, per row: datagram split (per s) and the store identity before / after removing coded datagrams")
    hdr = ["hint", "D", "O", "pin", "src/s", "cod/s", "c/s", "c0/s", "c1/s", "hand-(s+c+on)", "s1/s", "tx1/s",
           "E0", "E1", "F", "Fc", "Fc_tx", "dB", "Fc1", "F_s", "F_src", "F_src_tx", "O-F", "O-F_s", "O-F_src", "rh_raw", "rh_cor", "m_cor"]
    print(" ".join(f"{h:>8}" for h in ["set", "arm", "seed", "rep"] + hdr))
    for k, (h, r) in allr.items():
        o, n, T = r["o"], r["n"], r["T"]
        vals = [h, o["PLAT.D"], o["PLAT.O"], o["PLAT.pin"], r["dsrc"] / T, r["dcod"] / T,
                (n["c"][0] + n["c"][1]) / T, n["c"][0] / T, n["c"][1] / T,
                (n["hand"][0] + n["hand"][1] - r["dsrc"] - r["dcod"] - r["dretx"]) / T, n["s"][1] / T, n["tx"][1] / T,
                o["PLAT.E0"], o["PLAT.E1"], o["PLAT.F"], r["Fc"], r["Fct"], r["dB"], r["Fc_x"][1], r["oc"]["PLAT.F"], r["Fsrc"], r["Fsrc_tx"],
                o["PLAT.room"], r["oc"]["PLAT.room"], o["PLAT.O"] - r["Fsrc"], r["p_raw"]["rh"], r["p_cor"]["rh"], r["p_cor"]["m"]]
        print(" ".join(f"{x:>8}" for x in list(map(str, k)) + [v if isinstance(v, str) else fmt(v) for v in vals]))
    for h0 in ("auto", "bulk"):
        rs = [r for hh, r in allr.values() if hh == h0]
        print(f"absolute check, {h0}: F <= O on {sum(r['o']['PLAT.F'] <= r['o']['PLAT.O'] for r in rs)}/{len(rs)};"
              f" F_s <= O on {sum(r['oc']['PLAT.F'] <= r['o']['PLAT.O'] for r in rs)}/{len(rs)};"
              f" F_src <= O on {sum(r['Fsrc'] <= r['o']['PLAT.O'] for r in rs)}/{len(rs)}"
              f" (tx-weighted {sum(r['Fsrc_tx'] <= r['o']['PLAT.O'] for r in rs)}/{len(rs)}); min O - F_src {min(r['o']['PLAT.O'] - max(r['Fsrc'], r['Fsrc_tx']) for r in rs):.0f}")
    print("\n== what closes the holes (receiver's final [RFA] / [SUCC]), and the frontier against the slow leg's loop (PLAT)")
    hdr = ["hint", "fill_cod", "fill_src", "rtx_n", "orig_frac", "succ_rep", "retx/s", "rh_cor", "D", "E1", "Emax", "D-E1", "D-Emax",
           "Lbar(A)", "Lbar-D"]
    print(" ".join(f"{h:>9}" for h in ["set", "arm", "seed", "rep"] + hdr))
    for k, (h, r) in allr.items():
        sv, o, p = r["srv"], r["o"], r["p_cor"]
        vals = [h, sv.get("RFA.fill_coded"), sv.get("RFA.fill_src"), sv.get("SUCC.rtx_n"), sv.get("SUCC.orig_frac"), sv.get("SUCC.rep_n"),
                o["PLAT.retx"], p["rh"], o["PLAT.D"], o["PLAT.E1"], o["PLAT.Emax"], r["DmE1"], r["DmEmax"], p["Lacc"], p["Lacc"] - o["PLAT.D"]]
        print(" ".join(f"{x:>9}" for x in list(map(str, k)) + [v if isinstance(v, str) else fmt(v) for v in vals]))
    print("\n== local drops (quinn send-buffer evictions) over PLAT, per s; second correction (tx-weighted F_s, holes incl. evicted sources)")
    hdr = ["hint", "ev0", "d(h-t)0", "ev1", "evsrc0", "rh_cor", "rh_cor2", "retx/s", "m_cor2", "O-F_s2", "Lbar2", "Lbar2-D", "dfrac", "plat"]
    print(" ".join(f"{h:>8}" for h in ["set", "arm", "seed", "rep"] + hdr))
    for k, (h, r) in allr.items():
        o, p2 = r["o"], r["p_cor2"]
        vals = [h, r["ev"][0], r["evh"][0], r["ev"][1], r["ev_src"][0], r["p_cor"]["rh"], p2["rh"], o["PLAT.retx"], p2["m"],
                r["o2"]["PLAT.room"], p2["Lacc"], p2["Lacc"] - o["PLAT.D"], o["PLAT.dfrac"], str(abs(o["PLAT.dfrac"]) <= 0.15)]
        print(" ".join(f"{x:>8}" for x in list(map(str, k)) + [v if isinstance(v, str) else fmt(v) for v in vals]))
    print("\n== delay law on the corrected inputs (PLAT; residual = measured - law, s)")
    hdr = ["D", "Dlaw_raw", "Dlaw_cor", "res_cor", "res/D", "V", "floor", "Dfire", "res_fire", "Dfire0", "res_fire0", "fire_age", "Er", "Eo", "Dlaw2", "res2", "floor2", "res_fire2", "res_f0_2"]
    print(" ".join(f"{h:>8}" for h in ["set", "arm", "seed", "rep"] + hdr))
    arms = {}
    for k, (h, r) in allr.items():
        p, q, p2 = r["p_cor"], r["p_raw"], r["p_cor2"]
        vals = [p["D"], q["Dlaw"], p["Dlaw"], p["D"] - p["Dlaw"], (p["D"] - p["Dlaw"]) / p["D"], p["V"], str(p["floor"]), p["Dfire"],
                p["D"] - p["Dfire"] if p["Dfire"] is not None else None, p["Dfire0"],
                p["D"] - p["Dfire0"] if p["Dfire0"] is not None else None, p["fa_m"], p["Er"], p["Eo"],
                p2["Dlaw"], p2["D"] - p2["Dlaw"], str(p2["floor"]), p2["D"] - p2["Dfire"] if p2["Dfire"] is not None else None,
                p2["D"] - p2["Dfire0"] if p2["Dfire0"] is not None else None]
        arms.setdefault((k[0], k[1]), []).append(vals)
        print(" ".join(f"{x:>8}" for x in list(map(str, k)) + [v if isinstance(v, str) else fmt(v) for v in vals]))
    print("\n== arm medians")
    for (lab, arm), lst in arms.items():
        med = lambda j: st.median(v[j] for v in lst if v[j] is not None)
        print(f"{lab:>8} {arm:>4} n={len(lst):2d} D={med(0):.3f} law_raw={med(1):.3f} law_cor={med(2):.3f} res_room={med(3):+.3f}"
              f" ({med(4):+.0%}) floor={sum(1 for v in lst if v[6] == 'True')} res_fire={med(8):+.3f} res_fire0={med(10):+.3f}"
              f" | 2nd: law={med(14):.3f} res_room={med(15):+.3f} floor={sum(1 for v in lst if v[16] == 'True')} res_fire={med(17):+.3f} res_fire0={med(18):+.3f}")


if __name__ == "__main__":
    main()
