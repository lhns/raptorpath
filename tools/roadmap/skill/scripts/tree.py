#!/usr/bin/env python3
"""Query and edit the nodes file of a tech tree.

Read:  list, show, deps, ready, running.
Write: add, delete, note, set, close. Each write changes only the target node's lines (everything else stays byte
for byte, including each line's own line end), refuses with a message, writing nothing, when the edit would ADD a
validation error under check.py's node rules (errors the file already had do not block it), and writes atomically
(through a symlink, keeping the file mode).

An edited field is rewritten whole: a comment inside its value, or after it on the same line, is lost. Comments on
their own lines between fields and between nodes stay.

The generated pages are not rebuilt; run build.py afterwards. Exit 0 ok, 1 refused or not found, 2 bad config/usage.
"""
import argparse
import collections
import datetime
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import check  # noqa: E402
import tree_config  # noqa: E402

REMOVE = object()  # a change that deletes an optional field

DATE_FIELDS = ("start", "end", "confirmed")
BOOL_FIELDS = ("overview", "diagram")
ENUM_FIELDS = ("kind", "state", "outcome", "lane")
SETTABLE = (*check.TEXT_FIELDS, *ENUM_FIELDS, *DATE_FIELDS, *BOOL_FIELDS, "queue_order",
            *check.ID_LIST_FIELDS, *check.TEXT_LIST_FIELDS)
OPTIONAL_FIELDS = set(check.OPTIONAL)  # removed, not blanked, when set to ""
FIELD_ORDER = check.FIELDS + ["plain", "notes"]
CLOSED = ("done", "abandoned")
# YAML counts these as line breaks inside a scalar, this tool's line splitting does not
SEPARATORS = ("\x85", " ", " ")


class TreeError(Exception):
    """A refusal with a message for the user (exit 1)."""


# ---------------------------------------------------------------- the file: text-level edits of one node

