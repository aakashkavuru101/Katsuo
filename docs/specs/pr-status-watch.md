# Wait for a current PR decision

## Goal

Let a coding agent follow CI and reruns until Katsuo can route its next action.

## Acceptance criteria

- **AC1:** Watch mode retries pending and stale reports and returns the first current decision. A known author action or an unavailable report returns immediately.
- **AC2:** A single deadline bounds the waits and GitHub requests. A timeout exposes the last pending or stale observation and withholds an active decision.
- **AC3:** The watch command prints one final JSON result. It exits successfully for a current decision and unsuccessfully on timeout, matching the exit convention of the single-read command.

## Test evidence

- AC1: `test_pr_status.WatchReportTest.test_waits_through_pending_and_stale_until_a_current_decision`
- AC1: `test_pr_status.WatchReportTest.test_returns_author_action_or_unavailable_without_waiting`
- AC2: `test_pr_status.WatchReportTest.test_timeout_preserves_the_last_observation_without_an_active_decision`
- AC2: `test_pr_status.WatchReportTest.test_requests_respect_the_remaining_watch_budget`
- AC3: `test_pr_status.WatchReportTest.test_watch_cli_prints_only_the_final_json_and_returns_its_exit_status`
