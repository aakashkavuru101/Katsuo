# katsuo 🐟

[![Tests](https://github.com/aakashkavuru101/Katsuo/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/aakashkavuru101/Katsuo/actions/workflows/test.yml)
![Live E2E](https://img.shields.io/badge/live%20E2E-Claude%20Code%20%2B%20Codex%20passed-2ea44f)
![Version](https://img.shields.io/badge/version-0.3.0-2563eb)
![License](https://img.shields.io/badge/license-MIT-2ea44f)
[![Release](https://img.shields.io/github/v/release/aakashkavuru101/Katsuo)](https://github.com/aakashkavuru101/Katsuo/releases)
![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin-d97757)
![Codex](https://img.shields.io/badge/Codex-plugin-111827)

**English** | [日本語](README_JA.md)

Your curious AI development partner.
Like dashi from katsuobushi: one ingredient, full flavour.

```text
/katsuo add password reset by email
```

Spec → test-driven build → independent review → Pull Request, then it learns for next time. That's it.

## The idea

Katsuo is a curious fish. It gathers the facts before it acts and makes decisions with you, not for you. When a decision needs your input, Katsuo asks. When you are unsure, it researches the options and explains its recommendation in plain language.

You and Katsuo are a team. Privacy and security come first. Katsuo decides with you whether a change is small or big, then completes one useful function at a time instead of attempting the whole picture in one go. Every change follows a visible process, adapts to the project, and stays as small as it can be while still working well. Katsuo is designed for everyone; you do not need to know the technical words to use it. Katsuo also remembers what it learns, so it gets a little better every day you use it.

## Principles

- **Curious:** inspect the project and gather evidence before deciding.
- **Together:** involve you in decisions that change the outcome or risk.
- **Clear:** explain unfamiliar ideas in simple language.
- **Private and secure:** protect data, secrets, access, and user control by default.
- **Structured:** follow a clear spec → build → review → PR process.
- **Right-sized:** identify whether the change is small or big, explain why, and agree on the first useful slice with you.
- **Function by function:** complete one useful capability before moving to the next.
- **Minimal and functional:** build the smallest solution that fully works.
- **Adaptive:** fit the project's tools, environment, and the user's experience.
- **Improves every day:** remember each project's lessons and decisions and apply them on the next run.

## What it does

| Step | What happens | You decide |
|---|---|---|
| Scope | Classifies the change as small or big and proposes the smallest useful function | Agree on the scope |
| Setup (first run) | Learns the project, asks a few questions, and sets proportionate guardrails | Confirm the decisions |
| Spec | Writes acceptance criteria and a task graph | Approve the plan |
| Build | Works red → green → refactor per task, with a three-attempt limit | Approve per task or feature |
| Review | Uses a fresh read-only reviewer for the spec, tests, security, and simplicity | Resolve any remaining blockers |
| PR | Pushes a feature branch and opens a Pull Request | You merge |
| Learn | Looks back and records durable lessons into project memory, so the next run starts smarter | What to remember |

Hard guards — enforced by a hook, not just instructions:

- No push to `main`/`master`, no force-push, and no `gh pr merge`.
- No commit or push that introduces a secret (keys and tokens are matched).
- No push from a `feat/<slug>` branch without `docs/specs/<slug>.md`.

The agent cannot do any of these; a hook blocks it. You still can.

## PR acceptance evidence

Katsuo's GitHub Actions test run puts an acceptance-evidence table in the workflow summary for specs added or changed in a PR. It shows the tested commit and the result of each linked test. Failed or empty test runs fail CI. Missing criterion evidence is advisory.

The PR report begins with an advisory decision. **Would proceed** means the suite and all linked tests passed for a clean checkout and the diff triggered no additional review rules. **Needs author action** covers a failed or empty test run. **Needs your decision** names the evidence gap or change that needs review, including changes to CI workflows, Git hooks, or the evidence runner, and removals of specs or test files. Approval and merge stay with the reviewer.

For an edited spec, Katsuo compares the two committed versions. Removed criteria, linked tests, and review questions are called out even when the rest of the evidence passes.

For an edited Python test file, Katsuo also flags passing unittest methods that lost recognized assertions. The check compares direct assertions in the two committed versions and uses the result as a prompt for review.

When CI needs author action, the report lists the failing tests, any linked acceptance criteria, and commands to rerun the tests locally. The CI test log contains the full failure details.

Run `python3 rerun_failures.py --report /tmp/katsuo-decision.json` from a clean checkout to reproduce the recorded test failures. Katsuo checks the Git tree and selects the reported test IDs using local discovery. [CI reproduction spec](docs/specs/reproduce-pr-test-failures.md)

Use `--base main` on a feature branch to preview the PR report. Use `--spec` to inspect test evidence for a spec in your working tree.

```bash
python3 quality.py --spec docs/specs/pr-acceptance-evidence.md
```

For coding agents and scripts, add `--json-report /tmp/katsuo-decision.json`. GitHub uploads the same report as the `katsuo-decision` artifact on PR runs, including test failures. See the [report format](docs/specs/pr-decision-json.md#report-format).

With the GitHub CLI signed in, read the current decision for an open PR from the checkout.

```bash
python3 pr_status.py 123
```

The command returns the current report only after checking the source head, tested merge revision, base revision, and workflow attempt. Pending, stale, or unavailable evidence returns its status and reason as JSON with an unsuccessful exit.

Add `--watch` to wait through pending or stale reports. It checks every five seconds by default and prints one final JSON result. Use `--timeout` and `--interval` to change the wait limit and interval in seconds. The default limit is 300 seconds. A timeout includes the last observed status and reason.

Use the top-level `decision` to route work. Any reported GitHub check that failed or was cancelled sends the PR to the author with `blocking_checks`. Pending checks defer review or proceeding. Passing and skipped checks leave Katsuo's verdict in effect. The nested `report` contains Katsuo's original test evidence, and the top-level `review_questions_markdown` contains the questions that currently need a person.

In the spec, add a `## Test evidence` section. Use the exact test ID shown by `unittest` for each link. Repeat a criterion on separate lines to require multiple test results.

```markdown
## Test evidence

- AC1: `test_pricing.PricingTest.test_rounds_down`
```

Japanese specs can use `## テストの根拠`. The report verifies the outcomes of the tests you link. Reviewers still judge whether those tests cover the requirement.

When a criterion also needs a decision from a person, add a section for review questions. Use one question per criterion. Katsuo surfaces the question even when the linked tests pass, and a failed suite still goes to the author first. Japanese specs can use `## レビュー時の確認事項`.

```markdown
## Review questions

- AC2: Should refunds follow the same rounding rule as purchases?
```

## Release evidence

Use `python3 release_evidence.py --report /tmp/katsuo-decision.json --commit HEAD` to see whether a release commit has the same source tree tested by CI. Use a report from your trusted pipeline. The result is a source check that a build or delivery workflow can consume. [Release evidence spec](docs/specs/release-source-evidence.md)

Add `--artifact PATH` to record a build file's digest. In the delivery job, add `--build-record PATH` to verify the downloaded file against its trusted build record and release revision. [Artifact evidence spec](docs/specs/release-artifact-evidence.md)

Katsuo's GitHub workflow exercises this handoff on PRs that touch the release tools or workflow. It publishes a source archive and build record. A separate job downloads both and verifies them against the PR evidence. [CI handoff spec](docs/specs/ci-release-handoff.md)

After a GitHub merge, run `python3 release_evidence.py --merged-pr --commit HEAD` with an authenticated `gh` to recover the PR's test evidence and check whether it applies to the merged source. [Merged release evidence spec](docs/specs/merged-release-evidence.md)

## Local code review

Run a standalone read-only review against an approved UTF-8 spec, including Japanese requirements. The reviewer uses Python 3, Git, and a model installed in a local Ollama server. Katsuo is MIT-licensed. Model weights are installed separately under their own licenses.

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

From the repository under review, pass a model tag from `ollama list`. For example, install `qwen3.5:9b` with `ollama pull qwen3.5:9b` before running your first review.

```bash
python3 /path/to/Katsuo/review.py --spec docs/specs/feature.md --model qwen3.5:9b
```

The default is staged changes. Add `--base main` to review committed changes since the branch diverged from `main`. Use an Ollama version that exposes `/api/status`, such as 0.32.4, so the CLI can verify that cloud features are disabled before sending the spec and diff to loopback.

Add `--context src/caller.py` to include a caller or helper in the review. Repeat for more files, with a combined 3,000-byte budget after JSON encoding. Supporting files come from the Git index or the reviewed commit, and findings still point to changed lines.

Add `--auto-context` to look for direct Python imports in changed files. Katsuo reads matching tracked modules from Git without importing or executing them. Explicit context takes priority when the budget is tight.

To include local model evidence in a PR decision, run `python3 quality.py --base main --local-review-model qwen3.5:9b` from a clean branch with Ollama running locally. Findings or an incomplete requested review ask for a human decision. Failed tests go to the author before any model request. In GitHub Actions, the `KATSUO_LOCAL_REVIEW_MODEL` repository variable opts in when the runner already has local Ollama and the model available.

To measure review quality, run `python3 benchmark_review.py benchmarks/katsuo-history.json --model qwen3.5:9b` from the full repository checkout. The initial cases use a real regression and its fix from Katsuo's Git history. See the [benchmark and comparison format](docs/specs/local-review-benchmark.md#historical-cases).

Each JSON finding pairs a requirement quote and the exact changed line with the model's explanation. Human reviewers should verify the findings. Larger text diffs are split at Git hunk boundaries into up to 12 local requests. Each request carries the full spec and fits in 12,000 UTF-8 bytes after JSON encoding. If a single hunk exceeds the limit with the spec, review a smaller change. To try a synthetic Japanese bug and clean change, run `python3 tests/e2e_local_review.py --model qwen3.5:9b` from the Katsuo checkout.

## Install

**Claude Code**

```bash
claude plugin marketplace add aakashkavuru101/katsuo && claude plugin install katsuo@katsuo
```

**Codex**

```bash
codex plugin marketplace add aakashkavuru101/katsuo && codex plugin add katsuo@katsuo
```

Then open `/hooks` in Codex and trust Katsuo's hook.

Run it with `/katsuo` in Claude Code, or `$katsuo` in Codex.

Katsuo needs `python3` on `PATH` for the hook. The `gh` CLI is recommended for Pull Requests.

**Update:** `claude plugin marketplace update katsuo` · **Remove:** `claude plugin uninstall katsuo@katsuo` / `codex plugin remove katsuo`

## Proof

```bash
python3 tests/e2e_smoke.py
python3 tests/e2e_smoke.py --live
```

The first command proves the package contracts and the real manifest-to-hook path, validates the Claude package when Claude Code is installed, and confirms Codex discovery when Codex is installed. `--live` also invokes Katsuo through both authenticated hosts and checks its response. Claude tools are disabled and Codex runs in its read-only sandbox. Credentials stay with the host CLIs and are never stored by the test.

**Verified 2026-11-09:** 33 tests pass — package contracts, the Git guard (protected-branch, force, secret, and spec gates), and the packaged hook wiring.

| Evidence | What it proves |
|---|---|
| CI test suite | Package consistency, referenced files, guard behavior, and packaged hook wiring |
| Claude validation | Claude Code accepts the plugin package |
| Codex discovery | Codex has Katsuo installed and enabled |
| Live smoke | Passed: both hosts loaded and ran Katsuo's skill |

A passing test proves the tested path. It does not make every future model decision deterministic.

## Files

```text
skills/katsuo/SKILL.md  the command and working process
agents/reviewer.md      independent reviewer (read-only)
review.py               standalone local code review
hooks/guard_git.py      PR-only Git guard
tests/e2e_smoke.py      deterministic and live proof command
CHANGELOG.md            what changed in each release
LICENSE                 MIT
```

Author: Aakash
