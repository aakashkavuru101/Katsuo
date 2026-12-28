# Machine-readable PR decision report

## Goal

Give developers and coding agents a stable way to read Katsuo's decision, the tested revisions, and the evidence behind it.

## Acceptance criteria

- **AC1:** A passing, complete PR report exports version 1 JSON with the same advisory decision as the summary, the compared revisions, and structured criterion and test outcomes.
- **AC2:** A failed suite still exports a JSON file and exits unsuccessfully. The file identifies the failed tests, linked criteria, and rerun arguments. Pending human questions stay out of the active review list during author action.
- **AC3:** A passing suite that needs human review exports the decision and its review questions. Spec questions retain their original language.
- **AC4:** Explicit spec mode exports evidence with a null decision. A requested output that cannot be written produces a clear error and an unsuccessful exit.

## Test evidence

- AC1: `test_quality.QualityTest.test_would_proceed_with_complete_evidence_on_a_clean_revision`
- AC2: `test_quality.QualityTest.test_reports_passing_failing_and_missing_evidence_on_pr_revision`
- AC3: `test_quality.QualityTest.test_reports_declared_review_questions_alongside_linked_test_evidence`
- AC4: `test_quality.QualityTest.test_explicit_spec_json_has_no_decision_and_write_errors_fail`

## Report format

Use `--json-report PATH` with either `--base` or `--spec`. On GitHub, download the `katsuo-decision` artifact from the PR workflow run. The file is named `katsuo-decision.json`.

| Field | Version 1 meaning |
| --- | --- |
| `schema_version` | Integer `1`. |
| `decision` | `would_proceed`, `needs_author_action`, or `needs_human_decision` in PR mode. Null in explicit spec mode. |
| `github` | PR artifacts record the repository, PR number, source head, run ID, and attempt. Null for local reports. |
| `revisions` | Git IDs in `head`, `base`, and `tested_tree`, plus `working_tree_dirty`. The tree is null when the checkout is dirty or its revision changed during tests. |
| `suite` | `passed`, `tests_run`, `rerun_args` for the full suite, and the `failures` array. Each failure includes `test_id`, display `kinds`, targeted `rerun_args` or null, and `linked_criteria` grouped by spec. |
| `review_questions_markdown` | Active review messages for `needs_human_decision`. Empty for other decisions. |
| `specs` | Spec paths, any read errors, and evidence for each criterion. Criteria include the requirement, status, test IDs with outcomes, and the original `review_question` or null. |

The decision is advisory. Approval and merge stay with the reviewer.
