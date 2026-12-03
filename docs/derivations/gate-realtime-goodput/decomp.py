#!/usr/bin/env python3
"""gate-realtime-goodput: exact per-row goodput decomposition on stored Realtime c2 rows (post hoc).

    python -I decomp.py <stage-dir> <label> > <out>

<stage-dir> holds ld.log and diag-ld.tgz (read in memory, nothing extracted): 69b/rt (B, G, Z) or 69c1/d
(Boff, Zoff, Bon, Zon). Per row, from the ledger row (seconds, src, cod) and the driver's QDISC/[TRUTH] lines:

    goodput / C = busy * fill * useful * pack * keep                                   (exact identity)
      busy   = Sent_bytes * 8 / (C * T)            link busy over the row (netem egress, client -> server)
      fill   = S / (512 * src)                     payload bytes per source symbol (S = 1e8 B)
      useful = src / (src + cod)                   source share of the symbols sent (1 - coded share)
      pack   = 512 * (src + cod) / (egress_dg * b)  symbol bytes per wire byte, b = Sent_bytes / netem_pkts
      keep   = egress_dg / netem_pkts               datagrams lost in netem take no link time (>= 1)

On rows without the ledger's src/cod (diagnostics off), fill * useful * pack is printed as one term, wire.

so log(G/B) of goodput is the sum of the terms' log ratios (geometric means over rows; medians printed too).
Per-tick readings from the client log (t >= 2 s): [HOFF] hand_bind, beta, B (quinn queue hand - tx, the gate's
own read), [DIAG] wrtt, rtt, win (sender window), sidle (sender idle total); [SPAN] rr (the rate law's r).
Time split: t_last = first [DIAG] tick at which cum src reached its final value (the last new source left);
tail = T - t_last.
"""
import json
import math
import os
import re
import statistics
import sys
import tarfile

ANSI = re.compile(r"\x1b\[[0-9;]*m")
QD = re.compile(r"QDISC cli0:.*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt")
TR = re.compile(r"\[TRUTH\] leg=0 .*?egress_dgrams=(\d+) .*?netem_sent_dgrams=(\d+) .*?lost=(\d+)")
TT = re.compile(r"^\[(DIAG|HOFF|SPAN|QCC)\] t=([0-9.]+)s")
HB = re.compile(r"\bB=(\d+)/(\d+)/(\d+) .*?beta=([0-9.]+) hand_bind=([0-9.]+)")
HB_TF = re.compile(r"tau_floor_bind=([0-9.]+)")
HSB = re.compile(r"spare_bind=([0-9.]+)")
DW = re.compile(r"rtt=(\d+)/wrtt=(\d+)")
DWIN = re.compile(r"\bwin=(\d+)/(\d+)")
DCUM = re.compile(r"\bcum=(\d+)/(\d+)/(\d+)")
DSI = re.compile(r"sidle=(\d+)ms/(\d+)/mx(\d+)ms")
DGOOD = re.compile(r"good=([0-9.]+)Mbit")
DSRC = re.compile(r"\bsrc=(\d+)sym/s cod=(\d+)sym/s")
DGQ = re.compile(r"dgq0\[hand=(\d+) tx=(\d+)")
DCW = re.compile(r"\bcwnd=(\d+) infl=(\d+)")
SRR = re.compile(r"\brr=([0-9.]+)")
QBW = re.compile(r"qbw=(\d+)")


def med(v):
    return statistics.median(v) if v else float("nan")


def gmean(v):
    return math.exp(sum(math.log(x) for x in v) / len(v))


def ledger(path):
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            for tag in ("P69ROW ", "P38ROW "):
                if ln.startswith(tag):
                    r = json.loads(ln[len(tag):])
                    out[(r["arm"], str(r["seed"]), int(r["rep"]))] = r
    return out


