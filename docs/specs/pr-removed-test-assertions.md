# Flag assertion loss in green Python tests

## Goal

Ask for review when a passing test loses assertions and could be hiding a regression.

## Acceptance criteria

- **AC1:** When an existing Python unittest method passes with fewer recognized assertions, the PR report asks for human review and names the test, location, and counts. Replacing an assertion with `pass`, `self.assertTrue(True)`, or a self-comparison does not count as preserving it.
- **AC2:** A passing test that retains or adds recognized assertions can still receive **Would proceed**.

## Test evidence

- AC1: `test_quality.QualityTest.test_green_ci_flags_a_test_weakened_to_hide_a_rounding_regression`
- AC2: `test_quality.QualityTest.test_reformatting_or_adding_test_assertions_preserves_proceed`
