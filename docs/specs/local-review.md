# Local code review

Review a Git change against a UTF-8 specification, including Japanese requirements, with a model running on the same machine.

| ID | Acceptance criteria |
|---|---|
| AC1 | From a Git repo, `review.py` accepts an approved spec and reviews staged changes by default. With `--base`, it reviews commits since the merge base of that ref and `HEAD`. |
| AC2 | The CLI sends review input only to a loopback Ollama server that reports cloud features disabled. It reads Git snapshots, gives the model no tools, and writes only to stdout and stderr. |
| AC3 | The CLI emits JSON findings with an exact spec quote, code location, impact, and evidence in the spec’s language. Incomplete or invalid responses exit with an error. |

The initial input is the spec and text diff. Repository-wide context, model training, and pull request integrations are future work.

The live smoke test uses a synthetic Japanese spec with a rounding regression and a corrected change. Use independent PRs with verified defects and clean changes to measure review accuracy.

With Ollama 0.32.4 on 2026-12-06, `qwen3.5:9b` found the regression and returned zero findings on the corrected change. `qwen3:4b` found the regression and also reported a false positive on the corrected change. These cases were used during development.
