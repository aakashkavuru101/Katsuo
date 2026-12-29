"""Exercise Katsuo's PR evidence report with real Git commits and unittest runs."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

import quality
import review


ROOT = Path(__file__).resolve().parents[1]
PASSING_TEST = "test_sample.SampleTest.test_passing"
PASSING_SUITE = """import unittest


class SampleTest(unittest.TestCase):
    def test_passing(self):
        self.assertEqual(int(1.5), 1)
"""


class QualityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        self.write("docs/specs/unchanged.md", "- AC1: Already on the base branch.\n")
        self.base = self.commit()

    def write(self, name, contents):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo,
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def commit(self):
        self.git("add", "--all")
        self.git("commit", "-qm", "fixture", "--no-gpg-sign")
        return self.git("rev-parse", "HEAD")

    def run_quality(self, *args, summary="", extra_env=None, model_responses=None):
        env = dict(os.environ, GITHUB_STEP_SUMMARY=summary, PYTHONDONTWRITEBYTECODE="1")
        env.update(extra_env or {})
        command = [sys.executable, str(ROOT / "quality.py")]
        if model_responses is not None:
            script = """
import json
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv[1])
import quality
responses = json.loads(sys.argv[2])
sys.argv = ["quality.py", *sys.argv[3:]]
with patch("review.ollama", side_effect=responses):
    sys.exit(quality.main())
"""
            command = [sys.executable, "-c", script, str(ROOT), json.dumps(model_responses)]
        return subprocess.run(
            [*command, *args], cwd=self.repo, timeout=15,
            env=env, capture_output=True, encoding="utf-8",
        )

    def test_reports_passing_failing_and_missing_evidence_on_pr_revision(self):
        self.write("tests/test_sample.py", PASSING_SUITE + """
    def test_bad_subtest(self):
        for amount in (1.5, 3.5):
            with self.subTest(amount=amount):
                self.assertEqual(round(amount), int(amount))

    def test_skip_subtest(self):
        with self.subTest(amount=1.5):
            self.skipTest('fixture unavailable')
""")
        self.write("docs/specs/price.md", f"""# 価格表示

## 受け入れ条件

- **AC1:** 小数点以下を切り捨てる。
- **AC2:** 丸め処理を確認する。
- **AC3:** 追加の入力例を確認する。
- **AC4:** 通貨も確認する。

## テストの根拠

- AC1: `{PASSING_TEST}`
- AC2: `{PASSING_TEST}`
- AC2: `test_sample.SampleTest.test_bad_subtest`
- AC3: `test_sample.SampleTest.test_skip_subtest`
- AC4: `test_sample.SampleTest.test_missing`

## レビュー時の確認事項

- AC2: 返金にも同じ丸め方を適用しますか？
""")
        self.write("docs/specs/refunds.md", """- AC1: Keep refund rounding consistent with purchases.

## Test evidence