class NodesText:
    """The nodes file as lines, each with its own terminator. Edits replace or add whole field regions of one
    node and nothing else."""

    def __init__(self, text):
        for c in SEPARATORS:
            if c in text:
                raise TreeError(f"the nodes file contains U+{ord(c):04X}, a line separator YAML counts differently from "
                                "this tool; remove it by hand once")
        if re.search(r"\r(?!\n)", text):
            raise TreeError("the nodes file contains a lone carriage return; remove it by hand once")
        self.lines = re.findall(r"[^\n]*\n|[^\n]+", text)
        first = next((ln for ln in self.lines if ln.endswith("\n")), "\n")
        self.eol = "\r\n" if first.endswith("\r\n") else "\n"

    def render(self):
        return "".join(self.lines)

    @staticmethod
    def _eol_of(line):
        return "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""

    def _copy(self):
        out = NodesText.__new__(NodesText)
        out.lines, out.eol = list(self.lines), self.eol
        return out

    def _locate(self):
        """(root, nodes sequence or None, the `nodes` key node or None). An empty file has no root."""
        root = yaml.compose(self.render(), Loader=yaml.SafeLoader)
        if root is None:
            return None, None, None
        if isinstance(root, yaml.MappingNode):
            for k, v in root.value:
                if k.value == "nodes":
                    return root, v, k
            raise TreeError("the nodes file has no 'nodes' key")
        if isinstance(root, yaml.SequenceNode):
            return root, root, None
        raise TreeError("the nodes file is not a list of nodes")

    def _find(self, nid):
        _, seq, _ = self._locate()
        items = seq.value if isinstance(seq, yaml.SequenceNode) else []
        for idx, item in enumerate(items):
            if isinstance(item, yaml.MappingNode) and any(k.value == "id" and v.value == nid for k, v in item.value):
                return item, (items[idx + 1].start_mark.line if idx + 1 < len(items) else len(self.lines))
        raise TreeError(f"no node with id '{nid}'")

    def _trim(self, start, end, col):
        """End of a region: drop trailing blank lines and own-line comments at or left of the field column; those
        sit between fields or nodes, not in the value."""
        while end > start + 1:
            s = self.lines[end - 1].rstrip("\r\n")
            if s.strip() == "" or (s.lstrip().startswith("#") and len(s) - len(s.lstrip()) <= col):
                end -= 1
            else:
                break
        return end

    def _spans(self, item, nend):
        pairs = item.value
        col = pairs[0][0].start_mark.column
        spans = {}
        for i, (k, _) in enumerate(pairs):
            s = k.start_mark.line
            spans[k.value] = (s, self._trim(s, pairs[i + 1][0].start_mark.line if i + 1 < len(pairs) else nend, col))
        return col, spans

    def _dump(self, field, value, prefix, col):
        """Lines (no terminators) of `field: value` as YAML; the first starts with prefix, the rest are indented col."""
        body = yaml.safe_dump({field: value}, default_flow_style=False, allow_unicode=True, width=1 << 30,
                              sort_keys=False).rstrip("\n").split("\n")
        return [prefix + body[0]] + [" " * col + ln for ln in body[1:]]

    def _replace(self, s, e, bodies):
        """Lines [s, e) become bodies, using the line end of the lines they replace."""
        eol = self._eol_of(self.lines[s]) or self.eol if s < len(self.lines) else self.eol
        last = (self._eol_of(self.lines[e - 1]) if e > s else eol)  # "" only for a final line without a newline
        new = [b + eol for b in bodies]
        if new:
            new[-1] = bodies[-1] + last
        self.lines[s:e] = new

    def _insert(self, at, bodies):
        """Lines inserted before index at; a final line without a newline gets one and the file keeps ending without."""
        prev = self.lines[at - 1] if at > 0 else ""
        eol = self._eol_of(prev) or self.eol
        new = [b + eol for b in bodies]
        if at == len(self.lines) and prev and not prev.endswith("\n"):
            self.lines[at - 1] = prev + eol
            new[-1] = bodies[-1]
        self.lines[at:at] = new

    def edit(self, nid, changes):
        """Apply {field: value | REMOVE} to node nid; returns the new NodesText. Existing fields are replaced where
        they stand, new ones go after the node's last field."""
        out = self._copy()
        item, nend = out._find(nid)
        col, spans = out._spans(item, nend)
        ops = []  # (position, kind, end, bodies), applied bottom-up
        appended = []
        for f, v in changes.items():
            if f in spans:
                s, e = spans[f]
                if v is REMOVE and s == item.start_mark.line:
                    raise TreeError(f"cannot remove the first field '{f}'")
                ops.append((s, "replace", e, [] if v is REMOVE else out._dump(f, v, out.lines[s][:col], col)))
            elif v is not REMOVE:
                appended += out._dump(f, v, " " * col, col)
        if appended:
            at = max(e for _, e in spans.values())
            ops.append((at, "insert", at, appended))
        for pos, kind, e, bodies in sorted(ops, key=lambda o: (o[0], o[2]), reverse=True):
            out._replace(pos, e, bodies) if kind == "replace" else out._insert(pos, bodies)
        return out

    def append_node(self, node):
        """Add a whole node after the last one (indentation follows the first node), separated by a blank line.
        Works on an empty file, a comment-only file, `[]` and `nodes: []` / a bare `nodes:`."""
        out = self._copy()
        root, seq, key = out._locate()
        existing = isinstance(seq, yaml.SequenceNode) and seq.value
        col = seq.value[0].start_mark.column if existing else 2
        dash = max(col - 2, 0)
        block = []
        for i, (f, v) in enumerate(node.items()):
            block += out._dump(f, v, " " * dash + "- " if i == 0 else " " * col, col)
        if existing:
            while out.lines and out.lines[-1].strip() == "":
                out.lines.pop()
            out._insert(len(out.lines), [""] + block)
        elif key is not None:  # `nodes: []` or `nodes:` with nothing: keep the key, drop the empty value
            kl = key.start_mark.line
            m = re.match(r"^(\s*nodes:)", out.lines[kl])
            out._replace(kl, kl + 1, [m.group(1)])
            out._insert(kl + 1, block)
        else:
            if seq is not None:  # a bare `[]`
                out.lines[seq.start_mark.line:seq.start_mark.line + 1] = []
            while out.lines and out.lines[-1].strip() == "":
                out.lines.pop()
            out._insert(len(out.lines), block)
        return out

    def delete(self, nid):
        """Remove node nid and one blank line next to it."""
        out = self._copy()
        item, nend = out._find(nid)
        _, spans = out._spans(item, nend)
        s, e = item.start_mark.line, max(e for _, e in spans.values())
        if e < len(out.lines) and out.lines[e].strip() == "":
            e += 1
        elif s > 0 and out.lines[s - 1].strip() == "":
            s -= 1
        del out.lines[s:e]
        return out


