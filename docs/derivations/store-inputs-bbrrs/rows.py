"""Shared row reader for store-inputs-bbrrs: every stored VM row that carries bbr_rs's [QCC] gauge.

Archives are read in memory (never extracted). Usage from the sibling scripts:
    from rows import load_rows
Run directly to print the inventory: python -I -X utf8 rows.py <docs/l1-raw>
"""
import gzip
import io
import os
import re
import sys
import tarfile

# Sessions on the one release binary cae42aff (main's release build; bbr_rs's release code since 0522c480 is
# unchanged, commit c134ed05). Older eras (bbr48b, hoff68u/v) are listed by inventory() but not scored.
SESSIONS = {
    "69a/g1": ("hoff69/69a/g1/diag-ld.tgz", "cae42aff"),
    "69b/k": ("hoff69/69b/k/diag-ld.tgz", "cae42aff"),
    "69b/a": ("hoff69/69b/a/diag-ld.tgz", "cae42aff"),
    "69b/rt": ("hoff69/69b/rt/diag-ld.tgz", "cae42aff"),
    "69b/l": ("hoff69/69b/l/diag-ld.tgz", "cae42aff"),
    "69b/p": ("hoff69/69b/p/diag-ld.tgz", "cae42aff"),
    "69c1/g3": ("bbrrs69c/69c1/g3/diag-ld.tgz", "cae42aff"),
    "69c2/c": ("bbrrs69c/69c2/c/diag-ld.tgz", "cae42aff"),
    "70a": ("s70/run70a.tgz", "cae42aff"),
}
OLD_ERA = {
    "bbr48b/full": "bbr48b/diag-ld-full.tgz",
    "bbr48b/qcc": "bbr48b/c2c8-diag-qcc.tgz",
    "68u": "hoff68u/rep68u/diag-ld.tgz",
    "68v": "hoff68v/rep68v/diag-ld.tgz",
}

# netem per leg: (rate bit/s, one-way delay D ms, jitter J ms); tools/l1/lib.sh scenario_params.
# c8 = c2 leg (p0) + c3 leg (p1); c1d = two c1 legs.
NETEM = {
    "c1": (1e9, 1.0, 0.0),
    "c2": (100e6, 5.0, 3.0),
    "c3": (20e6, 20.0, 5.0),
}
CELL_LEGS = {"c1s": ["c1"], "c1d": ["c1", "c1"], "c2": ["c2"], "c8": ["c2", "c3"]}

ANSI = re.compile(r"\x1b\[[0-9;]*m")
NAME = re.compile(r"(?:^|/)(?P<cell>c\w+?)-(?P<mb>\d+)@(?P<hint>\w+)-(?P<arm>[A-Za-z0-9]+)-s(?P<seed>\d+)-r(?P<rep>\d+)-a(?P<att>\d+)-(?P<side>c|s|drv)\.(?:log|out)$")
QCC_T = re.compile(r"\[QCC\] t=([\d.]+)s(.*)")
QCC_P = re.compile(r"p(\d+):qm=(\w) qrt_us=(\d+) qsr_us=(\d+) qbw=(\d+) qmin_us=(\d+) qcns=\S+\s+qrn=(\d+) qrus=(\d+) qrb=(\d+) qab=(\d+) qage_us=(\d+) qal=(\d+)/(\d+)/(\d+)")
QDISC = re.compile(r"QDISC (cli\d+): qdisc netem \S+ root .*? rate (\S+) .*?Sent (\d+) bytes (\d+) pkt")
TRUTH = re.compile(r"\[TRUTH\] leg=(\d+) dev=(\S+) egress_dgrams=(\d+) .*?netem_sent_dgrams=(\d+)")
SUMMARY = re.compile(r'"mean_mbps":([\d.]+),"mean_s":([\d.]+)')


def _members(path):
    with tarfile.open(path) as t:
        for m in t.getmembers():
            if m.isfile():
                yield m.name, t.extractfile(m).read()


def _text(b):
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    return ANSI.sub("", b.decode("utf8", "replace"))