- AC1: `test_sample.SampleTest.test_bad_subtest`
""")
        head = self.commit()
        summary = self.repo / "summary.md"
        artifact = self.repo / "decision.json"
        run = self.run_quality("--base", self.base, "--json-report", str(artifact), summary=str(summary))

        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(run.stdout, "")
        report = summary.read_text(encoding="utf-8")
        self.assertIn("Advisory decision — Needs author action", report)
        self.assertIn("Fix the test suite failures", report)
        self.assertEqual(report.count("<code>test_sample.SampleTest.test_bad_subtest</code> — Assertion failure."), 1)
        self.assertIn("Linked criteria <code>docs/specs/price.md</code> (AC2), <code>docs/specs/refunds.md</code> (AC1).",
                      report)
        command = "python3 -m unittest discover -s tests -v -k test_sample.SampleTest.test_bad_subtest"
        self.assertIn(f"Rerun locally with `{command}`.", report)
        rerun = subprocess.run(
            [sys.executable, *shlex.split(command)[1:]], cwd=self.repo, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(rerun.returncode, 1, rerun.stderr)
        self.assertIn("Ran 1 test", rerun.stderr)
        self.assertNotIn("test_passing", rerun.stderr)
        self.assertNotIn("Needs your decision", report)
        self.assertNotIn("**AC2** in <code>docs/specs/price.md</code>", report)
        self.assertIn(f"Checkout `{head}`.", report)
        self.assertIn("docs/specs/price.md", report)
        self.assertNotIn("unchanged.md", report)
        self.assertIn(f"**AC1** 小数点以下を切り捨てる。 | Passing evidence | `{PASSING_TEST}` (passed)", report)
        self.assertIn("**AC2** 丸め処理を確認する。 | Failing evidence", report)
        self.assertIn("`test_sample.SampleTest.test_bad_subtest` (failed)", report)
        self.assertIn("返金にも同じ丸め方を適用しますか？", report)
        self.assertIn("**AC3** 追加の入力例を確認する。 | Needs evidence", report)
        self.assertIn("`test_sample.SampleTest.test_skip_subtest` (skipped)", report)
        self.assertIn("**AC4** 通貨も確認する。 | Needs evidence", report)
        self.assertIn("`test_sample.SampleTest.test_missing` (did not run)", report)
        machine = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertEqual(machine["schema_version"], 1)
        self.assertEqual(machine["decision"], "needs_author_action")
        self.assertEqual(machine["revisions"], {
            "head": head, "base": self.base, "working_tree_dirty": False,
            "tested_tree": self.git("rev-parse", "HEAD^{tree}"),
        })
        self.assertFalse(machine["suite"]["passed"])
        self.assertEqual(machine["review_questions_markdown"], [])
        failure, = machine["suite"]["failures"]
        self.assertEqual(failure["test_id"], "test_sample.SampleTest.test_bad_subtest")
        self.assertEqual(failure["rerun_args"], shlex.split(command))
        self.assertEqual(failure["linked_criteria"], [
            {"spec": "docs/specs/price.md", "criteria": ["AC2"]},
            {"spec": "docs/specs/refunds.md", "criteria": ["AC1"]},
        ])

    def test_missing_evidence_is_advisory_with_a_passing_suite(self):
        self.write("tests/test_sample.py", PASSING_SUITE + """
    @unittest.expectedFailure
    def test_expected_failure(self):
        self.fail('still unresolved')
""")
        self.write("docs/specs/price.md", f"""| AC1 | Test for valid amounts. |
| AC2 | Check edge cases. |
| AC3 | Exercise a rounding tie. |

## Test evidence

- AC2: `{PASSING_TEST}`
- AC2: `test_sample.SampleTest.test_missing`
- AC3: `test_sample.SampleTest.test_expected_failure`
""")
        run = self.run_quality("--spec", "docs/specs/price.md")

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("with working-tree changes", run.stdout)
        self.assertNotIn("Advisory decision", run.stdout)
        self.assertIn("**AC1** Test for valid amounts. | Needs evidence | No test linked", run.stdout)
        self.assertIn("**AC2** Check edge cases. | Needs evidence", run.stdout)
        self.assertIn("**AC3** Exercise a rounding tie. | Needs evidence", run.stdout)
        self.assertIn("`test_sample.SampleTest.test_expected_failure` (expected failure)", run.stdout)

    def test_invalid_spec_map_reports_unavailable_evidence(self):
        for incorrect, expected in (
            ("- AC1: Duplicate criterion.\n", "repeats AC1"),
            ("## Test evidence\n- AC2: `test_sample.SampleTest.test_passing`\n", "unknown criteria (AC2)"),
            ("## Test evidence\n- AC1: a test suite\n", "must link a criterion to a test"),
        ):
            with self.subTest(incorrect=incorrect):
                path = self.write("docs/specs/invalid.md", f"AC1: A real requirement.\n{incorrect}")
                lines, questions, _ = quality.report_spec(path, {PASSING_TEST: "passed"})
                report = "\n".join(lines)
                self.assertIn("Evidence unavailable", report)
                self.assertIn(expected, report)
                self.assertNotIn("Passing evidence", report)
                self.assertIn("Its evidence or review questions could not be read", questions[0])

    def test_ignores_examples_and_selects_multiple_explicit_specs(self):
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.write("docs/specs/price.md", f"""- AC1. A numbered criterion.

```markdown
AC1: Example only.
## Review questions
- AC1: Should this example be rendered?
```

## Test evidence

