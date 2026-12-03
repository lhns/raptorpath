"""Per-row, per-leg bind fraction of Copa's MAX_CWND clamp, from every stored VM client log (host, post hoc).

  python -I scan.py <repo>/docs/l1-raw > rows.tsv
  python -I scan.py <repo>/docs/l1-raw --legacy > legacy.out    (logs from before scw=, summed cwnd only)

Reads every client log (`*-c.log`) under docs/l1-raw: plain files, `.gz` files and members of `.tgz`
archives (nested `.tgz` members too), all in memory. A row counts if its `[DIAG]` lines carry `scw=`
(the per-path scheduler cwnd, printed since c207e000, 2026-11-19).

Per row and leg i, over the client's `[DIAG]` ticks in two windows, ALL (t >= 2 s) and LATE
(t >= 15 s; c1 cells t >= 5 s, the store-coupling convention):
  n      ticks with a p<i> segment
  bind   share of those ticks with scw = 10000 (PathState::MAX_CWND, scheduler/path.rs:116)
  fbind  share of the bind ticks on which the anchor floor alone asks for >= MAX_CWND:
         round(0.85 * bdp_i) >= 10000 (copa.rs anchor_floor, ANCHOR_FLOOR_GAIN 0.85; bdp_i = the `bdp`
         field, PathState::copa_bdp_anchor = max_bw * min_rtt). The rest is not attributable at tick
         resolution: the update law (pull toward bdp, +2, ramp) or a value set at an earlier update.
  n_entries, entries_floor, entries_bdp_ge_max: ticks at MAX whose previous tick was below it, and how many
         of those had the floor >= MAX, or bdp >= MAX (the anchor pull's target above the ceiling).
  sat_bind  bind ticks with infl >= scw (the leg 'saturated' for K04's filter; expected 0).
  witness   per row: RWM_CC_PACE, RWM_LATE_BRAKE, RWM_COPA_FEED from [GATES], quic_cc from the Copa signal
         echo, and the largest Copa-feed `ANCHOR sent=` counter (0 = the Copa-feed seat never ran).
  med_scw, med_bdp, med_btlbw, med_infl, med_rtp_us (Copa min_rtt), med_wpl_us (quinn wire srtt): medians
         over the window's ticks.
  qt_bind_ms, qshare_bind, qshare_all: placement's queue term (I/W)*s in ms and its share of
         E_i = (I/W)*s + (1/2 + eps)*w, median over the bind ticks and over all ticks (see leg_fields).
Row metadata from the session's `ld.log` header line (`=== rep= seed= cell= arm= ... arm_env='..' bin=..
sha=..`) where one is found in the archive or the directories above it; `-` otherwise.
"""
import gzip
import io
import os
import re
import statistics
import sys
import tarfile

MAX_CWND = 10000
FLOOR_GAIN = 0.85
ROW_RX = re.compile(r"([^/]+)@def-([^-/]+)-s(\d+)-r(\d+)-a(\d+)-c\.log$")
HDR_RX = re.compile(r"^=== rep=(\d+) seed=(\d+) cell=(\S+) arm=(\S+) .*?hint=(\S+) .*?arm_env='([^']*)' bin=(\S+) sha=(\S+)")
T_RX = re.compile(r"\[DIAG\] t=([0-9.]+)s")
SEG_SPLIT = re.compile(r" p(\d+):infl=")


