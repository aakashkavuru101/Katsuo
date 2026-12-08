# Review quality on public PR snapshots

This first held-out run compares the adaptive reviewer and the merged diff-only reviewer with the same local model. Both get the same Japanese requirements, derived from the upstream PR and its follow-up fix. Each receives a source snapshot from before the fix and another after it. The pinned commits and reviewer inputs are in [the case manifest](../tests/review_quality_cases.json). [ReviewBench snapshot selection](https://github.com/review-bench/ReviewBench/blob/main/docs/METHODOLOGY.md#32-pull-request-selection)

## Expected behavior

| Case | Before the fix | After the fix |
|---|---|---|
| [Download locale](https://github.com/Marvell-Consulting/statswales-frontend/pull/626) | The three download methods accept arbitrary strings and assert that they are `Locale` at the fetch call. The type assertion cannot enforce the method contract. | All three methods take `Locale` and pass the typed value to the fetch call. |
| [Review freshness](https://github.com/k1LoW/gh-copilot-review/pull/9) | A review submitted after a new commit can still refer to the older commit. Comparing timestamps can suppress a review request for the current head. | Freshness compares the review’s commit ID with the current head SHA. |

Judge the named defect and the material claims in each finding separately. Count a finding as a hit only when its explanation identifies the actual mismatch and cites source that supports it. Check all additional findings against the relevant source, including findings on the corrected snapshot. Record misses, false alarms, inaccurate explanations, and unresolved reviews separately.

For this set, the quality gate requires both known defects to be identified accurately, no false alarms on the two corrected snapshots, and a complete report for each snapshot.

## Reproduce

With cloud-disabled Ollama running on loopback, run `python3 tests/e2e_review_quality.py --model qwen3.5:9b` from the Katsuo checkout. The driver fetches public Git history into temporary repositories and prints the reports as JSON Lines. It uses static inspection and executes only Katsuo. The upstream snapshots are held out from the reviewer changes. Model training exposure is unknown.

## Results

The adaptive reviewer **missed the quality gate**. It correctly identified one of two defects, raised zero findings on the two corrected snapshots, and completed all four reviews. Its empty report on the defective Go snapshot was a silent miss.

| Snapshot | Diff-only reviewer | Adaptive reviewer |
|---|---|---|
| Locale before | Flagged one of three affected methods. The explanation blurred TypeScript checking and download-time behavior. | Correctly identified the missing `Locale` constraint at all three methods. |
| Locale after | No findings | No findings |
| Freshness before | Flagged the timestamp comparison and mentioned stale reviews. Its example claimed that requesting a review when the previous review predates the head commit violates the spec. That request is expected. | No findings |
| Freshness after | No findings | No findings |

The freshness counterexample has two commits. Commit B is the head at 11:00, and a review targeting older commit A finishes at 12:00. The original comparison returns fresh because 12:00 is after 11:00 and the caller skips a needed request. The corrected code compares A with B and leaves the freshness flag unset. The change already exposes the decisive comparison, so this miss identifies a gap in checking behavior against a concrete case. [Original comparison](https://github.com/k1LoW/gh-copilot-review/blob/f98281938e63acd1d2df9b89d6af98dcf58c9fa8/internal/github/github.go#L83-L116) · [Corrected comparison](https://github.com/k1LoW/gh-copilot-review/blob/395fb81237f1cce30bfbdfa7b24a53edc3ce8e93/internal/github/github.go#L102-L111)

The run used Ollama 0.32.4 and `qwen3.5:9b` with model digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7`. The baseline was commit `3597df6`. The manifest SHA-256 was `9f294134e1ecde2d5567fc6c3f11ba93fd9c59a9e0369178dcc80a65f506b81b` and the adaptive reviewer SHA-256 was `51211ceb2beec2f9672a60a406d76d1316ece42413fcd1e194c9e4d488cb52a1`.

## Regression replay after the coverage changes

The updated reviewer asks for a concrete check of each affected requirement. It reports skipped spec lines in `unchecked_requirements` and constrains citation IDs to the supplied evidence. The Go review now examines the timestamp comparison when one item can receive a result after another becomes current.

| Snapshot | Result with the same local model |
|---|---|
| Locale before | Three findings at the affected call sites. The type diagnosis is correct. One explanation names the publisher file for a consumer call site. |
| Locale after | No findings |
| Freshness before | Two findings at the timestamp comparison. The reviewer identifies that a late review can suppress a required request. One example takes a branch that correctly requests a review. |
| Freshness after | No findings |

All four reviews completed without unchecked requirements or outstanding lookups. Both defect categories surfaced, with zero false alarms on the corrected snapshots. The strict gate still fails on explanation accuracy. These snapshots were used to develop the revised prompt and serve as regression cases. The reviewer SHA-256 for this replay was `9eb451b9809886eaad9498e4e4443f3648e2bc02713ecc9cb0fdeac89cd6cd19`.

## Finding verification

The reviewer now asks the model to reconstruct a concrete counterexample from the cited source before publishing a proposed finding. It keeps the original source location and lists the requirement as unchecked if the proposal cannot be confirmed. Automated tests exercise this behavior with simulated model responses. A live replay and a comparison on fresh PRs remain necessary to measure the effect on explanation accuracy, missed defects, and false alarms.