- AC1: `{PASSING_TEST}`
""")
        run = self.run_quality("--spec", "docs/specs/price.md", "--spec", "docs/specs/unchanged.md")

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("**AC1** A numbered criterion. | Passing evidence", run.stdout)
        self.assertIn("**AC1** Already on the base branch. | Needs evidence", run.stdout)
        self.assertNotIn("Should this example be rendered?", run.stdout)

    def test_empty_suite_exits_unsuccessfully(self):
        for tests_directory_exists in (False, True):
            with self.subTest(tests_directory_exists=tests_directory_exists):
                if tests_directory_exists:
                    (self.repo / "tests").mkdir()
                run = self.run_quality("--base", self.base)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn("Advisory decision — Needs author action", run.stdout)
                self.assertIn("Restore test execution", run.stdout)
                self.assertIn("Run the full suite locally with `python3 -m unittest discover -s tests -v`.", run.stdout)
                self.assertNotIn("Rerun locally with", run.stdout)
                self.assertIn("0 tests run", run.stdout)
                self.assertIn("No added or changed specifications", run.stdout)

    def add_passing_change(self):
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.write("docs/specs/price.md", f"""- AC1: Test for valid amounts.

## Test evidence

- AC1: `{PASSING_TEST}`
""")
        self.commit()

    def test_would_proceed_with_complete_evidence_on_a_clean_revision(self):
        self.add_passing_change()
        artifact = self.repo / "decision.json"
        run = self.run_quality("--base", self.base, "--json-report", str(artifact))

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Would proceed", run.stdout)
        self.assertNotIn("Needs your decision", run.stdout)
        machine = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertEqual(machine["decision"], "would_proceed")
        self.assertTrue(machine["suite"]["passed"])
        self.assertEqual(machine["specs"][0]["criteria"][0]["status"], "passing_evidence")
        artifact.unlink()

        self.write("local-notes.txt", "untracked\n")
        run = self.run_quality("--base", self.base)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn("rerun from a clean checkout", run.stdout)

    def test_names_the_spec_and_criteria_that_need_review(self):
        self.add_passing_change()
        self.write("docs/specs/refunds.md", "- AC1: 返金時の丸め方を確認する。\n")
        self.write("docs/specs/broken.md", "A spec with no acceptance criteria.\n")
        self.commit()

        run = self.run_quality("--base", self.base)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn("Can you verify AC1 in <code>docs/specs/refunds.md</code>?", run.stdout)
        self.assertIn("Can you verify the requirements in <code>docs/specs/broken.md</code>?", run.stdout)
        self.assertNotIn("Can you verify AC1 in <code>docs/specs/price.md</code>?", run.stdout)
        self.assertNotIn("Would proceed", run.stdout)

    def test_escalates_control_changes_and_removed_evidence_even_when_tests_pass(self):
        self.write(".github/workflows/old.yml", "name: Tests\n")
        self.write("tests/test_old.py", PASSING_SUITE)
        base = self.commit()
        self.add_passing_change()
        self.git("mv", ".github/workflows/old.yml", "old.yml")
        self.git("rm", "tests/test_old.py", "docs/specs/unchanged.md")
        self.write("quality.py", "# Changed evidence runner\n")
        self.write("pr_status.py", "# Changed PR decision reader\n")
        self.write("hooks/guard_git.py", "# Changed Git policy\n")
        self.commit()

        run = self.run_quality("--base", base)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn("changes to CI or Katsuo’s quality controls? <code>.github/workflows/old.yml</code>", run.stdout)
        self.assertIn("<code>hooks/guard_git.py</code>, <code>pr_status.py</code>, <code>quality.py</code>", run.stdout)
        self.assertIn("removal of these specs or test files? <code>docs/specs/unchanged.md</code>", run.stdout)
        self.assertIn("<code>tests/test_old.py</code>", run.stdout)

    def test_needs_a_decision_when_spec_or_diff_is_missing(self):
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.commit()
        for base, reason in (
            (self.base, "whether this change needs an acceptance spec"),
            ("missing-revision", "could not verify the revision or change scope"),
        ):
            with self.subTest(base=base):
                run = self.run_quality("--base", base)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("Advisory decision — Needs your decision", run.stdout)
                self.assertIn(reason, run.stdout)

    def test_reports_declared_review_questions_alongside_linked_test_evidence(self):
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.write("docs/specs/refunds.md", f"""- AC1: Decide the rounding policy for refunds.
- AC2: Keep the wording consistent with receipts.
- AC3: Review the zero-amount case.

## テストの根拠