def read_row(cli, drv, r):
    m = QD.search(drv)
    t = TR.search(drv)
    C = int(m.group(1)) * 1e6
    sent_b, pkts = int(m.group(2)), int(m.group(3))
    eg, ns, lost = int(t.group(1)), int(t.group(2)), int(t.group(3))
    T = float(r["seconds"])
    S = float(r["bytes"])
    b = sent_b / pkts
    row = {
        "T": T, "goodput": S * 8 / T / 1e6, "egress": eg, "lost": lost, "sent_mb": sent_b / 1e6, "b_dg": b,
        "busy": sent_b * 8 / (C * T), "wire": S / (eg * b), "keep": eg / pkts, "ratio": S * 8 / T / C,
        "inorder": r.get("inorder_mean"),
    }
    if r.get("src") is not None:
        src, cod = int(r["src"]), int(r["cod"])
        row.update({"src": src, "cod": cod, "sym_per_dg": (src + cod) / eg, "fill": S / (512 * src),
                    "useful": src / (src + cod), "pack": 512 * (src + cod) / (eg * b)})
    else:
        row.update({k: float("nan") for k in ("src", "cod", "sym_per_dg", "fill", "useful", "pack")})
    hb, beta, Bq, Bmax, tfb, spb, wr, rt, win, rr, qbw, Bdg = [], [], [], [], [], [], [], [], [], [], [], []
    cum_hist, sidle, good, cw = [], None, [], []
    for ln in cli.splitlines():
        ln = ANSI.sub("", ln)
        mt = TT.match(ln)
        if not mt:
            continue
        kind, ts = mt.group(1), float(mt.group(2))
        if kind == "DIAG":
            c = DCUM.search(ln)
            if c:
                cum_hist.append((ts, int(c.group(1))))
            s = DSI.search(ln)
            if s:
                sidle = (int(s.group(1)), int(s.group(2)), int(s.group(3)))
        if ts < 2.0:
            continue
        if kind == "HOFF":
            h = HB.search(ln)
            if h:
                Bq.append(int(h.group(2)))
                Bmax.append(int(h.group(3)))
                beta.append(float(h.group(4)))
                hb.append(float(h.group(5)))
            x = HB_TF.search(ln)
            if x:
                tfb.append(float(x.group(1)))
            x = HSB.search(ln)
            if x:
                spb.append(float(x.group(1)))
        elif kind == "DIAG":
            x = DW.search(ln)
            if x:
                rt.append(int(x.group(1)))
                wr.append(int(x.group(2)))
            x = DWIN.search(ln)
            if x:
                win.append(int(x.group(1)))
            x = DGOOD.search(ln)
            if x:
                good.append(float(x.group(1)))
            x = DGQ.search(ln)
            if x:
                Bdg.append(int(x.group(1)) - int(x.group(2)))
            x = DCW.search(ln)
            if x:
                cw.append(int(x.group(1)))
        elif kind == "SPAN":
            x = SRR.search(ln)
            if x:
                rr.append(float(x.group(1)))
        elif kind == "QCC":
            x = QBW.search(ln)
            if x:
                qbw.append(int(x.group(1)) * 8 / C)
    fin = cum_hist[-1][1] if cum_hist else None
    t_last = next((ts for ts, c in cum_hist if c == fin), None)
    row.update({
        "hand_bind": med(hb), "hand_bind_max": max(hb) if hb else float("nan"), "beta": med(beta),
        "B_gate": med(Bq), "B_over_beta": med([q / b_ for q, b_ in zip(Bq, beta) if b_ > 0]),
        "tau_floor_bind": med(tfb), "spare_bind": med(spb), "Bq_dgq": med(Bdg),
        "wrtt": med(wr), "rtt": med(rt), "win": med(win), "cwnd": med(cw), "rr": med(rr), "qbw_C": med(qbw),
        "good_tick": med(good), "t_last": t_last, "tail": (T - t_last) if t_last is not None else float("nan"),
        "sidle_ms": sidle[0] if sidle else float("nan"), "sidle_n": sidle[1] if sidle else float("nan"),
    })
    return row


