# Read the current PR decision

## Goal

Give a coding agent an advisory decision tied to the current GitHub pull request and workflow attempt.

## Acceptance criteria

- **AC1:** PR artifacts identify the repository, PR number, source head, workflow run, and run attempt.
- **AC2:** The reader returns a matching report for a completed current run, including a test failure with **Needs author action**. It checks the source, base, test merge commit, and workflow identity before returning the report.
- **AC3:** The reader reports pending or unavailable evidence without using an older report. It withholds artifacts for a different revision or attempt, or a decision that conflicts with the workflow result. It checks for PR updates and reruns after downloading.

## Test evidence

- AC1: `test_quality.QualityTest.test_github_artifact_records_pr_and_workflow_attempt`
- AC2: `test_pr_status.CurrentReportTest.test_returns_current_success_and_author_action_reports`
- AC2: `test_pr_status.CurrentReportTest.test_prefers_the_latest_run_for_the_commit_and_pr`
- AC3: `test_pr_status.CurrentReportTest.test_does_not_use_old_reports_when_latest_run_is_pending_or_unavailable`
- AC3: `test_pr_status.CurrentReportTest.test_withholds_artifacts_with_mismatched_revision_or_attempt`
- AC3: `test_pr_status.CurrentReportTest.test_withholds_reports_after_a_concurrent_pr_update_or_rerun`
- AC3: `test_pr_status.CurrentReportTest.test_missing_artifacts_and_legacy_reports_are_unavailable`
- AC3: `test_pr_status.CurrentReportTest.test_withholds_a_proceed_decision_if_the_workflow_later_failed`