- AC2: `{PASSING_TEST}`
- AC3: `test_sample.SampleTest.test_missing`

## レビュー時の確認事項

- AC1: 返金にも同じ丸め方を適用しますか？
- AC2: レシートと同じ文言でよいですか？
- AC3: Should zero-amount refunds use the same wording?
""")
        self.commit()

        artifact = self.repo / "decision.json"
        run = self.run_quality("--base", self.base, "--json-report", str(artifact))

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn("**AC1** in <code>docs/specs/refunds.md</code> — 返金にも同じ丸め方を適用しますか？", run.stdout)
        self.assertIn("**AC1** Decide the rounding policy for refunds. | Needs human review | No test linked", run.stdout)
        self.assertIn(f"| Needs human review | `{PASSING_TEST}` (passed) | レシートと同じ文言でよいですか？ |", run.stdout)
        self.assertIn("| Needs evidence | `test_sample.SampleTest.test_missing` (did not run) |", run.stdout)
        self.assertIn("Should zero-amount refunds use the same wording? The linked tests also need passing evidence.",
                      run.stdout)
        self.assertNotIn("Can you verify AC1", run.stdout)
        machine = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertEqual(machine["decision"], "needs_human_decision")
        self.assertEqual(len(machine["review_questions_markdown"]), 3)
        criteria = machine["specs"][0]["criteria"]
        self.assertEqual(criteria[0]["review_question"], "返金にも同じ丸め方を適用しますか？")
        self.assertEqual(criteria[1]["tests"], {PASSING_TEST: "passed"})
        self.assertEqual(criteria[2]["tests"], {"test_sample.SampleTest.test_missing": "did_not_run"})

    def test_explicit_spec_json_has_no_decision_and_write_errors_fail(self):
        self.add_passing_change()
        artifact = self.repo / "decision.json"
        artifact.write_text("old content\n", encoding="utf-8")
        args = ("--spec", "docs/specs/price.md", "--json-report")
        run = self.run_quality(*args, str(artifact))

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("Advisory decision", run.stdout)
        machine = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertIsNone(machine["decision"])
        self.assertIsNone(machine["revisions"]["base"])
        self.assertEqual(machine["specs"][0]["path"], "docs/specs/price.md")

        run = self.run_quality(*args, str(self.repo / "missing-directory" / "decision.json"))
        self.assertEqual(run.returncode, 1)
        self.assertIn("could not write the JSON report", run.stderr)
        self.assertIn("Test suite passed", run.stdout)

    def test_github_artifact_records_pr_and_workflow_attempt(self):
        self.add_passing_change()
        event = self.write("event.json", json.dumps({
            "repository": {"full_name": "example/Katsuo"}, "number": 23,
            "pull_request": {"head": {"sha": "source-commit"}},
        }))
        self.commit()
        output = self.repo / "decision.json"
        run = self.run_quality(
            "--base", self.base, "--json-report", str(output), "--github-event", str(event),
            extra_env={"GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"},
        )

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["github"], {
            "repository": "example/Katsuo", "pull_request": 23, "source_head": "source-commit",
            "run_id": 123, "run_attempt": 2,
        })

    def test_rejects_invalid_review_question_mappings(self):
        for items, expected in (
            ("- AC2: Is the wording approved?\n", "review questions refer to unknown criteria (AC2)"),
            ("- AC1: \n", "must link a criterion to a review question"),
            ("- AC1: Ready to ship?\n- AC1: Safe to ship?\n", "repeats the review question for AC1"),
        ):
            with self.subTest(items=items):
                path = self.write("docs/specs/invalid.md", f"- AC1: A real requirement.\n\n## Review questions\n{items}")
                lines, questions, _ = quality.report_spec(path, {PASSING_TEST: "passed"})
                report = "\n".join(lines)
                self.assertIn("Evidence unavailable", report)
                self.assertIn(expected, report)
                self.assertEqual(len(questions), 1)

    def test_author_report_handles_errors_without_test_methods_and_unexpected_successes(self):
        self.write("tests/test_fixtures.py", """import unittest


class BrokenFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError('fixture details in the test log')

    def test_never_ran(self):
        pass


class Unexpected(unittest.TestCase):
    @unittest.expectedFailure
    def test_passes(self):
        self.assertTrue(True)
