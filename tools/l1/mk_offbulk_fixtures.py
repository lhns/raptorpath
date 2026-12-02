#!/usr/bin/env python3
"""Regenerate tools/l1/fixtures/offbulk/ from stored ledgers (docs/l1-raw is export-ignore'd, so the tests read these compact extracts).

    mk_offbulk_fixtures.py <dir holding docs/l1-raw> [<git rev> <git repo>] [--ledger <law-ledger.yaml of that rev>]

Each .rows line is a ledger line (P69ROW / P67ROW json) cut to the keys the off-Bulk guard reads; the schema is the ledger's own.
ledger_e15.yaml is a snapshot of the law ledger rows around E15 (the stage rule's dry run, guard-offbulk.md 9.2).
PROVENANCE.txt lists each source file with its git blob sha at the rev (docs/derivations/guard-offbulk.md section 9)."""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "fixtures", "offbulk")
TOP = ("bin_sha", "arm", "cell", "seed", "rep", "status", "dnf", "bytes", "mbps", "cpu_cli", "cpu_srv", "inorder_mean", "coded_share", "src", "cod", "plan", "stage", "void69", "problems")
TOP_RE = re.compile(r"^(truth_(egress|lost|loss)_p\d+|plc_p\d+|feed_ratio_p\d+)$")
W = {"P69ROW": ("cod", "coded_share", "cod_src", "cpu_cli_gb", "cpu_srv_gb", "inorder_mean_ms", "hand_bind", "spare_bind", "rr"),
     "P67ROW": ("cod", "coded_share", "taper", "pslot", "fill_coded", "rr_med", "beta_med")}
# the engine's datagram counts ([IOWN] phase=run) come from each row's own logs in the stage's diag-ld.tgz (single-path rows only)
TGZ = {"hoff_l": "hoff69/69b/l/diag-ld.tgz", "hoff_p": "hoff69/69b/p/diag-ld.tgz", "hoff_rt": "hoff69/69b/rt/diag-ld.tgz"}
SOURCES = [("sa", "P67ROW", "vmb1/sa/ld.log", ("S1", "S2")), ("hoff_a", "P69ROW", "hoff69/69b/a/ld.log", ("B", "Z")), ("hoff_rt", "P69ROW", "hoff69/69b/rt/ld.log", ("B", "Z")),
           ("hoff_l", "P69ROW", "hoff69/69b/l/ld.log", ("B", "G")), ("hoff_p", "P69ROW", "hoff69/69b/p/ld.log", ("B", "G"))]
LEDGER_IDS = ("E15", "K04", "K05", "K06", "K07", "K08", "G01", "E01", "E02", "K01", "K11", "C01")
LF = chr(10)


def git(args, cwd):
    return subprocess.run(["git"] + args, capture_output=True, text=True, cwd=cwd).stdout.strip()


def trim_ledger(path):
    rows, cur = {}, None
    text = open(path, encoding="utf-8", newline="").read().replace(chr(13) + LF, LF)
    for ln in text.split(LF):
        m = re.match(r"^- id: (\S+)", ln)
        if m:
            cur = rows.setdefault(m.group(1), [])
        elif cur is not None and ln.startswith("  "):
            cur.append(ln)
        elif cur is not None and ln.strip() and not ln.startswith("#"):
            cur = None
    out = ["# Trimmed snapshot of docs/derivations/law-ledger.yaml (mk_offbulk_fixtures.py; PROVENANCE.txt): the rows around E15.", "rows:", ""]
    for i in LEDGER_IDS:
        out.append("- id: " + i)
        for ln in rows[i]:
            k, v = ln.split(":", 1)
            k, v = k.strip(), v.strip()
            if k in ("loc", "clamp", "name", "depends_on"):
                if len(v) > 200 and k != "depends_on":
                    v = '"' + v.strip('"')[:190].replace('"', "'") + '"'
                out.append(f"  {k}: {v}")
        out.append("")
    with open(os.path.join(OUT, "ledger_e15.yaml"), "w", encoding="utf-8", newline=LF) as f:
        f.write(LF.join(out))


def main(root, rev=None, repo=None, ledger=None):
    os.makedirs(OUT, exist_ok=True)
    prov = []
    for name, tag, rel, arms in SOURCES:
        path = os.path.join(root, "docs", "l1-raw", rel)
        out = []
        logs = {}
        if name in TGZ:
            import tarfile
            with tarfile.open(os.path.join(root, "docs", "l1-raw", TGZ[name])) as tf:
                for m in tf.getmembers():
                    if m.isfile() and m.name.endswith(("-c.log", "-s.log")):
                        logs[m.name.split("/")[-1]] = tf.extractfile(m).read().decode("utf-8", "replace").splitlines()
        for ln in open(path, encoding="utf-8", errors="replace", newline=""):
            ln = ln.rstrip(chr(13) + LF)
            if not ln.startswith(tag + " "):
                continue
            r = json.loads(ln[len(tag) + 1:])
            if r["arm"] not in arms:
                continue
            c = {k: r[k] for k in TOP if k in r}
            c.update({k: v for k, v in r.items() if TOP_RE.match(k)})
            if logs:
                import truth_check
                stem = "%s@def-%s-s%s-r%s-a1" % (r["cell"], r["arm"], r["seed"], r["rep"])
                c.update(truth_check.iown_fields(logs.get(stem + "-c.log", []), logs.get(stem + "-s.log", [])))
            wk = "w69" if tag == "P69ROW" else "w67"
            c[wk] = {k: r[wk][k] for k in W[tag] if k in (r.get(wk) or {})}
            out.append(f"{tag} " + json.dumps(c, sort_keys=True, separators=(",", ":")))
        with open(os.path.join(OUT, name + ".rows"), "w", encoding="utf-8", newline=LF) as f:
            f.write(LF.join(out) + LF)
        sha = git(["rev-parse", f"{rev}:docs/l1-raw/{rel}"], repo or root) if rev else ""
        prov.append(f"{name}.rows {len(out)} rows arms={','.join(arms)} from docs/l1-raw/{rel} blob={sha or '-'}")
    if ledger:
        trim_ledger(ledger)
        sha = git(["rev-parse", f"{rev}:docs/derivations/law-ledger.yaml"], repo or root) if rev else ""
        prov.append(f"ledger_e15.yaml from docs/derivations/law-ledger.yaml (id, name, loc, clamp, depends_on of {','.join(LEDGER_IDS)}) blob={sha or '-'}")
    if rev:
        prov.append("source rev: " + git(["rev-parse", rev], repo or root))
    with open(os.path.join(OUT, "PROVENANCE.txt"), "w", encoding="utf-8", newline=LF) as f:
        f.write(LF.join(prov) + LF)


if __name__ == "__main__":
    a = sys.argv[1:]
    led = None
    if "--ledger" in a:
        i = a.index("--ledger")
        led = a[i + 1]
        a = a[:i] + a[i + 2:]
    main(a[0], a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None, led)