def parse_nodes(text):
    """The node list of a nodes file text; an empty file, a bare `nodes:` and `[]` are no nodes."""
    data = yaml.safe_load(text)
    if data is None or (isinstance(data, dict) and set(data) == {"nodes"} and data["nodes"] is None):
        return []
    try:
        return build.nodes_from_data(data, "the nodes file")
    except ValueError as e:
        raise TreeError(str(e)) from None


def norm(v):
    """A value as the file would read it back (dates compare as text)."""
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    if isinstance(v, list):
        return [norm(x) for x in v]
    return v


def date_of(s):
    return datetime.date.fromisoformat(str(s))


class Tree:
    """A loaded tree: config, file text, parsed nodes."""

    def __init__(self, cfg):
        self.cfg = cfg
        try:
            self.file = NodesText(Path(cfg.nodes_path).read_bytes().decode("utf-8"))
            self.nodes = parse_nodes(self.file.render())
        except UnicodeDecodeError as e:
            raise TreeError(f"{cfg.nodes_path}: not valid UTF-8 ({e.reason})") from None
        except (OSError, yaml.YAMLError) as e:
            raise TreeError(f"{cfg.nodes_path}: {e}") from None
        for i, n in enumerate(self.nodes):
            if not isinstance(n, dict) or not isinstance(n.get("id"), str):
                raise TreeError(f"node #{i} is not a mapping with a string id; run check.py")
        self.by = {n["id"]: n for n in self.nodes}

    def get(self, nid):
        if nid not in self.by:
            raise TreeError(f"no node with id '{nid}'")
        return self.by[nid]

    def commit(self, new_file, expected):
        """Validate, check that exactly the expected nodes changed (and as intended), write atomically.

        expected: {id: ("edit", {field: value|REMOVE}) | ("add", node) | ("delete", None)}.
        Returns (warnings on the target nodes, number of errors the file already had)."""
        for _, val in expected.values():
            for v in (val or {}).values():
                for s in (v if isinstance(v, list) else [v]):
                    if isinstance(s, str):
                        for c in SEPARATORS:
                            if c in s:
                                raise TreeError(f"the text contains U+{ord(c):04X}, a line separator YAML cannot keep "
                                                "in a one-line value; use a plain space")
        text = new_file.render()
        try:
            NodesText(text)
            new_nodes = parse_nodes(text)
        except yaml.YAMLError as e:
            raise TreeError(f"the edit would make the file invalid YAML, nothing written: {e}") from None
        errors, warnings = check.validate_nodes(self.cfg, new_nodes)
        before, _ = check.validate_nodes(self.cfg, self.nodes)
        added = list((collections.Counter(errors) - collections.Counter(before)).elements())
        if added:
            raise TreeError("nothing written; the edit adds validation errors:\n  " + "\n  ".join(added))
        self.guard(new_nodes, expected)
        write_file(self.cfg.nodes_path, text)
        keep = tuple(i + ":" for i in expected)
        return [w for w in warnings if w.startswith(keep)], len(before)

    def guard(self, new_nodes, expected):
        """Only the expected nodes differ, and they hold what was asked for."""
        new_by = {n["id"]: n for n in new_nodes if isinstance(n, dict) and "id" in n}
        others_old = [n for n in self.nodes if n["id"] not in expected]
        others_new = [n for n in new_nodes if not (isinstance(n, dict) and n.get("id") in expected)]
        problem = None
        if others_old != others_new:
            problem = "other nodes would change"
        for nid, (kind, val) in expected.items():
            got = new_by.get(nid)
            if kind == "delete":
                bad = got is not None
            elif got is None:
                bad = True
            elif kind == "add":
                bad = nid in self.by or {f: norm(v) for f, v in val.items()} != {f: norm(v) for f, v in got.items()}
            else:
                want = {f: norm(v) for f, v in {**self.by[nid], **val}.items() if v is not REMOVE}
                want = {f: v for f, v in want.items() if not (f in val and val[f] is REMOVE)}
                bad = want != {f: norm(v) for f, v in got.items()}
            if bad:
                problem = f"node '{nid}' would not hold what was asked for"
        if problem:
            raise TreeError(f"internal error: {problem}; nothing written")


