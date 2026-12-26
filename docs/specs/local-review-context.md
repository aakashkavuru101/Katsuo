# Include supporting code in local reviews

## Acceptance criteria

- **AC1:** The reviewer accepts repository-relative supporting files and reads them from the Git index for staged reviews or the pinned head commit for branch reviews. Working-tree edits stay out of the request.
- **AC2:** Supporting files help interpret the diff. Only changed lines in the current batch can anchor findings.
- **AC3:** Traversal, missing Git paths, and oversized supporting files fail before contacting Ollama.

## Test evidence

- AC1: `test_local_review.LocalReviewTest.test_context_uses_index_or_reviewed_commit_without_worktree_content`
- AC2: `test_local_review.LocalReviewTest.test_unchanged_supporting_file_does_not_add_finding_locations`
- AC3: `test_local_review.LocalReviewTest.test_invalid_or_oversized_context_stops_before_ollama`
