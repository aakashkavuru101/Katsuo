import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import benchmark_review


class BenchmarkTest(unittest.TestCase):
    def test_scores_matches_misses_and_clean_case_noise_without_counting_unavailable(self):
        base, head = "a" * 40, "b" * 40
        expected = {"requirement": "Preserve refunds.", "locations": ["refund.py:7", "refund.py:8"]}
        common = {"base": base, "head": head, "paths": ["refund.py"], "spec": expected["requirement"]}
        cases = [dict(common, id=name, expected=label) for name, label in (
            ("matched", expected), ("missed", expected), ("clean", None), ("stale", expected),
        )]
        hit = {"requirement": expected["requirement"], "location": "refund.py:7"}
        wrong = dict(hit, requirement="An unrelated requirement.")
        with TemporaryDirectory() as folder:
            reports = Path(folder)
            manifest = reports / "manifest.json"
            manifest.write_text(json.dumps({"schema_version": 1, "cases": cases}), encoding="utf-8")
            for name, findings in (("matched", [hit, hit]), ("missed", []), ("clean", [wrong]), ("stale", [])):
                (reports / f"{name}.json").write_text(json.dumps({
                    "base": base, "head": base if name == "stale" else head, "findings": findings,
                }), encoding="utf-8")
            result = benchmark_review.benchmark(benchmark_review.read_cases(manifest), reports_dir=reports)

        self.assertEqual(result["totals"], {
            "matched": 1, "missed": 1, "unexpected": 1, "clean_cases": 1, "clean_cases_flagged": 1,
            "unavailable": 1, "precision": 0.5, "recall": 0.5,
        })
        self.assertEqual(result["cases"][3]["status"], "unavailable")
        self.assertEqual(result["cases"][2]["unexpected"], [wrong])