def write_file(path, text):
    """Atomic replace through a symlink, keeping the file's mode."""
    target = Path(os.path.realpath(path))
    fd, tmp = None, None
    try:
        try:
            mode = stat.S_IMODE(os.stat(target).st_mode)
        except OSError:
            mode = None
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            fd = None
            f.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, target)
    except OSError as e:
        if fd is not None:
            os.close(fd)
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise TreeError(f"cannot write {target}: {e.strerror or e}; nothing written") from None


# ---------------------------------------------------------------- graph helpers

def normalized(nodes):
    """build.normalize with the fields the commands read filled in, so an unchecked file still lists."""
    out = []
    for m in build.normalize(nodes):
        for f in ("title", "track", "kind", "state", "lane", "outcome", "verdict_quote", "headline"):
            m.setdefault(f, "")
        for f in ("depends_on", "replaced_by", "evidence", "folded"):
            m.setdefault(f, [])
        out.append(m)
    return out


def is_open(n):
    return n["state"] not in CLOSED


def unblocked_nodes(cfg, nodes):
    """`blocked` nodes that have prerequisites, all of them done: candidates to move to `next`. (A blocked node
    with no prerequisites is blocked for a reason the graph does not hold.)"""
    by = {n["id"]: n for n in nodes}
    return [n for n in nodes if n["state"] == "blocked" and n["depends_on"] and not check.open_prereqs(cfg, by, n)]


def dependants(nodes, nid, field="depends_on"):
    return [n for n in nodes if nid in n.get(field, [])]


# ---------------------------------------------------------------- read commands

def print_nodes(nodes, as_json=False):
    if as_json:
        print(json.dumps([jsonable(n) for n in nodes], indent=2, ensure_ascii=False))
        return
    if not nodes:
        print("(none)")
        return
    w = [max(len(str(n[k])) for n in nodes) for k in ("id", "state", "track")]
    for n in nodes:
        print(f"{n['id']:<{w[0]}}  {n['state']:<{w[1]}}  {n['track']:<{w[2]}}  {n['title']}")


def jsonable(v):
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, list):
        return [jsonable(x) for x in v]
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return v


def searchable(n):
    parts = [n["id"], n["title"], n["plain"], n["notes"], n["verdict_quote"], n["headline"], n["waiting_on"], n["order_reason"]]
    return "\n".join(parts + list(n["evidence"]) + list(n["folded"]))


