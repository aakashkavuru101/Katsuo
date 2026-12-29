"""Run the Python test suite and report evidence for spec acceptance criteria."""

import argparse
import ast
from html import escape
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import NamedTemporaryFile
import unittest

import review as local_review


CRITERION = r"AC[1-9][0-9]*"
CRITERION_LINE = re.compile(
    rf"^\s*(?:-\s+)?(?:\*\*)?({CRITERION})(?:\*\*)?[:.]\s*(?:\*\*)?\s*(\S.*)$"
)
CRITERION_ROW = re.compile(rf"^\s*\|\s*({CRITERION})\s*\|\s*(.+?)\s*\|\s*$")
EVIDENCE_LINE = re.compile(rf"^\s*-\s+({CRITERION}):\s+`([\w.]+)`\s*$")
QUESTION_LINE = re.compile(rf"^\s*-\s+({CRITERION}):\s+(\S.*)$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
TEST_COMMAND = ("python3", "-m", "unittest", "discover", "-s", "tests", "-v")
SPEC_SECTIONS = {
    "test evidence": "tests",
    "テストの根拠": "tests",
    "review questions": "questions",
    "レビュー時の確認事項": "questions",
}


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.passed = set()
        self.skipped_tests = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.add(test.id())

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.skipped_tests.add(getattr(test, "test_case", test).id())

    def failed_tests(self):
        failed = {}
        for label, tests in (
            ("Assertion failure", [test for test, _ in self.failures]),
            ("Test or fixture error", [test for test, _ in self.errors]),
            ("Unexpected success", self.unexpectedSuccesses),
        ):
            for test in tests:
                parent = getattr(test, "test_case", test)
                failed.setdefault(parent.id(), set()).add(label)
        return failed

    def outcomes(self, failed):
        outcomes = dict.fromkeys(self.passed, "passed")
        outcomes.update(dict.fromkeys(self.skipped_tests, "skipped"))
        outcomes.update((test.id(), "expected failure") for test, _ in self.expectedFailures)
        outcomes.update(dict.fromkeys(failed, "failed"))
        return outcomes


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True, timeout=15).stdout


def assertion_count(method):
    count = 0
    nodes = list(method.body)
    while nodes:
        node = nodes.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Assert) and not isinstance(node.test, ast.Constant):
            count += 1
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            receiver = node.func.value
            args = node.args
            if (isinstance(receiver, ast.Name) and receiver.id == "self" and node.func.attr.startswith("assert")
                    and any(not isinstance(arg, ast.Constant) for arg in args)):
                # Comparing an expression with itself can leave a broken implementation green.
                same_operand = (node.func.attr in {"assertEqual", "assertIs"} and len(args) >= 2
                                and ast.dump(args[0]) == ast.dump(args[1]))
                count += not same_operand
        nodes.extend(ast.iter_child_nodes(node))
    return count


def test_assertions(path, revision):
    tree = ast.parse(git("cat-file", "blob", f"{revision}:{path.as_posix()}"), filename=path.as_posix())
    module = ".".join(path.relative_to("tests").with_suffix("").parts)
    return {
        f"{module}.{cls.name}.{method.name}": (assertion_count(method), method.lineno)
        for cls in tree.body if isinstance(cls, ast.ClassDef)
        for method in cls.body if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
        and method.name.startswith("test")
    }


def assertion_questions(path, base, head, passing_tests):
    label = f"<code>{markdown(path)}</code>"
    try:
        before = test_assertions(path, base)
        after = test_assertions(path, head)
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
        return [f"Can you review the assertion changes in {label}? Katsuo could not compare the test file."]
    questions = []
    for name in sorted(passing_tests & before.keys() & after.keys()):
        old_count, _ = before[name]
        new_count, line = after[name]
        if new_count < old_count:
            location = f"<code>{markdown(path)}:{line}</code>"
            questions.append(
                f"Can you verify the lost assertion coverage in <code>{markdown(name)}</code> at {location}? "
                f"The test passed with {new_count} recognized assertions, down from {old_count}."
            )
    return questions


def review_scope(base, head, passing_tests):
    base = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode("ascii").strip()
    # A rename still changes the original path, which may be a quality control.
    changes = git("diff", "--name-status", "--no-renames", "-z", base, head, "--")
    entries = changes.split(b"\0")
    specs, controls, removed = {}, [], []
    questions = []
    for status, name in zip(entries[::2], entries[1::2]):
        path = Path(os.fsdecode(name))
        directory = path.parts[0]
        is_spec = path.parts[:2] == ("docs", "specs") and path.suffix == ".md"
        if status == b"D" and (is_spec or directory == "tests"):
            removed.append(path)
        elif is_spec:
            specs[path] = None if status == b"A" else base
        if status in {b"M", b"T"} and directory == "tests" and path.match("test*.py"):
            questions.extend(assertion_questions(path, base, head, passing_tests))
        if (
            path.as_posix() in {"quality.py", "pr_status.py"}
            or path.parts[:2] == (".github", "workflows") or directory == "hooks"
        ):
            controls.append(path)

    if controls:
        paths = ", ".join(f"<code>{markdown(path)}</code>" for path in controls)
        questions.append(f"Can you confirm the changes to CI or Katsuo’s quality controls? {paths}")
    if removed:
        paths = ", ".join(f"<code>{markdown(path)}</code>" for path in removed)
        questions.append(f"Can you confirm the removal of these specs or test files? {paths}")
    return base, specs, questions


