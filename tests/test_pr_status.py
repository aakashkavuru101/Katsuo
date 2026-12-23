"""Check current PR decisions against GitHub metadata and artifacts."""

from copy import deepcopy
import json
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


class CurrentReportTest(unittest.TestCase):
    def test_returns_current_success_and_author_action_reports(self):
        for conclusion, decision in (("success", "would_proceed"), ("failure", "needs_author_action")):
            with self.subTest(conclusion=conclusion):
                report = dict(REPORT, decision=decision)
                with patch("pr_status.pr_revision", return_value=REVISION), \
                     patch("pr_status.latest_run", return_value=dict(RUN, conclusion=conclusion)), \
                     patch("pr_status.download_report", return_value=report) as download:
                    result = pr_status.current_report(REPO, NUMBER)
                self.assertEqual(result["status"], "current")
                self.assertEqual(result["report"], report)
                download.assert_called_once_with(REPO, 123)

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


if __name__ == "__main__":
    unittest.main()
