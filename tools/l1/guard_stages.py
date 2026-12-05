#!/usr/bin/env python3
"""The off-Bulk guard's stage rule (docs/derivations/guard-offbulk.md section 2.2): which extension stages a change requires, computed from the law ledger and not argued in a registration.

    guard_stages.py <ledger.yaml> [--reads guard_reads.yaml] [--start ID,ID] [--changed file::fn,...] [--depth 2]   -> the GUARD-STAGES line, then the closure and the stage cells

Start set: the ledger rows the registration names plus every row whose `loc` names a changed `file::fn` (the form wants gate 3's `file::fn` loc form; until then a changed `file::fn` matches
when the loc text contains `fn` and the file's basename). Closure: the start rows and their readers (the rows listing a closure row in `depends_on`), to DEPTH (2). Required stages: the core A, R, P, M
plus, for each `reads:` entry in the closure, `low-rate-accounting` -> L, `rho` / `eviction` -> E, `delta` -> C, `tunnel` -> T. C runs at c2, and at c8 too when `multipath` is read.
`reads:` is read from the ledger row when it has the field, else from the side file (guard_reads.yaml). The ledger is read by line (the test image has no PyYAML): rows start `- id: <ID>`,
keys are two-space indented, `depends_on: [A, B]` is an inline list."""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEPTH = 2
CORE = ["A", "R", "P", "M"]
EXT_ORDER = ["L", "E", "C", "T"]            # the order of the GUARD-STAGES line: A,R,P,M[,L][,E][,C][,T]
READS_TO_STAGE = {"low-rate-accounting": "L", "rho": "E", "eviction": "E", "delta": "C", "tunnel": "T"}
READS = ("delta", "rho", "eviction", "low-rate-accounting", "multipath", "tunnel")


def _list(v):
    v = v.strip()
    m = re.fullmatch(r"\[(.*)\]", v)
    return [x.strip().strip("\"'") for x in m.group(1).split(",") if x.strip()] if m else ([v.strip("\"'")] if v and v not in ("none", "n/a") else [])


def load_ledger(path):
    """{id: {"depends_on": [...], "loc": str, "clamp": str, "name": str, "reads": [...] or None}} in ledger order."""
    rows, cur = {}, None
    with open(path, encoding="utf-8", newline="") as f:
        for ln in f:
            ln = ln.rstrip("\r\n")
            m = re.match(r"^- id: (\S+)\s*$", ln)
            if m:
                cur = rows.setdefault(m.group(1), {"depends_on": [], "loc": "", "clamp": "", "name": "", "reads": None})
                continue
            if cur is None:
                continue
            m = re.match(r"^  (depends_on|loc|clamp|name|reads): (.*)$", ln)
            if m:
                k, v = m.groups()
                cur[k] = _list(v) if k in ("depends_on", "reads") else v.strip().strip("\"")
            elif ln and not ln.startswith(" ") and not ln.startswith("#"):
                cur = None
    return rows


def load_reads(path):
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for n, ln in enumerate(f, 1):
            ln = ln.split("#", 1)[0].strip()
            if not ln:
                continue
            m = re.fullmatch(r"([A-Za-z]+\d+):\s*\[(.*)\]", ln)
            if not m:
                raise ValueError(f"{path}:{n}: not `<id>: [reads, ...]`: {ln!r}")
            rs = [x.strip() for x in m.group(2).split(",") if x.strip()]
            bad = [x for x in rs if x not in READS]
            if bad:
                raise ValueError(f"{path}:{n}: unknown reads {bad} (one of {READS})")
            out[m.group(1)] = rs
    return out


def start_set(ledger, ids=(), changed=()):
    """The named ids plus every row whose loc names a changed `file::fn`. An unknown id is an error (a typo must not shrink the closure)."""
    unknown = [i for i in ids if i not in ledger]
    if unknown:
        raise KeyError(f"ledger rows not found: {unknown}")
    out = list(ids)
    for ch in changed:
        f, _, fn = ch.partition("::")
        base = os.path.basename(f)
        for i, r in ledger.items():
            if i not in out and base in r["loc"] and (not fn or fn in r["loc"]):
                out.append(i)
    return out


def closure(ledger, start, depth=DEPTH):
    """The start rows and their readers to `depth`: -> ordered list of ids (start first, then depth 1, then depth 2)."""
    seen, frontier, order = set(start), list(start), list(start)
    for _ in range(depth):
        nxt = []
        for i, r in ledger.items():
            if i not in seen and any(d in frontier for d in r["depends_on"]):
                seen.add(i)
                nxt.append(i)
        order += nxt
        frontier = nxt
    return order


def stage_rule(ledger_path, reads_path=None, start=(), changed=(), depth=DEPTH):
    """-> dict(required [letters in line order], closure, cells {stage: [cells]}, reads {id: [..]}, start)."""
    ledger = load_ledger(ledger_path)
    side = load_reads(reads_path) if reads_path and os.path.exists(reads_path) else {}
    st = start_set(ledger, start, changed)
    cl = closure(ledger, st, depth)
    reads = {i: (ledger[i]["reads"] if ledger[i]["reads"] is not None else side.get(i, [])) for i in cl}
    union = {x for v in reads.values() for x in v}
    ext = {READS_TO_STAGE[x] for x in union if x in READS_TO_STAGE}
    required = CORE + [s for s in EXT_ORDER if s in ext]
    cells = {s: ["c2-100"] for s in required}
    cells["A"] = ["c2-100", "c8-100"]
    if "C" in required and "multipath" in union:
        cells["C"] = ["c2-100", "c8-100"]
    return {"required": required, "closure": cl, "cells": cells, "reads": reads, "start": st, "depth": depth, "union": sorted(union)}


def clamps(ledger_path, ids):
    """[(id, clamp text)] of the closure rows with a bound (a `clamp:` other than none / n/a): the bounds guard.txt lists as GUARD-BIND."""
    ledger = load_ledger(ledger_path)
    return [(i, ledger[i]["clamp"]) for i in ids if i in ledger and ledger[i]["clamp"].strip().lower() not in ("", "none", "n/a")]


def blob_sha(path=None):
    """The git blob sha1 of this script (what `git hash-object` prints), computed with LF line ends so a CRLF checkout agrees with the archive."""
    data = open(path or os.path.abspath(__file__), "rb").read().replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def stages_line(sr):
    return "GUARD-STAGES required=%s closure=%s depth=%d script=%s" % (",".join(sr["required"]), ",".join(sr["closure"]), sr["depth"], blob_sha())


def main(argv):
    if len(argv) < 1 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    ledger = argv[0]
    reads = os.path.join(HERE, "guard_reads.yaml")
    start, changed, depth = [], [], DEPTH
    it = iter(argv[1:])
    for a in it:
        if a == "--reads":
            reads = next(it)
        elif a == "--start":
            start = [x for x in next(it).split(",") if x]
        elif a == "--changed":
            changed = [x for x in next(it).split(",") if x]
        elif a == "--depth":
            depth = int(next(it))
    sr = stage_rule(ledger, reads, start, changed, depth)
    print(stages_line(sr))
    for s in sr["required"]:
        print(f"STAGE {s} cells={','.join(sr['cells'][s])}")
    for i in sr["closure"]:
        print(f"CLOSURE {i} reads={','.join(sr['reads'][i]) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