def cmd_list(t, a):
    states = [s for x in (a.state or []) for s in x.split(",")]
    try:
        rx = re.compile(a.text, re.I) if a.text else None
    except re.error as e:
        raise TreeError(f"--text: not a valid regex ({e})") from None
    out = []
    for n in normalized(t.nodes):
        if (states and n["state"] not in states) or (a.open and not is_open(n)):
            continue
        if (a.track and n["track"] != a.track) or (a.lane and n["lane"] != a.lane) or (a.kind and n["kind"] != a.kind):
            continue
        if rx and not rx.search(searchable(n)):
            continue
        out.append(n)
    print_nodes(out, a.json)


def cmd_show(t, a):
    nodes = normalized(t.nodes)
    by = {n["id"]: n for n in nodes}
    n = by.get(a.id)
    if n is None:
        raise TreeError(f"no node with id '{a.id}'")
    waits = [{"id": d, "state": by[d]["state"] if d in by else "missing", "title": by[d]["title"] if d in by else ""}
             for d in n["depends_on"]]
    waited = [{"id": m["id"], "state": m["state"], "title": m["title"]} for m in dependants(nodes, a.id)]
    if a.json:
        print(json.dumps({"node": jsonable(n), "waits_on": waits, "waited_on_by": waited}, indent=2, ensure_ascii=False))
        return
    for f in FIELD_ORDER + [f for f in n if f not in FIELD_ORDER]:
        v = n.get(f)
        if f not in n or v in ("", None, []):
            continue
        if isinstance(v, list):
            print(f"{f}:")
            for x in v:
                print(f"  - {x}")
        else:
            print(f"{f}: {str(v).lower() if isinstance(v, bool) else v}")
    print("waits on:" + ("" if waits else " (nothing)"))
    for w in waits:
        print(f"  - {w['id']} [{w['state']}] {w['title']}")
    print("waited on by:" + ("" if waited else " (nothing)"))
    for w in waited:
        print(f"  - {w['id']} [{w['state']}] {w['title']}")


def cmd_deps(t, a):
    nodes = normalized(t.nodes)
    by = {n["id"]: n for n in nodes}
    if a.id not in by:
        raise TreeError(f"no node with id '{a.id}'")
    edges = {n["id"]: ([m["id"] for m in dependants(nodes, n["id"])] if a.down else [d for d in n["depends_on"] if d in by])
             for n in nodes}
    seen = set()

    def show(i, depth):
        again = i in seen and edges[i]
        print("  " * depth + f"{i} [{by[i]['state']}] {by[i]['title']}" + (" (shown above)" if again else ""))
        if again or (a.depth is not None and depth >= a.depth):
            return
        seen.add(i)
        for j in edges[i]:
            show(j, depth + 1)

    show(a.id, 0)


def cmd_ready(t, a):
    nodes = normalized(t.nodes)
    ready = [n for n in nodes if build.is_ready(t.cfg, n)]
    unb = unblocked_nodes(t.cfg, nodes)
    if a.json:
        print(json.dumps({"ready": [jsonable(n) for n in ready], "blocked_but_unblocked": [jsonable(n) for n in unb]},
                         indent=2, ensure_ascii=False))
        return
    print_nodes(ready)
    if unb:
        print("\nblocked, but every prerequisite is done (set state next):")
        print_nodes(unb)


def cmd_running(t, a):
    nodes = [n for n in normalized(t.nodes) if n["state"] == "in-progress"]
    if a.json:
        print_nodes(nodes, True)
        return
    print_nodes(nodes)
    for n in nodes:
        if n["waiting_on"]:
            print(f"  {n['id']}: waiting on {n['waiting_on']}")


# ---------------------------------------------------------------- write commands

def id_list(s):
    return [x.strip() for x in s.split(",") if x.strip()]