TERMS = ["busy", "wire", "fill", "useful", "pack", "keep"]
SHOW = ["goodput", "ratio", "busy", "wire", "fill", "useful", "pack", "keep", "sym_per_dg", "b_dg", "src", "cod",
        "egress", "lost", "T", "t_last", "tail", "sidle_ms", "inorder", "wrtt", "rtt", "Bq_dgq", "win", "cwnd", "rr",
        "qbw_C", "hand_bind", "hand_bind_max", "beta", "B_gate", "B_over_beta", "tau_floor_bind", "spare_bind"]


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    d, label = sys.argv[1], sys.argv[2]
    led = ledger(os.path.join(d, "ld.log"))
    rows = {}
    with tarfile.open(os.path.join(d, "diag-ld.tgz")) as tf:
        mem = {os.path.basename(m.name): m for m in tf.getmembers()}
        for name, m in sorted(mem.items()):
            if not name.endswith("-c.log"):
                continue
            arm = name.split("@def-")[1].split("-s")[0]
            sd, rp = re.search(r"-s(\d+)-r(\d+)-", name).groups()
            r = led.get((arm, sd, int(rp)))
            drv = mem.get(name.replace("-c.log", "-drv.out"))
            if r is None or drv is None:
                print("MISSING", name)
                continue
            row = read_row(tf.extractfile(m).read().decode("utf-8", "replace"),
                           tf.extractfile(drv).read().decode("utf-8", "replace"), r)
            # identity check: the product of the terms equals goodput / C
            prod = row["busy"] * row["wire"] * row["keep"]
            assert abs(prod / row["ratio"] - 1) < 1e-9, (name, prod, row["ratio"])
            if not math.isnan(row["src"]):
                assert abs(row["fill"] * row["useful"] * row["pack"] / row["wire"] - 1) < 1e-9, name
            rows.setdefault(arm, []).append((sd, int(rp), row))
    print(f"DECOMP {label}: goodput/C = busy * wire * keep, wire = fill * useful * pack (identities checked on every row)")
    arms = sorted(rows)
    for a in arms:
        print(f"\nARM {a} n={len(rows[a])}")
        print("  " + " ".join(f"{k:>9}" for k in ["seed", "rep"] + SHOW[:12]))
        for sd, rp, row in sorted(rows[a]):
            print("  " + " ".join(f"{x:>9}" for x in [sd, rp]) + " " +
                  " ".join(f"{row[k]:>9.4f}" if isinstance(row[k], float) else f"{row[k]:>9}" for k in SHOW[:12]))
        print("  medians:")
        for k in SHOW:
            v = [row[k] for _, _, row in rows[a] if row[k] is not None and not (isinstance(row[k], float) and math.isnan(row[k]))]
            if v:
                print(f"    {k:<15} med {med(v):>12.4f}  [{min(v):.4f} .. {max(v):.4f}]")
    ref = "B" if "B" in rows else arms[0]
    print(f"\nLOG-RATIO DECOMPOSITION against {ref} (geometric means over rows; share of the goodput log ratio)")
    for a in arms:
        if a == ref:
            continue
        lg = math.log(gmean([row["ratio"] for _, _, row in rows[a]]) / gmean([row["ratio"] for _, _, row in rows[ref]]))
        print(f"  {a}/{ref}: goodput ratio (geo) {math.exp(lg):.4f}  (median ratio {med([r['goodput'] for _, _, r in rows[a]]) / med([r['goodput'] for _, _, r in rows[ref]]):.4f})")
        for k in TERMS:
            if any(math.isnan(row[k]) for _, _, row in rows[a] + rows[ref]):
                continue
            lk = math.log(gmean([row[k] for _, _, row in rows[a]]) / gmean([row[k] for _, _, row in rows[ref]]))
            share = lk / lg if lg else float("nan")
            print(f"    {k:<7} ratio {math.exp(lk):.4f}  log {lk:+.5f}  share {share:+.2f}")


if __name__ == "__main__":
    main()
