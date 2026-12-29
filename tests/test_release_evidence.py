"""Exercise the GitHub evidence lookup for merged release commits."""

from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import release_evidence


REPO = "example/Katsuo"
COMMIT, BASE, HEAD, TREE, TEST_HEAD = (letter * 40 for letter in "abcde")
PULL = {
    "number": 25, "merged_at": "2026-12-29T00:00:00Z", "merge_commit_sha": COMMIT,
    "head": {"sha": HEAD}, "base": {"sha": BASE},
}
RUN = {"id": 123, "run_attempt": 2, "status": "completed", "conclusion": "success", "html_url": "https://example.com/123"}
REPORT = {
    "schema_version": 1, "decision": "needs_human_decision",
    "revisions": {"base": BASE, "head": TEST_HEAD, "tested_tree": TREE, "working_tree_dirty": False},
    "suite": {"passed": True, "tests_run": 92},
    "github": {"repository": REPO, "pull_request": 25, "source_head": HEAD, "run_id": 123, "run_attempt": 2},
}


class MergedReleaseTest(unittest.TestCase):
    def setUp(self):
        mocks = {
            "gh": patch("pr_status.gh", return_value=json.dumps([[PULL]])),
            "run": patch("pr_status.latest_run", return_value=RUN),
            "download": patch("pr_status.download_report", return_value=REPORT),
            "git": patch("release_evidence.git", side_effect=[COMMIT.encode(), COMMIT.encode(), TREE.encode()]),
        }
        for name, mocked in mocks.items():
            setattr(self, name, mocked.start())
            self.addCleanup(mocked.stop)

    def test_reads_matching_ci_evidence_from_the_merged_pr(self):
        result = release_evidence.merged_source(REPO, "HEAD")

        self.assertEqual(result["status"], "matches")
        self.assertEqual(result["pull_request"], 25)
        self.assertEqual(result["candidate_commit"], COMMIT)
        self.assertEqual(result["tested_head"], TEST_HEAD)
        self.assertEqual(result["review_decision"], "needs_human_decision")
        self.gh.assert_called_once_with("api", "--paginate", "--slurp", f"repos/{REPO}/commits/{COMMIT}/pulls")
        self.download.assert_called_once_with(REPO, 123)
        self.assertEqual(self.run.call_count, 2)

    def test_refuses_non_merge_commits_and_ambiguous_pr_matches(self):
        for candidates in ([dict(PULL, merge_commit_sha=HEAD)], [dict(PULL, merged_at=None)], [PULL, dict(PULL, number=26)]):
            with self.subTest(candidates=candidates):
                self.git.side_effect = [COMMIT.encode()]
                self.gh.return_value = json.dumps([candidates])
                with self.assertRaisesRegex(ValueError, "one merged PR"):
                    release_evidence.merged_source(REPO, "HEAD")
        self.run.assert_not_called()
        self.download.assert_not_called()

    def test_requires_the_latest_workflow_to_be_successful(self):
        for run in (None, dict(RUN, status="queued"), dict(RUN, conclusion="failure")):
            with self.subTest(run=run):
                self.git.side_effect = [COMMIT.encode()]
                self.run.return_value = run
                with self.assertRaisesRegex(ValueError, "no current successful"):
                    release_evidence.merged_source(REPO, "HEAD")
        self.download.assert_not_called()

    def test_rejects_stale_reports_and_a_run_restarted_during_the_read(self):
        for section, key, value in (("github", "run_attempt", 1), ("github", "source_head", BASE), ("revisions", "base", HEAD)):
            with self.subTest(key=key):
                self.git.side_effect = [COMMIT.encode()]
                report = deepcopy(REPORT)
                report[section][key] = value
                self.download.return_value = report
                with self.assertRaisesRegex(ValueError, "does not match"):
                    release_evidence.merged_source(REPO, "HEAD")

        self.git.side_effect = [COMMIT.encode(), COMMIT.encode(), TREE.encode()]
        self.download.return_value = REPORT
        self.run.side_effect = [RUN, dict(RUN, run_attempt=3, status="queued")]
        with self.assertRaisesRegex(ValueError, "run changed"):
            release_evidence.merged_source(REPO, "HEAD")

    def test_reports_when_merged_source_differs_from_the_tested_tree(self):
        self.git.side_effect = [COMMIT.encode(), COMMIT.encode(), BASE.encode()]
        result = release_evidence.merged_source(REPO, "HEAD")
        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(result["candidate_tree"], BASE)


if __name__ == "__main__":
    unittest.main()
