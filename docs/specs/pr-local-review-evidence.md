# Include local review findings in PR decisions

## Acceptance criteria

- **AC1:** An opt-in local model review uses the same committed spec, base, and head as the PR evidence report. Grounded findings appear in the summary and JSON and ask for human review. A completed model review with no findings can preserve **Would proceed**.
- **AC2:** If the requested model review cannot complete, the report makes the missing evidence visible and asks for a human decision. The suite remains successful if the tests passed.
- **AC3:** Failing tests route to the author without invoking the model.

## Test evidence

- AC1: `test_quality.QualityTest.test_pr_model_findings_are_grounded_and_feed_the_advisory_decision`
- AC2: `test_quality.QualityTest.test_pr_model_findings_are_grounded_and_feed_the_advisory_decision`
- AC3: `test_quality.QualityTest.test_failed_tests_skip_model_review_and_keep_author_priority`