def coerce(field, raw):
    """The value to store for `set field raw`, or REMOVE."""
    if field in check.TEXT_FIELDS or field in ENUM_FIELDS:
        return REMOVE if raw == "" and field in OPTIONAL_FIELDS else raw
    if field in DATE_FIELDS:
        if raw == "":
            return REMOVE if field in OPTIONAL_FIELDS else ""
        try:
            return datetime.date.fromisoformat(raw)
        except ValueError:
            raise TreeError(f"{field}: '{raw}' is not a YYYY-MM-DD date") from None
    if field in BOOL_FIELDS:
        if raw.lower() not in ("true", "false"):
            raise TreeError(f"{field}: must be true or false")
        return raw.lower() == "true"
    if field == "queue_order":
        if raw == "":
            return REMOVE
        try:
            return int(raw)
        except ValueError:
            raise TreeError("queue_order must be an integer") from None
    if field in check.ID_LIST_FIELDS:
        return id_list(raw)
    if field in check.TEXT_LIST_FIELDS:
        try:
            v = json.loads(raw) if raw.strip() else []
        except ValueError:
            raise TreeError(f"{field}: give a JSON list of strings, e.g. '[\"PR #1\"]'") from None
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise TreeError(f"{field}: give a JSON list of strings")
        return v
    raise TreeError(f"cannot set '{field}' (settable: {', '.join(SETTABLE)})")


def merged(node, changes):
    """The node as it will read after the changes."""
    out = {**node, **{f: v for f, v in changes.items() if v is not REMOVE}}
    for f, v in changes.items():
        if v is REMOVE:
            out.pop(f, None)
    return out


def settle(t, node, changes, today):
    """The readiness and date rules that go with the new state, added to changes (an explicit change wins).
    `next` behind a prerequisite that is not done becomes `blocked`; in-progress gets a start; done or abandoned
    gets an end (and a start); a reopened node loses its end."""
    n = merged(node, changes)
    state = n.get("state")
    if state == "next":
        try:
            open_ = check.open_blockers(t.cfg, normalized_by(t, n), n)
        except KeyError:  # an unknown kind or a missing field: validation reports it
            open_ = []
        if open_:
            changes["state"] = state = "blocked"
            print(f"state blocked instead of next: prerequisite(s) not done: {', '.join(open_)}", file=sys.stderr)
    if state == "in-progress" and not n.get("start"):
        changes["start"] = today
    if state in CLOSED:
        end = n.get("end") or today
        changes["end"] = end
        if not n.get("start"):
            changes["start"] = end
    elif "state" in changes and node.get("state") in CLOSED and node.get("end") and "end" not in changes:
        changes["end"] = ""
    return changes


def normalized_by(t, n):
    by = {m["id"]: m for m in normalized(t.nodes)}
    by[n["id"]] = n
    n.setdefault("depends_on", [])
    return by


def effective(node, changes):
    """The changes that actually alter the node."""
    out = {}
    for f, v in changes.items():
        if v is REMOVE:
            if f in node:
                out[f] = v
        elif f not in node or norm(node[f]) != norm(v):
            out[f] = v
    return out


def append_note(existing, text, today):
    note = f"{today}: {text.strip()}"
    return f"{existing.rstrip()} {note}" if existing and existing.strip() else note


def write_edit(t, nid, changes, what):
    changes = effective(t.by[nid], changes)
    if not changes:
        print(f"{nid}: no change")
        return
    finish(t, t.file.edit(nid, changes), {nid: ("edit", changes)}, what)


def finish(t, new_file, expected, what):
    warnings, pre = t.commit(new_file, expected)
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    if pre:
        print(f"note: the file already had {pre} validation error(s) that this edit did not cause; run check.py",
              file=sys.stderr)
    print(f"{what} ({t.cfg.nodes_path.name}); run build.py to refresh the pages")


def cmd_note(t, a):
    if not a.text.strip():
        raise TreeError("the note is empty")
    n = t.get(a.id)
    write_edit(t, a.id, {"notes": append_note(n.get("notes", ""), a.text, a.today)}, f"noted on {a.id}")