""")
        self.write("tests/test_import.py", "raise ImportError('import details in the test log')\n")
        self.commit()

        run = self.run_quality("--base", self.base)

        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Advisory decision — Needs author action", run.stdout)
        self.assertIn("<code>setUpClass (test_fixtures.BrokenFixture)</code> — Test or fixture error.", run.stdout)
        self.assertIn("<code>unittest.loader._FailedTest.test_import</code> — Test or fixture error.", run.stdout)
        self.assertIn("<code>test_fixtures.Unexpected.test_passes</code> — Unexpected success.", run.stdout)
        self.assertEqual(run.stdout.count("Rerun locally with"), 1)
        self.assertIn("-k test_fixtures.Unexpected.test_passes", run.stdout)
        self.assertIn("Run the full suite locally", run.stdout)
        for message in ("fixture details in the test log", "import details in the test log"):
            self.assertIn(message, run.stderr)
            self.assertNotIn(message, run.stdout)

    def test_needs_review_when_a_passing_spec_loses_existing_evidence(self):
        self.write("tests/test_sample.py", PASSING_SUITE + """
    def test_refund(self):
        self.assertEqual(int(3.5), 3)
""")
        retained = f"""- AC1: Round purchases down.
- AC3: Review the receipt wording.

## Test evidence

- AC1: `{PASSING_TEST}`
- AC3: `{PASSING_TEST}`
"""
        self.write("docs/specs/prices.md", "- AC2: Accept refunds.\n" + retained + """- AC1: `test_sample.SampleTest.test_refund`
- AC2: `test_sample.SampleTest.test_refund`

## Review questions

- AC3: Is this wording clear on the receipt?
""")
        base = self.commit()
        self.write("docs/specs/prices.md", retained)
        self.commit()

        run = self.run_quality("--base", base)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn(f"Compared with base `{base}`.", run.stdout)
        self.assertIn("removed criteria in <code>docs/specs/prices.md</code>? AC2.", run.stdout)
        self.assertIn("removed test links in <code>docs/specs/prices.md</code>? AC1 ", run.stdout)
        self.assertIn("AC1 (<code>test_sample.SampleTest.test_refund</code>)", run.stdout)
        self.assertNotIn("AC2 (<code>test_sample.SampleTest.test_refund</code>)", run.stdout)
        self.assertIn("removed review questions in <code>docs/specs/prices.md</code>? AC3.", run.stdout)
        self.assertEqual(run.stdout.count("| Passing evidence |"), 2)

    def test_allows_added_evidence_and_compares_committed_spec_versions(self):
        self.write("tests/test_sample.py", PASSING_SUITE + """
    def test_refund(self):
        self.assertEqual(int(3.5), 3)
""")
        original = f"""- AC1: Round purchases down.

## Test evidence

- AC1: `{PASSING_TEST}`
"""
        self.write("docs/specs/prices.md", original)
        base = self.commit()
        self.write("docs/specs/prices.md", original + "- AC1: `test_sample.SampleTest.test_refund`\n")
        self.commit()

        run = self.run_quality("--base", base)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Would proceed", run.stdout)

        self.write("docs/specs/prices.md", "- AC1: Uncommitted requirement with no evidence.\n")
        run = self.run_quality("--base", base)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("rerun from a clean checkout", run.stdout)
        self.assertIn("Round purchases down. | Passing evidence", run.stdout)
        self.assertNotIn("Uncommitted requirement", run.stdout)
        self.assertNotIn("removed test links", run.stdout)

    def test_needs_review_when_the_base_evidence_cannot_be_read(self):
        path = self.write("docs/specs/prices.md", "- AC1: An old requirement.\n")
        path.write_bytes(b"\xff")
        base = self.commit()
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.write("docs/specs/prices.md", f"""- AC1: A supported requirement.

## Test evidence

