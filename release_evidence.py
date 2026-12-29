"""Check release source and optionally record or verify a build artifact."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

import pr_status
from review import git


GIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA256 = re.compile(r"[0-9a-f]{64}")


def resolve_commit(candidate):
    commit = git("--no-replace-objects", "rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}")
    return commit.decode("ascii").strip()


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

    commit = resolve_commit(candidate)
    tree = git("--no-replace-objects", "rev-parse", "--verify", f"{commit}^{{tree}}").decode("ascii").strip()
    return {
        "status": "matches" if tested_tree == tree else "mismatch",
        "tested_head": tested_head, "tested_tree": tested_tree, "candidate_commit": commit, "candidate_tree": tree,
        "review_decision": decision,
    }


def merged_source(repo, candidate):
    commit = resolve_commit(candidate)
    endpoint = f"repos/{repo}/commits/{commit}/pulls"
    pages = json.loads(pr_status.gh("api", "--paginate", "--slurp", endpoint))
    matches = [pull for page in pages for pull in page
               if pull.get("merged_at") and pull.get("merge_commit_sha") == commit]
    if len(matches) != 1:
        raise ValueError("GitHub did not identify one merged PR for this exact commit.")

    pull = matches[0]
    number, source_head = pull["number"], pull["head"]["sha"]
    run = pr_status.latest_run(repo, number, source_head)
    if run is None or run["status"] != "completed" or run["conclusion"] != "success":
        raise ValueError("The merged PR has no current successful Katsuo workflow run.")
    report = pr_status.download_report(repo, run["id"])
    if (not isinstance(report, dict) or not pr_status.report_matches_run(report, repo, number, source_head, run)
            or report.get("revisions", {}).get("base") != pull["base"]["sha"]):
        raise ValueError("The report does not match the merged PR revisions and workflow attempt.")

    result = source_match(report, commit)
    latest = pr_status.latest_run(repo, number, source_head)
    if latest is None or any(latest[key] != run[key] for key in ("id", "run_attempt", "status", "conclusion")):
        raise ValueError("The PR workflow run changed while Katsuo was reading its evidence.")
    return dict(result, repository=repo, pull_request=number, run_url=run["html_url"], run_attempt=run["run_attempt"])


def artifact_evidence(result, artifact, build_record=None):
    if build_record is not None:
        record = json.loads(build_record.read_text(encoding="utf-8"))
        if (not isinstance(record, dict) or record.get("schema_version") != 1 or record.get("status") != "matches"
                or record.get("artifact_verification") != "recorded"):
            raise ValueError("A successful version 1 artifact build record is required.")
        expected = record.get("artifact_sha256")
        if not isinstance(expected, str) or not SHA256.fullmatch(expected):
            raise ValueError("The build record has no valid artifact digest.")
        fields = ("tested_head", "tested_tree", "candidate_commit", "candidate_tree")
        if any(record.get(key) != result[key] for key in fields):
            return dict(result, status="mismatch", reason="The build record belongs to a different release or CI revision.")
    else:
        expected = None

    if not artifact.is_file():
        raise ValueError("The release artifact must be a regular file.")
    digest = sha256()
    with artifact.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    actual = digest.hexdigest()
    evidence = dict(result, schema_version=1, artifact_sha256=actual)
    if expected is None:
        return dict(evidence, artifact_verification="recorded")
    matches = actual == expected
    return dict(
        evidence, status="matches" if matches else "mismatch",
        artifact_verification="matches" if matches else "mismatch", expected_artifact_sha256=expected,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    evidence = parser.add_mutually_exclusive_group(required=True)
    evidence.add_argument("--report", type=Path, help="Katsuo report from your CI run")
    evidence.add_argument("--merged-pr", action="store_true", help="Retrieve CI evidence for the merged GitHub PR")
    parser.add_argument("--repo", help="GitHub OWNER/REPO for --merged-pr (defaults to the current repository)")
    parser.add_argument("--commit", required=True, help="Git commit, branch, or tag selected for the release")
    parser.add_argument("--artifact", type=Path, help="Build artifact file to record or verify")
    parser.add_argument("--build-record", type=Path, help="Trusted build record to verify against")
    args = parser.parse_args(argv)
    if args.build_record is not None and args.artifact is None:
        parser.error("--build-record requires --artifact")
    if args.repo is not None and not args.merged_pr:
        parser.error("--repo requires --merged-pr")
    try:
        if args.merged_pr:
            repo = args.repo or pr_status.gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()
            if not pr_status.valid_repo_name(repo):
                parser.error("--repo must be a GitHub OWNER/REPO")
            result = merged_source(repo, args.commit)
        else:
            result = source_match(json.loads(args.report.read_text(encoding="utf-8")), args.commit)
        if result["status"] == "matches" and args.artifact is not None:
            result = artifact_evidence(result, args.artifact, args.build_record)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        result = {"status": "unavailable", "reason": str(error)}
    print(json.dumps(result, indent=2))
    return int(result["status"] != "matches")


if __name__ == "__main__":
    sys.exit(main())