def cmd_set(t, a):
    if a.field in ("id", "track"):
        raise TreeError(f"cannot set '{a.field}': ids start with the track code, so rename by adding a new node")
    n = t.get(a.id)
    changes = {a.field: coerce(a.field, a.value)}
    if a.field in ("state", "depends_on"):
        settle(t, n, changes, date_of(a.today))
    write_edit(t, a.id, changes, f"set {a.field} on {a.id}")


def cmd_close(t, a):
    n = t.get(a.id)
    today = date_of(a.today)
    for e in a.evidence or []:
        if not e.strip():
            raise TreeError("--evidence must not be empty")
    if a.end is not None and not a.end.strip():
        raise TreeError("--end must not be empty")
    evidence = list(n.get("evidence", []))
    evidence += [e for e in (a.evidence or []) if e not in evidence]
    if not evidence:
        raise TreeError("closing needs evidence: pass --evidence (a PR, commit, document)")
    changes = {"state": "done", "evidence": evidence}
    if a.end:
        changes["end"] = coerce("end", a.end)
    if a.outcome:
        changes["outcome"] = a.outcome
    if a.quote:
        changes["verdict_quote"] = a.quote
    if a.note:
        changes["notes"] = append_note(n.get("notes", ""), a.note, a.today)
    settle(t, n, changes, today)
    write_edit(t, a.id, changes, f"closed {a.id}")
    after = [dict(m, state="done") if m["id"] == a.id else m for m in normalized(t.nodes)]
    freed = [m["id"] for m in unblocked_nodes(t.cfg, after) if a.id in m["depends_on"]]
    if freed:
        print(f"now unblocked (set state next): {', '.join(freed)}")


def cmd_add(t, a):
    cfg = t.cfg
    if a.id in t.by:
        raise TreeError(f"duplicate id '{a.id}'")
    lane = a.lane or (cfg.lanes[0] if len(cfg.lanes) == 1 else None)
    if lane is None:
        raise TreeError(f"--lane is required (one of {cfg.lanes})")
    if any(not e.strip() for e in a.evidence or []):
        raise TreeError("--evidence must not be empty")
    node = {"id": a.id, "title": a.title, "track": a.track, "kind": a.kind, "state": a.state,
            "outcome": a.outcome or "unrated", "evidence": list(a.evidence or []), "verdict_quote": a.quote or "",
            "headline": "", "depends_on": id_list(a.depends or ""), "replaced_by": [], "lane": lane,
            "start": coerce("start", a.start) if a.start else "", "end": coerce("end", a.end) if a.end else "",
            "folded": [], "overview": False}
    if a.plain:
        node["plain"] = a.plain
    if a.notes:
        node["notes"] = a.notes
    if not a.outcome and a.kind in cfg.kinds and cfg.kinds[a.kind]["owner_gate"]:
        node["outcome"] = "n/a"
    settle(t, node, node, date_of(a.today))
    finish(t, t.file.append_node(node), {a.id: ("add", node)}, f"added {a.id} (state {node['state']})")


def cmd_delete(t, a):
    t.get(a.id)
    refs = {m["id"]: [f for f in check.ID_LIST_FIELDS if a.id in m.get(f, [])] for m in t.nodes if m["id"] != a.id}
    refs = {i: fs for i, fs in refs.items() if fs}
    if refs and not a.force:
        raise TreeError(f"'{a.id}' is still referenced by: " + ", ".join(f"{i} ({', '.join(fs)})" for i, fs in refs.items())
                        + "; delete those references first, or pass --force to drop them")
    new, expected = t.file, {}
    for i, fs in refs.items():
        changes = {f: [x for x in t.by[i][f] if x != a.id] for f in fs}
        new, expected[i] = new.edit(i, changes), ("edit", changes)
        print(f"dropped '{a.id}' from {', '.join(fs)} of {i}", file=sys.stderr)
    expected[a.id] = ("delete", None)
    finish(t, new.delete(a.id), expected, f"deleted {a.id}")


