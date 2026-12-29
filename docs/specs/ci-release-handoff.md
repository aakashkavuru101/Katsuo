# Exercise the release handoff in CI

## Acceptance criteria

- **AC1:** A PR that changes release tooling can package the tested revision and record its source and artifact evidence. The verifier accepts the same evidence and detects changed bytes.
- **AC2:** A separate CI job downloads the archive, build record, and PR report, verifies them for the same revision, and publishes the result. The handoff runs only for PRs that touch the release scripts or workflow.

## Test evidence

- AC1: `test_quality.QualityTest.test_release_artifact_round_trip_verifies_bytes_and_release_identity`

## Review questions

- AC2: Does the Verify release handoff job download the two artifacts and report matching source and artifact evidence?
