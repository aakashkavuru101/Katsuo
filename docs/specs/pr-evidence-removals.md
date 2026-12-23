# Review evidence removals from existing specs

## Goal

Surface evidence that disappears between the base revision and the PR, even when the remaining tests pass.

## Acceptance criteria

- **AC1:** With a passing suite, removing a criterion, a test link from a retained criterion, or a review question from a retained criterion requests a human decision. The report names the spec and affected criterion IDs. Removed test links include the test IDs.
- **AC2:** Adding passing evidence without removing existing requirements, links, or questions can still produce **Would proceed**.
- **AC3:** If Katsuo cannot read the base spec, the report asks the reviewer to compare it and still shows the current spec's test outcomes.
- **AC4:** The report identifies the base and tested revisions. CI comparisons read both committed specs, and uncommitted spec edits do not appear as changes in the PR.

## Test evidence

- AC1: `test_quality.QualityTest.test_needs_review_when_a_passing_spec_loses_existing_evidence`
- AC2: `test_quality.QualityTest.test_allows_added_evidence_and_compares_committed_spec_versions`
- AC3: `test_quality.QualityTest.test_needs_review_when_the_base_evidence_cannot_be_read`
- AC4: `test_quality.QualityTest.test_allows_added_evidence_and_compares_committed_spec_versions`
- AC4: `test_quality.QualityTest.test_needs_review_when_a_passing_spec_loses_existing_evidence`