def read_spec(path, revision=None):
    if revision is None:
        contents = path.read_text(encoding="utf-8-sig")
    else:
        contents = git("cat-file", "blob", f"{revision}:{path.as_posix()}").decode("utf-8-sig")
    criteria = {}
    links = {}
    review_questions = {}
    section = None
    section_level = 0
    fence = None
    for number, line in enumerate(contents.splitlines(), 1):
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
            new_section = SPEC_SECTIONS.get(heading[2].casefold())
            if new_section:
                section, section_level = new_section, level
            elif level <= section_level:
                section = None
            continue
        if not line.strip():
            continue
        if section == "tests":
            match = EVIDENCE_LINE.fullmatch(line)
            if not match:
                raise ValueError(
                    f"line {number} must link a criterion to a test as '- AC1: `module.Class.test_method`'"
                )
            links.setdefault(match[1], set()).add(match[2])
        elif section == "questions":
            match = QUESTION_LINE.fullmatch(line)
            if not match:
                raise ValueError(
                    f"line {number} must link a criterion to a review question as '- AC1: What should we decide?'"
                )
            if match[1] in review_questions:
                raise ValueError(f"line {number} repeats the review question for {match[1]}")
            review_questions[match[1]] = match[2].strip()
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
    unknown = review_questions.keys() - criteria.keys()
    if unknown:
        raise ValueError(f"review questions refer to unknown criteria ({', '.join(sorted(unknown))})")
    return criteria, links, review_questions


def markdown(value):
    return escape(str(value)).replace("\n", " ").replace("|", "&#124;")


def evidence_removals(path, base, current):
    label = f"<code>{markdown(path)}</code>"
    try:
        old_criteria, old_links, old_questions = read_spec(path, base)
    except (OSError, ValueError, subprocess.SubprocessError):
        return [f"Can you compare {label} with the base revision? Katsuo could not read its previous evidence."]

    criteria, links, review_questions = current
    questions = []
    removed_criteria = [criterion for criterion in old_criteria if criterion not in criteria]
    if removed_criteria:
        questions.append(f"Can you confirm the removed criteria in {label}? {', '.join(removed_criteria)}.")

    removed_links = []
    for criterion, tests in old_links.items():
        if criterion in criteria:
            removed_tests = sorted(tests - links.get(criterion, set()))
            if removed_tests:
                names = ", ".join(f"<code>{name}</code>" for name in removed_tests)
                removed_links.append(f"{criterion} ({names})")
    if removed_links:
        questions.append(f"Can you confirm the removed test links in {label}? {', '.join(removed_links)}.")

    cleared = [criterion for criterion in old_questions if criterion in criteria and criterion not in review_questions]
    if cleared:
        questions.append(f"Can you confirm the removed review questions in {label}? {', '.join(cleared)}.")
    return questions


def report_spec(path, outcomes, *, base=None, head=None):
    label = markdown(path)
    lines = [f"### {label}", ""]
    evidence = {"path": path.as_posix(), "error": None, "criteria": []}
    try:
        current = read_spec(path, head)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        question = (
            f"Can you verify the requirements in <code>{label}</code>? Its evidence or review questions could not be read."
        )
        evidence["error"] = str(error)
        return [*lines, f"Evidence unavailable. {markdown(error)}", ""], [question], evidence
    criteria, links, review_questions = current
    header = "| Criterion | Status | Linked tests |"
    separator = "| --- | --- | --- |"
    if review_questions:
        header += " Review question |"
        separator += " --- |"
    lines.extend([header, separator])
    missing = []
    questions = evidence_removals(path, base, current) if base is not None else []
    for criterion, requirement in criteria.items():
        tests = {name: outcomes.get(name, "did not run") for name in sorted(links.get(criterion, ()))}
        all_passed = bool(tests) and all(outcome == "passed" for outcome in tests.values())
        question = markdown(review_questions.get(criterion, ""))
        if "failed" in tests.values():
            status = "Failing evidence"
        elif question and (not tests or all_passed):
            status = "Needs human review"
        elif all_passed:
            status = "Passing evidence"
        else:
            status = "Needs evidence"
            if not question:
                missing.append(criterion)
        evidence["criteria"].append({
            "id": criterion, "requirement": requirement, "status": status.lower().replace(" ", "_"),
            "tests": {name: outcome.replace(" ", "_") for name, outcome in tests.items()},
            "review_question": review_questions.get(criterion),
        })
        linked = ", ".join(f"`{name}` ({outcome})" for name, outcome in tests.items())
        row = f"| **{criterion}** {markdown(requirement)} | {status} | {linked or 'No test linked'} |"
        lines.append(f"{row} {question} |" if review_questions else row)
        if question:
            request = f"**{criterion}** in <code>{label}</code> — {question}"
            if status == "Needs evidence":
                request += " The linked tests also need passing evidence."
            questions.append(request)
    if missing:
        questions.append(
            f"Can you verify {', '.join(missing)} in <code>{label}</code>? Passing linked tests are missing."
        )
    return [*lines, ""], questions, evidence


