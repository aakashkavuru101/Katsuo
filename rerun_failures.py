"""Reproduce a Katsuo CI failure with the local unittest suite."""

import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import subprocess
import sys
import unittest

from quality import EvidenceResult, checkout_state
from release_evidence import GIT_ID


def failed_test_ids(document):
    if not isinstance(document, dict):
        raise ValueError("A Katsuo decision report is required.")
    report = document.get("report", document)
    if document is not report and (
        document.get("status") != "current" or document.get("decision") != "needs_author_action"
    ):
        raise ValueError("The PR status must contain a current author-action decision.")
    if (not isinstance(report, dict) or report.get("schema_version") != 1
            or report.get("decision") != "needs_author_action" or report["suite"].get("passed") is not False):
        raise ValueError("The report has no failing Katsuo test suite to reproduce.")
    revisions = report["revisions"]
    tree = revisions.get("tested_tree")
    if revisions.get("working_tree_dirty") is not False or not isinstance(tree, str) or not GIT_ID.fullmatch(tree):
        raise ValueError("The report needs a tested tree from a clean checkout.")
    failures = report["suite"]["failures"]
    if not isinstance(failures, list) or not failures or any(
        not isinstance(failure, dict) or not isinstance(failure.get("test_id"), str) or not failure["test_id"]
        for failure in failures
    ):
        raise ValueError("The report has no test failures to reproduce.")
    return tree, {failure["test_id"] for failure in failures}


def suite_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from suite_ids(item)
        else:
            yield item.id()


def reproduce(document):
    tree, expected = failed_test_ids(document)
    before = checkout_state()
    if before[1] != tree or before[2]:
        raise ValueError("The checkout must be clean and match the tree tested by CI.")

    targeted = all(
        not name.startswith("unittest.loader._FailedTest.") and all(part.isidentifier() for part in name.split("."))
        for name in expected
    )
    loader = unittest.TestLoader()
    if targeted:
        loader.testNamePatterns = sorted(expected)
    with redirect_stdout(sys.stderr):
        suite = loader.discover("tests")
        if targeted and set(suite_ids(suite)) != expected:
            raise ValueError("The reported tests could not be selected exactly in this checkout.")
        result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    if checkout_state() != before:
        raise ValueError("The checkout changed during the rerun.")

    failed = result.failed_tests()
    if targeted:
        unverified = expected - result.passed - failed.keys()
    else:
        unverified = {name for name, outcome in result.outcomes(failed).items()
                      if outcome in {"skipped", "expected failure"}}
    if not failed and not unverified and result.testsRun == 0:
        raise ValueError("The rerun executed no tests.")
    reproduced = sorted(expected & failed.keys())
    if reproduced:
        status = "reproduced"
    elif failed:
        status = "different_failure"
    elif unverified:
        status = "inconclusive"
    else:
        status = "passed"
    return {
        "status": status, "selection": "targeted" if targeted else "full_suite",
        "tested_tree": tree, "tests_run": result.testsRun,
        "reproduced": reproduced, "not_reproduced": sorted(expected - failed.keys()),
        "unverified": sorted(unverified),
        "failures": [{"test_id": name, "kinds": sorted(failed[name])} for name in sorted(failed)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="Katsuo artifact or current pr_status.py JSON")
    args = parser.parse_args(argv)
    try:
        result = reproduce(json.loads(args.report.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, subprocess.SubprocessError) as error:
        result = {"status": "unavailable", "reason": str(error)}
    print(json.dumps(result, indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    sys.exit(main())
