"""Compare identical diffs whose unchanged helper determines correctness."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT = "入力の前後に空白があっても、保存するキーから前後の空白を取り除く。"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Installed Ollama model tag")
    parser.add_argument("--baseline", type=Path, help="Optional path to a previous review.py")
    args = parser.parse_args()
    reviewers = [("adaptive", ROOT / "review.py")]
    if args.baseline:
        reviewers.append(("baseline", args.baseline.resolve()))

    failures = []
    first_patch = None
    with tempfile.TemporaryDirectory() as directory:
        for case, helper, expected in (("defect", "value", " A "), ("clean", "value.strip()", "A")):
            repo = Path(directory, case)
            repo.mkdir()
            spec = repo / "spec.md"
            spec.write_text(REQUIREMENT + "\n", encoding="utf-8")
            (repo / "formatting.py").write_text(f"def normalize_key(value):\n    return {helper}\n", encoding="utf-8")
            code = repo / "storage.py"
            prefix = "from formatting import normalize_key\n\ndef storage_key(value):\n"
            code.write_text(prefix + "    return value.strip()\n", encoding="utf-8")
            git = ["git", "-c", "user.name=Katsuo Smoke", "-c", "user.email=smoke@example.com",
                   "-c", "core.hooksPath=/dev/null", "-C", str(repo)]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "formatting.py", "storage.py"], check=True)
            subprocess.run([*git, "commit", "-qm", "baseline"], check=True)
            code.write_text(prefix + "    return normalize_key(value)\n", encoding="utf-8")
            subprocess.run([*git, "add", "storage.py"], check=True)
            diff = subprocess.check_output([*git, "diff", "--cached"])
            if first_patch is not None and diff != first_patch:
                raise SystemExit("FAIL: fixture diffs are different")
            first_patch = diff
            subprocess.run([
                sys.executable, "-B", "-c", "from storage import storage_key; "
                f"assert storage_key(' A ') == {expected!r}",
            ], cwd=repo, check=True)

            for name, reviewer in reviewers:
                result = subprocess.run(
                    [sys.executable, str(reviewer), "--model", args.model, "--spec", str(spec)],
                    cwd=repo, capture_output=True, encoding="utf-8", timeout=390,
                )
                print(f"{name} {case}\n{result.stdout or result.stderr}", flush=True)
                if name == "baseline":
                    continue
                if result.returncode:
                    failures.append(f"{case}: {result.stderr.strip()}")
                    continue
                report = json.loads(result.stdout)
                if report.get("unresolved_context") or report.get("unchecked_requirements"):
                    failures.append(f"{case}: reviewer left part of the requirement unchecked")
                if case == "defect" and not any(
                    item["requirement"] == REQUIREMENT and item["location"] == "storage.py:4"
                    and item.get("related_evidence") == {
                        "location": "formatting.py:1", "evidence": "def normalize_key(value):\n    return value",
                    }
                    for item in report["findings"]
                ):
                    failures.append("expected the related source excerpt to include the unchanged helper's return line")
                if case == "clean" and report["findings"]:
                    failures.append("expected no findings on the clean change")
    if failures:
        raise SystemExit("FAIL: " + ", ".join(failures))
    print("PASS adaptive model smoke")


if __name__ == "__main__":
    main()
