# Advisory PR review decision

## Goal

Show what Katsuo would do with a pull request and give the reviewer a concrete question when their judgment is needed. People continue to approve and merge PRs.

## Acceptance criteria

- **AC1:** A clean PR revision with a readable base, passing suite, and passing evidence for all criteria in its changed specs shows **Would proceed**, provided its changed paths do not require additional review.
- **AC2:** If the suite fails or runs zero tests, the report shows **Needs author action** and the runner exits unsuccessfully. Acceptance evidence still appears in the report.
- **AC3:** A passing suite with missing or invalid evidence, no changed spec, an unavailable revision or diff, or working-tree changes shows **Needs your decision**. The report gives the reason and, where available, names the spec and criteria to verify. The suite remains successful.
- **AC4:** Changes to CI workflows, the Git hooks, or the evidence runner, and removals of specs or files under `tests/`, ask for human review with affected paths listed. Renaming a tracked control or evidence file preserves review of the original path.

## Test evidence

- AC1: `test_quality.QualityTest.test_would_proceed_with_complete_evidence_on_a_clean_revision`
- AC2: `test_quality.QualityTest.test_empty_suite_exits_unsuccessfully`
- AC2: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC3: `test_quality.QualityTest.test_names_the_spec_and_criteria_that_need_review`
- AC3: `test_quality.QualityTest.test_needs_a_decision_when_spec_or_diff_is_missing`
- AC3: `test_quality.QualityTest.test_would_proceed_with_complete_evidence_on_a_clean_revision`
- AC4: `test_quality.QualityTest.test_escalates_control_changes_and_removed_evidence_even_when_tests_pass`
