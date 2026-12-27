"""Measure review findings against labeled Git revisions and clean controls."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from time import perf_counter

import review


def read_cases(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("schema_version") != 1
            or not isinstance(manifest.get("cases"), list) or not manifest["cases"]):
        raise ValueError("Provide a version 1 benchmark manifest with cases.")
    cases = manifest["cases"]
    seen = set()
    for case in cases:
        name = case["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) or name in seen:
            raise ValueError(f"Invalid or repeated benchmark case ID: {name!r}.")
        seen.add(name)
        for key in ("base", "head"):
            if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", case[key]):
                raise ValueError(f"Case {name} needs a full Git commit ID for {key}.")
        paths = case["paths"]
        if not isinstance(paths, list) or not paths or any(
            PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts or not PurePosixPath(path).parts
            for path in paths
        ):
            raise ValueError(f"Case {name} needs repository-relative file paths.")
        if not case["spec"].strip():
            raise ValueError(f"Case {name} has an empty spec.")
        expected = case["expected"]
        if expected is not None and (expected["requirement"] not in case["spec"].splitlines()
                                     or not isinstance(expected["locations"], list) or not expected["locations"]
                                     or not all(isinstance(location, str) for location in expected["locations"])):
            raise ValueError(f"Case {name} needs a requirement from its spec and expected finding locations.")
    return cases


def get_findings(case, model, reports_dir):
    if reports_dir is not None:
        path = reports_dir / (case["id"] + ".json")
        report = json.loads(path.read_text(encoding="utf-8"))
        if (report["base"], report["head"]) != (case["base"], case["head"]):
            raise ValueError("The report does not match the benchmark revisions.")
    else:
        diff, anchors = review.prepare_diff(review.git_diff(case["base"], case["head"], paths=case["paths"]))
        expected = case["expected"]
        if expected is not None and not set(expected["locations"]) <= {location for location, _ in anchors.values()}:
            raise ValueError("The expected locations are outside the benchmark diff.")
        inferred = review.infer_supporting_files(case["head"], anchors, {})
        report = review.review(model, case["spec"], diff, anchors, inferred=inferred)
    findings = report["findings"]
    if not isinstance(findings, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("location"), str)
        or not isinstance(item.get("requirement"), str) for item in findings
    ):
        raise ValueError("Findings must list string locations and requirements.")
    return {(item["requirement"], item["location"]) for item in findings}


def benchmark(cases, model=None, reports_dir=None):
    totals = dict(matched=0, missed=0, unexpected=0, clean_cases=0, clean_cases_flagged=0, unavailable=0)
    rows = []
    for case in cases:
        row = {"id": case["id"], "base": case["base"], "head": case["head"]}
        start = perf_counter()
        try:
            findings = get_findings(case, model, reports_dir)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            row.update(status="unavailable", reason=str(error))
            totals["unavailable"] += 1
        else:
            expected = case["expected"]
            accepted = {(expected["requirement"], location) for location in expected["locations"]} if expected else set()
            matched = int(bool(findings & accepted))
            missed = int(expected is not None and not matched)
            unexpected = sorted(findings - accepted)
            totals["matched"] += matched
            totals["missed"] += missed
            totals["unexpected"] += len(unexpected)
            totals["clean_cases"] += int(expected is None)
            totals["clean_cases_flagged"] += int(expected is None and bool(findings))
            row.update(status="scored", matched=bool(matched), missed=bool(missed), unexpected=[
                {"requirement": requirement, "location": location} for requirement, location in unexpected
            ])
        row["seconds"] = round(perf_counter() - start, 3)
        rows.append(row)
    predicted = totals["matched"] + totals["unexpected"]
    labeled = totals["matched"] + totals["missed"]
    totals["precision"] = totals["matched"] / predicted if predicted else None
    totals["recall"] = totals["matched"] / labeled if labeled else None
    return {"schema_version": 1, "model": model, "totals": totals, "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Labeled review cases and pinned Git revisions")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", help="Installed local Ollama model tag")
    mode.add_argument("--reports-dir", type=Path, help="Score normalized findings from another reviewer")
    args = parser.parse_args(argv)
    try:
        result = benchmark(read_cases(args.manifest), args.model, args.reports_dir)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Katsuo benchmark: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["totals"]["unavailable"] > 0)


if __name__ == "__main__":
    sys.exit(main())
