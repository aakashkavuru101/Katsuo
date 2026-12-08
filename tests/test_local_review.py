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


REQUIREMENT = "税込金額は小数点以下を切り捨てる。"
FINDING = {
    "requirement_line": 1, "line_id": 2, "context_id": 0,
    "impact": "端数が切り捨てられません。", "violates_spec": True,
}
CLOUD_OFF = {"cloud": {"disabled": True}}
COUNTEREXAMPLE = {"scenario": "入力金額は11.9円です。", "expected": "11円を返します。", "actual": "12円を返します。"}


def reply(candidates, reason="stop", context_request=""):
    return {
        "done": True,
        "done_reason": reason,
        "message": {"content": json.dumps({"candidates": candidates, "context_request": context_request})},
    }


def verification(*checks):
    return {"done": True, "done_reason": "stop", "message": {"content": json.dumps({"checks": checks})}}


VERIFIED = verification(dict(COUNTEREXAMPLE, finding_id=1))


class LocalReviewTest(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "core.hooksPath=/dev/null", *args],
            stderr=subprocess.PIPE,
        )

    def setUp(self):
        repo = tempfile.TemporaryDirectory()
        self.addCleanup(repo.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo.name)
        self.git("init", "-q")
        Path("price.py").write_text("def total(amount):\n    return int(amount)\n")
        Path("test_price.py").write_text("assert total(11.9) == 11\n")
        self.git("add", "price.py", "test_price.py")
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
        proposal = dict(FINDING, impact="unrelated.py の処理が誤っています。")
        status, output, errors, requests = self.run_review(CLOUD_OFF, reply([proposal]), CLOUD_OFF, VERIFIED)
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"findings": [{
            "requirement": REQUIREMENT, "location": "price.py:2", "impact": "\n".join(COUNTEREXAMPLE.values()),
            "evidence": "+    return round(amount)", "counterexample": COUNTEREXAMPLE,
        }]})
        self.assertEqual([request.args[:2] for request in requests],
                         [("GET", "/api/status"), ("POST", "/api/chat")] * 2)
        payload = json.loads(requests[1].kwargs["body"])
        self.assertEqual(payload["model"], "test:local")
        allowed_requests = payload["format"]["properties"]["context_request"]["enum"]
        self.assertIn("", allowed_requests)
        self.assertIn("round", allowed_requests)
        self.assertNotIn("unrelated_symbol", allowed_requests)
        fields = payload["format"]["properties"]["candidates"]["items"]["properties"]
        self.assertEqual(fields["requirement_line"]["enum"], [1])
        self.assertEqual(fields["line_id"]["enum"], [0, 1, 2])
        self.assertEqual(fields["context_id"]["enum"], [0])
        context = json.loads(payload["messages"][1]["content"])
        self.assertEqual(context["specification"], {"1": REQUIREMENT})
        self.assertIn("+[2]     return round(amount)", context["diff"])
        self.assertNotIn("return 1000", context["diff"])
        verification_payload = json.loads(requests[3].kwargs["body"])
        verification_input = json.loads(verification_payload["messages"][1]["content"])
        self.assertEqual(verification_input, dict(context, proposed_findings={"1": [1, 2, 0]}))
        self.assertNotIn("unrelated.py", output)
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_base_reviews_committed_changes(self):
        base = self.git("rev-parse", "HEAD").decode().strip()
        self.git("commit", "-qm", "change rounding")
        status, output, errors, requests = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=1)]), CLOUD_OFF, VERIFIED, extra_args=("--base", base),
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output)["findings"][0]["evidence"], "-    return int(amount)")
        payload = json.loads(requests[1].kwargs["body"])
        context = json.loads(payload["messages"][1]["content"])
        self.assertIn("+[2]     return round(amount)", context["diff"])

    def test_review_requests_and_cites_context_from_staged_snapshot(self):
        Path("test_price.py").write_text("assert total(11.9) == 999\n")
        status, output, errors, requests = self.run_review(
            CLOUD_OFF, reply([], context_request="total"), CLOUD_OFF, reply([dict(FINDING, context_id=1)]),
            CLOUD_OFF, VERIFIED,
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([request.args[:2] for request in requests], [
            ("GET", "/api/status"), ("POST", "/api/chat"),
        ] * 3)
        payload = json.loads(requests[3].kwargs["body"])
        context = json.loads(payload["messages"][1]["content"])["repository_context"]
        evidence = {"location": "test_price.py:1", "evidence": "assert total(11.9) == 11"}
        self.assertEqual(context, {"1": evidence})
        self.assertEqual(json.loads(output)["findings"][0]["related_evidence"], evidence)
        verification_input = json.loads(json.loads(requests[5].kwargs["body"])["messages"][1]["content"])
        self.assertEqual(verification_input["repository_context"], context)

    def test_introduced_call_looks_up_helper_before_first_response(self):
        Path("helpers.py").write_text("def round(amount):\n    return amount\n")
        self.git("add", "helpers.py")
        self.git("commit", "-qm", "add helper", "helpers.py")
        Path("price.py").write_text("from helpers import round\n\ndef total(amount):\n    return round(amount)\n")
        self.git("add", "price.py")
        status, output, errors, requests = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=4, context_id=1)]), CLOUD_OFF, VERIFIED,
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(len(requests), 4)
        evidence = {"location": "helpers.py:1", "evidence": "def round(amount):\n    return amount"}
        self.assertEqual(json.loads(output)["findings"][0]["related_evidence"], evidence)
        payload = json.loads(requests[1].kwargs["body"])
        context = json.loads(payload["messages"][1]["content"])
        self.assertEqual(context["repository_context"]["1"], evidence)
        alternatives = payload["format"]["properties"]["candidates"]["items"]["anyOf"]
        self.assertIn(4, alternatives[0]["properties"]["line_id"]["enum"])
        self.assertEqual(alternatives[0]["properties"]["context_id"]["enum"], [1])
        status, output, errors, _ = self.run_review(CLOUD_OFF, reply([dict(FINDING, line_id=4)]))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {
            "findings": [], "unresolved_context": "round", "unchecked_requirements": [1],
        })
        status, output, errors, _ = self.run_review(
            CLOUD_OFF, reply([dict(FINDING, line_id=4, violates_spec=False)]),
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {
            "findings": [], "unresolved_context": "round", "unchecked_requirements": [1],
        })

    def test_context_for_base_review_uses_committed_head(self):
        base = self.git("rev-parse", "HEAD").decode().strip()
        self.git("commit", "-qm", "change rounding")
        Path("test_price.py").write_text("assert total(11.9) == 999\n")
        self.git("add", "test_price.py")
        status, output, errors, _ = self.run_review(
            CLOUD_OFF, reply([], context_request="total"), CLOUD_OFF, reply([dict(FINDING, context_id=1)]),
            CLOUD_OFF, VERIFIED,
            extra_args=("--base", base),
        )
        self.assertEqual((status, errors), (0, ""))
        evidence = json.loads(output)["findings"][0]["related_evidence"]
        self.assertEqual(evidence, {"location": "test_price.py:1", "evidence": "assert total(11.9) == 11"})

    def test_missing_context_is_distinct_from_a_clean_review(self):
        status, output, errors, requests = self.run_review(CLOUD_OFF, reply([], context_request="round"))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {
            "findings": [], "unresolved_context": "round", "unchecked_requirements": [1],
        })
        self.assertEqual(len(requests), 2)

    def test_second_context_request_is_reported_without_another_model_call(self):
        status, output, errors, requests = self.run_review(
            CLOUD_OFF, reply([], context_request="total"), CLOUD_OFF, reply([], context_request="round"),
        )
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {
            "findings": [], "unresolved_context": "round", "unchecked_requirements": [1],
        })
        self.assertEqual(len(requests), 4)

    def test_staged_changes_during_lookup_stop_the_review(self):
        search = review.search_context

        def change_index(snapshot, symbol, paths):
            lines = search(snapshot, symbol, paths)
            if symbol == "total":
                Path("test_price.py").write_text("assert total(11.9) == 999\n")
                self.git("add", "test_price.py")
            return lines

        with patch("review.search_context", side_effect=change_index):
            status, output, errors, requests = self.run_review(CLOUD_OFF, reply([], context_request="total"))
        self.assertEqual((status, output), (1, ""))
        self.assertIn("staged files changed", errors)
        self.assertEqual(len(requests), 2)

    def test_cloud_must_be_explicitly_disabled_before_sending_inputs(self):
        for status_response in ({"cloud": {"disabled": False}}, {}):
            with self.subTest(status_response=status_response):
                status, output, errors, requests = self.run_review(status_response)
                self.assertEqual((status, output), (1, ""))
                self.assertIn("OLLAMA_NO_CLOUD=1", errors)
                self.assertEqual([request.args[:2] for request in requests], [("GET", "/api/status")])

    def test_incomplete_or_ungrounded_review_is_an_error(self):
        for response in (
            reply([], "length"), reply([dict(FINDING, requirement_line=2)]),
            reply([dict(FINDING, line_id=3)]), reply([dict(FINDING, context_id=1)]),
            reply([dict(FINDING, line_id=0)]),
            reply([], context_request="../secret"), reply([], context_request="unrelated_symbol"),
        ):
            with self.subTest(response=response):
                status, output, errors, _ = self.run_review(CLOUD_OFF, response)
                self.assertEqual((status, output), (1, ""))
                self.assertIn("Ollama", errors)

    def test_candidate_that_satisfies_the_spec_is_not_reported(self):
        candidate = dict(FINDING, impact="入力が12.0なら期待どおり12を返します。", violates_spec=False)
        status, output, errors, _ = self.run_review(CLOUD_OFF, reply([candidate]))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"findings": []})

    def test_empty_review_reports_unchecked_requirements(self):
        Path("spec.md").write_text(f"# 価格仕様\n\n{REQUIREMENT}\n", encoding="utf-8")
        status, output, errors, _ = self.run_review(CLOUD_OFF, reply([]))
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"findings": [], "unchecked_requirements": [3]})

    def test_reports_gaps_alongside_findings_and_explicit_out_of_scope_checks(self):
        Path("spec.md").write_text(f"# 価格仕様\n\n{REQUIREMENT}\n入力金額は0以上とする。\n", encoding="utf-8")
        heading = dict(FINDING, line_id=0, impact="見出しです。", violates_spec=False)
        status, output, errors, _ = self.run_review(
            CLOUD_OFF, reply([heading, dict(FINDING, requirement_line=3)]), CLOUD_OFF, VERIFIED,
        )
        self.assertEqual((status, errors), (0, ""))
        report = json.loads(output)
        self.assertEqual(report["unchecked_requirements"], [4])
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["findings"][0]["requirement"], REQUIREMENT)

    def test_unconfirmed_violation_keeps_the_requirement_unchecked(self):
        expected = "11円を返します。"
        for check in (verification(), verification(dict(COUNTEREXAMPLE, finding_id=1, expected=expected, actual=expected))):
            with self.subTest(check=check):
                status, output, errors, _ = self.run_review(CLOUD_OFF, reply([FINDING]), CLOUD_OFF, check)
                self.assertEqual((status, errors), (0, ""))
                self.assertEqual(json.loads(output), {"findings": [], "unchecked_requirements": [1]})

    def test_verification_cannot_introduce_a_finding(self):
        check = dict(COUNTEREXAMPLE, finding_id=1)
        for response in (verification(dict(check, finding_id=2)), verification(check, check)):
            with self.subTest(response=response):
                status, output, errors, _ = self.run_review(CLOUD_OFF, reply([FINDING]), CLOUD_OFF, response)
                self.assertEqual((status, output), (1, ""))
                self.assertIn("verification ID", errors)

    def test_cloud_is_checked_before_finding_verification(self):
        status, output, errors, requests = self.run_review(CLOUD_OFF, reply([FINDING]), {"cloud": {"disabled": False}})
        self.assertEqual((status, output), (1, ""))
        self.assertIn("OLLAMA_NO_CLOUD=1", errors)
        self.assertEqual([request.args[:2] for request in requests], [
            ("GET", "/api/status"), ("POST", "/api/chat"), ("GET", "/api/status"),
        ])

    def test_oversized_input_stops_before_ollama(self):
        Path("spec.md").write_text("あ" * 5_000, encoding="utf-8")
        status, output, errors, requests = self.run_review()
        self.assertEqual((status, output, requests), (1, "", []))
        self.assertIn("12,000 UTF-8 bytes", errors)


if __name__ == "__main__":
    unittest.main()
