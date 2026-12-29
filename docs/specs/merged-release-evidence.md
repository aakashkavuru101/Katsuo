# Recover tested source evidence after a GitHub merge

## Acceptance criteria

- **AC1:** Given a local release commit, Katsuo finds the single GitHub PR whose recorded merge commit matches it. It retrieves the latest successful workflow report for that PR and compares the tested Git tree with the release tree. The original review decision stays visible.
- **AC2:** Missing or ambiguous PRs, unsuccessful workflows, stale artifacts, and workflow changes during retrieval return unavailable evidence. A different source tree returns a mismatch.

## Test evidence

- AC1: `test_release_evidence.MergedReleaseTest.test_reads_matching_ci_evidence_from_the_merged_pr`
- AC2: `test_release_evidence.MergedReleaseTest.test_refuses_non_merge_commits_and_ambiguous_pr_matches`
- AC2: `test_release_evidence.MergedReleaseTest.test_requires_the_latest_workflow_to_be_successful`
- AC2: `test_release_evidence.MergedReleaseTest.test_rejects_stale_reports_and_a_run_restarted_during_the_read`
- AC2: `test_release_evidence.MergedReleaseTest.test_reports_when_merged_source_differs_from_the_tested_tree`

## Pipeline use

With GitHub CLI access to the repository and its Actions artifacts, run the check against the merged release commit.

```bash
python3 release_evidence.py --merged-pr --commit "$RELEASE_SHA"
```

The result includes the originating PR and workflow run so the pipeline can trace the evidence. A successful result means the merged commit has the source tree tested by that PR. Approval and deployment policy belong to the delivery workflow. For other CI providers, supply a trusted local report with `--report`.