def failure_details(failed, affected):
    failures = []
    for name, kinds in sorted(failed.items()):
        # Discovery and fixture errors have no test method to filter on.
        rerun = None
        if not name.startswith("unittest.loader._FailedTest.") and all(
            part.isidentifier() for part in name.split(".")
        ):
            rerun = [*TEST_COMMAND, "-k", name]
        failures.append({
            "test_id": name, "kinds": sorted(kinds), "rerun_args": rerun,
            "linked_criteria": [
                {"spec": path, "criteria": criteria} for path, criteria in affected.get(name, {}).items()
            ],
        })
    return failures


def author_actions(failures):
    action = "Fix the test suite failures and rerun CI." if failures else "Restore test execution and rerun CI."
    lines = ["**Advisory decision — Needs author action**", "", action, ""]
    for failure in failures:
        details = f"- <code>{markdown(failure['test_id'])}</code> — {', '.join(failure['kinds'])}."
        linked = [
            f"<code>{markdown(item['spec'])}</code> ({', '.join(item['criteria'])})"
            for item in failure["linked_criteria"]
        ]
        if linked:
            details += f" Linked criteria {', '.join(linked)}."
        lines.append(details)
        if failure["rerun_args"]:
            lines.append(f"  - Rerun locally with `{shlex.join(failure['rerun_args'])}`.")
    if failures:
        lines.append("")
    lines.extend([f"Run the full suite locally with `{shlex.join(TEST_COMMAND)}`.", ""])
    return lines


def decision_lines(decision, failures, questions):
    if decision is None:
        return []
    if decision == "needs_author_action":
        return author_actions(failures)
    if decision == "needs_human_decision":
        return ["**Advisory decision — Needs your decision**", "", *(f"- {question}" for question in questions), ""]
    return [
        "**Advisory decision — Would proceed**", "",
        "The suite and all linked tests passed. The changed paths did not trigger additional review rules.", "",
    ]


def write_json(path, report):
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            json.dump(report, output, indent=2)
            output.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def github_run(event_path):
    event = json.loads(event_path.read_text(encoding="utf-8"))
    return {
        "repository": event["repository"]["full_name"],
        "pull_request": event["number"],
        "source_head": event["pull_request"]["head"]["sha"],
        "run_id": int(os.environ["GITHUB_RUN_ID"]),
        "run_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
    }


def model_evidence(model, base, head, specs):
    try:
        diff, anchors = local_review.prepare_diff(local_review.git_diff(base, head))
        inferred = local_review.infer_supporting_files(head, anchors, {})
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return {"status": "unavailable", "reason": str(error), "specs": []}

    reports = []
    for spec in specs:
        path = spec["path"]
        entry = {"path": path, "findings": []}
        try:
            if spec["error"] is not None:
                raise ValueError("The acceptance spec is invalid.")
            text = local_review.git_blob(path, head, local_review.MAX_INPUT_BYTES).decode("utf-8-sig")
            entry.update(local_review.review(model, text, diff, anchors, inferred=inferred))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            entry["error"] = str(error)
        reports.append(entry)
    status = "incomplete" if any("error" in entry for entry in reports) else "complete"
    return {"status": status, "specs": reports}


def model_review_lines(evidence):
    lines = ["### Local model review", ""]
    questions = []
    if "reason" in evidence:
        lines.extend([markdown(evidence["reason"]), ""])
    if evidence["status"] in {"unavailable", "incomplete"}:
        questions.append("Can you verify the changes manually? The requested local model review did not complete.")
    for entry in evidence["specs"]:
        label = f"<code>{markdown(entry['path'])}</code>"
        if "error" in entry:
            lines.append(f"- {label} — {markdown(entry['error'])}")
        elif not entry["findings"]:
            lines.append(f"- {label} — No findings reported.")
        for finding in entry["findings"]:
            location = f"<code>{markdown(finding['location'])}</code>"
            question = f"Can you confirm this possible spec violation at {location}? {markdown(finding['impact'])}"
            questions.append(question)
            lines.append(f"- {location} — {markdown(finding['impact'])} Requirement from {label} — {markdown(finding['requirement'])}")
    return [*lines, ""], questions