- AC1: `{PASSING_TEST}`
""")
        self.commit()

        run = self.run_quality("--base", base)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Needs your decision", run.stdout)
        self.assertIn("compare <code>docs/specs/prices.md</code> with the base revision", run.stdout)
        self.assertIn("A supported requirement. | Passing evidence", run.stdout)

    def test_green_ci_flags_a_test_weakened_to_hide_a_rounding_regression(self):
        self.add_passing_change()
        self.write("price.py", "def total(amount):\n    return int(amount)\n")
        suite = PASSING_SUITE.replace("import unittest", "import unittest\nfrom price import total")
        suite = suite.replace("int(1.5)", "total(1.5)")
        self.write("tests/test_sample.py", suite)
        base = self.commit()
        self.write("price.py", "def total(amount):\n    return round(amount)\n")
        spec = self.repo / "docs/specs/price.md"
        spec.write_text(spec.read_text(encoding="utf-8") + "\n## Notes\n\nReview rounding.\n", encoding="utf-8")
        self.commit()
        env = {"PYTHONPATH": str(self.repo)}
        failing = self.run_quality("--base", base, extra_env=env)
        self.assertEqual(failing.returncode, 1, failing.stderr)

        for replacement in ("pass", "self.assertTrue(True)", "self.assertEqual(total(1.5), total(1.5))"):
            with self.subTest(replacement=replacement):
                self.write("tests/test_sample.py", suite.replace("self.assertEqual(total(1.5), 1)", replacement))
                self.commit()
                run = self.run_quality("--base", base, extra_env=env)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("Advisory decision — Needs your decision", run.stdout)
                self.assertIn(f"lost assertion coverage in <code>{PASSING_TEST}</code>", run.stdout)
                self.assertIn("0 recognized assertions, down from 1", run.stdout)

    def test_reformatting_or_adding_test_assertions_preserves_proceed(self):
        self.add_passing_change()
        base = self.git("rev-parse", "HEAD")
        spec = self.repo / "docs/specs/price.md"
        spec.write_text(spec.read_text(encoding="utf-8") + "\n## Notes\n\nReview rounding.\n", encoding="utf-8")
        self.write("tests/test_sample.py", PASSING_SUITE.replace("int(1.5)", "int( 1.5 )") + "        assert int(3.5) == 3\n")
        self.commit()

        run = self.run_quality("--base", base)

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Advisory decision — Would proceed", run.stdout)
        self.assertNotIn("lost assertion coverage", run.stdout)

    def test_pr_model_findings_are_grounded_and_feed_the_advisory_decision(self):
        self.add_passing_change()
        self.write("price.py", "def total(amount):\n    return int(amount)\n")
        base = self.commit()
        self.write("price.py", "def total(amount):\n    return round(amount)\n")
        self.write("docs/specs/price.md", f"""- AC1: 税込金額は小数点以下を切り捨てる。

## Test evidence