def leg_fields(seg):
    out = {"infl": float(seg.split("/", 1)[0])}
    m = re.search(r"/bdp([0-9.]+)\(", seg)
    out["bdp"] = float(m.group(1)) if m else None
    for k in ("btlbw", "scw", "rtp_us", "wpl_us", "pl"):
        m = re.search(r" " + k + r"=([0-9.]+)", seg)
        out[k] = float(m.group(1)) if m else None
    m = re.search(r" rtt=([0-9.]+)/wrtt=", seg)
    out["rtt_ms"] = float(m.group(1)) if m else None
    # placement's load term, paper §5.7 (scheduler/path.rs expected_delivery_load_at), from logged inputs:
    # E_i = (I_i/W_i)*s_i + (1/2 + eps_i)*w_i ; I = infl, W = scw, s ~ rtt (est.rtt; Copa srtt equals it to
    # rounding off the wire signal, ledger E02), eps = pl, w = wpl_us.
    if out["scw"] and out["rtt_ms"] is not None and out["wpl_us"] is not None and out["pl"] is not None:
        q = out["infl"] / max(out["scw"], 1.0) * out["rtt_ms"]
        base = (0.5 + out["pl"]) * out["wpl_us"] / 1000.0
        out["qt_ms"], out["qshare"] = q, (q / (q + base) if q + base > 0 else None)
    else:
        out["qt_ms"], out["qshare"] = None, None
    return out


def witnesses(text):
    """Which cwnd readers could execute on this row: the gates echo and the Copa-feed ANCHOR counter."""
    g = {}
    m = re.search(r"\[GATES\][^\n]*", text)
    for k in ("RWM_CC_PACE", "RWM_LATE_BRAKE", "RWM_COPA_FEED"):
        mm = re.search(r"\b" + k + r"=(\S+)", m.group(0)) if m else None
        g[k] = mm.group(1) if mm else "-"
    mm = re.search(r'quic_cc\S*?=\S*?"(\w+)"', text)
    g["quic_cc"] = mm.group(1) if mm else "-"
    sent = [int(x) for x in re.findall(r"ANCHOR sent=(\d+)", text)]
    g["anchor_sent_max"] = str(max(sent)) if sent else "-"
    return ",".join("%s=%s" % kv for kv in g.items())


def parse_client(text, cell):
    late = 5.0 if cell.startswith("c1") else 15.0
    ticks = []  # (t, {leg: fields})
    for line in text.splitlines():
        if "[DIAG] t=" not in line or "scw=" not in line:
            continue
        m = T_RX.search(line)
        if not m:
            continue
        t = float(m.group(1))
        parts = SEG_SPLIT.split(line)
        legs = {}
        for j in range(1, len(parts) - 1, 2):
            f = leg_fields(parts[j + 1])
            if f["scw"] is not None:
                legs[int(parts[j])] = f
        if legs:
            ticks.append((t, legs))
    res = {"_witness": witnesses(text)}
    for wname, t0 in (("ALL", 2.0), ("LATE", late)):
        legs = sorted({i for _, L in ticks for i in L})
        for i in legs:
            vals = [L[i] for t, L in ticks if t >= t0 and i in L]
            n = len(vals)
            if n == 0:
                res[(wname, i)] = None
                continue
            b = [v for v in vals if v["scw"] >= MAX_CWND]
            # entries: ticks at MAX whose previous tick (same leg, same window) was below it
            ent = [cur for prev, cur in zip(vals, vals[1:]) if prev["scw"] < MAX_CWND <= cur["scw"]]
            ent_f = sum(1 for v in ent if v["bdp"] is not None and round(FLOOR_GAIN * v["bdp"]) >= MAX_CWND)
            ent_p = sum(1 for v in ent if v["bdp"] is not None and v["bdp"] >= MAX_CWND)
            sat = sum(1 for v in b if v["infl"] >= v["scw"])  # K04's 'saturated' (available() = 0) on a bind tick
            fb = [v for v in b if v["bdp"] is not None and round(FLOOR_GAIN * v["bdp"]) >= MAX_CWND]
            def med(k, vs=vals):
                xs = [v[k] for v in vs if v[k] is not None]
                return statistics.median(xs) if xs else float("nan")
            res[(wname, i)] = dict(n=n, bind=len(b) / n, fbind=(len(fb) / len(b)) if b else float("nan"),
                                   med_scw=med("scw"), med_bdp=med("bdp"), med_btlbw=med("btlbw"), med_infl=med("infl"),
                                   med_rtp_us=med("rtp_us"), med_wpl_us=med("wpl_us"),
                                   qt_bind=med("qt_ms", b), qs_bind=med("qshare", b), qs_all=med("qshare"),
                                   n_ent=len(ent), ent_floor=ent_f, ent_bdp=ent_p, sat_bind=sat)
    return res


