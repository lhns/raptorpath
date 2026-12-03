#!/usr/bin/env python3
"""Claims check for the law ledger (gate 3b) and CLAUDE.md's enforcement bullets (gate 3d).

  python tools/ci/ledger_check.py [--root REPO]

Checks, each a finding with a stable key:
  ledger-test   a test named in a row's evidence/gauge/derivation exists nowhere as a test
                (fn in .rs/.py, or a test file stem); a row whose loc names a remote branch
                (github/...) gets a warning instead, the test may live on that branch
  ledger-loc    a loc file:line names a file that is not tracked, or a function that is not in it
  ledger-line   (warning) the cited line is more than LINE_SLACK lines from the definition
  claims-path   a path in a CLAUDE.md enforcement bullet does not exist
  claims-test   a test in an enforcement bullet does not exist; a "bounding test" names none
  claims-owed   an "owed" paragraph names no open roadmap node

A test that is owed and not in the tree is cited as "owed (not in the tree): <names>, roadmap <node-id>"
(names comma-separated, ending at ", roadmap"); it is accepted while the node is open (not done or abandoned),
and fails as ledger-owed once the node closes or does not exist.

A cited test is a snake_case token of 4+ segments, 3 segments before "::" (a module path), or test_*.
Fewer segments are too often a variable or field name to tell from a test.
Failures must be fixed or listed in tools/ci/ledger_claims_burndown.txt, one line each:
  <key> | <roadmap node id> | <due YYYY-MM-DD>
A line with a missing node, a past due date, or no finding to cover fails: the list only shrinks.
"""
import argparse
import datetime
import pathlib
import re
import subprocess
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LEDGER = "docs/derivations/law-ledger.yaml"
BURNDOWN = HERE / "ledger_claims_burndown.txt"
SRC_EXT = (".rs", ".py", ".mjs", ".js")
LOC_EXT = SRC_EXT + (".html", ".sh", ".toml")
LINE_SLACK = 3
TEST_TOKEN = re.compile(r"\b(?:test_[a-z0-9_]+|[a-z][a-z0-9]*(?:_[a-z0-9]+){3,}|[a-z][a-z0-9]*(?:_[a-z0-9]+){2}(?=::))\b")
FILE_REF = re.compile(r"([\w./-]+\.(?:rs|py|mjs|js|html|sh|toml))\b")
LINE_FN = re.compile(r":(\d+)(?:-\d+)?\s+([A-Za-z_]\w*)")
OWED_TEST = re.compile(r"owed \(not in the tree\):\s*(.+?),\s*roadmap\s+([a-z][a-z0-9]*(?:-[a-z0-9]+)*)")
BRANCH_REF = re.compile(r"\bgithub/[\w./-]+")


AMBIGUOUS = "?"  # a bare file name several tracked files share: cannot be checked


class Tree:
    def __init__(self, root):
        self.root = pathlib.Path(root)
        out = subprocess.check_output(["git", "-C", str(self.root), "ls-files"], text=True, encoding="utf-8")
        self.files = out.splitlines()
        self.text = {}
        self.test_names = set()
        self.stems = {pathlib.PurePosixPath(f).stem for f in self.files if f.endswith(SRC_EXT)}
        for f in self.files:
            if f.endswith(SRC_EXT):
                t = self.read(f)
                for m in re.finditer(r"\bfn\s+(\w+)|\bdef\s+(\w+)|\btest\(\s*['\"]([\w ]+)['\"]", t):
                    self.test_names.add(next(g for g in m.groups() if g))

    def read(self, f):
        if f not in self.text:
            self.text[f] = (self.root / f).read_text(encoding="utf-8", errors="ignore")
        return self.text[f]

    def resolve(self, ref):
        """The tracked file a loc names: exact path, else the unique path ending in /ref."""
        if ref in self.files:
            return ref
        hits = [f for f in self.files if f.endswith("/" + ref)]
        return hits[0] if len(hits) == 1 else (AMBIGUOUS if hits else None)

    def has_test(self, name):
        return name in self.test_names or name in self.stems

    def exists(self, path):
        return (self.root / path).exists() or self.resolve(path) not in (None,)


def cited_tests(text):
    return sorted(set(TEST_TOKEN.findall(str(text))))


def check_loc(row, tree):
    """Yield (level, key, msg) for the file:line [fn] citations of one row's loc."""
    loc, rid = str(row["loc"]), row["id"]
    branch = BRANCH_REF.search(loc) or "not in repo" in loc
    cur = None
    for m in re.finditer(FILE_REF.pattern + r"|" + LINE_FN.pattern, loc):
        if m.group(1) and not m.group(2):
            f = tree.resolve(m.group(1))
            cur = None if f == AMBIGUOUS else f
            if f is None:
                yield ("warn" if branch else "fail", f"{rid}:ledger-loc:{m.group(1)}",
                       f"{rid}: loc names {m.group(1)}, not a tracked file" + (" (on a branch)" if branch else ""))
            continue
        if cur is None or not m.group(2):
            continue
        line, fn = int(m.group(2)), m.group(3)
        text = tree.read(cur)
        d = re.search(rf"\b(?:fn|def|struct|enum|trait|const|static|type|mod)\s+{re.escape(fn)}\b", text)
        if d is None:
            if not re.search(rf"\b{re.escape(fn)}\b", text):
                yield ("fail", f"{rid}:ledger-loc:{cur}::{fn}", f"{rid}: loc names {fn} in {cur}, not found there")
            continue
        at = text.count("\n", 0, d.start()) + 1
        if abs(at - line) > LINE_SLACK:
            yield ("warn", f"{rid}:ledger-line:{cur}::{fn}", f"{rid}: loc says {cur}:{line} {fn}, defined at {at}")


