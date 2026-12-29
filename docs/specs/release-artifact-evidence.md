# Verify build artifacts across CI and delivery

## Acceptance criteria

- **AC1:** With matching source evidence, the build step can record a SHA-256 digest for an artifact file. The record names the tested and candidate revisions.
- **AC2:** A delivery step can compare its file with a trusted build record. Different bytes or a different release revision return a mismatch.

## Test evidence

- AC1: `test_quality.QualityTest.test_release_artifact_round_trip_verifies_bytes_and_release_identity`
- AC2: `test_quality.QualityTest.test_release_artifact_round_trip_verifies_bytes_and_release_identity`

## Pipeline use

Create the record after a trusted build of the chosen release commit.

```bash
python3 release_evidence.py --report katsuo-decision.json --commit "$RELEASE_SHA" \
  --artifact dist/package.tgz > build-evidence.json
```

Store the record alongside the artifact in your pipeline. Verify the downloaded file before promotion.

```bash
python3 release_evidence.py --report katsuo-decision.json --commit "$RELEASE_SHA" \
  --artifact dist/package.tgz --build-record build-evidence.json
```

The build step returns `artifact_verification: recorded`. The delivery step returns `artifact_verification: matches` for the same bytes and release identity. The pipeline supplies the trusted build record, CI report, and release commit. The result checks the handoff between those steps. Build provenance and deployment approval require their own evidence.