def iter_logs(root):
    """Yield (container path, member name, bytes) for every client log and every ld.log."""
    def want(name):
        return name.endswith("-c.log") or name.endswith("-c.log.gz") or os.path.basename(name) == "ld.log"

    def from_tar(label, data):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
            for mem in tf:
                if not mem.isfile():
                    continue
                if mem.name.endswith(".tgz") or mem.name.endswith(".tar.gz"):
                    yield from from_tar(label + "!" + mem.name, tf.extractfile(mem).read())
                elif want(mem.name):
                    b = tf.extractfile(mem).read()
                    if mem.name.endswith(".gz"):
                        b = gzip.decompress(b)
                    yield label, mem.name[:-3] if mem.name.endswith(".gz") else mem.name, b

    for d, _, files in os.walk(root):
        for fn in sorted(files):
            p = os.path.join(d, fn)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if fn.endswith(".tgz") or fn.endswith(".tar.gz"):
                yield from from_tar(rel, open(p, "rb").read())
            elif want(fn):
                b = open(p, "rb").read()
                if fn.endswith(".gz"):
                    b = gzip.decompress(b)
                yield os.path.dirname(rel), (fn[:-3] if fn.endswith(".gz") else fn), b


def member_dir(label, sub):
    """Directory of a file, relative to the root: the archive's directory joined with the member's directory."""
    c = label.split("!")[0]
    c = os.path.dirname(c) if (c.endswith(".tgz") or c.endswith(".tar.gz")) else c
    return os.path.normpath(os.path.join(c, sub)).replace(os.sep, "/").strip(".").strip("/") if (c or sub) else ""


LEG_RX = re.compile(r"\scwnd=(\d+) .*? np=(\d+)")


def parse_legacy(text, cell):
    """A log from before scw= (c207e000): the [DIAG] head carries cwnd = the sum over legs and np.
    -> {win: (n, np set, share sum >= np*MAX (every leg pinned), share sum >= MAX (necessary for any leg))}."""
    late = 5.0 if cell.startswith("c1") else 15.0
    ticks = []
    for line in text.splitlines():
        if "[DIAG] t=" not in line:
            continue
        m, mm = T_RX.search(line), LEG_RX.search(line)
        if m and mm:
            ticks.append((float(m.group(1)), int(mm.group(1)), int(mm.group(2))))
    out = {}
    for w, t0 in (("ALL", 2.0), ("LATE", late)):
        v = [(c, n) for t, c, n in ticks if t >= t0 and n >= 1]
        if not v:
            out[w] = None
            continue
        out[w] = (len(v), sorted({n for _, n in v}), sum(1 for c, n in v if c >= n * MAX_CWND) / len(v),
                  sum(1 for c, n in v if c >= MAX_CWND) / len(v))
    return out


def print_legacy(old, meta_for):
    """Per session (top directory under docs/l1-raw), cell, hint and leg count: rows and bind bounds over rows.
    Arms are pooled (main and candidates alike): pre-scw sessions name their arms differently."""
    groups = {}
    for label, name, key, res in old:
        meta = meta_for(label, name, key) or dict(hint="-", env="-", bin="-", sha="-")
        m = re.search(r"(c\d+[a-z]*-\d+)", os.path.basename(name)) or re.search(r"(c\d+[a-z]*-\d+)", name)
        cell = m.group(1) if m else "?"
        for w, r in res.items():
            if r is None:
                continue
            g = (label.split("/")[0], cell, meta["hint"], w, ",".join(map(str, r[1])))
            groups.setdefault(g, []).append(r)
    print("Client logs without scw= (before c207e000): bind read from the summed cwnd= on [DIAG], arms pooled")
    print("all = share of ticks with sum >= np*10000 (every leg at MAX; the leg's own share when np = 1);")
    print("any_ub = share with sum >= 10000 (an upper bound on any leg at MAX when np >= 2). Median [min, max] over rows;")
    print("rows>=0.5 counts rows whose 'all' share is at least 0.5.")
    print("session | cell | hint | win | np | rows | all | rows>=0.5 | any_ub")
    for g in sorted(groups):
        rs = groups[g]
        a = sorted(r[2] for r in rs)
        u = sorted(r[3] for r in rs)
        print("%s | %s | %s | %s | %s | %d | %.2f [%.2f, %.2f] | %d | %.2f [%.2f, %.2f]" % (
            *g, len(rs), statistics.median(a), a[0], a[-1], sum(1 for x in a if x >= 0.5),
            statistics.median(u), u[0], u[-1]))


