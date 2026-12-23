# Route PR decisions with GitHub checks

## Goal

Make an agent's next action reflect the current GitHub PR checks as well as Katsuo's own acceptance evidence.

## Acceptance criteria

- **AC1:** A failed or cancelled GitHub PR check returns **Needs author action** with the blocking check details. It takes priority over pending checks and reviewer questions. The original Katsuo artifact remains available in the current response.
- **AC2:** Pending checks withhold **Would proceed** and **Needs human decision**. A known Katsuo test failure still goes to the author while other checks run.
- **AC3:** Passing and skipped checks preserve the Katsuo verdict and any active review questions. Missing or unrecognized check data withholds an active decision.
- **AC4:** Changes to the live PR decision reader trigger a human decision in the acceptance-evidence report.

## Test evidence

- AC1: `test_pr_status.CurrentReportTest.test_failed_and_cancelled_checks_route_to_the_author_first`
- AC1: `test_pr_status.GitHubChecksTest.test_reads_check_json_even_with_failed_or_pending_exit_status`
- AC2: `test_pr_status.CurrentReportTest.test_pending_checks_hold_proceed_and_human_decisions`
- AC3: `test_pr_status.CurrentReportTest.test_passing_and_skipped_checks_preserve_the_review_questions`
- AC3: `test_pr_status.CurrentReportTest.test_check_lookup_failure_withholds_the_verdict`
- AC3: `test_pr_status.GitHubChecksTest.test_rejects_missing_or_unknown_check_results`
- AC4: `test_quality.QualityTest.test_escalates_control_changes_and_removed_evidence_even_when_tests_pass`
