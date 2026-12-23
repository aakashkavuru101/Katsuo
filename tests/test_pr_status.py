"""Check current PR decisions against GitHub metadata and artifacts."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import subprocess
import unittest
from unittest.mock import patch

import pr_status


REPO = "example/Katsuo"
NUMBER = 23
REVISION = ("open", "source-head", "base-head", "test-merge")
RUN = {
    "id": 123, "run_number": 20, "run_attempt": 2, "status": "completed", "conclusion": "success",
    "head_sha": "source-head", "html_url": "https://github.com/example/Katsuo/actions/runs/123",
    "pull_requests": [{"number": NUMBER}],
}
REPORT = {
    "schema_version": 1, "decision": "would_proceed",
    "github": {
        "repository": REPO, "pull_request": NUMBER, "source_head": "source-head", "run_id": 123, "run_attempt": 2,
    },
    "revisions": {"head": "test-merge", "base": "base-head", "working_tree_dirty": False},
}
PASSING_CHECK = {"name": "Tests", "bucket": "pass"}


class CurrentReportTest(unittest.TestCase):
    def setUp(self):
        checks = patch("pr_status.pr_checks", return_value=[PASSING_CHECK])
        self.checks = checks.start()
        self.addCleanup(checks.stop)

    def test_returns_current_success_and_author_action_reports(self):
        for conclusion, decision in (("success", "would_proceed"), ("failure", "needs_author_action")):
            with self.subTest(conclusion=conclusion):
                report = dict(REPORT, decision=decision)
                with patch("pr_status.pr_revision", return_value=REVISION), \
                     patch("pr_status.latest_run", return_value=dict(RUN, conclusion=conclusion)), \
                     patch("pr_status.download_report", return_value=report) as download:
                    result = pr_status.current_report(REPO, NUMBER)
                self.assertEqual(result["status"], "current")
                self.assertEqual(result["decision"], decision)
                self.assertEqual(result["report"], report)
                download.assert_called_once_with(REPO, 123, deadline=None)

    def test_prefers_the_latest_run_for_the_commit_and_pr(self):
        pending = dict(RUN, id=124, run_number=21, status="queued", pull_requests=[])
        elsewhere = dict(RUN, id=125, run_number=22, pull_requests=[{"number": 24}])
        old_head = dict(RUN, id=126, run_number=23, head_sha="superseded")
        pages = [{"workflow_runs": [elsewhere, old_head]}, {"workflow_runs": [RUN, pending]}]
        with patch("pr_status.gh", return_value=json.dumps(pages)) as gh:
            result = pr_status.latest_run(REPO, NUMBER, "source-head")
        self.assertEqual(result, pending)
        self.assertIn("event=pull_request&head_sha=source-head", gh.call_args.args[-1])

    def test_does_not_use_old_reports_when_latest_run_is_pending_or_unavailable(self):
        for run, expected in (
            (None, "pending"), (dict(RUN, status="in_progress"), "pending"),
            (dict(RUN, conclusion="cancelled"), "unavailable"),
        ):
            with self.subTest(run=run):
                with patch("pr_status.pr_revision", return_value=REVISION), \
                     patch("pr_status.latest_run", return_value=run), patch("pr_status.download_report") as download:
                    result = pr_status.current_report(REPO, NUMBER)
                self.assertEqual(result["status"], expected)
                self.assertNotIn("report", result)
                download.assert_not_called()

    def test_withholds_artifacts_with_mismatched_revision_or_attempt(self):
        for section, key, value in (
            ("github", "repository", "another/Katsuo"), ("github", "pull_request", 24),
            ("github", "source_head", "superseded"), ("github", "run_id", 124),
            ("github", "run_attempt", 1), ("revisions", "head", "old-merge"),
            ("revisions", "base", "old-base"), ("revisions", "working_tree_dirty", True),
        ):
            with self.subTest(key=key):
                report = deepcopy(REPORT)
                report[section][key] = value
                with patch("pr_status.pr_revision", return_value=REVISION), \
                     patch("pr_status.latest_run", return_value=RUN), \
                     patch("pr_status.download_report", return_value=report):
                    result = pr_status.current_report(REPO, NUMBER)
                self.assertEqual(result["status"], "stale")
                self.assertNotIn("report", result)

    def test_withholds_reports_after_a_concurrent_pr_update_or_rerun(self):
        with patch("pr_status.pr_revision", side_effect=[REVISION, ("open", "new", "base-head", "new-merge")]), \
             patch("pr_status.latest_run", return_value=RUN), patch("pr_status.download_report", return_value=REPORT):
            self.assertEqual(pr_status.current_report(REPO, NUMBER)["status"], "stale")

        with patch("pr_status.pr_revision", return_value=REVISION), \
             patch("pr_status.latest_run", side_effect=[RUN, dict(RUN, run_attempt=3, status="queued")]), \
             patch("pr_status.download_report", return_value=REPORT):
            self.assertEqual(pr_status.current_report(REPO, NUMBER)["status"], "stale")

    def test_missing_artifacts_and_legacy_reports_are_unavailable(self):
        for response in (FileNotFoundError(), dict(REPORT, github=None), dict(REPORT, schema_version=2)):
            with self.subTest(response=response):
                with patch("pr_status.pr_revision", return_value=REVISION), \
                     patch("pr_status.latest_run", return_value=RUN), \
                     patch("pr_status.download_report", side_effect=[response]):
                    result = pr_status.current_report(REPO, NUMBER)
                self.assertEqual(result["status"], "unavailable")

    def test_withholds_a_proceed_decision_if_the_workflow_later_failed(self):
        with patch("pr_status.pr_revision", return_value=REVISION), \
             patch("pr_status.latest_run", return_value=dict(RUN, conclusion="failure")), \
             patch("pr_status.download_report", return_value=REPORT):
            result = pr_status.current_report(REPO, NUMBER)
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("disagrees with the workflow", result["reason"])

    def read_with_checks(self, checks, *, decision="would_proceed", conclusion="success"):
        self.checks.return_value = checks
        report = dict(REPORT, decision=decision, review_questions_markdown=["Has the preview been approved?"])
        with patch("pr_status.pr_revision", return_value=REVISION), \
             patch("pr_status.latest_run", return_value=dict(RUN, conclusion=conclusion)), \
             patch("pr_status.download_report", return_value=report):
            return pr_status.current_report(REPO, NUMBER)

    def test_failed_and_cancelled_checks_route_to_the_author_first(self):
        pending = {"name": "Preview", "bucket": "pending"}
        for bucket in ("fail", "cancel"):
            with self.subTest(bucket=bucket):
                blocking = {"name": "Integration", "bucket": bucket, "link": "https://example.com/checks/1"}
                result = self.read_with_checks([PASSING_CHECK, blocking, pending], decision="needs_human_decision")

                self.assertEqual(result["status"], "current")
                self.assertEqual(result["decision"], "needs_author_action")
                self.assertEqual(result["blocking_checks"], [blocking])
                self.assertEqual(result["review_questions_markdown"], [])
                self.assertEqual(result["report"]["decision"], "needs_human_decision")

    def test_pending_checks_hold_proceed_and_human_decisions(self):
        pending = {"name": "Preview", "bucket": "pending"}
        for decision in ("would_proceed", "needs_human_decision"):
            with self.subTest(decision=decision):
                result = self.read_with_checks([PASSING_CHECK, pending], decision=decision)
                self.assertEqual(result["status"], "pending")
                self.assertNotIn("decision", result)
                self.assertNotIn("report", result)
                self.assertEqual(result["blocking_checks"], [pending])

        result = self.read_with_checks([pending], decision="needs_author_action", conclusion="failure")
        self.assertEqual(result["decision"], "needs_author_action")

    def test_passing_and_skipped_checks_preserve_the_review_questions(self):
        checks = [PASSING_CHECK, {"name": "Preview", "bucket": "skipping"}]
        result = self.read_with_checks(checks, decision="needs_human_decision")

        self.assertEqual(result["status"], "current")
        self.assertEqual(result["decision"], "needs_human_decision")
        self.assertEqual(result["review_questions_markdown"], ["Has the preview been approved?"])
        self.assertEqual(result["blocking_checks"], [])

    def test_check_lookup_failure_withholds_the_verdict(self):
        self.checks.side_effect = ValueError("missing checks")
        result = self.read_with_checks([])
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("could not verify the current GitHub PR checks", result["reason"])
        self.assertNotIn("decision", result)


class GitHubChecksTest(unittest.TestCase):
    def test_reads_check_json_even_with_failed_or_pending_exit_status(self):
        for status, bucket in ((1, "fail"), (8, "pending")):
            with self.subTest(status=status):
                checks = [{"name": "CI", "bucket": bucket}]
                error = subprocess.CalledProcessError(status, "gh", output=json.dumps(checks))
                with patch("pr_status.gh", side_effect=error) as gh:
                    self.assertEqual(pr_status.pr_checks(REPO, NUMBER), checks)
                self.assertEqual(gh.call_args.args[:5], ("pr", "checks", str(NUMBER), "--repo", REPO))

    def test_rejects_missing_or_unknown_check_results(self):
        for checks in ([], {"bad": True}, [{"bucket": "unknown"}]):
            with self.subTest(checks=checks), patch("pr_status.gh", return_value=json.dumps(checks)):
                with self.assertRaises(ValueError):
                    pr_status.pr_checks(REPO, NUMBER)


class WatchReportTest(unittest.TestCase):
    def setUp(self):
        self.clock = 0
        clock = patch("pr_status.monotonic", side_effect=lambda: self.clock)
        clock.start()
        self.addCleanup(clock.stop)
        pause = patch("pr_status.sleep", side_effect=self.advance)
        self.sleep = pause.start()
        self.addCleanup(pause.stop)

    def advance(self, seconds):
        self.clock += seconds

    def test_waits_through_pending_and_stale_until_a_current_decision(self):
        pending = {"status": "pending", "reason": "Checks are running."}
        stale = {"status": "stale", "reason": "The run changed."}
        ready = {"status": "current", "decision": "needs_human_decision"}
        with patch("pr_status.current_report", side_effect=[pending, stale, ready]) as report:
            result = pr_status.watch_report(REPO, NUMBER, deadline=10, interval=2)

        self.assertEqual(result, ready)
        self.assertEqual(self.clock, 4)
        self.assertEqual(report.call_count, 3)
        report.assert_called_with(REPO, NUMBER, deadline=10)

    def test_returns_author_action_or_unavailable_without_waiting(self):
        for ready in ({"status": "current", "decision": "needs_author_action"}, {"status": "unavailable"}):
            with self.subTest(ready=ready), patch("pr_status.current_report", return_value=ready) as report:
                self.assertEqual(pr_status.watch_report(REPO, NUMBER, deadline=10, interval=2), ready)
                report.assert_called_once()
        self.sleep.assert_not_called()

    def test_timeout_preserves_the_last_observation_without_an_active_decision(self):
        pending = {"status": "pending", "reason": "Checks are running.", "blocking_checks": [{"name": "CI"}]}
        with patch("pr_status.current_report", return_value=pending) as report:
            result = pr_status.watch_report(REPO, NUMBER, deadline=3, interval=2)

        self.assertEqual(result["status"], "timeout")
        self.assertEqual(result["last_status"], "pending")
        self.assertEqual(result["last_reason"], pending["reason"])
        self.assertEqual(result["blocking_checks"], pending["blocking_checks"])
        self.assertNotIn("decision", result)
        self.assertEqual(self.clock, 3)
        self.assertEqual(report.call_count, 2)

    def test_requests_respect_the_remaining_watch_budget(self):
        self.clock = 7
        failure = subprocess.TimeoutExpired("gh", 3)
        with patch("pr_status.subprocess.run", side_effect=failure) as run:
            with self.assertRaises(pr_status.WatchDeadlineExpired):
                pr_status.gh("api", "endpoint", deadline=10)
            self.assertEqual(run.call_args.kwargs["timeout"], 3)
        with patch("pr_status.subprocess.run") as run:
            with self.assertRaises(pr_status.WatchDeadlineExpired):
                pr_status.gh("api", "endpoint", deadline=7)
            run.assert_not_called()

    def test_watch_cli_prints_only_the_final_json_and_returns_its_exit_status(self):
        for result, expected in (({"status": "current", "decision": "would_proceed"}, 0), ({"status": "timeout"}, 1)):
            with self.subTest(result=result):
                args = ["pr_status.py", str(NUMBER), "--repo", REPO, "--watch", "--timeout", "10", "--interval", "2"]
                output = StringIO()
                with patch("pr_status.sys.argv", args), patch("pr_status.watch_report", return_value=result) as watch:
                    with redirect_stdout(output):
                        self.assertEqual(pr_status.main(), expected)
                self.assertEqual(json.loads(output.getvalue()), result)
                watch.assert_called_once_with(REPO, NUMBER, deadline=10, interval=2)


if __name__ == "__main__":
    unittest.main()
