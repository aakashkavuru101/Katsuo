"""Read Katsuo's current advisory report for an open GitHub pull request."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.parse import urlencode


DECISIONS = {"would_proceed", "needs_author_action", "needs_human_decision"}
CHECK_BUCKETS = ("pass", "fail", "pending", "skipping", "cancel")
REQUEST_TIMEOUT = 30


class WatchDeadlineExpired(Exception):
    """The watch deadline elapsed during a GitHub request."""


def valid_repo_name(repo):
    return bool(re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo)) and repo.split("/", 1)[1] not in {".", ".."}


def gh(*args, deadline=None):
    remaining = deadline - monotonic() if deadline is not None else REQUEST_TIMEOUT
    if remaining <= 0:
        raise WatchDeadlineExpired
    try:
        return subprocess.run(
            ["gh", *args], capture_output=True, encoding="utf-8", check=True, timeout=min(REQUEST_TIMEOUT, remaining),
        ).stdout
    except subprocess.TimeoutExpired as error:
        if deadline is not None and remaining <= REQUEST_TIMEOUT:
            raise WatchDeadlineExpired from error
        raise


def pr_revision(repo, number, *, deadline=None):
    pull = json.loads(gh("api", f"repos/{repo}/pulls/{number}", deadline=deadline))
    return pull["state"], pull["head"]["sha"], pull["base"]["sha"], pull["merge_commit_sha"]


def latest_run(repo, number, source_head, *, deadline=None):
    query = urlencode({"event": "pull_request", "head_sha": source_head, "per_page": 100})
    endpoint = f"repos/{repo}/actions/workflows/test.yml/runs?{query}"
    pages = json.loads(gh("api", "--paginate", "--slurp", endpoint, deadline=deadline))
    runs = (
        run for page in pages for run in page["workflow_runs"]
        if run["head_sha"] == source_head and (
            not run["pull_requests"] or any(pull["number"] == number for pull in run["pull_requests"])
        )
    )
    return max(runs, key=lambda run: run["run_number"], default=None)


def download_report(repo, run_id, *, deadline=None):
    with TemporaryDirectory() as folder:
        gh(
            "run", "download", str(run_id), "--repo", repo, "--name", "katsuo-decision", "--dir", folder,
            deadline=deadline,
        )
        return json.loads((Path(folder) / "katsuo-decision.json").read_text(encoding="utf-8"))


def report_matches_run(report, repo, number, source_head, run):
    binding = report.get("github")
    return isinstance(binding, dict) and (
        str(binding.get("repository", "")).casefold() == repo.casefold()
        and binding.get("pull_request") == number and binding.get("source_head") == source_head
        and binding.get("run_id") == run["id"] and binding.get("run_attempt") == run["run_attempt"]
    )


def pr_checks(repo, number, *, deadline=None):
    try:
        output = gh(
            "pr", "checks", str(number), "--repo", repo, "--json", "bucket,state,name,workflow,link", deadline=deadline,
        )
    except subprocess.CalledProcessError as error:
        if error.returncode not in {1, 8} or not error.stdout:
            raise
        output = error.stdout
    checks = json.loads(output)
    if not isinstance(checks, list) or not checks or any(
        not isinstance(check, dict) or check.get("bucket") not in CHECK_BUCKETS for check in checks
    ):
        raise ValueError("GitHub did not provide recognizable PR check results.")
    return checks


def current_report(repo, number, *, deadline=None):
    result = {"repository": repo, "pull_request": number}
    start = pr_revision(repo, number, deadline=deadline)
    state, source_head, base, merge = start
    if state != "open":
        return dict(result, status="unavailable", reason="The pull request is closed.")

    run = latest_run(repo, number, source_head, deadline=deadline)
    if run is None:
        return dict(result, status="pending", reason="No Katsuo workflow run exists for the current PR head.")
    result["run_url"] = run["html_url"]
    if run["status"] != "completed":
        return dict(result, status="pending", reason="The latest Katsuo workflow run is still in progress.")
    if run["conclusion"] not in {"success", "failure"}:
        return dict(result, status="unavailable", reason=f"The workflow concluded with {run['conclusion']}.")
    if not merge:
        return dict(result, status="unavailable", reason="GitHub has not provided a test merge revision.")

    try:
        report = download_report(repo, run["id"], deadline=deadline)
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(result, status="unavailable", reason="The latest run has no readable Katsuo decision artifact.")
    if (
        not isinstance(report, dict) or report.get("schema_version") != 1
        or not isinstance(report.get("decision"), str) or report["decision"] not in DECISIONS
        or not isinstance(report.get("github"), dict) or not isinstance(report.get("revisions"), dict)
    ):
        return dict(result, status="unavailable", reason="The artifact has an unsupported decision report format.")
    if (run["conclusion"] == "failure") != (report["decision"] == "needs_author_action"):
        return dict(result, status="unavailable", reason="The artifact's decision disagrees with the workflow result.")

    revisions = report["revisions"]
    if (
        not report_matches_run(report, repo, number, source_head, run)
        or revisions.get("base") != base or revisions.get("head") != merge
        or revisions.get("working_tree_dirty") is not False
    ):
        return dict(result, status="stale", reason="The artifact does not match the current PR revision and run attempt.")

    try:
        checks = pr_checks(repo, number, deadline=deadline)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return dict(result, status="unavailable", reason="Katsuo could not verify the current GitHub PR checks.")
    if pr_revision(repo, number, deadline=deadline) != start:
        return dict(result, status="stale", reason="The pull request changed while Katsuo was reading its report.")
    latest = latest_run(repo, number, source_head, deadline=deadline)
    if latest is None or (latest["id"], latest["run_attempt"], latest["status"]) != (
        run["id"], run["run_attempt"], "completed"
    ):
        return dict(result, status="stale", reason="The current workflow run changed while Katsuo was reading its report.")

    failed = [check for check in checks if check["bucket"] in {"fail", "cancel"}]
    pending = [check for check in checks if check["bucket"] == "pending"]
    decision = report["decision"]
    if failed:
        decision = "needs_author_action"
    elif pending and decision != "needs_author_action":
        return dict(
            result, status="pending", reason="GitHub PR checks are still in progress.",
            checks=checks, blocking_checks=pending,
        )
    questions = report.get("review_questions_markdown", []) if decision == "needs_human_decision" else []
    return dict(
        result, status="current", decision=decision, checks=checks, blocking_checks=failed,
        review_questions_markdown=questions, report=report,
    )


def timed_out(result):
    return dict(
        result, status="timeout", reason="Timed out waiting for a current PR decision.",
        last_status=result.get("status"), last_reason=result.get("reason"),
    )


def watch_report(repo, number, *, deadline, interval):
    result = {"repository": repo, "pull_request": number}
    while monotonic() < deadline:
        try:
            result = current_report(repo, number, deadline=deadline)
        except WatchDeadlineExpired:
            break
        if result["status"] not in {"pending", "stale"}:
            return result
        remaining = deadline - monotonic()
        if remaining > 0:
            sleep(min(interval, remaining))
    return timed_out(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int, help="GitHub pull request number")
    parser.add_argument("--repo", help="GitHub OWNER/REPO (defaults to this checkout's repository)")
    parser.add_argument("--watch", action="store_true", help="Wait through pending or stale reports")
    parser.add_argument("--timeout", type=int, help="Watch limit in seconds (default 300)")
    parser.add_argument("--interval", type=int, help="Seconds between watch retries (default 5)")
    args = parser.parse_args()
    if args.number < 1:
        parser.error("the pull request number must be positive")
    if not args.watch and (args.timeout is not None or args.interval is not None):
        parser.error("--timeout and --interval require --watch")
    if any(value is not None and value < 1 for value in (args.timeout, args.interval)):
        parser.error("--timeout and --interval must be positive")
    deadline = monotonic() + (args.timeout or 300) if args.watch else None
    repo = args.repo
    try:
        if repo is None:
            repo = gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner", deadline=deadline).strip()
        if not valid_repo_name(repo):
            parser.error("--repo must be a GitHub OWNER/REPO")
        if deadline is None:
            result = current_report(repo, args.number)
        else:
            result = watch_report(repo, args.number, deadline=deadline, interval=args.interval or 5)
    except WatchDeadlineExpired:
        result = timed_out({"repository": repo, "pull_request": args.number})
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        reason = getattr(error, "stderr", None) or str(error)
        result = {"repository": repo, "pull_request": args.number, "status": "unavailable", "reason": reason.strip()}
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "current" else 1


if __name__ == "__main__":
    sys.exit(main())
