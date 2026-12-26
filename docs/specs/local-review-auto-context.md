# Discover local Python review context

## Acceptance criteria

- **AC1:** With `--auto-context`, the reviewer includes direct Python imports found in tracked Git files, including relative imports. It reads context from the same Git source as the review and skips untracked or transitive files.
- **AC2:** Inferred files respect the context budget. If an inferred file would make the review exceed the request limits, the reviewer can proceed with less context.

## Test evidence

- AC1: `test_local_review.LocalReviewTest.test_auto_context_reads_only_direct_tracked_python_imports`
- AC2: `test_local_review.LocalReviewTest.test_inferred_context_yields_to_the_review_payload_limit`
