# Actionable PR test failures

## Goal

Help a PR author reproduce CI failures and see which acceptance criteria lost passing evidence before they ask for a review.

## Acceptance criteria

- **AC1:** A failed test appears once in the author summary, with its linked criteria across changed specs and a local rerun command for ordinary test methods. Failed subtests appear under their parent test.
- **AC2:** A failing run still exits unsuccessfully and shows **Needs author action** ahead of any reviewer questions. The acceptance-evidence table remains visible.
- **AC3:** Fixture and discovery errors show the failing item and a full-suite rerun command. Unexpected successes are identified. Exception message text stays in the test log.
- **AC4:** A suite that finds zero tests directs the author to restore test execution and gives a full-suite rerun command.

## Test evidence

- AC1: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC2: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC3: `test_quality.QualityTest.test_author_report_handles_errors_without_test_methods_and_unexpected_successes`
- AC4: `test_quality.QualityTest.test_empty_suite_exits_unsuccessfully`
