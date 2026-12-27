#!/usr/bin/env python3
"""Fast tests of the CI checkers, each shown red on a bad fixture and green on a good one:
the flake rule (ADR-0080), the shed-site rule (coverage_by_row.py), the expected-failure
scanner and verdict, the ledger and CLAUDE.md claims check (ledger_check.py). Run: python tools/ci/test_ci_tools.py (needs pyyaml, as coverage_by_row does)."""
import datetime
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coverage_by_row as cov  # noqa: E402
import expected_failure as ef  # noqa: E402
import flake_rule as fr  # noqa: E402
import ledger_check as lc  # noqa: E402

Q = "# c\nslow_timing_test | alice | timing bound, diagnosed in status 12\n"


class FlakeRule(unittest.TestCase):
    def test_failure_outside_quarantine_fails(self):  # red
        out, bad = fr.report(["net::tests::flaky_one [cargo test -p x]"], fr.parse_quarantine(Q))
        self.assertTrue(bad)
        self.assertIn("FAIL  net::tests::flaky_one", out)

    def test_one_failure_in_many_runs_still_fails(self):  # the old rule passed it on a re-run
        lines = ["t_a [c]"]  # failed once in 30 runs, passed the other 29
        _, bad = fr.report(lines, {}, runs=30)
        self.assertTrue(bad)

    def test_quarantined_failure_passes_and_is_listed(self):  # green
        out, bad = fr.report(["net::tests::slow_timing_test [c]"], fr.parse_quarantine(Q))
        self.assertFalse(bad)
        self.assertIn("QUARANTINED", out)
        self.assertIn("alice", out)

    def test_no_failures_green(self):
        self.assertFalse(fr.report([], {})[1])

    def test_quarantine_needs_owner_and_reason(self):
        for bad in ("t | alice\n", "t | | reason\n", "t\n"):
            with self.assertRaises(ValueError):
                fr.parse_quarantine(bad)

    def test_shipped_quarantine_parses(self):
        fr.parse_quarantine(fr.DEFAULT_Q.read_text(encoding="utf-8"))

    def test_suffix_match_is_on_a_path_boundary(self):
        q = fr.parse_quarantine(Q)
        self.assertTrue(fr.is_quarantined("a::b::slow_timing_test", q))
        self.assertFalse(fr.is_quarantined("a::not_slow_timing_test", q))

    def test_pass_counts(self):
        rows = fr.pass_table(["t [c] ok"] * 29 + ["t [c] FAILED", "u [c] ok"], 30)
        self.assertEqual(rows, [("t", "c", 29, 1), ("u", "c", 1, 0)])

    def test_quarantine_exit_after_n_clean_runs(self):  # ADR-0080 decision 3
        q = fr.parse_quarantine(Q)
        P = lambda ok, bad, name="a::slow_timing_test": [f"{name} [c] ok"] * ok + [f"{name} [c] FAILED"] * bad
        self.assertEqual(fr.exit_status(P(30, 0), q, 30), {"slow_timing_test": "EXIT-ELIGIBLE"})
        self.assertEqual(fr.exit_status(P(29, 0), q, 30), {"slow_timing_test": "STAYS (29/30 clean runs)"})
        self.assertEqual(fr.exit_status(P(30, 1), q, 30), {"slow_timing_test": "STAYS (failed 1x)"})  # one failure sends it back
        self.assertEqual(fr.exit_status(P(30, 0, "a::other"), q, 30), {"slow_timing_test": "STAYS (no runs: the repeat job must run it with --include-ignored)"})

    def test_cli_exit_report_is_informational(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "q.txt").write_text(Q)
            (d / "p.txt").write_text("a::slow_timing_test [c] ok\n" * 30)
            r = subprocess.run([sys.executable, str(HERE / "flake_rule.py"), "--quarantine", str(d / "q.txt"), "--passes", str(d / "p.txt"),
                                "--runs", "30", "--exit-after", "30"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertIn("EXIT-ELIGIBLE  slow_timing_test", r.stdout)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "q.txt").write_text(Q)
            (d / "f_bad.txt").write_text("other_test [c]\n")
            (d / "f_ok.txt").write_text("slow_timing_test [c]\n")
            run = lambda f: subprocess.run([sys.executable, str(HERE / "flake_rule.py"), "--quarantine", str(d / "q.txt"), "--failures", str(d / f)],
                                           capture_output=True).returncode
            self.assertEqual((run("f_bad.txt"), run("f_ok.txt")), (1, 0))
            chk = lambda n: subprocess.run([sys.executable, str(HERE / "flake_rule.py"), "--quarantine", str(d / "q.txt"), "--check", n]).returncode
            self.assertEqual((chk("slow_timing_test"), chk("other_test")), (0, 1))


def site(line=10, hits=None, reason=None):
    return {"desc": "d", "miss_reason": reason, "line": line, "by_group": hits or {}}


class ShedSiteRule(unittest.TestCase):
    G = ["a", "b"]

    def test_miss_everywhere_without_reason_fails(self):  # red
        v = cov.site_violations({"s": site(hits={"a": 0, "b": None})}, self.G)
        self.assertEqual(len(v), 1)
        self.assertIn("no miss_reason", v[0])

    def test_miss_everywhere_with_reason_passes(self):  # green
        self.assertEqual(cov.site_violations({"s": site(hits={"a": 0, "b": 0}, reason="ADR-0079")}, self.G), [])

    def test_hit_somewhere_passes(self):  # green
        self.assertEqual(cov.site_violations({"s": site(hits={"a": 0, "b": 3})}, self.G), [])

    def test_stale_reason_fails(self):  # the reason must not rot
        v = cov.site_violations({"s": site(hits={"a": 2}, reason="old")}, self.G)
        self.assertIn("remove it", v[0])

    def test_site_not_found_fails(self):
        self.assertEqual(len(cov.site_violations({"s": site(line="not found")}, self.G)), 1)

    def test_no_lcov_fails(self):
        self.assertEqual(len(cov.site_violations({"s": site()}, [])), 1)

    def test_shipped_sites_each_have_regex_and_reasons_are_text(self):
        import json
        for s in json.loads((HERE / "coverage_sites.json").read_text(encoding="utf-8"))["sites"]:
            self.assertTrue(s["regex"] and s["file"])
            self.assertIsInstance(s.get("miss_reason", ""), str)


class ExpectedFailure(unittest.TestCase):
    def tree(self, d, src):
        d = pathlib.Path(d)
        (d / "c/tests").mkdir(parents=True)
        (d / "c/Cargo.toml").write_text('[package]\nname="c"\n[[test]]\nname="t"\nrequired-features=["sim"]\n')
        (d / "c/tests/t.rs").write_text(src)
        return d

    SRC = ('#[test]\n#[ignore = "bench: measurement only"]\nfn m() {}\n'
           '#[test]\n#[ignore = "rec-evict-x: stuck"]\nfn defect() {}\n'
           '#[test]\n#[ignore]\nfn plain() {}\n')

    def test_scan_finds_only_node_id_reasons(self):
        with tempfile.TemporaryDirectory() as d:
            ts = ef.scan(self.tree(d, self.SRC))
            self.assertEqual([(t["id"], t["fn"], t["target"], t["features"]) for t in ts], [("rec-evict-x", "defect", "t", ["sim"])])
            self.assertIn("--features", ef.command(ts[0]))
            self.assertIn("tokio_unstable", ef.env_for(ts[0])["RUSTFLAGS"])

    def test_real_tree_has_no_stale_exclusion(self):
        # The one excluded defect test went with the rho < 1 seat (ADR-0098 (b)): the scan finds no test the
        # exclusion list names, and a name left in the list that no test carries is a rotted entry.
        fns = {t["fn"] for t in ef.scan(HERE.parents[1])}
        self.assertNotIn("liveness_after_shed_at_rho_below_1", fns)
        self.assertEqual(set(ef.EXCLUDED) - fns, set(), "EXCLUDED names a test the tree no longer has")

    def test_unknown_node_id_is_an_error_not_a_skip(self):
        with tempfile.TemporaryDirectory() as d:
            d = self.tree(d, self.SRC)
            (d / "docs/roadmap").mkdir(parents=True)
            (d / "docs/roadmap/nodes.yaml").write_text("- id: some-other-node\n")
            with self.assertRaises(SystemExit) as e:
                ef.scan(d)
            self.assertIn("not a node id", str(e.exception))

    T = {"id": "n-x", "fn": "defect"}

    def test_verdict_failing_defect_is_green(self):
        self.assertTrue(ef.verdict(self.T, "test defect ... FAILED\n")[0])

    def test_verdict_passing_defect_is_red(self):
        ok, msg = ef.verdict(self.T, "test defect ... ok\n")
        self.assertFalse(ok)
        self.assertIn("a defect test now passes: fix landed or the test rotted; un-ignore it or fix it", msg)

    def test_verdict_not_run_is_red(self):
        self.assertFalse(ef.verdict(self.T, "error[E0432]: unresolved import\n")[0])
        self.assertFalse(ef.verdict(self.T, "test defect ... ignored\n")[0])


class LedgerClaims(unittest.TestCase):
    """Gate 3b/3d: a ledger test or loc, or a CLAUDE.md claim, that names nothing real fails."""

    ROW = "rows:\n- id: X1\n  loc: \"{loc}\"\n  evidence: \"{ev}\"\n  gauge: 'no'\n  derivation: d\n"
    CLAUDE = "Enforcement:\n- `{path}` and `{test}`.\n\n{extra}\n"
    RS = "pub fn alpha() {}\n\n#[test]\nfn real_test_of_alpha_here() {}\n"

    def tree(self, d, loc="a.rs:1 alpha", ev="bounded by real_test_of_alpha_here", claude=None):
        d = pathlib.Path(d)
        (d / "docs/derivations").mkdir(parents=True)
        (d / "docs/roadmap").mkdir(parents=True)
        (d / "a.rs").write_text(self.RS)
        (d / "docs/derivations/law-ledger.yaml").write_text(self.ROW.format(loc=loc, ev=ev))
        (d / "docs/roadmap/nodes.yaml").write_text("nodes:\n- {id: open-node, state: next}\n- {id: done-node, state: done}\n")
        claude = claude or self.CLAUDE.format(path="a.rs", test="real_test_of_alpha_here", extra="")
        (d / "CLAUDE.md").write_text(claude)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        return lc.Tree(d)

    def findings(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            t = self.tree(d, **kw)
            return [(lvl, k) for lvl, k, _ in list(lc.check_ledger(t)) + list(lc.check_claims(t))]

    def claim(self, extra):
        return self.CLAUDE.format(path="a.rs", test="real_test_of_alpha_here", extra=extra)

    def test_good_tree_is_clean(self):
        self.assertEqual(self.findings(), [])

    def test_ledger_names_a_test_that_exists_nowhere(self):  # the G02 shape
        self.assertEqual(self.findings(ev="bounded by sack_release_step_is_bounded"),
                         [("fail", "X1:ledger-test:sack_release_step_is_bounded")])

    def test_owed_test_needs_an_open_node(self):
        owed = lambda node: self.findings(ev=f"owed (not in the tree): sack_release_step_is_bounded, roadmap {node}; see also sack_release_step_is_bounded")
        self.assertEqual(owed("open-node"), [])
        self.assertEqual(owed("done-node"), [("fail", "X1:ledger-owed:sack_release_step_is_bounded")])
        self.assertEqual(owed("no-such-node"), [("fail", "X1:ledger-owed:sack_release_step_is_bounded")])
        # only the names listed before ", roadmap" are owed; another missing test still fails
        r = self.findings(ev="owed (not in the tree): sack_release_step_is_bounded, roadmap open-node; and other_missing_test_name_x")
        self.assertEqual(r, [("fail", "X1:ledger-test:other_missing_test_name_x")])

    def test_missing_test_in_a_branch_row_is_a_warning(self):  # the K10 shape
        r = self.findings(loc="github/bbrrs-r3 d1fadd7c a.rs:1 alpha", ev="bounded by only_on_a_branch_test_x")
        self.assertEqual(r, [("warn", "X1:ledger-test:only_on_a_branch_test_x")])

    def test_loc_file_missing_fails(self):
        self.assertEqual(self.findings(loc="nowhere/b.rs:3 alpha"), [("fail", "X1:ledger-loc:nowhere/b.rs")])

    def test_loc_function_missing_fails(self):
        self.assertEqual(self.findings(loc="a.rs:1 gone_fn"), [("fail", "X1:ledger-loc:a.rs::gone_fn")])

    def test_stale_line_is_only_a_warning(self):  # the C13 shape: line 1213, function at 1289
        self.assertEqual(self.findings(loc="a.rs:40 alpha"), [("warn", "X1:ledger-line:a.rs::alpha")])

    def test_claims_name_a_missing_path_and_test(self):
        c = self.CLAUDE.format(path="gone/rho_deny.rs", test="no_such_test_anywhere_x", extra="")
        self.assertEqual(self.findings(claude=c), [("fail", "claims:claims-path:gone/rho_deny.rs"),
                                                  ("fail", "claims:claims-test:no_such_test_anywhere_x")])

    def test_bounding_test_claim_must_name_a_test(self):  # the find_t_cut shape
        r = self.findings(claude=self.claim("Debt in `f` keeps a bounding test until fixed."))
        self.assertEqual([k for _, k in r], ["claims:claims-test:debt-in-f-keeps-a-bounding-test-until"])
        self.assertEqual(self.findings(claude=self.claim("`f` has no bounding test.")), [])

    def test_owed_item_needs_an_open_node(self):  # the 'owed' deny test that has landed
        keys = lambda x: [k for _, k in self.findings(claude=self.claim(x))]
        self.assertEqual(keys("The test is owed."), ["claims:claims-owed:the-test-is-owed"])
        self.assertEqual(keys("Owed by `open-node`."), [])
        self.assertEqual(keys("Owed by `done-node`."), ["claims:claims-owed:done-node"])

    def test_burndown_rules(self):
        nodes, today = {"open-node": "next"}, datetime.date(2026, 12, 2)
        self.assertEqual(lc.parse_burndown("# c\nk1 | open-node | 2026-12-16\n", nodes, today), ({"k1"}, []))
        for line in ("k1 | open-node\n", "k1 | no-node | 2026-12-16\n", "k1 | open-node | 2026-12-01\n"):
            self.assertTrue(lc.parse_burndown(line, nodes, today)[1], line)

    def test_burndown_line_without_a_finding_fails(self):
        with tempfile.TemporaryDirectory() as d:
            out, ok = lc.run(self.tree(d), "gone:key | open-node | 2099-01-01\n", datetime.date(2026, 12, 2))
        self.assertFalse(ok)
        self.assertIn("covers no finding", out[0])

    def test_burndown_allows_a_listed_failure_and_not_a_new_one(self):
        with tempfile.TemporaryDirectory() as d:
            t = self.tree(d, ev="bounded by sack_release_step_is_bounded")
            today = datetime.date(2026, 12, 2)
            bd = "X1:ledger-test:sack_release_step_is_bounded | open-node | 2099-01-01\n"
            self.assertTrue(lc.run(t, bd, today)[1])
            self.assertFalse(lc.run(t, "", today)[1])

    def test_shipped_tree_is_green_with_its_burndown(self):  # live
        t = lc.Tree(lc.ROOT)
        out, ok = lc.run(t, lc.BURNDOWN.read_text(encoding="utf-8"), datetime.date(2026, 12, 2))
        self.assertTrue(ok, "\n".join(line for line in out if line.startswith("FAIL")))


if __name__ == "__main__":
    unittest.main()
