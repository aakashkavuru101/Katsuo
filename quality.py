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


def changed_specs(base, head):
    base = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode("ascii").strip()
    paths = git("diff", "--name-only", "--diff-filter=ACMR", "-z", base, head, "--", "docs/specs/")
    return [Path(os.fsdecode(path)) for path in paths.split(b"\0") if path.endswith(b".md")]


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
    lines = [f"### {markdown(path)}", ""]
    try:
        criteria, links = read_spec(path)
    except (OSError, ValueError) as error:
        return [*lines, f"Evidence unavailable. {markdown(error)}", ""]
    lines.extend(["| Criterion | Status | Linked tests |", "| --- | --- | --- |"])
    for criterion, requirement in criteria.items():
        tests = {name: outcomes.get(name, "did not run") for name in sorted(links.get(criterion, ()))}
        if "failed" in tests.values():
            status = "Failing evidence"
        elif tests and all(outcome == "passed" for outcome in tests.values()):
            status = "Passing evidence"
        else:
            status = "Needs evidence"
        evidence = ", ".join(f"`{name}` ({outcome})" for name, outcome in tests.items())
        lines.append(f"| **{criterion}** {markdown(requirement)} | {status} | {evidence or 'No test linked'} |")
    return [*lines, ""]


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
    lines = ["## Katsuo acceptance evidence", "", f"Test suite {verdict} ({result.testsRun} tests run).", ""]
    try:
        head = git("rev-parse", "HEAD").decode("ascii").strip()
        dirty = git("status", "--porcelain")
        checkout = f"Checkout `{head}`"
        if dirty:
            checkout += " with working-tree changes"
        lines.extend([f"{checkout}.", ""])
        specs = changed_specs(args.base, head) if args.base is not None else args.spec
    except (OSError, subprocess.SubprocessError):
        specs = args.spec
        lines.extend(["Git revision or diff unavailable.", ""])
    else:
        if not specs:
            lines.extend(["No added or changed specifications under `docs/specs/`.", ""])

    outcomes = result.outcomes()
    for spec in dict.fromkeys(specs or ()):
        lines.extend(report_spec(spec, outcomes))
    summary = "\n".join(lines)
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
