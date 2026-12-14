#!/usr/bin/env python3
"""Absolute loss-feed clause, T-loss (docs/derivations/guard-offbulk.md section 5; gate 2, node meas-gate-truth-ratios): per row and leg, the fed loss (`[DIAG] p<i> plc=`) over the harness's
per-datagram wire loss (`[TRUTH] leg=<i> loss=`), against the band [0.90, 1.10], on both arms.

    truth_check.py <ledger-or-fixture> [<ledger> ...] [--owed truth_owed.txt]   per arm, cell and leg: the readings, the mode and the class

The truth is the engine's own DATAGRAM loss, not the harness's packet loss: [TRUTH] divides by every UDP packet on the leg, and at low rate 42-43 % of them are QUIC ACK-only packets (no engine datagram), which
dilutes the truth and over-reads fed/truth (stage L, 12 of 12 rows 1.10-1.48). Per single-path row, data loss = (client datagrams sent: [IOWN] phase=run tx_dg + ctrl_dg) minus (server datagrams received: rx_dg),
over the sent (reference reader: docs/l1-raw/hoff69/post/ltruth.py, branch lossfeed-design; `iown_fields`). A row that carries it (tdata_sent_p<i>, tdata_lost_p<i>) is read on it; the old total-packet ratio stays
beside it as `ratio_all` (printed, never decides). A row without it (a multi-path leg, a log without [IOWN]) falls back to the total-packet ratio, marked mode `all`.
Reading rule (5.1): a leg whose row lost >= FLOOR (1 000) datagrams is read per row; the legs of an arm's rows that lost fewer are pooled (sum of fed loss x egress over sum of lost: truth loss is
lost / egress, so the ratio of the rates is the ratio of the counts) and read once if the pool lost >= FLOOR, else `UNREAD-LOWCOUNT`.
Classes (5.2): CAND out of band where every BASE row is in band -> ABS-FAIL; both out of band -> held under the owed list's node (or a proposed one); BASE out, CAND in -> held; a cell with an
UNREAD-LOWCOUNT arm is held as well (5.3). `fixes` (the change fixes that input, 5.2's exception): the ratio is scored on CAND alone.

tools/l1/truth_owed.txt: one exemption per line, `OWED <stage>/<cell> | node=<id> date=<YYYY-MM-DD> | <reading>`. The list shrinks and never grows (test_truth_check.py pins its maximum).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rows as rw  # noqa: E402

FLOOR = 1000
BAND = (0.90, 1.10)
OWED_LINE = re.compile(r"^OWED (?P<cls>[A-Z]\w*/\S+) \| node=(?P<node>[a-z0-9][a-z0-9-]*) date=(?P<date>\d{4}-\d\d-\d\d) \| (?P<text>.+)$")


def load_owed(path):
    """{class "<stage>/<cell>": {"node", "date", "text"}}; a malformed or duplicate line is an error (the list is data the guard reads)."""
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for n, ln in enumerate(f, 1):
            ln = ln.rstrip("\r\n")
            if not ln.strip() or ln.startswith("#"):
                continue
            m = OWED_LINE.match(ln)
            if not m:
                raise ValueError(f"{path}:{n}: not an OWED line (OWED <stage>/<cell> | node=<id> date=<YYYY-MM-DD> | <reading>): {ln!r}")
            if m["cls"] in out:
                raise ValueError(f"{path}:{n}: duplicate class {m['cls']}")
            out[m["cls"]] = {"node": m["node"], "date": m["date"], "text": m["text"]}
    return out


IOWN_C = re.compile(r"\[IOWN\] phase=run side=client path=(\d+) .*?tx_dg=(\d+) ctrl_batches=\d+ ctrl_dg=(\d+)")
IOWN_S = re.compile(r"\[IOWN\] phase=run side=server path=(\d+) .*?rx_batches=\d+ rx_dg=(\d+)")


DGQ_FULL = re.compile(r"dgq0\[hand=(\d+) tx=\d+ full=(\d+)")
DGEV0 = re.compile(r"(?:^|\s)dgev0=(\d+)")


EV_WINDOW = 5      # [DIAG] ticks (0.25 s each) the eviction reading looks back over


def _evictions(cli):
    """(evicted, full) of the data-sender: `evicted` estimates the datagrams the quinn buffer evicted after the engine handed them over, `full` is the last `full=` of dgq0[ (None when no line prints dgq0[).
    dgev0= is `hand - frame_tx`, a LEVEL: cumulative evictions PLUS the datagrams still queued (and the snapshot lag), 80-200 on a clean row and 1 000-2 000 as the row winds down (the queue is still
    draining at the last ticks, and the last tick can read 0 or a spike). Evictions only grow, the queue part comes and goes, so the minimum over the last EV_WINDOW ticks is the reading that does not
    count a transient backlog as an eviction (a backlog is still sent, tx_dg counts it). It under-reads by the eviction growth inside the window (read as wire loss, never hidden). No cumulative
    eviction counter is logged; the last tick's level is NOT used (it was: one spike read T-loss 1.17 on a clean row)."""
    lines = []
    for ln in cli:
        m = DGQ_FULL.search(ln)
        if m and "[DIAG]" in ln:
            e = DGEV0.search(ln)
            lines.append((int(m.group(1)), int(e.group(1)) if e else None, int(m.group(2))))
    if not lines:
        return (None, None)
    last = max(lines, key=lambda x: x[0])      # hand is cumulative: the highest is the row's last tick
    evs = [e for _, e, _ in lines[-EV_WINDOW:] if e is not None]
    return (min(evs) if evs and last[1] is not None else None, last[2])


def iown_fields(cli, srv):
    """{tdata_sent_p0, tdata_lost_p0} from the last `[IOWN] phase=run` lines of a SINGLE-path row (client tx_dg + ctrl_dg MINUS the datagrams the quinn buffer evicted, dgev0; server rx_dg); {} when a line is
    missing or the row has a second path. GUARD: a row whose buffer was ever full (`full=` > 0) with no dgev0 to subtract reads {} (mode `all`, marked): evicted datagrams never reached the wire, and counting them as
    sent would read them as wire loss."""
    cl = [m for m in (IOWN_C.search(x) for x in cli) if m]
    sl = [m for m in (IOWN_S.search(x) for x in srv) if m]
    if not cl or not sl or any(m.group(1) != "0" for m in cl + sl):
        return {}
    ev, full = _evictions(cli)
    if (full or 0) > 0 and ev is None:
        return {}
    sent = int(cl[-1].group(2)) + int(cl[-1].group(3)) - (ev or 0)
    return {"tdata_sent_p0": sent, "tdata_lost_p0": sent - int(sl[-1].group(2))}


def leg_reading(row, i):
    """One leg of one row: dict(leg, fed, truth, lost, egress, ratio, ratio_all, mode) or None when the leg has no fed or truth reading. `egress` is the datagram count the loss rate is over (the engine's sent datagrams
    in mode `data`, the harness's packets in mode `all`)."""
    fed, tr, lost, eg = row.get(f"plc_p{i}"), row.get(f"truth_loss_p{i}"), row.get(f"truth_lost_p{i}"), row.get(f"truth_egress_p{i}")
    if fed is None or tr is None or lost is None or eg is None:
        return None
    ratio_all = (fed / tr) if tr > 0 else None
    sent, dlost = row.get(f"tdata_sent_p{i}"), row.get(f"tdata_lost_p{i}")
    if sent and dlost is not None and sent > 0:
        td = dlost / sent
        return {"leg": i, "fed": fed, "truth": td, "lost": dlost, "egress": sent, "ratio": (fed / td) if td > 0 else None, "ratio_all": ratio_all, "mode": "data"}
    return {"leg": i, "fed": fed, "truth": tr, "lost": lost, "egress": eg, "ratio": ratio_all, "ratio_all": ratio_all, "mode": "all"}


def read_arm(rows, floor=FLOOR, band=BAND):
    """One arm's rows of one cell -> {"legs": {leg: {"mode", "readings": [ratio...], "lost", "status"}}, "n_out", "unread"}.
    mode per leg: `row` (each row that lost >= floor), `pooled` (the smaller rows together, lost >= floor) or `UNREAD-LOWCOUNT`; a leg can have both a row part and a pooled part."""
    legs = {}
    for r in rows:
        for i in rw.legs_of(r):
            lr = leg_reading(r, i)
            if lr:
                legs.setdefault(i, []).append(lr)
    out, n_out, unread = {}, 0, False
    for i, lst in sorted(legs.items()):
        big = [x for x in lst if x["lost"] >= floor and x["ratio"] is not None]
        small = [x for x in lst if x["lost"] < floor]
        readings, modes = [x["ratio"] for x in big], []
        if big:
            modes.append("row")
        status = "ok"
        if small:
            lost = sum(x["lost"] for x in small)
            if lost >= floor:
                readings.append(sum(x["fed"] * x["egress"] for x in small) / lost)
                modes.append("pooled")
            else:
                modes.append("UNREAD-LOWCOUNT")
                status = "UNREAD-LOWCOUNT"
                unread = True
        out_n = sum(1 for v in readings if not band[0] - 1e-9 <= v <= band[1] + 1e-9)       # inclusive, with float slack (0.011 / 0.01 reads 1.1000000000000001)
        n_out += out_n
        out[i] = {"mode": "+".join(modes), "readings": readings, "lost": sum(x["lost"] for x in lst), "status": status, "n_out": out_n,
                  "basis": sorted({x["mode"] for x in lst}), "all_packets": [x["ratio_all"] for x in lst if x["ratio_all"] is not None]}
    return {"legs": out, "n_out": n_out, "unread": unread}


def span(arm_read):
    """(min, max) of every reading of an arm, or None."""
    v = [x for leg in arm_read["legs"].values() for x in leg["readings"]]
    return (min(v), max(v)) if v else None


def classify(base_rows, cand_rows, cls, owed, fixes=False, floor=FLOOR, band=BAND):
    """The class of one stage-cell (5.2 / 5.3): dict(verdict, base, cand, n_out_cand, n_out_base, node, mode).
    verdict: IN-BAND | ABS-FAIL | HELD-<node> | HELD-NEW:<cls> (a class not on the owed list: held under a proposed node) | UNREAD-LOWCOUNT."""
    b, c = read_arm(base_rows, floor, band), read_arm(cand_rows, floor, band)
    res = {"base": span(b), "cand": span(c), "n_out_base": b["n_out"], "n_out_cand": c["n_out"], "node": None, "base_read": b, "cand_read": c, "cls": cls}
    if c["unread"] or (b["unread"] and not fixes):
        res["verdict"] = "UNREAD-LOWCOUNT"
        return res
    if fixes:                          # the guard of the change that fixes the input: scored on CAND alone, the cell is not held
        res["verdict"] = "ABS-FAIL" if c["n_out"] else "IN-BAND"
        return res
    base_out, cand_out = b["n_out"] > 0, c["n_out"] > 0
    if not base_out and not cand_out:
        res["verdict"] = "IN-BAND"
    elif cand_out and not base_out:
        res["verdict"] = "ABS-FAIL"
    else:                              # both out, or BASE out and CAND in: the comparison is against a dishonest feed, the cell is held
        node = (owed.get(cls) or {}).get("node")
        res["node"] = node
        res["verdict"] = f"HELD-{node}" if node else f"HELD-NEW:{cls}"
    return res


def fmt_span(s):
    return "-" if s is None else "%.3f..%.3f" % s


def report(rows, base_arm, cand_arm, owed, out=print):
    cells = sorted({r["cell"] for r in rows})
    for cell in cells:
        c = classify(rw.live(rows, base_arm, cell), rw.live(rows, cand_arm, cell), "?/" + cell, owed)
        out(f"TRUTH {cell} base={fmt_span(c['base'])} cand={fmt_span(c['cand'])} out(base/cand rows)={c['n_out_base']}/{c['n_out_cand']} {c['verdict']}")
        for name, rd in (("base", c["base_read"]), ("cand", c["cand_read"])):
            for i, leg in rd["legs"].items():
                out(f"  {name} leg{i} {leg['mode']} basis={'+'.join(leg['basis'])} lost={leg['lost']} readings={['%.3f' % x for x in leg['readings']]} {leg['status']}")
                if "data" in leg["basis"]:
                    out(f"  {name} leg{i} REPORTED total-packet ratio (not scored): {['%.3f' % x for x in leg['all_packets']]}")


def main(argv):
    owed_path = os.path.join(HERE, "truth_owed.txt")
    paths = []
    it = iter(argv)
    for a in it:
        if a == "--owed":
            owed_path = next(it)
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 2
    owed = load_owed(owed_path)
    rows = [r for p in paths for r in rw.load_rows(p)]
    arms = sorted({r["arm"] for r in rows})
    if len(arms) != 2:
        print("truth_check: need exactly two arms, BASE first in sort order; got", arms)
        return 2
    report(rows, arms[0], arms[1], owed)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