def parse_client(txt):
    """Per path: list of ticks (t, mode, m_hat_us, srtt_loop_us, b_hat, qmin_us, qrn, qab, qal triple)."""
    paths = {}
    for line in txt.split("\n"):
        m = QCC_T.search(line)
        if not m:
            continue
        t = float(m.group(1))
        for p in QCC_P.finditer(m.group(2)):
            k = int(p.group(1))
            paths.setdefault(k, []).append(dict(
                t=t, mode=p.group(2), mhat=int(p.group(3)), sr=int(p.group(4)), bhat=int(p.group(5)),
                qmin=int(p.group(6)), qrn=int(p.group(7)), qab=int(p.group(10)), qage=int(p.group(11)),
                al=(int(p.group(12)), int(p.group(13)), int(p.group(14)))))
    gates = {}
    for line in txt.split("\n"):
        if "[GATES]" in line:
            for kv in re.findall(r"(RWM_\w+)=(\S+)", line):
                gates.setdefault(kv[0], kv[1])
            break
    hint = None
    m = re.search(r"\[PIPE\] .*hint=(\w+)", txt)
    if m:
        hint = m.group(1)
    cc = "bbr_rs" if "burst-robust BBR" in txt else ("bbr" if "quinn congestion controller: BBR" in txt else "?")
    return paths, gates, hint, cc


def parse_drv(txt):
    legs = {}
    for m in QDISC.finditer(txt):
        dev = m.group(1)
        legs[int(dev[3:])] = dict(rate=m.group(2), sent_bytes=int(m.group(3)), sent_pkts=int(m.group(4)))
    truth = {int(m.group(1)): dict(egress=int(m.group(3)), netem_sent=int(m.group(4))) for m in TRUTH.finditer(txt)}
    s = SUMMARY.search(txt)
    o = re.search(r" rate=(\S+) start=", txt)
    return dict(offered=o.group(1) if o else "?", legs=legs, truth=truth, mbps=float(s.group(1)) if s else None, secs=float(s.group(2)) if s else None)


def load_rows(root, sessions=None, need_qcc=True):
    rows = []
    for sess, (rel, sha) in (sessions or SESSIONS).items():
        byrow = {}
        for name, b in _members(os.path.join(root, rel)):
            m = NAME.search(name)
            if not m or "diag-smoke" in name:
                continue
            key = (m["cell"], m["mb"], m["hint"], m["arm"], m["seed"], m["rep"], m["att"])
            byrow.setdefault(key, {})[m["side"]] = _text(b)
        for key, sides in sorted(byrow.items()):
            if "c" not in sides:
                continue
            paths, gates, hint, cc = parse_client(sides["c"])
            if need_qcc and not paths:
                continue
            drv = parse_drv(sides.get("drv", ""))
            cell = key[0].split("-")[0]
            rows.append(dict(session=sess, sha=sha, cell=cell, cellname=f"{key[0]}-{key[1]}", hint_tag=key[2],
                             arm=key[3], seed=key[4], rep=key[5], att=key[6], hint=hint, cc=cc, gates=gates,
                             paths=paths, drv=drv))
    return rows


def legs_of(cell):
    return CELL_LEGS[cell]


def inventory(root):
    rows = load_rows(root)
    agg = {}
    for r in rows:
        dur = max(x["t"] for p in r["paths"].values() for x in p)
        k = (r["session"], r["cellname"], r["hint"], r["arm"], r["cc"], r["gates"].get("RWM_STORE", "?"),
             r["gates"].get("RWM_STORE_PATH_POOL", "?"))
        a = agg.setdefault(k, [0, 1e9, 0])
        a[0] += 1
        a[1] = min(a[1], dur)
        a[2] = max(a[2], dur)
    print("session cell hint arm cc RWM_STORE pool | rows  last-QCC-tick s (min-max)")
    for k, (n, lo, hi) in sorted(agg.items()):
        print(" ".join(str(x) for x in k), f"| {n}  {lo:.1f}-{hi:.1f}")
    print(f"total rows {len(rows)}")
    print("\nolder eras (not scored; other binaries):")
    for sess, rel in OLD_ERA.items():
        n = 0
        for name, b in _members(os.path.join(root, rel)):
            if name.endswith("-c.log") and b"[QCC]" in (gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b):
                n += 1
        print(f"  {sess} {rel}: {n} client logs with [QCC]")


if __name__ == "__main__":
    inventory(sys.argv[1])
