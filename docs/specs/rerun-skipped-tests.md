# Keep skipped reruns inconclusive

## Acceptance criteria

- **AC1:** When a reported failing test is skipped during its local rerun, Katsuo marks the outcome inconclusive and names the test that supplied no passing evidence. A rerun that actually passes still succeeds.

## Test evidence

- AC1: `test_quality.QualityTest.test_rerun_reports_skipped_test_as_inconclusive`
