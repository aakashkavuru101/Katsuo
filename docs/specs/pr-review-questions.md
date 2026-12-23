# PR review questions

## Goal

Carry decisions that require human judgment from the spec into the PR report, alongside automated test evidence.

## Acceptance criteria

- **AC1:** A valid review question is shown with its criterion and spec in the original language. It requests a human decision even when its linked tests passed or no tests were declared for that criterion.
- **AC2:** Linked test outcomes remain visible alongside the question. If a linked test did not run, the report identifies the missing evidence. If a test failed, the report directs the author to repair CI before it asks for a decision.
- **AC3:** A blank or duplicate question, or one linked to an unknown criterion, is reported as invalid. Fenced Markdown examples are ignored.
- **AC4:** The reviewer can decide whether one question per criterion fits their PR review workflow.

## Test evidence

- AC1: `test_quality.QualityTest.test_reports_declared_review_questions_alongside_linked_test_evidence`
- AC2: `test_quality.QualityTest.test_reports_declared_review_questions_alongside_linked_test_evidence`
- AC2: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC3: `test_quality.QualityTest.test_rejects_invalid_review_question_mappings`
- AC3: `test_quality.QualityTest.test_ignores_examples_and_selects_multiple_explicit_specs`

## Review questions

- AC4: Is one focused question per acceptance criterion enough for your PR review workflow?
