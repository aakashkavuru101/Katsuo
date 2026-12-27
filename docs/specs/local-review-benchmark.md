# Measure local review quality

## Acceptance criteria

- **AC1:** A benchmark case uses pinned Git revisions and selected paths. Running the reviewer leaves the working tree unchanged, and findings can be scored against a labeled requirement and location.
- **AC2:** The benchmark reports matches, misses, unexpected findings, and clean cases that were flagged. Duplicate findings count once. Unavailable or stale reports stay out of the quality metrics.

## Test evidence

- AC1: `test_local_review.LocalReviewTest.test_benchmark_reviews_pinned_git_changes_without_checkout`
- AC2: `test_benchmark_review.BenchmarkTest.test_scores_matches_misses_and_clean_case_noise_without_counting_unavailable`

## Historical cases

The initial pair in `benchmarks/katsuo-history.json` comes from PR #14. The first revision can return a current verdict even when it conflicts with the workflow conclusion. The second revision adds the consistency check. The control is clean for the stated requirement and file scope.

Run `python3 benchmark_review.py benchmarks/katsuo-history.json --model qwen3.5:9b` from a checkout with the historical revisions and local Ollama available. The initial pair verifies that the benchmark can run on real Git history. A useful accuracy comparison needs independent labeled changes and clean controls.

To compare with another reviewer, use `--reports-dir DIRECTORY`. Supply one `<case-id>.json` per case with the exact `base` and `head` from the manifest and a `findings` array. Normalize each finding to its `requirement` and `location` so both reviewers are scored against the same label. Locations use `path:line`. Reviewers should confirm matches where different issues could point to the same line.

The command prints per-case timings and totals. Precision is matches divided by matches plus unexpected findings. Recall is matches divided by matches plus misses. Metrics with no denominator are null. The command exits unsuccessfully if a case could not be scored.
