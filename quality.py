"""Run the Python test suite and report evidence for spec acceptance criteria."""

import argparse
from html import escape
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest


CRITERION = r"AC[1-9][0-9]*"
CRITERION_LINE = re.compile(
    rf"^\s*(?:-\s+)?(?:\*\*)?({CRITERION})(?:\*\*)?[:.]\s*(?:\*\*)?\s*(\S.*)$"
)
CRITERION_ROW = re.compile(rf"^\s*\|\s*({CRITERION})\s*\|\s*(.+?)\s*\|\s*$")
EVIDENCE_LINE = re.compile(rf"^\s*-\s+({CRITERION}):\s+`([\w.]+)`\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.passed = set()
        self.failed_subtests = set()
        self.skipped_tests = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.add(test.id())

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.skipped_tests.add(getattr(test, "test_case", test).id())

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.failed_subtests.add(test.id())

    def outcomes(self):
        outcomes = dict.fromkeys(self.passed, "passed")
        outcomes.update(dict.fromkeys(self.skipped_tests, "skipped"))
        outcomes.update((test.id(), "expected failure") for test, _ in self.expectedFailures)
        failed = self.failed_subtests | {test.id() for test, _ in self.failures + self.errors}
        failed.update(test.id() for test in self.unexpectedSuccesses)
        outcomes.update(dict.fromkeys(failed, "failed"))
        return outcomes


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True, timeout=15).stdout


def review_scope(base, head):
    base = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode("ascii").strip()
    # A rename still changes the original path, which may be a quality control.
    changes = git("diff", "--name-status", "--no-renames", "-z", base, head, "--")
    entries = changes.split(b"\0")
    specs, controls, removed = [], [], []
    for status, name in zip(entries[::2], entries[1::2]):
        path = Path(os.fsdecode(name))
        directory = path.parts[0]
        is_spec = path.parts[:2] == ("docs", "specs") and path.suffix == ".md"
        if status == b"D" and (is_spec or directory == "tests"):
            removed.append(path)
        elif is_spec:
            specs.append(path)
        if path == Path("quality.py") or path.parts[:2] == (".github", "workflows") or directory == "hooks":
            controls.append(path)

    questions = []
    if controls:
        paths = ", ".join(f"<code>{markdown(path)}</code>" for path in controls)
        questions.append(f"Can you confirm the changes to CI or Katsuo’s quality controls? {paths}")
    if removed:
        paths = ", ".join(f"<code>{markdown(path)}</code>" for path in removed)
        questions.append(f"Can you confirm the removal of these specs or test files? {paths}")
    return specs, questions


def read_spec(path):
    criteria = {}
    links = {}
    evidence_level = None
    fence = None
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        heading = HEADING.match(line)
        if heading:
            level = len(heading[1])
            if heading[2].casefold() in {"test evidence", "テストの根拠"}:
                evidence_level = level
            elif evidence_level is not None and level <= evidence_level:
                evidence_level = None
            continue
        if evidence_level is not None and line.strip():
            match = EVIDENCE_LINE.fullmatch(line)
            if not match:
                raise ValueError(
                    f"line {number} must link a criterion to a test as '- AC1: `module.Class.test_method`'"
                )
            links.setdefault(match[1], set()).add(match[2])
        else:
            match = CRITERION_LINE.fullmatch(line) or CRITERION_ROW.fullmatch(line)
            if match:
                if match[1] in criteria:
                    raise ValueError(f"line {number} repeats {match[1]}")
                criteria[match[1]] = match[2].strip()
    if not criteria:
        raise ValueError("no numbered acceptance criteria were found")
    unknown = links.keys() - criteria.keys()
    if unknown:
        raise ValueError(f"test evidence refers to unknown criteria ({', '.join(sorted(unknown))})")
    return criteria, links


def markdown(value):
    return escape(str(value)).replace("\n", " ").replace("|", "&#124;")


def report_spec(path, outcomes):
    label = markdown(path)
    lines = [f"### {label}", ""]
    try:
        criteria, links = read_spec(path)
    except (OSError, ValueError) as error:
        question = f"Can you verify the requirements in <code>{label}</code>? Its test evidence could not be read."
        return [*lines, f"Evidence unavailable. {markdown(error)}", ""], question
    lines.extend(["| Criterion | Status | Linked tests |", "| --- | --- | --- |"])
    missing = []
    for criterion, requirement in criteria.items():
        tests = {name: outcomes.get(name, "did not run") for name in sorted(links.get(criterion, ()))}
        if "failed" in tests.values():
            status = "Failing evidence"
        elif tests and all(outcome == "passed" for outcome in tests.values()):
            status = "Passing evidence"
        else:
            status = "Needs evidence"
            missing.append(criterion)
        evidence = ", ".join(f"`{name}` ({outcome})" for name, outcome in tests.items())
        lines.append(f"| **{criterion}** {markdown(requirement)} | {status} | {evidence or 'No test linked'} |")
    question = None
    if missing:
        question = f"Can you verify {', '.join(missing)} in <code>{label}</code>? Passing linked tests are missing."
    return [*lines, ""], question


def advisory_decision(success, tests_run, questions):
    if not success:
        action = "Fix the test suite failures and rerun CI." if tests_run else "Restore test execution and rerun CI."
        return ["**Advisory decision — Needs author action**", "", action, ""]
    if questions:
        return ["**Advisory decision — Needs your decision**", "", *(f"- {question}" for question in questions), ""]
    return [
        "**Advisory decision — Would proceed**", "",
        "The suite and all linked tests passed. The changed paths did not trigger additional review rules.", "",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--spec", type=Path, action="append", help="Spec file to report on (repeatable)")
    selection.add_argument("--base", help="Select specs added or changed between this Git revision and HEAD")
    args = parser.parse_args()

    suite = unittest.defaultTestLoader.discover("tests") if Path("tests").is_dir() else unittest.TestSuite()
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    success = result.wasSuccessful() and result.testsRun > 0
    verdict = "passed" if success else "failed"
    lines = [f"Test suite {verdict} ({result.testsRun} tests run).", ""]
    specs = args.spec
    questions = []
    try:
        head = git("rev-parse", "HEAD").decode("ascii").strip()
        dirty = git("status", "--porcelain")
        checkout = f"Checkout `{head}`"
        if dirty:
            checkout += " with working-tree changes"
            questions.append("Can you rerun from a clean checkout so the test run can be tied to the PR revision?")
        lines.extend([f"{checkout}.", ""])
        if args.base is not None:
            specs, scope_questions = review_scope(args.base, head)
            questions.extend(scope_questions)
    except (OSError, subprocess.SubprocessError):
        lines.extend(["Git revision or diff unavailable.", ""])
        questions.append("Can you confirm the PR base and rerun? Katsuo could not verify the revision or change scope.")
    else:
        if not specs:
            lines.extend(["No added or changed specifications under `docs/specs/`.", ""])
            questions.append("Can you confirm whether this change needs an acceptance spec? The diff contains none.")

    outcomes = result.outcomes()
    for spec in dict.fromkeys(specs or ()):
        spec_lines, question = report_spec(spec, outcomes)
        lines.extend(spec_lines)
        if question:
            questions.append(question)
    decision = advisory_decision(success, result.testsRun, questions) if args.base is not None else []
    summary = "\n".join(["## Katsuo acceptance evidence", "", *decision, *lines])
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            with open(summary_path, "a", encoding="utf-8") as output:
                output.write(summary + "\n")
        except OSError as error:
            print(f"Katsuo: could not write the job summary ({error}).", file=sys.stderr)
            print(summary)
    else:
        print(summary)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
