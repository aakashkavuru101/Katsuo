"""Exercise the review CLI with real Git snapshots and stubbed Ollama responses."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import review
import benchmark_review


REQUIREMENT = "税込金額は小数点以下を切り捨てる。"
FINDING = {"requirement_line": 1, "line_id": 2, "impact": "端数が切り捨てられません。", "violates_spec": True}
CLOUD_OFF = {"cloud": {"disabled": True}}


def reply(candidates, reason="stop"):
    return {
        "done": True,
        "done_reason": reason,
        "message": {"content": json.dumps({"candidates": candidates})},
    }


class LocalReviewTest(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
            stderr=subprocess.PIPE,
        )

    def setUp(self):
        repo = tempfile.TemporaryDirectory()
        self.addCleanup(repo.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo.name)
        self.git("init", "-q")
        Path("price.py").write_text("def total(amount):\n    return int(amount)\n")
        self.git("add", "price.py")
        self.git("commit", "-qm", "baseline")
        Path("price.py").write_text("def total(amount):\n    return round(amount)\n")
        self.git("add", "price.py")
        Path("spec.md").write_text(REQUIREMENT + "\n", encoding="utf-8")

    def run_review(self, *responses, extra_args=()):
        stdout, stderr = StringIO(), StringIO()
        with patch("review.HTTPConnection") as client, redirect_stdout(stdout), redirect_stderr(stderr):
            client.return_value.getresponse.side_effect = [
                SimpleNamespace(status=200, read=lambda _, value=value: json.dumps(value).encode())
                for value in responses
            ]
            status = review.main(["--spec", "spec.md", "--model", "test:local", *extra_args])
            requests = client.return_value.request.call_args_list
            if requests:
                self.assertEqual(client.call_args.args[:2], ("127.0.0.1", 11434))
        return status, stdout.getvalue(), stderr.getvalue(), requests

    def test_review_uses_staged_diff_and_japanese_spec(self):
        Path("price.py").write_text("def total(amount):\n    return 1000\n")
        before = self.git("status", "--porcelain")
        status, output, errors, requests = self.run_review(CLOUD_OFF, reply([FINDING]))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"findings": [{
            "requirement": REQUIREMENT, "location": "price.py:2", "impact": FINDING["impact"],
            "evidence": "+    return round(amount)",
        }]})
        self.assertEqual([request.args[:2] for request in requests],
                         [("GET", "/api/status"), ("POST", "/api/chat")])
        payload = json.loads(requests[1].kwargs["body"])
        self.assertEqual(payload["model"], "test:local")
        context = json.loads(payload["messages"][1]["content"])
        self.assertEqual(context["specification"], {"1": REQUIREMENT})
        self.assertIn("+[2]     return round(amount)", context["diff"])
        self.assertNotIn("return 1000", context["diff"])
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_base_reviews_committed_changes(self):
        base = self.git("rev-parse", "HEAD").decode().strip()
        self.git("commit", "-qm", "change rounding")
        status, output, errors, requests = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=1)]), extra_args=("--base", base),
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output)["findings"][0]["evidence"], "-    return int(amount)")
        payload = json.loads(requests[1].kwargs["body"])
        context = json.loads(payload["messages"][1]["content"])
        self.assertIn("+[2]     return round(amount)", context["diff"])

    def test_cloud_must_be_explicitly_disabled_before_sending_inputs(self):
        for status_response in ({"cloud": {"disabled": False}}, {}):
            with self.subTest(status_response=status_response):
                status, output, errors, requests = self.run_review(status_response)
                self.assertEqual((status, output), (1, ""))
                self.assertIn("OLLAMA_NO_CLOUD=1", errors)
                self.assertEqual([request.args[:2] for request in requests], [("GET", "/api/status")])

    def test_incomplete_or_ungrounded_review_is_an_error(self):
        for response in (reply([], "length"), reply([dict(FINDING, requirement_line=2)]),
                         reply([dict(FINDING, line_id=3)])):
            with self.subTest(response=response):
                status, output, errors, _ = self.run_review(CLOUD_OFF, response)
                self.assertEqual((status, output), (1, ""))
                self.assertIn("Ollama", errors)

    def test_candidate_that_satisfies_the_spec_is_not_reported(self):
        candidate = dict(FINDING, impact="仕様を満たしています。", violates_spec=False)
        status, output, errors, _ = self.run_review(CLOUD_OFF, reply([candidate]))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"findings": []})

    def test_oversized_input_stops_before_ollama(self):
        Path("spec.md").write_text("あ" * 5_000, encoding="utf-8")
        status, output, errors, requests = self.run_review()
        self.assertEqual((status, output, requests), (1, "", []))
        self.assertIn("12,000 UTF-8 bytes", errors)

    def stage_large_diff(self):
        for name in ("a_extra.py", "z_extra.py"):
            Path(name).write_text("# " + "あ" * 2300 + "\n", encoding="utf-8")
        self.git("add", "a_extra.py", "z_extra.py")

    def test_large_diff_batches_findings_with_exact_locations(self):
        self.stage_large_diff()
        before = self.git("status", "--porcelain")
        status, stdout, errors, requests = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=1)]), CLOUD_OFF, reply([dict(FINDING, line_id=4)]),
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([item["location"] for item in json.loads(stdout)["findings"]], ["a_extra.py:1", "z_extra.py:1"])
        for request in requests[1::2]:
            context = json.loads(request.kwargs["body"])["messages"][1]["content"]
            self.assertLessEqual(len(context.encode("utf-8")), review.MAX_INPUT_BYTES)
            self.assertEqual(json.loads(context)["specification"], {"1": REQUIREMENT})
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_later_batch_cannot_cite_another_batch_or_publish_partial_results(self):
        self.stage_large_diff()
        status, stdout, errors, _ = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=1)]), CLOUD_OFF, reply([dict(FINDING, line_id=1)]),
        )
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("outside the supplied diff", errors)

    def test_oversized_later_hunk_is_rejected_before_inference(self):
        Path("z_extra.py").write_text("# " + "あ" * 5000 + "\n", encoding="utf-8")
        self.git("add", "z_extra.py")
        status, stdout, errors, requests = self.run_review()
        self.assertEqual((status, stdout, requests), (1, "", []))
        self.assertIn("One diff hunk", errors)

    def test_batches_repeat_file_header_for_later_hunks(self):
        header = "diff --git price.py price.py\n--- price.py\n+++ price.py\n"
        hunks = [f"@@ -{line} +{line} @@\n+[{line}] {text}\n" for line, text in ((1, "a" * 7000), (50, "b" * 7000))]
        self.assertEqual(review.diff_batches({1: REQUIREMENT}, header + "".join(hunks)),
                         [header + hunk for hunk in hunks])

    def test_context_uses_index_or_reviewed_commit_without_worktree_content(self):
        caller = Path("caller.py")
        caller.write_text("# 承認済み\n", encoding="utf-8")
        self.git("add", "caller.py")
        base = self.git("rev-parse", "HEAD").decode().strip()
        self.git("commit", "-qm", "approved caller and change")
        caller.write_text("# staged caller\n", encoding="utf-8")
        self.git("add", "caller.py")
        caller.write_text("# unstaged caller\n", encoding="utf-8")
        before = self.git("status", "--porcelain")
        for flags, expected in (((), "# staged caller\n"), (("--base", base), "# 承認済み\n")):
            with self.subTest(flags=flags):
                status, _, errors, requests = self.run_review(
                    CLOUD_OFF, reply([]), extra_args=(*flags, "--context", "caller.py", "--context", "./caller.py"),
                )
                self.assertEqual((status, errors), (0, ""))
                payload = json.loads(requests[1].kwargs["body"])
                context = json.loads(payload["messages"][1]["content"])
                self.assertEqual(context["supporting_files"], {"caller.py": expected})
                self.assertNotIn("unstaged caller", context["diff"])
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_unchanged_supporting_file_does_not_add_finding_locations(self):
        Path("caller.py").write_text("import price\n", encoding="utf-8")
        self.git("add", "caller.py")
        self.git("commit", "-qm", "add caller", "--only", "--", "caller.py")
        status, stdout, errors, _ = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=3)]), extra_args=("--context", "caller.py"),
        )
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("outside the supplied diff", errors)

    def test_invalid_or_oversized_context_stops_before_ollama(self):
        Path("caller.py").write_text("あ" * 650, encoding="utf-8")
        Path("helper.py").write_text("あ" * 650, encoding="utf-8")
        Path("untracked.py").write_text("not in Git", encoding="utf-8")
        self.git("add", "caller.py", "helper.py")
        for paths, expected in (
            (("../other.py",), "repository-relative"),
            (("untracked.py",), "unavailable in the selected Git revision"),
            (("caller.py", "helper.py"), "3,000 UTF-8 bytes"),
        ):
            with self.subTest(paths=paths):
                args = tuple(arg for path in paths for arg in ("--context", path))
                status, stdout, errors, requests = self.run_review(extra_args=args)
                self.assertEqual((status, stdout, requests), (1, "", []))
                self.assertIn(expected, errors)

    def test_auto_context_reads_only_direct_tracked_python_imports(self):
        package = Path("pricing")
        package.mkdir()
        (package / "__init__.py").write_text("")
        (package / "helper.py").write_text("import indirect\n# 履歴\n", encoding="utf-8")
        Path("indirect.py").write_text("# two hops\n")
        Path("local_rule.py").write_text("# tracked rule\n")
        self.git("add", "pricing", "local_rule.py", "indirect.py")
        self.git("commit", "-qm", "add helpers", "--only", "--", "pricing", "local_rule.py", "indirect.py")
        (package / "helper.py").write_text("# unstaged helper\n")
        Path("hidden.py").write_text("# untracked\n")
        (package / "change.py").write_text("from .helper import amount\nimport local_rule, hidden, decimal\n")
        self.git("add", "pricing/change.py")
        status, _, errors, requests = self.run_review(CLOUD_OFF, reply([]), extra_args=("--auto-context",))

        self.assertEqual((status, errors), (0, ""))
        payload = json.loads(requests[1].kwargs["body"])
        self.assertEqual(json.loads(payload["messages"][1]["content"])["supporting_files"], {
            "pricing/helper.py": "import indirect\n# 履歴\n", "local_rule.py": "# tracked rule\n",
        })

    def test_inferred_context_yields_to_the_review_payload_limit(self):
        Path("helper.py").write_text("# " + "h" * 1500 + "\n")
        self.git("add", "helper.py")
        self.git("commit", "-qm", "add helper", "--only", "--", "helper.py")
        Path("price.py").write_text("import helper\n# " + "x" * 11000 + "\n")
        self.git("add", "price.py")
        status, stdout, errors, requests = self.run_review(CLOUD_OFF, reply([]), extra_args=("--auto-context",))

        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(stdout), {"findings": []})
        payload = json.loads(requests[1].kwargs["body"])
        self.assertNotIn("supporting_files", json.loads(payload["messages"][1]["content"]))

    def test_benchmark_reviews_pinned_git_changes_without_checkout(self):
        base = self.git("rev-parse", "HEAD").decode().strip()
        self.git("commit", "-qm", "rounding regression")
        head = self.git("rev-parse", "HEAD").decode().strip()
        Path("price.py").write_text("def total(amount):\n    return 1000\n")
        changed = self.git("status", "--porcelain")
        case = {"id": "rounding", "base": base, "head": head, "paths": ["price.py"], "spec": REQUIREMENT,
                "expected": {"requirement": REQUIREMENT, "locations": ["price.py:2"]}}
        with patch("review.ollama", side_effect=[CLOUD_OFF, reply([FINDING])]) as ollama:
            result = benchmark_review.benchmark([case], model="test:local")

        self.assertEqual(result["totals"]["matched"], 1)
        self.assertEqual(result["totals"]["unavailable"], 0)
        payload = ollama.call_args.args[1]["messages"][1]["content"]
        self.assertIn("return round(amount)", payload)
        self.assertNotIn("return 1000", payload)
        self.assertEqual(self.git("status", "--porcelain"), changed)


if __name__ == "__main__":
    unittest.main()
