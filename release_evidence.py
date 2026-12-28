"""Check whether a release commit has the same source tree tested by CI."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from review import git


GIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def source_match(report, candidate):
    if not isinstance(report, dict) or report.get("schema_version") != 1:
        raise ValueError("A version 1 Katsuo report is required.")
    revisions = report["revisions"]
    tested_head = revisions.get("head")
    tested_tree = revisions.get("tested_tree")
    base = revisions.get("base")
    if not all(isinstance(value, str) and GIT_ID.fullmatch(value) for value in (tested_head, tested_tree, base)):
        raise ValueError("The report needs a tested revision, source tree, and base revision.")
    decision = report.get("decision")
    tests = report["suite"]
    if (revisions.get("working_tree_dirty") is not False or tests.get("passed") is not True
            or type(tests.get("tests_run")) is not int or tests["tests_run"] < 1
            or decision not in ("would_proceed", "needs_human_decision")):
        raise ValueError("The report must come from passing tests on a clean PR revision.")

    commit = git("--no-replace-objects", "rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}")
    commit = commit.decode("ascii").strip()
    tree = git("--no-replace-objects", "rev-parse", "--verify", f"{commit}^{{tree}}").decode("ascii").strip()
    return {
        "status": "matches" if tested_tree == tree else "mismatch",
        "tested_head": tested_head, "tested_tree": tested_tree, "candidate_commit": commit, "candidate_tree": tree,
        "review_decision": decision,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="Katsuo report from your CI run")
    parser.add_argument("--commit", required=True, help="Git commit, branch, or tag selected for the release")
    args = parser.parse_args(argv)
    try:
        result = source_match(json.loads(args.report.read_text(encoding="utf-8")), args.commit)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        result = {"status": "unavailable", "reason": str(error)}
    print(json.dumps(result, indent=2))
    return int(result["status"] != "matches")


if __name__ == "__main__":
    sys.exit(main())