# ---------------------------------------------------------------- command line

COMMANDS = {"list": cmd_list, "show": cmd_show, "deps": cmd_deps, "ready": cmd_ready, "running": cmd_running,
            "add": cmd_add, "delete": cmd_delete, "note": cmd_note, "set": cmd_set, "close": cmd_close}


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=argparse.SUPPRESS, help="path of the config (default ./tech-tree.yaml)")
    common.add_argument("--today", type=build._date_arg, default=argparse.SUPPRESS,
                        help="YYYY-MM-DD used for new dates (default: today)")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, help_):
        return sub.add_parser(name, help=help_, parents=[common])

    p = add("list", "one line per node")
    p.add_argument("--state", action="append", help="state (repeat or comma-separate)")
    p.add_argument("--track")
    p.add_argument("--lane")
    p.add_argument("--kind")
    p.add_argument("--text", metavar="REGEX", help="case-insensitive search in id, title, plain, notes, quote, evidence, folded")
    p.add_argument("--open", action="store_true", help="not done or abandoned")
    p.add_argument("--json", action="store_true")
    p = add("show", "all fields of a node, what it waits on and what waits on it")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p = add("deps", "dependency tree (prerequisites; --down: dependants)")
    p.add_argument("id")
    p.add_argument("--down", action="store_true", help="dependants instead of prerequisites")
    p.add_argument("--depth", type=int)
    p = add("ready", "the Ready now list: next nodes (owner gates excluded)")
    p.add_argument("--json", action="store_true")
    p = add("running", "every in-progress node, also those waiting on something (the page's Running omits those)")
    p.add_argument("--json", action="store_true")
    p = add("add", "add a node (done nodes too: pass --evidence, and --end/--outcome/--quote)")
    p.add_argument("id")
    p.add_argument("--title", required=True)
    p.add_argument("--track", required=True)
    p.add_argument("--kind", required=True)
    p.add_argument("--lane", help="required unless the config has exactly one lane")
    p.add_argument("--plain")
    p.add_argument("--notes")
    p.add_argument("--depends", help="comma-separated prerequisite ids")
    p.add_argument("--state", default="next")
    p.add_argument("--start", help="YYYY-MM-DD")
    p.add_argument("--end", help="YYYY-MM-DD")
    p.add_argument("--evidence", action="append", help="repeat for several")
    p.add_argument("--outcome")
    p.add_argument("--quote", help="the verbatim verdict_quote the outcome is read from")
    p = add("delete", "remove a node; refused while other nodes refer to it")
    p.add_argument("id")
    p.add_argument("--force", action="store_true", help="drop the references to it from the nodes that have them")
    p = add("note", "append a dated note")
    p.add_argument("id")
    p.add_argument("text")
    p = add("set", "set one field")
    p.add_argument("id")
    p.add_argument("field")
    p.add_argument("value")
    p = add("close", "mark done with evidence")
    p.add_argument("id")
    p.add_argument("--evidence", action="append", help="repeat for several; added to the node's existing evidence")
    p.add_argument("--note")
    p.add_argument("--end", help="end date (default today)")
    p.add_argument("--outcome")
    p.add_argument("--quote", help="the verbatim verdict_quote the outcome is read from")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    tree_config.utf8_stdio()
    a.config = getattr(a, "config", Path(tree_config.DEFAULT_CONFIG))
    a.today = getattr(a, "today", None) or str(datetime.date.today())
    cfg = tree_config.load_for_cli(a.config, "tree")
    if cfg is None:
        return 2
    try:
        COMMANDS[a.cmd](Tree(cfg), a)
    except TreeError as e:
        print(f"tree: {e}", file=sys.stderr)
        return 1
    except KeyError as e:
        print(f"tree: the nodes file lacks a field or names an unknown kind ({e}); run check.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