def checkout_state():
    head, tree = git("--no-replace-objects", "rev-parse", "HEAD^{commit}", "HEAD^{tree}").decode("ascii").splitlines()
    return head, tree, bool(git("status", "--porcelain"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--spec", type=Path, action="append", help="Spec file to report on (repeatable)")
    selection.add_argument("--base", help="Select specs added or changed between this Git revision and HEAD")
    parser.add_argument("--json-report", type=Path, help="Also write a machine-readable report to this file")
    parser.add_argument("--github-event", type=Path, help="GitHub Actions PR event for binding the JSON to its run")
    parser.add_argument("--local-review-model", help="Also review the change with this installed local Ollama model")
    args = parser.parse_args()
    if args.local_review_model is not None and args.base is None:
        parser.error("--local-review-model requires --base")

    try:
        before = checkout_state()
    except (OSError, subprocess.SubprocessError):
        before = None
    suite = unittest.defaultTestLoader.discover("tests") if Path("tests").is_dir() else unittest.TestSuite()
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    success = result.wasSuccessful() and result.testsRun > 0
    verdict = "passed" if success else "failed"
    lines = [f"Test suite {verdict} ({result.testsRun} tests run).", ""]
    specs = dict.fromkeys(args.spec or ())
    head = base = dirty = tested_tree = None
    questions = []
    try:
        head, tree, dirty = checkout_state()
        dirty = dirty or bool(before and before[2])
        checkout = f"Checkout `{head}`"
        if dirty:
            checkout += " with working-tree changes"
            questions.append("Can you rerun from a clean checkout so the test run can be tied to the PR revision?")
        lines.extend([f"{checkout}.", ""])
        if not before or before[:2] != (head, tree):
            dirty = True
            questions.append("Can you rerun the tests? Katsuo could not verify that the checkout stayed on one revision.")
        elif not dirty:
            tested_tree = tree
        if args.base is not None:
            base, specs, scope_questions = review_scope(args.base, head, result.passed)
            lines.extend([f"Compared with base `{base}`.", ""])
            questions.extend(scope_questions)
    except (OSError, subprocess.SubprocessError):
        lines.extend(["Git revision or diff unavailable.", ""])
        questions.append("Can you confirm the PR base and rerun? Katsuo could not verify the revision or change scope.")
    else:
        if not specs:
            lines.extend(["No added or changed specifications under `docs/specs/`.", ""])
            questions.append("Can you confirm whether this change needs an acceptance spec? The diff contains none.")

    failed = result.failed_tests()
    outcomes = result.outcomes(failed)
    affected = {}
    spec_reports = []
    for spec, previous in specs.items():
        spec_lines, spec_questions, evidence = report_spec(spec, outcomes, base=previous, head=head if base else None)
        lines.extend(spec_lines)
        questions.extend(spec_questions)
        spec_reports.append(evidence)
        for criterion in evidence["criteria"]:
            for name in failed.keys() & criterion["tests"].keys():
                affected.setdefault(name, {}).setdefault(evidence["path"], []).append(criterion["id"])
    failures = failure_details(failed, affected)
    model_report = None
    if args.local_review_model is not None:
        if not success or dirty or base is None or not spec_reports:
            model_report = {"status": "skipped", "reason": "Local review needs passing tests, a clean revision, and a changed spec.", "specs": []}
        else:
            model_report = model_evidence(args.local_review_model, base, head, spec_reports)
        model_lines, model_questions = model_review_lines(model_report)
        lines.extend(model_lines)
        questions.extend(model_questions)
    decision = None
    if args.base is not None:
        if not success:
            decision = "needs_author_action"
        elif questions:
            decision = "needs_human_decision"
        else:
            decision = "would_proceed"
    summary = "\n".join(["## Katsuo acceptance evidence", "", *decision_lines(decision, failures, questions), *lines])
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
    if args.json_report is not None:
        try:
            write_json(args.json_report, {
                "schema_version": 1,
                "decision": decision,
                "github": github_run(args.github_event) if args.github_event is not None else None,
                "revisions": {"head": head, "base": base, "tested_tree": tested_tree, "working_tree_dirty": dirty},
                "suite": {
                    "passed": success, "tests_run": result.testsRun, "failures": failures,
                    "rerun_args": TEST_COMMAND,
                },
                "review_questions_markdown": questions if decision == "needs_human_decision" else [],
                "specs": spec_reports,
                "local_review": model_report,
            })
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Katsuo: could not write the JSON report ({error}).", file=sys.stderr)
            return 1
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
