"""List law-ledger rows that are not OK and have no open roadmap node.

A node covers a row when its notes carry the token `ledger: <id>` (comma lists allowed).
Exit 1 when any non-OK row is uncovered. Run with build.py and check.py.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ledger = yaml.safe_load((ROOT / "docs/derivations/law-ledger.yaml").read_text(encoding="utf-8"))
rows = ledger if isinstance(ledger, list) else (ledger.get("rows") or ledger.get("laws"))
nodes = yaml.safe_load((ROOT / "docs/roadmap/nodes.yaml").read_text(encoding="utf-8"))["nodes"]

covered = set()
for n in nodes:
    if n["state"] in ("done", "abandoned"):
        continue
    for m in re.finditer(r"ledger: ([A-Z]\d\d(?:, ?[A-Z]\d\d)*)", str(n.get("notes", ""))):
        covered.update(x.strip() for x in m.group(1).split(","))

bad = [r["id"] for r in rows if (r.get("verdicts") or []) != ["OK"]]
missing = [i for i in bad if i not in covered]
print(f"ledger_cover: {len(bad)} non-OK rows, {len(bad) - len(missing)} covered by an open node")
if missing:
    print("uncovered: " + " ".join(missing))
    sys.exit(1)