def owed_tests(text):
    """{test: node} for the tests a text declares owed and not in the tree."""
    return {t: m.group(2) for m in OWED_TEST.finditer(str(text)) for t in cited_tests(m.group(1))}


def check_ledger(tree):
    rows = yaml.safe_load(tree.read(LEDGER))["rows"]
    nodes = node_states(tree)
    for row in rows:
        branch = BRANCH_REF.search(str(row["loc"]))
        for field in ("evidence", "gauge", "derivation"):
            owed = owed_tests(row.get(field, ""))
            for t, node in owed.items():
                if nodes.get(node, "done") in ("done", "abandoned"):
                    yield ("fail", f"{row['id']}:ledger-owed:{t}",
                           f"{row['id']}: {field} says {t} is owed under {node}, which is not an open roadmap node")
            for t in cited_tests(row.get(field, "")):
                if t not in owed and not tree.has_test(t):
                    yield ("warn" if branch else "fail", f"{row['id']}:ledger-test:{t}",
                           f"{row['id']}: {field} cites {t}, no such test" + (" (row's loc is a branch)" if branch else ""))
        yield from check_loc(row, tree)


def node_states(tree):
    d = yaml.safe_load(tree.read("docs/roadmap/nodes.yaml"))
    return {n["id"]: n["state"] for n in d["nodes"]}


def claims_section(tree):
    """Paragraphs of CLAUDE.md that make claims about checks: the enforcement bullets, the
    engine-enforcement paragraph and the scope rules."""
    paras = re.split(r"\n\s*\n", tree.read("CLAUDE.md"))
    return [p for p in paras if re.search(r"Enforcement|enforcement|bounding test|owed", p, re.I)]


def check_claims(tree):
    nodes = node_states(tree)
    for p in claims_section(tree):
        flat = " ".join(p.split())
        for tok in re.findall(r"`([^`]+)`", flat):
            if re.fullmatch(r"[\w./-]+\.(?:rs|mjs|py|sh|yml|yaml|md)", tok):
                if not tree.exists(tok):
                    yield ("fail", f"claims:claims-path:{tok}", f"CLAUDE.md names {tok}, which does not exist")
            elif TEST_TOKEN.fullmatch(tok) and not tree.has_test(tok):
                yield ("fail", f"claims:claims-test:{tok}", f"CLAUDE.md names test {tok}, which exists in no source file")
        if re.search(r"bounding test", flat):
            for sent in re.split(r"(?<=[.;])\s", flat):
                if "bounding test" in sent and "no bounding test" not in sent and not any(TEST_TOKEN.fullmatch(t) for t in re.findall(r"`([^`]+)`", sent)):
                    key = re.sub(r"\W+", "-", sent[:40]).strip("-").lower()
                    yield ("fail", f"claims:claims-test:{key}", f"CLAUDE.md claims a bounding test but names none: {sent[:100]}")
        if re.search(r"\bowed\b", flat, re.I):
            ids = [i for i in re.findall(r"`?([a-z][a-z0-9]*(?:-[a-z0-9]+)+)`?", flat) if i in nodes]
            if not ids:
                yield ("fail", "claims:claims-owed:" + re.sub(r"\W+", "-", flat[:30]).strip("-").lower(),
                       f"CLAUDE.md says owed but names no roadmap node: {flat[:80]}")
            for i in ids:
                if nodes[i] == "done":
                    yield ("fail", f"claims:claims-owed:{i}", f"CLAUDE.md owed item points at {i}, which is done")


def parse_burndown(text, nodes, today):
    """Return ({key}, [problems]) from the burn-down file."""
    keys, bad = set(), []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not all(parts):
            bad.append(f"burn-down line {n}: want '<key> | <node> | <due YYYY-MM-DD>'")
            continue
        key, node, due = parts
        if node not in nodes:
            bad.append(f"burn-down line {n}: {node} is not a roadmap node")
        try:
            if datetime.date.fromisoformat(due) < today:
                bad.append(f"burn-down line {n}: {key} was due {due}")
        except ValueError:
            bad.append(f"burn-down line {n}: bad date {due}")
        keys.add(key)
    return keys, bad


def run(tree, burndown_text, today):
    """Return (report lines, ok)."""
    findings = list(check_ledger(tree)) + list(check_claims(tree))
    allowed, problems = parse_burndown(burndown_text, node_states(tree), today)
    out, ok = [], not problems
    out += problems
    fails = {k for lvl, k, _ in findings if lvl == "fail"}
    for lvl, k, msg in findings:
        if lvl == "warn":
            out.append(f"warn  {msg}")
        elif k in allowed:
            out.append(f"debt  {msg}")
        else:
            out.append(f"FAIL  {msg}")
            ok = False
    for k in sorted(allowed - fails):
        out.append(f"FAIL  burn-down line {k} covers no finding any more: delete it")
        ok = False
    return out, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--burndown", default=str(BURNDOWN))
    a = ap.parse_args()
    tree = Tree(a.root)
    bd = pathlib.Path(a.burndown)
    out, ok = run(tree, bd.read_text(encoding="utf-8") if bd.exists() else "", datetime.date.today())
    print("\n".join(out))
    print("ledger_check: " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
