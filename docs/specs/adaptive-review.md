# Adaptive local review

Katsuo should look for specific evidence when the specification and diff leave an important behavior uncertain. CodeRabbit can formally check selected findings in cloud PRs, Copilot can adjust review effort to risk, and Qodo considers past review decisions. Katsuo’s first target is to distinguish identical diffs with different outcomes using evidence from the reviewed Git snapshot. [CodeRabbit](https://docs.coderabbit.ai/pr-reviews/formal-verification) · [Copilot](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-code-review) · [Qodo](https://www.qodo.ai/blog/introducing-qodo-2.0-agentic-code-review/)

| ID | Acceptance criteria |
|---|---|
| AC1 | Katsuo searches for a single newly introduced call before review. If the model asks for additional evidence and the first request had no related lines, Katsuo can search for one identifier from the diff and use the matches in a follow-up. |
| AC2 | The lookup has a one-round and input-size limit. Katsuo checks that cloud features are disabled before each model request and treats source and search results as data. It reads Git snapshots and executes no project code. |
| AC3 | Findings about a looked-up identifier need an exact source excerpt as well as the changed line and requirement. The report names outstanding lookups or missing citations so a human can follow up. |
| AC4 | A paired Japanese-spec evaluation checks that the same model flags the defective change and stays quiet on the identical diff when the unchanged helper satisfies the spec. Existing self-contained cases continue to pass. |
| AC5 | For each affected requirement, the model traces a concrete case through the code and compares its result with the expected result. The report lists omitted or ungrounded spec line numbers in `unchecked_requirements`, including when there are no findings. |
| AC6 | Proposed findings receive one separate model call using the same spec, snapshot, and cited source. A published finding includes a concrete input, expected result, and different actual result. The report lists requirements with unconfirmed proposals in `unchecked_requirements`. |

## Evaluation

Run `python3 tests/e2e_adaptive_review.py --model qwen3.5:9b` with cloud-disabled Ollama. Pass `--baseline /path/to/review.py` to compare a previous reviewer on the same cases. The fixture checks a defect and a clean change with identical diffs. Use held-out PRs to measure review accuracy across repositories.

| Reviewer with `qwen3.5:9b` | Defective helper | Correct helper |
|---|---|---|
| Diff-only baseline from `3597df6` | No finding | No finding |
| Adaptive reviewer | One finding with the helper’s return statement in the cited excerpt | No finding |

In the initial development run, all 45 automated tests passed. The self-contained rounding smoke detected the regression and stayed quiet on the clean change. One generated explanation misstated the result of `round(1.5)`. These cases were used during development.

[Public PR evaluation and regression replay](../review-quality.md)
