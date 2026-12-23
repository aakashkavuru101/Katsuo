"""Exercise Katsuo's PR evidence report with real Git commits and unittest runs."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import quality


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

    def run_quality(self, *args, summary=""):
        return subprocess.run(
            [sys.executable, str(ROOT / "quality.py"), *args], cwd=self.repo, timeout=15,
            env=dict(os.environ, GITHUB_STEP_SUMMARY=summary, PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, encoding="utf-8",
        )

    def test_reports_passing_failing_and_missing_evidence_on_pr_revision(self):
        self.write("tests/test_sample.py", PASSING_SUITE + """
    def test_bad_subtest(self):
        with self.subTest(amount=1.5):
            self.assertEqual(round(1.5), 1)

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
""")
        head = self.commit()
        summary = self.repo / "summary.md"
        run = self.run_quality("--base", self.base, summary=str(summary))

        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(run.stdout, "")
        report = summary.read_text(encoding="utf-8")
        self.assertIn(f"Checkout `{head}`.", report)
        self.assertIn("docs/specs/price.md", report)
        self.assertNotIn("unchanged.md", report)
        self.assertIn(f"**AC1** 小数点以下を切り捨てる。 | Passing evidence | `{PASSING_TEST}` (passed)", report)
        self.assertIn("**AC2** 丸め処理を確認する。 | Failing evidence", report)
        self.assertIn("`test_sample.SampleTest.test_bad_subtest` (failed)", report)
        self.assertIn("**AC3** 追加の入力例を確認する。 | Needs evidence", report)
        self.assertIn("`test_sample.SampleTest.test_skip_subtest` (skipped)", report)
        self.assertIn("**AC4** 通貨も確認する。 | Needs evidence", report)
        self.assertIn("`test_sample.SampleTest.test_missing` (did not run)", report)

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
                report = "\n".join(quality.report_spec(path, {PASSING_TEST: "passed"}))
                self.assertIn("Evidence unavailable", report)
                self.assertIn(expected, report)
                self.assertNotIn("Passing evidence", report)

    def test_ignores_examples_and_selects_multiple_explicit_specs(self):
        self.write("tests/test_sample.py", PASSING_SUITE)
        self.write("docs/specs/price.md", f"""- AC1. A numbered criterion.

```markdown
AC1: Example only.
## Test evidence
```

## Test evidence

- AC1: `{PASSING_TEST}`
""")
        run = self.run_quality("--spec", "docs/specs/price.md", "--spec", "docs/specs/unchanged.md")

        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("**AC1** A numbered criterion. | Passing evidence", run.stdout)
        self.assertIn("**AC1** Already on the base branch. | Needs evidence", run.stdout)

    def test_empty_suite_exits_unsuccessfully(self):
        for tests_directory_exists in (False, True):
            with self.subTest(tests_directory_exists=tests_directory_exists):
                if tests_directory_exists:
                    (self.repo / "tests").mkdir()
                run = self.run_quality("--base", self.base)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn("0 tests run", run.stdout)
                self.assertIn("No added or changed specifications", run.stdout)


if __name__ == "__main__":
    unittest.main()
