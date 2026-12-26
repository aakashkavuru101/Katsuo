# Batch larger local code reviews

## Acceptance criteria

- **AC1:** The reviewer splits larger text diffs at Git hunk boundaries, repeats file headers where needed, and keeps each specification and diff payload within the existing byte limit.
- **AC2:** Findings keep their exact locations. A batch can cite only its own changed lines. Failure of any batch exits without a partial report.
- **AC3:** An oversized hunk or specification fails before any model request.

## Test evidence

- AC1: `test_local_review.LocalReviewTest.test_large_diff_batches_findings_with_exact_locations`
- AC1: `test_local_review.LocalReviewTest.test_batches_repeat_file_header_for_later_hunks`
- AC2: `test_local_review.LocalReviewTest.test_large_diff_batches_findings_with_exact_locations`
- AC2: `test_local_review.LocalReviewTest.test_later_batch_cannot_cite_another_batch_or_publish_partial_results`
- AC3: `test_local_review.LocalReviewTest.test_oversized_later_hunk_is_rejected_before_inference`
- AC3: `test_local_review.LocalReviewTest.test_oversized_input_stops_before_ollama`
