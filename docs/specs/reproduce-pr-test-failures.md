# Reproduce CI test failures on the tested source

## Acceptance criteria

- **AC1:** Katsuo reruns exact reported unittest methods from a failing PR report. The rerun uses local test discovery and prints machine-readable evidence with the failures it reproduced.
- **AC2:** A dirty or different Git tree prevents the rerun. The command selects local test methods from the report's identifiers and ignores its command fields.
- **AC3:** A fixture or discovery failure without a test method can be reproduced through the full local suite.

## Test evidence

- AC1: `test_quality.QualityTest.test_reproduces_the_exact_failing_test_and_ignores_report_commands`
- AC2: `test_quality.QualityTest.test_reproduces_the_exact_failing_test_and_ignores_report_commands`
- AC2: `test_quality.QualityTest.test_refuses_to_rerun_on_a_dirty_or_different_tree`
- AC3: `test_quality.QualityTest.test_full_suite_rerun_reproduces_a_fixture_failure`

## Author workflow

Save a failing `katsuo-decision.json` artifact or current `pr_status.py` response outside the checkout. Use a clean checkout with the same Git tree CI tested, then run:

```bash
python3 rerun_failures.py --report /tmp/katsuo-decision.json
```

Standard output contains one JSON result. Test logs go to standard error. The `status` field reports `reproduced`, `different_failure`, `passed`, `inconclusive`, or `unavailable`. Skipped or expected-failure results can be inconclusive. A passing rerun exits successfully. Other statuses exit unsuccessfully with details. External check failures continue to use the check links in `pr_status.py`.