- AC1: `{PASSING_TEST}`
""")
        head = self.commit()
        _, anchors = review.annotate_diff(self.git("diff", "--no-prefix", base, head))
        line_id = next(key for key, (_, line) in anchors.items() if line == "+    return round(amount)")
        finding = {"requirement_line": 1, "line_id": line_id, "violates_spec": True,
                   "impact": "1.5 は 1 ではなく 2 になります。"}
        artifact = self.repo / "decision.json"
        args = ("--base", base, "--local-review-model", "local:test", "--json-report", str(artifact))

        for candidates, expected in (([finding], "needs_human_decision"), ([], "would_proceed")):
            with self.subTest(expected=expected):
                response = {"done": True, "done_reason": "stop", "message": {"content": json.dumps({"candidates": candidates})}}
                run = self.run_quality(*args, model_responses=[{"cloud": {"disabled": True}}, response])
                self.assertEqual(run.returncode, 0, run.stderr)
                machine = json.loads(artifact.read_text(encoding="utf-8"))
                self.assertEqual(machine["decision"], expected)
                self.assertEqual(machine["revisions"]["head"], head)
                self.assertEqual(machine["local_review"]["status"], "complete")
                if candidates:
                    item, = machine["local_review"]["specs"][0]["findings"]
                    self.assertEqual(item["location"], "price.py:2")
                    self.assertIn("price.py:2", run.stdout)
                    self.assertIn(finding["impact"], run.stdout)
                artifact.unlink()

        run = self.run_quality(*args, model_responses=[{"cloud": {"disabled": False}}])
        self.assertEqual(run.returncode, 0, run.stderr)
        machine = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertEqual(machine["decision"], "needs_human_decision")
        self.assertEqual(machine["local_review"]["status"], "incomplete")

    def test_failed_tests_skip_model_review_and_keep_author_priority(self):
        self.add_passing_change()
        self.write("tests/test_sample.py", PASSING_SUITE.replace("int(1.5), 1", "int(1.5), 2"))
        self.commit()
        run = self.run_quality("--base", self.base, "--local-review-model", "local:test", model_responses=[])
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Needs author action", run.stdout)
        self.assertIn("Local review needs passing tests", run.stdout)

    def test_release_evidence_accepts_same_tree_and_rejects_changed_source(self):
        self.add_passing_change()
        tested_head = self.git("rev-parse", "HEAD")
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "decision.json"
            run = self.run_quality("--base", self.base, "--json-report", str(artifact))
            self.assertEqual(run.returncode, 0, run.stderr)
            self.git("commit", "-qm", "new release commit with the same files", "--no-gpg-sign", "--allow-empty")
            candidate = self.git("rev-parse", "HEAD")
            command = [sys.executable, str(ROOT / "release_evidence.py"), "--report", str(artifact), "--commit", "HEAD"]

            match = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(match.returncode, 0, match.stdout)
            result = json.loads(match.stdout)
            self.assertEqual(result["status"], "matches")
            self.assertEqual(result["tested_head"], tested_head)
            self.assertNotEqual(tested_head, candidate)
            self.assertEqual(result["candidate_commit"], candidate)

            self.write("price.py", "# source change after CI\n")
            self.commit()
            run = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(json.loads(run.stdout)["status"], "mismatch")

            report = json.loads(artifact.read_text(encoding="utf-8"))
            for revisions, passed in (({"tested_tree": None}, True), ({"working_tree_dirty": True}, True), ({}, False)):
                with self.subTest(revisions=revisions, passed=passed):
                    updated = dict(report, revisions={**report["revisions"], **revisions},
                                   suite={**report["suite"], "passed": passed})
                    artifact.write_text(json.dumps(updated), encoding="utf-8")
                    run = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=15)
                    self.assertEqual(run.returncode, 1)
                    self.assertEqual(json.loads(run.stdout)["status"], "unavailable")

    def test_report_withholds_a_tree_when_tests_change_the_checkout(self):
        self.add_passing_change()
        self.write("price.py", "# committed source\n")
        self.write("tests/test_sample.py", PASSING_SUITE + """
    def test_modifies_source(self):
        with open('price.py', 'w') as source:
            source.write('# changed by test\\n')
""")
        self.commit()
        artifact = self.repo / "decision.json"
        run = self.run_quality("--base", self.base, "--json-report", str(artifact))

        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(artifact.read_text(encoding="utf-8"))
        self.assertIsNone(report["revisions"]["tested_tree"])
        self.assertTrue(report["revisions"]["working_tree_dirty"])
        self.assertEqual(report["decision"], "needs_human_decision")

    def test_release_artifact_round_trip_verifies_bytes_and_release_identity(self):
        self.add_passing_change()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            report = folder / "decision.json"
            run = self.run_quality("--base", self.base, "--json-report", str(report))
            self.assertEqual(run.returncode, 0, run.stderr)
            artifact = folder / "package.tgz"
            artifact.write_bytes(b"abc")
            command = [sys.executable, str(ROOT / "release_evidence.py"), "--report", str(report),
                       "--commit", "HEAD", "--artifact", str(artifact)]

            recorded = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(recorded.returncode, 0, recorded.stdout)
            evidence = json.loads(recorded.stdout)
            self.assertEqual(evidence["artifact_verification"], "recorded")
            self.assertEqual(evidence["artifact_sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
            build_record = folder / "build-record.json"
            build_record.write_text(recorded.stdout, encoding="utf-8")
            verify = [*command, "--build-record", str(build_record)]

            run = subprocess.run(verify, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stdout)
            self.assertEqual(json.loads(run.stdout)["artifact_verification"], "matches")

            artifact.write_bytes(b"abd")
            run = subprocess.run(verify, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(json.loads(run.stdout)["artifact_verification"], "mismatch")

            artifact.write_bytes(b"abc")
            self.git("commit", "-qm", "different release commit", "--no-gpg-sign", "--allow-empty")
            run = subprocess.run(verify, cwd=self.repo, capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 1)
            self.assertIn("different release or CI revision", json.loads(run.stdout)["reason"])

    def run_failure_reproduction(self, report, extra_env=None):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env.update(extra_env or {})
        return subprocess.run(
            [sys.executable, str(ROOT / "rerun_failures.py"), "--report", str(report)], cwd=self.repo,
            env=env, capture_output=True, encoding="utf-8", timeout=15,
        )

    def test_reproduces_the_exact_failing_test_and_ignores_report_commands(self):
        self.add_passing_change()
        self.write("tests/test_sample.py", """import unittest

