# Check release source against PR evidence

## Acceptance criteria

- **AC1:** A clean PR report records the source tree tested by CI. A release commit with the same tree matches even if its commit ID differs. A changed tree returns a mismatch.
- **AC2:** A missing tree, dirty checkout, or failed test suite makes source evidence unavailable. A test run that leaves the checkout changed cannot supply a tested tree.

## Test evidence

- AC1: `test_quality.QualityTest.test_release_evidence_accepts_same_tree_and_rejects_changed_source`
- AC2: `test_quality.QualityTest.test_release_evidence_accepts_same_tree_and_rejects_changed_source`
- AC2: `test_quality.QualityTest.test_report_withholds_a_tree_when_tests_change_the_checkout`

## Pipeline use

Pass a Katsuo report from your trusted CI run and the Git revision selected for the release.

```bash
python3 release_evidence.py --report /tmp/katsuo-decision.json --commit HEAD
```

The command prints `matches`, `mismatch`, or `unavailable` as JSON. Only `matches` exits successfully. The output carries the original PR review decision. It confirms source equivalence only. Build artifact identity, release approval, and deployment remain separate checks in the delivery pipeline.
