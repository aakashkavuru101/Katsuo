# PR acceptance evidence

## Goal

Use Katsuo's existing test run to show reviewers which acceptance criteria have passing evidence for the revision under review.

## Acceptance criteria

- **AC1:** A report for a PR identifies the tested Git revision and includes added or changed specs. It preserves Japanese criterion text.
- **AC2:** A criterion shows passing evidence only when all linked tests passed. A failing linked test takes precedence, including a failed subtest.
- **AC3:** Missing, skipped, or expected-failure results leave a criterion needing evidence. Invalid mappings are visible. A successful suite can finish with incomplete evidence.
- **AC4:** The runner publishes a report even when tests fail and exits unsuccessfully if the suite fails or runs zero tests.

## Test evidence

- AC1: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC2: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC2: `test_quality.QualityTest.test_ignores_examples_and_selects_multiple_explicit_specs`
- AC2: `test_quality.QualityTest.test_missing_evidence_is_advisory_with_a_passing_suite`
- AC3: `test_quality.QualityTest.test_missing_evidence_is_advisory_with_a_passing_suite`
- AC3: `test_quality.QualityTest.test_invalid_spec_map_reports_unavailable_evidence`
- AC3: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC4: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC4: `test_quality.QualityTest.test_empty_suite_exits_unsuccessfully`
