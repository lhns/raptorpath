"""Tests for tree.py, the query and edit command.

Run from the repository root: python -m unittest discover -s skills/tech-tree/scripts/tests
Set TECH_TREE_REAL_CONFIG to a real project's tech-tree.yaml to also run checks against a copy of it.
"""
import contextlib
import difflib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))
import build  # noqa: E402
import tree  # noqa: E402
import tree_config  # noqa: E402

TODAY = "2026-11-13"


def run_main(*args):
    """tree.main in-process: (code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = tree.main(list(args))
    return code, out.getvalue(), err.getvalue()


def ready_ids(out):
    """The ids in the first (Ready now) section of `ready` output."""
    return [ln.split()[0] for ln in out.split("\nblocked,")[0].splitlines() if ln.strip() and ln != "(none)"]


class Project(unittest.TestCase):
    """A temp copy of a fixture project; `self.tree` runs a command in-process."""

    fixture = HERE / "clean"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name in ("tech-tree.yaml", "nodes.yaml"):
            shutil.copyfile(self.fixture / name, self.dir / name)
        self.config = self.dir / "tech-tree.yaml"
        self.nodes_path = self.dir / "nodes.yaml"

    def tearDown(self):
        self.tmp.cleanup()

    def tree(self, *args):
        return run_main("--config", str(self.config), "--today", TODAY, *args)

    def ok(self, *args):
        code, out, err = self.tree(*args)
        self.assertEqual(code, 0, err)
        return out

    def fails(self, *args, msg=""):
        """The command exits 1 with msg on stderr and leaves the file untouched."""
        before = self.raw()
        code, out, err = self.tree(*args)
        self.assertEqual(code, 1, (out, err))
        self.assertIn(msg, err)
        self.assertEqual(self.raw(), before, "a refused write must leave the file untouched")
        return err

    def raw(self):
        return self.nodes_path.read_bytes()

    def text(self):
        """The file as text with LF line ends (a Windows checkout of the fixture may hold CRLF)."""
        return self.raw().decode("utf-8").replace(chr(13) + chr(10), chr(10))

    def nodes(self):
        return {n["id"]: n for n in build.load_nodes(self.nodes_path)}

    def ids(self, out):
        return [ln.split()[0] for ln in out.splitlines() if ln.strip() and not ln.startswith((" ", "blocked,", "(none)"))]


class ReadTests(Project):
    def test_list_filters(self):
        self.assertEqual(len(self.ids(self.ok("list"))), len(self.nodes()))
        self.assertEqual(self.ids(self.ok("list", "--state", "next")), ["data-search-index", "data-retention-policy"])
        self.assertEqual(self.ids(self.ok("list", "--state", "next", "--state", "parked")),
                         ["data-search-index", "data-retention-policy", "data-sharding"])
        self.assertEqual(self.ids(self.ok("list", "--state", "next,parked", "--track", "data")),
                         ["data-search-index", "data-retention-policy", "data-sharding"])
        self.assertEqual(self.ids(self.ok("list", "--lane", "staging", "--kind", "feature")),
                         ["data-search-index", "ops-blue-green"])
        self.assertEqual(self.ids(self.ok("list", "--text", "PER-CLIENT api key")), ["api-auth-keys"])
        open_ = self.ids(self.ok("list", "--open"))
        self.assertEqual(sorted(open_), sorted(i for i, n in self.nodes().items() if n["state"] not in ("done", "abandoned")))

    def test_list_line_and_json(self):
        first = self.ok("list", "--track", "api").splitlines()[0]
        self.assertEqual(first.split()[:3], ["api-auth-keys", "done", "api"])
        self.assertIn("Per-client API keys", first)
        data = json.loads(self.ok("list", "--track", "api", "--json"))
        self.assertEqual([n["id"] for n in data], ["api-auth-keys", "api-rate-limit", "api-graphql-gateway"])
        self.assertEqual(data[0]["start"], "2026-01-05")

    def test_show_has_waits_on_and_waited_on_by(self):
        out = self.ok("show", "data-search-index")
        self.assertIn("title: Search index rebuild", out)
        self.assertIn("waits on:\n  - data-schema-v2 [done]", out)
        self.assertIn("  - data-stale-cache [in-progress] Stale prices in the cache", out)
        self.assertIn("waited on by:\n  - data-search-index [next]", self.ok("show", "data-stale-cache"))
        j = json.loads(self.ok("show", "data-search-index", "--json"))
        self.assertEqual([w["id"] for w in j["waits_on"]], ["data-schema-v2", "data-stale-cache"])
        self.fails("show", "nope", msg="no node with id 'nope'")

    def test_deps_up_down_and_depth(self):
        up = self.ok("deps", "data-search-index").splitlines()
        self.assertEqual(up[0].split()[0], "data-search-index")
        self.assertTrue(up[1].startswith("  data-schema-v2 [done]"))
        down = self.ok("deps", "data-stale-cache", "--down").splitlines()
        self.assertEqual([ln.strip().split()[0] for ln in down], ["data-stale-cache", "data-search-index"])
        self.assertEqual(len(self.ok("deps", "data-search-index", "--depth", "0").splitlines()), 1)
        self.assertGreater(len(self.ok("deps", "data-search-index", "--depth", "1").splitlines()), 1)

    def test_running_lists_in_progress(self):
        got = self.ids(self.ok("running"))
        self.assertEqual(sorted(got), sorted(i for i, n in self.nodes().items() if n["state"] == "in-progress"))

    def test_ready_agrees_with_the_build_page_list(self):
        for fixture in (HERE / "clean", HERE / "library"):
            cfg = tree_config.load(fixture / "tech-tree.yaml")
            region = build.r_ready(cfg, build.normalize(build.load_nodes(cfg.nodes_path)), TODAY)
            shown = re.findall(r"^- `([^`]+)`", region, re.M)
            code, out, _ = run_main("--config", str(fixture / "tech-tree.yaml"), "ready")
            self.assertEqual(code, 0)
            self.assertEqual(sorted(ready_ids(out)), sorted(shown), fixture.name)
            self.assertTrue(shown)

    def test_ready_excludes_owner_gates_and_names_unblocked_nodes(self):
        out = self.ok("ready")
        self.assertNotIn("data-retention-policy", out)  # an owner decision: listed under Waiting on the owner
        self.assertNotIn("blocked,", out)
        self.ok("close", "ops-staging-deploy", "--evidence", "PR #9")
        out = self.ok("ready")
        self.assertIn("blocked, but every prerequisite is done", out)
        self.assertIn("ops-blue-green", out)


class AddTests(Project):
    def add(self, nid="ops-new", *extra, track="ops", kind="tooling"):
        lane = [] if "--lane" in extra else ["--lane", "none"]
        return self.tree("add", nid, "--title", "A new thing", "--track", track, "--kind", kind, *lane, *extra)

    def test_add_writes_a_valid_complete_node(self):
        code, out, err = self.add("ops-new", "--lane", "local", "--plain", "It's a plain sentence.",
                                  "--notes", "Done when: it's checked.", "--depends", "ops-region-choice")
        self.assertEqual(code, 0, err)
        n = self.nodes()["ops-new"]
        self.assertEqual((n["state"], n["outcome"], n["lane"], n["depends_on"]), ("next", "unrated", "local", ["ops-region-choice"]))
        self.assertEqual(n["plain"], "It's a plain sentence.")
        self.assertEqual(n["notes"], "Done when: it's checked.")
        for f in ("evidence", "folded", "replaced_by"):
            self.assertEqual(n[f], [])
        self.assertIs(n["overview"], False)

    def test_lane_is_required_when_the_config_has_several(self):
        self.fails("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", msg="--lane is required")

    def test_lane_is_implied_when_the_config_has_exactly_one(self):
        raw = yaml.safe_load(self.config.read_text(encoding="utf-8"))
        raw["lanes"], raw["queue_lane"] = ["solo"], None
        self.config.write_text(yaml.safe_dump(raw), encoding="utf-8")
        self.nodes_path.write_text("", encoding="utf-8")
        code, out, err = self.tree("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.nodes()["ops-new"]["lane"], "solo")

    def test_duplicate_id(self):
        self.fails("add", "ops-region-choice", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", msg="duplicate id")

    def test_invalid_kind(self):
        self.fails("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "banana", "--lane", "none", msg="kind 'banana' not one of")

    def test_invalid_track_lane_and_id_prefix(self):
        self.fails("add", "ops-new", "--title", "X", "--track", "zzz", "--kind", "tooling", "--lane", "none", msg="track 'zzz' not one of")
        self.fails("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "moon", msg="lane 'moon'")
        self.fails("add", "web-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", msg="id must start with its track code 'ops-'")
        self.fails("add", "ops-New_One", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", msg="kebab-case")

    def test_dangling_prerequisite(self):
        self.fails("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", "--depends", "ops-ghost",
                   msg="dangling depends_on target 'ops-ghost'")

    def test_next_with_an_in_progress_prerequisite_becomes_blocked(self):
        code, out, err = self.add("ops-new", "--depends", "ops-staging-deploy", "--state", "next")
        self.assertEqual(code, 0, err)
        self.assertIn("blocked instead of next", err)
        self.assertEqual(self.nodes()["ops-new"]["state"], "blocked")
        self.assertNotIn("ops-new", self.ids(self.ok("ready")))

    def test_state_follows_the_prerequisites(self):
        self.add("ops-a", "--depends", "ops-region-choice", "--lane", "none")
        self.add("ops-b", "--depends", "ops-cost-alerts", "--lane", "none")
        self.assertEqual([self.nodes()[i]["state"] for i in ("ops-a", "ops-b")], ["next", "blocked"])

    def test_add_then_ready_reflects_it(self):
        self.assertNotIn("ops-new", self.ids(self.ok("ready")))
        self.add("ops-new", "--depends", "ops-region-choice")
        self.assertIn("ops-new", self.ids(self.ok("ready")))
        cfg = tree_config.load(self.config)  # and so does the page's Ready now list
        region = build.r_ready(cfg, build.normalize(build.load_nodes(cfg.nodes_path)), TODAY)
        self.assertIn("`ops-new`", region)

    def test_in_progress_gets_a_start_date_and_done_is_refused(self):
        self.add("ops-new", "--state", "in-progress")
        self.assertEqual(str(self.nodes()["ops-new"]["start"]), TODAY)
        self.fails("add", "ops-old", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", "--state", "done",
                   msg="needs at least one evidence")

    def test_add_only_appends(self):
        before = self.text()
        self.add("ops-new")
        after = self.text()
        self.assertTrue(after.startswith(before.rstrip("\n")))
        self.assertTrue(after.endswith("\n"))


class NoteTests(Project):
    def notes(self, nid):
        return self.nodes()[nid].get("notes", "")

    def test_apostrophe_in_a_note(self):
        self.ok("note", "ops-cost-alerts", "Don't page at night; it's the owner's call.")
        self.assertEqual(self.notes("ops-cost-alerts"), f"{TODAY}: Don't page at night; it's the owner's call.")

    def test_doubled_apostrophe_already_in_a_note_survives_more_notes(self):
        self.ok("set", "ops-cost-alerts", "notes", "Was titled ''Old name'' before.")
        self.assertEqual(self.notes("ops-cost-alerts"), "Was titled ''Old name'' before.")
        self.ok("note", "ops-cost-alerts", "Owner's call.")
        self.ok("note", "ops-cost-alerts", "Again.")
        self.assertEqual(self.notes("ops-cost-alerts"),
                         f"Was titled ''Old name'' before. {TODAY}: Owner's call. {TODAY}: Again.")

    def test_a_note_in_the_file_already_quoted_with_doubled_apostrophes_is_read_once(self):
        text = self.nodes_path.read_text(encoding="utf-8")
        text = text.replace('  notes: "Done when: the rebuild finishes on the staging copy in under an hour."',
                            "  notes: 'the owner''s call, was ''x'''")
        self.nodes_path.write_text(text, encoding="utf-8")
        self.assertEqual(self.notes("data-search-index"), "the owner's call, was 'x'")
        self.ok("note", "data-search-index", "more")
        self.assertEqual(self.notes("data-search-index"), f"the owner's call, was 'x' {TODAY}: more")

    def test_note_appends_to_existing_and_creates_when_absent(self):
        self.ok("note", "data-search-index", "second")
        self.assertEqual(self.notes("data-search-index"),
                         f"Done when: the rebuild finishes on the staging copy in under an hour. {TODAY}: second")
        self.ok("note", "api-auth-keys", "first: one note, with a colon")
        self.assertEqual(self.notes("api-auth-keys"), f"{TODAY}: first: one note, with a colon")

    def test_odd_characters_and_empty_note(self):
        text = "quote \" and 'single', #hash, [brackets], {braces}, key: value, accents café, backslash \\"
        self.ok("note", "ops-cost-alerts", text)
        self.assertTrue(self.notes("ops-cost-alerts").endswith(text))
        self.fails("note", "ops-cost-alerts", "   ", msg="empty")
        self.fails("note", "nope", "x", msg="no node with id")


class SetTests(Project):
    def test_set_scalars_and_types(self):
        self.ok("set", "ops-cost-alerts", "title", "Cost alert emails")
        self.ok("set", "ops-cost-alerts", "overview", "true")
        self.ok("set", "ops-cost-alerts", "headline", "5: 1 it's")
        self.ok("set", "ops-cost-alerts", "waiting_on", "billing export")
        n = self.nodes()["ops-cost-alerts"]
        self.assertEqual((n["title"], n["overview"], n["headline"], n["waiting_on"]),
                         ("Cost alert emails", True, "5: 1 it's", "billing export"))
        self.ok("set", "ops-cost-alerts", "waiting_on", "")
        self.assertNotIn("waiting_on", self.nodes()["ops-cost-alerts"])

    def test_set_lists(self):
        self.ok("set", "ops-cost-alerts", "depends_on", "ops-region-choice,ops-staging-deploy")
        self.assertEqual(self.nodes()["ops-cost-alerts"]["depends_on"], ["ops-region-choice", "ops-staging-deploy"])
        self.ok("set", "ops-cost-alerts", "evidence", '["PR #1", "it\'s: a doc"]')
        self.assertEqual(self.nodes()["ops-cost-alerts"]["evidence"], ["PR #1", "it's: a doc"])
        self.fails("set", "ops-cost-alerts", "evidence", "not json", msg="JSON list")
        self.fails("set", "ops-cost-alerts", "depends_on", "ops-ghost", msg="dangling")
        self.fails("set", "ops-cost-alerts", "depends_on", "ops-cost-alerts", msg="points at itself")

    def test_rejects_unknown_and_identity_fields_and_bad_values(self):
        self.fails("set", "ops-cost-alerts", "colour", "red", msg="cannot set 'colour'")
        self.fails("set", "ops-cost-alerts", "id", "ops-x", msg="cannot set 'id'")
        self.fails("set", "ops-cost-alerts", "track", "web", msg="cannot set 'track'")
        self.fails("set", "ops-cost-alerts", "kind", "banana", msg="kind 'banana'")
        self.fails("set", "ops-cost-alerts", "lane", "moon", msg="lane 'moon'")
        self.fails("set", "ops-cost-alerts", "overview", "yes", msg="true or false")
        self.fails("set", "ops-cost-alerts", "start", "last tuesday", msg="YYYY-MM-DD")

    def test_date_rules(self):
        self.fails("set", "ops-cost-alerts", "end", "2000-01-01", msg="end is before start")
        self.fails("set", "api-auth-keys", "start", "", msg="end set without start")
        self.ok("set", "ops-cost-alerts", "start", "2026-01-01")
        self.assertEqual(str(self.nodes()["ops-cost-alerts"]["start"]), "2026-01-01")

    def test_outcome_needs_a_quote_and_abandoned_needs_an_outcome(self):
        self.fails("set", "data-schema-v2", "outcome", "mixed", msg="needs a verdict_quote")
        self.ok("set", "data-schema-v2", "verdict_quote", "Merged; a mixed result.")
        self.ok("set", "data-schema-v2", "outcome", "mixed")
        self.fails("set", "ops-cost-alerts", "state", "abandoned", msg="needs outcome dead-end or superseded")
        self.fails("set", "data-schema-v2", "outcome", "superseded", msg="needs a non-empty replaced_by")

    def test_state_done_needs_evidence_and_fills_the_end_date(self):
        self.fails("set", "ops-cost-alerts", "state", "done", msg="needs at least one evidence")
        self.ok("set", "ops-cost-alerts", "evidence", '["PR #3"]')
        self.ok("set", "ops-cost-alerts", "state", "done")
        n = self.nodes()["ops-cost-alerts"]
        self.assertEqual((n["state"], str(n["end"])), ("done", TODAY))

    def test_state_in_progress_sets_the_start_date(self):
        self.ok("set", "data-sharding", "state", "in-progress")
        n = self.nodes()["data-sharding"]
        self.assertEqual((n["state"], str(n["start"])), ("in-progress", TODAY))

    def test_next_with_an_in_progress_prerequisite_becomes_blocked(self):
        code, out, err = self.tree("set", "ops-blue-green", "state", "next")
        self.assertEqual(code, 0, err)
        self.assertIn("blocked instead of next", err)
        self.assertEqual(self.nodes()["ops-blue-green"]["state"], "blocked")
        # the same for a prerequisite added to a next node
        code, out, err = self.tree("set", "data-search-index", "depends_on", "ops-cost-alerts")
        self.assertEqual(code, 0, err)
        self.assertIn("blocked instead of next", err)
        self.assertEqual(self.nodes()["data-search-index"]["state"], "blocked")

    def test_next_stays_next_when_prerequisites_are_done(self):
        self.ok("set", "ops-blue-green", "depends_on", "ops-region-choice")
        self.ok("set", "ops-blue-green", "state", "next")
        self.assertEqual(self.nodes()["ops-blue-green"]["state"], "next")

    def test_queue_order_rules(self):
        self.fails("set", "ops-blue-green", "queue_order", "2", msg="queue_order 2 already used by data-search-index")
        self.fails("set", "ops-blue-green", "queue_order", "two", msg="queue_order must be an integer")
        self.ok("set", "ops-blue-green", "queue_order", "9")
        self.assertEqual(self.nodes()["ops-blue-green"]["queue_order"], 9)
        self.ok("set", "ops-blue-green", "queue_order", "")
        self.assertNotIn("queue_order", self.nodes()["ops-blue-green"])

    def test_queue_order_needs_a_queue_lane_in_the_config(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("tech-tree.yaml", "nodes.yaml"):
                shutil.copyfile(HERE / "library" / name, Path(d) / name)
            code, _, err = run_main("--config", str(Path(d) / "tech-tree.yaml"), "set", "core-api-freeze", "queue_order", "1")
        self.assertEqual(code, 1)
        self.assertIn("config has no queue_lane", err)


class CloseTests(Project):
    def test_close_sets_state_end_evidence_and_note(self):
        out = self.ok("close", "ops-cost-alerts", "--evidence", "PR #77", "--evidence", "docs/alerts.md",
                      "--note", "Shipped; it's live.")
        n = self.nodes()["ops-cost-alerts"]
        self.assertEqual((n["state"], str(n["end"])), ("done", TODAY))
        self.assertEqual(n["evidence"], ["PR #77", "docs/alerts.md"])
        self.assertTrue(n["notes"].endswith(f"{TODAY}: Shipped; it's live."))
        self.assertIn("closed ops-cost-alerts", out)

    def test_close_keeps_existing_evidence_and_start_and_takes_an_end_date(self):
        self.ok("close", "api-auth-keys", "--evidence", "extra", "--end", "2026-02-01")
        n = self.nodes()["api-auth-keys"]
        self.assertEqual(n["evidence"], ["PR #101", "extra"])
        self.assertEqual((str(n["start"]), str(n["end"])), ("2026-01-05", "2026-02-01"))

    def test_close_needs_evidence(self):
        self.fails("close", "ops-cost-alerts", msg="needs evidence")

    def test_close_with_an_outcome_needs_the_quote(self):
        self.fails("close", "ops-cost-alerts", "--evidence", "PR #1", "--outcome", "successful", msg="needs a verdict_quote")
        self.ok("close", "ops-cost-alerts", "--evidence", "PR #1", "--outcome", "successful", "--quote", "Merged; works.")
        self.assertEqual(self.nodes()["ops-cost-alerts"]["outcome"], "successful")

    def test_close_reports_the_dependants_it_unblocks(self):
        out = self.ok("close", "ops-staging-deploy", "--evidence", "PR #5")
        self.assertIn("now unblocked (set state next): ops-blue-green", out)

    def test_close_fills_a_missing_start(self):
        self.ok("set", "data-stale-cache", "start", "")
        self.ok("close", "data-stale-cache", "--evidence", "PR #5")
        n = self.nodes()["data-stale-cache"]
        self.assertEqual((str(n["start"]), str(n["end"])), (TODAY, TODAY))


class WriteDiscipline(Project):
    def assert_only_block_changed(self, before, nid):
        a = before.splitlines(keepends=True)
        b = self.text().splitlines(keepends=True)
        start = next(i for i, ln in enumerate(a) if ln.rstrip() == f"- id: {nid}")
        end = next((i for i in range(start + 1, len(a)) if a[i].startswith("- id:")), len(a))
        ops = [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
        self.assertTrue(ops)
        for tag, i1, i2, _, _ in ops:
            self.assertTrue(start <= i1 and i2 <= end, f"change outside {nid}: {tag} lines {i1}-{i2}")

    def test_every_write_leaves_all_other_lines_byte_identical(self):
        cases = [("note", "ops-cost-alerts", "A note"),
                 ("set", "ops-cost-alerts", "title", "New title"),
                 ("set", "data-search-index", "notes", "multi word: with colon"),
                 ("set", "ops-cost-alerts", "overview", "true"),
                 ("set", "ops-cost-alerts", "evidence", '["x"]'),
                 ("set", "api-rate-limit", "folded", '["a", "b"]'),
                 ("close", "ops-cost-alerts", "--evidence", "PR #1", "--note", "done"),
                 ("set", "data-sharding", "state", "in-progress")]
        for args in cases:
            with self.subTest(args=args):
                before = self.text()
                self.ok(*args)
                self.assert_only_block_changed(before, args[1])

    def test_first_and_last_nodes_keep_the_blank_lines_between_nodes(self):
        for nid in ("api-auth-keys", "ops-cost-alerts"):
            before = self.text()
            self.ok("note", nid, "edge")
            self.assert_only_block_changed(before, nid)
            self.assertGreater(before.count("\n\n"), 5)
            self.assertEqual(before.count("\n\n"), self.text().count("\n\n"))

    def test_crlf_file_stays_crlf(self):
        text = self.text().replace("\n", "\r\n")
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.ok("note", "ops-cost-alerts", "crlf")
        raw = self.raw().decode("utf-8")
        self.assertNotRegex(raw, r"(?<!\r)\n")
        self.assertIn("crlf", raw)

    def test_bare_list_file_without_a_nodes_key(self):
        self.nodes_path.write_text(yaml.safe_dump(list(self.nodes().values()), allow_unicode=True, sort_keys=False),
                                   encoding="utf-8")
        before = self.text()
        self.ok("note", "ops-cost-alerts", "bare")
        self.assert_only_block_changed(before, "ops-cost-alerts")
        self.ok("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none")
        self.assertIn("ops-new", self.nodes())

    def test_comments_survive(self):
        text = self.text()
        text = "# a header comment\n" + text.replace("- id: ops-cost-alerts", "# comment between nodes\n- id: ops-cost-alerts")
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.ok("note", "ops-cost-alerts", "x")
        self.ok("set", "ops-region-choice", "title", "Hosting region now")
        after = self.text()
        self.assertIn("# a header comment\n", after)
        self.assertIn("# comment between nodes\n- id: ops-cost-alerts", after)

    def test_a_failed_write_leaves_no_temp_file(self):
        self.fails("set", "ops-cost-alerts", "state", "done", msg="evidence")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["nodes.yaml", "tech-tree.yaml"])

    def test_errors_the_file_already_had_do_not_block_an_edit_that_adds_none(self):
        text = self.text().replace("depends_on: [ops-staging-deploy]", "depends_on: [ops-ghost]")
        self.nodes_path.write_text(text, encoding="utf-8")
        code, out, err = self.tree("note", "ops-cost-alerts", "x")
        self.assertEqual(code, 0, err)
        self.assertIn("already had 1 validation error", err)

    def test_an_edit_that_adds_an_error_is_refused_with_the_added_error(self):
        text = self.text().replace("depends_on: [ops-staging-deploy]", "depends_on: [ops-ghost]")
        self.nodes_path.write_text(text, encoding="utf-8")
        err = self.fails("set", "ops-cost-alerts", "depends_on", "ops-nope", msg="the edit adds validation errors")
        self.assertIn("ops-nope", err)
        self.assertNotIn("ops-ghost", err)

    def test_edits_then_build_and_check_pass(self):
        import check
        self.ok("add", "ops-new", "--title", "A new thing", "--track", "ops", "--kind", "tooling", "--lane", "none",
                "--plain", "It's new.", "--depends", "ops-region-choice")
        self.ok("note", "ops-new", "Owner's note")
        self.ok("close", "ops-new", "--evidence", "PR #1", "--outcome", "successful", "--quote", "Merged; works.")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(["--config", str(self.config), "--today", TODAY]), 0)
            self.assertEqual(check.main(["--config", str(self.config)]), 0)

    def test_bad_config_is_exit_2(self):
        self.config.write_text("tracks: 3\n", encoding="utf-8")
        self.assertEqual(self.tree("list")[0], 2)


class AddMoreTests(Project):
    def add(self, nid, *extra, kind="tooling", lane="none"):
        return self.tree("add", nid, "--title", "A new thing", "--track", nid.split("-")[0], "--kind", kind,
                         *(["--lane", lane] if lane else []), *extra)

    def test_add_to_every_kind_of_empty_file(self):
        raw = yaml.safe_load(self.config.read_text(encoding="utf-8"))
        raw["lanes"], raw["queue_lane"] = ["solo"], None
        self.config.write_text(yaml.safe_dump(raw), encoding="utf-8")
        for text in ("", "\n", "# only a comment\n", "[]\n", "nodes: []\n", "nodes:\n", "nodes: [] # none yet\n",
                     "# header\nnodes: []\n"):
            with self.subTest(text=text):
                self.nodes_path.write_text(text, encoding="utf-8")
                self.assertEqual(self.add("ops-one", lane=None)[0], 0)
                self.assertEqual(self.add("ops-two", "--depends", "ops-one", lane=None)[0], 0)
                self.assertEqual(list(self.nodes()), ["ops-one", "ops-two"])
                self.assertIn("\n\n- id: ops-two", self.text())
                if text.startswith("#"):
                    self.assertTrue(self.text().startswith(text.split("\n")[0] + "\n"))

    def test_add_a_finished_node_in_one_call(self):
        code, out, err = self.add("ops-hist", "--state", "done", "--start", "2026-01-02", "--end", "2026-01-09",
                                  "--evidence", "PR #4", "--evidence", "docs/x.md", "--outcome", "successful",
                                  "--quote", "Merged; works.")
        self.assertEqual(code, 0, err)
        n = self.nodes()["ops-hist"]
        self.assertEqual((n["state"], n["evidence"], n["outcome"], str(n["start"]), str(n["end"])),
                         ("done", ["PR #4", "docs/x.md"], "successful", "2026-01-02", "2026-01-09"))
        self.assertIn("\n  end: 2026-01-09\n", self.text())  # a bare date, not a quoted string

    def test_done_without_a_start_gets_one_and_without_evidence_is_refused(self):
        self.add("ops-hist", "--state", "done", "--evidence", "PR #4", "--end", "2026-01-09")
        self.assertEqual(str(self.nodes()["ops-hist"]["start"]), "2026-01-09")
        self.fails("add", "ops-bad", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none", "--state", "done",
                   msg="needs at least one evidence")
        self.fails("add", "ops-bad", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none",
                   "--state", "done", "--evidence", " ", msg="--evidence must not be empty")

    def test_an_owner_gate_kind_always_gets_outcome_na(self):
        self.add("ops-gate-a", kind="owner-decision", lane="owner")
        self.add("ops-gate-b", "--state", "done", "--evidence", "docs/d.md", kind="owner-decision", lane="owner")
        self.assertEqual([self.nodes()[i]["outcome"] for i in ("ops-gate-a", "ops-gate-b")], ["n/a", "n/a"])

    def test_readiness_exemptions_follow_the_config(self):
        # a defect (rated: false) and an owner gate may be next behind an open prerequisite; a defect prerequisite
        # (blocks: false) does not hold a feature back
        self.add("ops-d", "--depends", "ops-staging-deploy", kind="defect")
        self.add("ops-g", "--depends", "ops-staging-deploy", kind="owner-decision", lane="owner")
        self.add("ops-f", "--depends", "data-stale-cache", kind="feature")
        self.assertEqual([self.nodes()[i]["state"] for i in ("ops-d", "ops-g", "ops-f")], ["next", "next", "next"])
        self.add("ops-h", "--depends", "ops-staging-deploy", kind="feature")
        self.assertEqual(self.nodes()["ops-h"]["state"], "blocked")

    def test_set_start_is_written_as_a_bare_date(self):
        self.ok("set", "ops-cost-alerts", "start", "2026-01-01")
        self.assertIn("\n  start: 2026-01-01\n", self.text())


class DeleteTests(Project):
    def test_delete_an_unreferenced_node_leaves_the_rest_byte_identical(self):
        before = self.raw()
        self.ok("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none")
        self.ok("delete", "ops-new")
        self.assertEqual(self.text(), before.decode("utf-8").replace("\r\n", "\n").rstrip("\n") + "\n")

    def test_delete_a_middle_node_removes_its_lines_and_one_blank_line(self):
        before = self.text()
        self.ok("delete", "ops-cost-alerts")
        self.assertNotIn("ops-cost-alerts", self.text())
        self.assertIn("ops-cost-alerts", before)
        self.assertEqual(self.text().count("- id:"), before.count("- id:") - 1)
        self.ok("delete", "api-rate-limit")
        self.assertNotIn("\n\n\n", self.text())

    def test_delete_is_refused_while_referenced_and_names_the_referrers(self):
        err = self.fails("delete", "data-stale-cache", msg="still referenced by")
        self.assertIn("data-search-index (depends_on)", err)
        self.assertIn("data-cache-layer (qualified_by)", err)
        self.fails("delete", "nope", msg="no node with id")

    def test_delete_force_drops_the_references(self):
        code, out, err = self.tree("delete", "data-stale-cache", "--force")
        self.assertEqual(code, 0, err)
        nodes = self.nodes()
        self.assertNotIn("data-stale-cache", nodes)
        self.assertEqual(nodes["data-search-index"]["depends_on"], ["data-schema-v2"])
        self.assertEqual(nodes["data-cache-layer"]["qualified_by"], [])
        self.assertIn("dropped 'data-stale-cache' from depends_on of data-search-index", err)

    def test_delete_force_still_refuses_when_dropping_a_reference_breaks_a_rule(self):
        self.fails("delete", "web-image-cdn", "--force", msg="needs a non-empty replaced_by")

    def test_deleting_every_node_leaves_a_file_add_still_works_on(self):
        self.nodes_path.write_text("nodes:\n", encoding="utf-8")
        self.ok("add", "ops-one", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none")
        self.ok("delete", "ops-one")
        self.assertEqual(self.nodes_path.read_text(encoding="utf-8").strip(), "nodes:")
        self.ok("add", "ops-two", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none")
        self.assertEqual(list(self.nodes()), ["ops-two"])


class CommentTests(Project):
    """Own-line comments at the field column belong to the file, not to the field above them."""

    def prepare(self):
        text = self.text()
        text = text.replace('  plain: "Email when the monthly cloud bill passes a set limit."\n',
                            '  # before plain\n  plain: "Email when the monthly cloud bill passes a set limit."\n'
                            '  # after plain, the last field\n')
        self.nodes_path.write_bytes(text.encode("utf-8"))
        return text

    def test_comment_after_the_last_field_survives_an_edit_of_it(self):
        self.prepare()
        self.ok("set", "ops-cost-alerts", "plain", "Changed.")
        t = self.text()
        self.assertIn("  # before plain\n  plain: Changed.\n  # after plain, the last field\n", t)

    def test_comment_between_fields_survives_an_edit_of_the_field_before_it(self):
        text = self.text().replace('  overview: false\n  plain: "Email', '  overview: false\n  # about plain\n  plain: "Email')
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.ok("set", "ops-cost-alerts", "overview", "true")
        self.assertIn("  overview: true\n  # about plain\n  plain:", self.text())

    def test_comments_before_and_after_notes_survive_an_edit_of_notes(self):
        text = self.text().replace('limit."\n', 'limit."\n  # before notes\n  notes: "n1"\n  # after notes\n')
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.ok("note", "ops-cost-alerts", "second")
        t = self.text().split("- id: ops-cost-alerts")[1]
        self.assertEqual((t.count("# before notes"), t.count("# after notes")), (1, 1))
        self.assertLess(t.index("# before notes"), t.index("  notes:"))
        self.assertLess(t.index("  notes:"), t.index("# after notes"))
        self.assertTrue(self.nodes()["ops-cost-alerts"]["notes"].endswith("second"))

    def test_a_new_field_lands_before_trailing_comments(self):
        self.prepare()
        self.ok("note", "ops-cost-alerts", "first")
        t = self.text().split("- id: ops-cost-alerts")[1]
        self.assertLess(t.index("  notes:"), t.index("# after plain, the last field"))

    def test_a_comment_on_the_edited_line_itself_is_lost(self):
        text = self.text().replace('  overview: false\n', '  overview: false  # keep this?\n')
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.ok("set", "ops-cost-alerts", "overview", "true")
        mine = self.text().split("- id: ops-cost-alerts")[1]
        self.assertNotIn("keep this?", mine)
        self.assertIn("  overview: true\n", mine)
        self.assertGreater(self.text().count("keep this?"), 0)  # the other nodes keep theirs

    def test_multi_line_folded_notes_are_replaced_whole(self):
        text = self.text().replace('  overview: false\n', '  overview: false\n  notes: >\n    one two\n    three four\n    five six\n    seven\n')
        self.nodes_path.write_bytes(text.encode("utf-8"))
        before = self.text()
        self.ok("note", "ops-cost-alerts", "more")
        self.assertTrue(self.nodes()["ops-cost-alerts"]["notes"].startswith("one two three four five six seven"))
        after = self.text()
        self.assertEqual(before.split("  notes: >")[0], after.split("  notes:")[0])
        self.assertTrue(after.split("\n  plain:")[1].startswith(" "))


class TextInputTests(Project):
    def test_line_separators_in_input_are_refused(self):
        for c in (" ", " ", "\x85"):
            with self.subTest(c=hex(ord(c))):
                self.fails("note", "ops-cost-alerts", f"a{c}b", msg=f"U+{ord(c):04X}")
                self.fails("set", "ops-cost-alerts", "plain", f"a{c}b", msg=f"U+{ord(c):04X}")
                self.fails("add", "ops-new", "--title", f"a{c}b", "--track", "ops", "--kind", "tooling", "--lane", "none",
                           msg=f"U+{ord(c):04X}")

    def test_a_file_that_already_holds_one_is_refused_with_a_message(self):
        text = self.text().replace("Email when", "Email when")
        self.nodes_path.write_bytes(text.encode("utf-8"))
        self.fails("note", "ops-cost-alerts", "x", msg="U+2028")
        self.assertEqual(self.tree("list")[0], 1)

    def test_the_edit_is_read_back_and_must_hold_what_was_asked(self):
        with mock.patch.object(tree.NodesText, "_dump", lambda self, f, v, prefix, col: [prefix + f + ": WRONG"]):
            self.fails("note", "ops-cost-alerts", "x", msg="would not hold what was asked for")

    def test_an_edit_that_changes_another_node_is_refused(self):
        orig = tree.NodesText.edit

        def sneaky(self, nid, changes):
            out = orig(self, nid, changes)
            out.lines = [ln.replace("Per-key rate limiting", "Sneaky") for ln in out.lines]
            return out

        with mock.patch.object(tree.NodesText, "edit", sneaky):
            self.fails("note", "ops-cost-alerts", "x", msg="other nodes would change")


class RobustnessTests(Project):
    def test_messages_not_tracebacks(self):
        self.fails("list", "--text", "(", msg="not a valid regex")
        self.nodes_path.write_bytes(b"\xff\xfe nodes")
        code, out, err = self.tree("list")
        self.assertEqual(code, 1)
        self.assertIn("not valid UTF-8", err)
        self.nodes_path.write_text("nodes:\n- 3\n- title: no id\n", encoding="utf-8")
        code, out, err = self.tree("list")
        self.assertEqual((code, "not a mapping with a string id" in err), (1, True))
        self.nodes_path.write_text("a: [", encoding="utf-8")
        self.assertEqual(self.tree("list")[0], 1)

    def test_a_node_without_a_lane_does_not_break_list_filters(self):
        text = self.text().replace("  lane: local\n", "", 1)
        self.nodes_path.write_bytes(text.encode("utf-8"))
        code, out, err = self.tree("list", "--lane", "staging")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.tree("list")[0], 0)

    def test_a_failed_replace_is_a_message_and_leaves_no_temp_file(self):
        before = self.raw()
        with mock.patch("os.replace", side_effect=OSError(13, "Permission denied")):
            code, out, err = self.tree("note", "ops-cost-alerts", "x")
        self.assertEqual(code, 1)
        self.assertIn("cannot write", err)
        self.assertEqual(self.raw(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["nodes.yaml", "tech-tree.yaml"])

    def test_writes_go_through_a_symlink(self):
        real = self.dir / "real.yaml"
        real.write_bytes(self.raw())
        self.nodes_path.unlink()
        try:
            os.symlink(real, self.nodes_path)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self.ok("note", "ops-cost-alerts", "via link")
        self.assertTrue(self.nodes_path.is_symlink())
        self.assertIn("via link", real.read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "file modes are POSIX")
    def test_the_file_mode_is_kept(self):
        os.chmod(self.nodes_path, 0o640)
        self.ok("note", "ops-cost-alerts", "x")
        self.assertEqual(os.stat(self.nodes_path).st_mode & 0o777, 0o640)


class ByteDiscipline(Project):
    def hunks(self, before):
        a, b = before.splitlines(keepends=True), self.raw().splitlines(keepends=True)
        return [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"], a, b

    def test_mixed_line_ends_are_kept_line_by_line(self):
        lf = self.text().split("\n")
        head, tail = lf[:40], lf[40:]  # the first nodes CRLF, the rest LF
        self.nodes_path.write_bytes(("\r\n".join(head) + "\r\n" + "\n".join(tail)).encode("utf-8"))
        before = self.raw()
        self.ok("note", "ops-cost-alerts", "tail node")
        ops, a, b = self.hunks(before)
        self.assertEqual(len(ops), 1)
        self.assertTrue(all(ln.endswith(b"\n") and not ln.endswith(b"\r\n") for ln in b[ops[0][3]:ops[0][4]]))
        before = self.raw()
        self.ok("note", "api-auth-keys", "head node")
        ops, a, b = self.hunks(before)
        self.assertEqual(len(ops), 1)
        self.assertTrue(all(ln.endswith(b"\r\n") for ln in b[ops[0][3]:ops[0][4]]))

    def test_a_file_without_a_final_newline_keeps_ending_that_way(self):
        self.nodes_path.write_bytes(self.text().rstrip("\n").encode("utf-8"))
        self.ok("note", "ops-cost-alerts", "tail")
        self.assertFalse(self.raw().endswith(b"\n"))
        self.ok("add", "ops-new", "--title", "X", "--track", "ops", "--kind", "tooling", "--lane", "none")
        self.assertIn("ops-new", self.nodes())

    def test_reopening_a_finished_node_clears_its_end(self):
        self.ok("set", "data-cache-layer", "state", "next")
        n = self.nodes()["data-cache-layer"]
        self.assertEqual((n["state"], n["end"]), ("next", ""))
        self.ok("set", "web-skeleton-loader", "state", "parked")  # abandoned: also has an end
        self.assertEqual(self.nodes()["web-skeleton-loader"]["end"], "")

    def test_close_writes_only_the_fields_it_changes(self):
        before = self.raw()
        self.ok("close", "api-auth-keys", "--evidence", "extra")
        ops, a, b = self.hunks(before)
        self.assertEqual(len(ops), 1)
        self.assertEqual(a[ops[0][1]:ops[0][2]], [b'  evidence: ["PR #101"]\r\n' if b"\r\n" in before else b'  evidence: ["PR #101"]\n'])

    def test_closing_a_finished_node_with_its_own_evidence_changes_nothing(self):
        before = self.raw()
        out = self.ok("close", "api-auth-keys", "--evidence", "PR #101")
        self.assertIn("no change", out)
        self.assertEqual(self.raw(), before)

    def test_close_rejects_empty_evidence_and_end(self):
        self.fails("close", "ops-cost-alerts", "--evidence", "", msg="--evidence must not be empty")
        self.fails("close", "ops-cost-alerts", "--evidence", "PR #1", "--end", "", msg="--end must not be empty")

    def test_ready_does_not_suggest_a_blocked_node_without_prerequisites(self):
        self.ok("set", "ops-blue-green", "depends_on", "")
        self.assertEqual(self.nodes()["ops-blue-green"]["state"], "blocked")
        self.assertNotIn("ops-blue-green", self.ok("ready"))


@unittest.skipUnless(os.environ.get("TECH_TREE_REAL_CONFIG"), "set TECH_TREE_REAL_CONFIG to a real tech-tree.yaml")
class RealTreeTests(unittest.TestCase):
    def test_ready_matches_build_and_a_write_touches_one_block(self):
        src = Path(os.environ["TECH_TREE_REAL_CONFIG"])
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            shutil.copyfile(tree_config.load(src).nodes_path, d / "nodes.yaml")
            raw = yaml.safe_load(src.read_text(encoding="utf-8"))
            raw["nodes"] = "nodes.yaml"
            (d / "tech-tree.yaml").write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
            cfg = tree_config.load(d / "tech-tree.yaml")
            nodes = build.load_nodes(cfg.nodes_path)
            shown = re.findall(r"^- `([^`]+)`", build.r_ready(cfg, build.normalize(nodes), TODAY), re.M)
            code, out, _ = run_main("--config", str(cfg.path), "ready")
            self.assertEqual((code, sorted(ready_ids(out))), (0, sorted(shown)))
            path = d / "nodes.yaml"
            raw_nodes = path.read_bytes().decode("utf-8").splitlines(keepends=True)
            # a node whose block holds a multi-line value if there is one, else one in the middle
            multi = [i for i, ln in enumerate(raw_nodes) if re.match(r"^  \w+: [>|]", ln)]
            starts = [i for i, ln in enumerate(raw_nodes) if ln.startswith("- id: ")]
            first = starts[len(starts) // 2] if not multi else max(s for s in starts if s <= multi[0])
            target = raw_nodes[first][len("- id: "):].strip()
            end = next((s for s in starts if s > first), len(raw_nodes))
            before = path.read_bytes()
            for args in (("note", target, "Owner's \"call\": it's 'fine'."), ("set", target, "overview", "true")):
                self.assertEqual(run_main("--config", str(cfg.path), "--today", TODAY, *args)[0], 0, args)
            a, b = before.splitlines(keepends=True), path.read_bytes().splitlines(keepends=True)
            ops = [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
            self.assertTrue(ops)
            for _, i1, i2, _, _ in ops:
                self.assertTrue(first <= i1 and i2 <= end, f"change outside {target}")
            self.assertEqual(self.reparsed_others(path, before, target), True)

    @staticmethod
    def reparsed_others(path, before, target):
        old = {n["id"]: n for n in tree.parse_nodes(before.decode("utf-8"))}
        new = {n["id"]: n for n in tree.parse_nodes(path.read_bytes().decode("utf-8"))}
        return old.keys() == new.keys() and all(old[i] == new[i] for i in old if i != target)


if __name__ == "__main__":
    unittest.main()