class SampleTest(unittest.TestCase):
    def test_passing(self):
        print('test output goes to stderr')
        self.fail('rounding regression')

    def test_passing_variant(self):
        self.fail('unrelated test')
""")
        self.commit()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "decision.json"
            initial = self.run_quality("--base", self.base, "--json-report", str(path))
            self.assertEqual(initial.returncode, 1, initial.stderr)
            report = json.loads(path.read_text(encoding="utf-8"))
            failure = next(item for item in report["suite"]["failures"] if item["test_id"] == PASSING_TEST)
            report["suite"]["failures"] = [dict(failure, rerun_args=["unused-report-command"])]
            path.write_text(json.dumps({"status": "current", "decision": "needs_author_action", "report": report}),
                            encoding="utf-8")
            run = self.run_failure_reproduction(path)

        self.assertEqual(run.returncode, 1, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "reproduced")
        self.assertEqual(result["reproduced"], [PASSING_TEST])
        self.assertEqual(result["tests_run"], 1)
        self.assertIn("test output goes to stderr", run.stderr)
        self.assertNotIn("unrelated test", run.stderr)

    def test_refuses_to_rerun_on_a_dirty_or_different_tree(self):
        self.add_passing_change()
        original = Path(self.repo / "tests/test_sample.py").read_text(encoding="utf-8")
        self.write("tests/test_sample.py", original.replace("int(1.5), 1", "int(1.5), 2"))
        self.commit()
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "decision.json"
            initial = self.run_quality("--base", self.base, "--json-report", str(report))
            self.assertEqual(initial.returncode, 1, initial.stderr)
            self.write("price.py", "# source drift\n")
            for change in ("dirty", "committed"):
                with self.subTest(change=change):
                    if change == "committed":
                        self.commit()
                    run = self.run_failure_reproduction(report)
                    self.assertEqual(run.returncode, 1, run.stdout)
                    self.assertEqual(json.loads(run.stdout)["status"], "unavailable")
                    self.assertNotIn("Ran", run.stderr)

    def test_full_suite_rerun_reproduces_a_fixture_failure(self):
        self.add_passing_change()
        self.write("tests/test_fixture.py", """import unittest

class BrokenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError('fixture failed')

    def test_value(self):
        pass
""")
        self.commit()
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "decision.json"
            initial = self.run_quality("--base", self.base, "--json-report", str(report))
            self.assertEqual(initial.returncode, 1, initial.stderr)
            run = self.run_failure_reproduction(report)

        self.assertEqual(run.returncode, 1, run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "reproduced")
        self.assertEqual(result["selection"], "full_suite")
        self.assertEqual(result["reproduced"], ["setUpClass (test_fixture.BrokenTest)"])

    def test_rerun_reports_skipped_test_as_inconclusive(self):
        self.add_passing_change()
        self.write("tests/test_sample.py", """import os
import unittest

class SampleTest(unittest.TestCase):
    @unittest.skipIf(os.environ.get('KATSUO_TEST_SKIP_RERUN') == '1', 'dependency unavailable')
    def test_passing(self):
        self.assertEqual(os.environ.get('KATSUO_TEST_PASS_RERUN'), '1')
""")
        self.commit()
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "decision.json"
            initial = self.run_quality("--base", self.base, "--json-report", str(report),
                                       extra_env={"KATSUO_TEST_SKIP_RERUN": "0", "KATSUO_TEST_PASS_RERUN": "0"})
            self.assertEqual(initial.returncode, 1, initial.stderr)
            run = self.run_failure_reproduction(report, extra_env={"KATSUO_TEST_SKIP_RERUN": "1"})
            passing = self.run_failure_reproduction(
                report, extra_env={"KATSUO_TEST_SKIP_RERUN": "0", "KATSUO_TEST_PASS_RERUN": "1"},
            )

        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "inconclusive")
        self.assertEqual(result["unverified"], [PASSING_TEST])
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertEqual(passing.returncode, 0, passing.stdout)
        self.assertEqual(json.loads(passing.stdout)["status"], "passed")


if __name__ == "__main__":
    unittest.main()