def main():
    root = sys.argv[1]
    legacy = "--legacy" in sys.argv[2:]
    headers = []  # (container dir, key, meta)
    rows = []
    old = []
    for label, name, b in iter_logs(root):
        text = b.decode("utf-8", "replace")
        if os.path.basename(name) == "ld.log":
            hdir = member_dir(label, os.path.dirname(name))
            for line in text.splitlines():
                m = HDR_RX.match(line)
                if m:
                    rep, seed, cell, arm, hint, env, binp, sha = m.groups()
                    headers.append((hdir, (cell, arm, seed, rep), dict(hint=hint, env=env, bin=binp, sha=sha)))
            continue
        if "scw=" not in text:
            if legacy and "[DIAG] t=" in text:
                m = ROW_RX.search(name)
                key = (m.group(1), m.group(2), m.group(3), m.group(4)) if m else (os.path.basename(name), "?", "?", "?")
                old.append((label, name, key, parse_legacy(text, key[0])))
            continue
        m = ROW_RX.search(name)
        if not m:
            cell, arm, seed, rep = os.path.basename(name), "?", "?", "?"
        else:
            cell, arm, seed, rep = m.group(1), m.group(2), m.group(3), m.group(4)
        rows.append((label, name, (cell, arm, seed, rep), parse_client(text, cell)))

    def meta_for(label, name, key):
        """The header in the row's own stage directory (the directory above its diag-ld/), else in the nearest
        directory above that; None if absent or if one directory holds disagreeing headers for the key."""
        d = member_dir(label, os.path.dirname(os.path.dirname(name)))
        while True:
            hits = [m for hd, k, m in headers if k == key and hd == d]
            if hits:
                return hits[0] if all(h == hits[0] for h in hits) else None
            if not d:
                return None
            d = os.path.dirname(d)

    if legacy:
        print_legacy(old, meta_for)
        return
    cols = ["container", "member", "cell", "arm", "seed", "rep", "hint", "arm_env", "bin", "sha", "win", "leg",
            "n", "bind", "fbind", "med_scw", "med_bdp", "med_btlbw", "med_infl", "med_rtp_us", "med_wpl_us",
            "qt_bind_ms", "qshare_bind", "qshare_all", "n_entries", "entries_floor", "entries_bdp_ge_max",
            "sat_bind", "witness"]
    print("\t".join(cols))
    for label, name, key, res in rows:
        meta = meta_for(label, name, key) or dict(hint="-", env="-", bin="-", sha="-")
        wit = res.pop("_witness")
        for (w, i), r in sorted(res.items()):
            base = [label, name, *key, meta["hint"], meta["env"] or "''", meta["bin"], meta["sha"], w, str(i)]
            if r is None:
                print("\t".join(base + ["0"] + ["-"] * 15 + [wit]))
            else:
                print("\t".join(base + [str(r["n"]), "%.4f" % r["bind"], "%.4f" % r["fbind"], "%.0f" % r["med_scw"],
                                        "%.0f" % r["med_bdp"], "%.0f" % r["med_btlbw"], "%.0f" % r["med_infl"],
                                        "%.0f" % r["med_rtp_us"], "%.0f" % r["med_wpl_us"], "%.2f" % r["qt_bind"],
                                        "%.4f" % r["qs_bind"], "%.4f" % r["qs_all"], str(r["n_ent"]), str(r["ent_floor"]),
                                        str(r["ent_bdp"]), str(r["sat_bind"]), wit]))


if __name__ == "__main__":
    main()
