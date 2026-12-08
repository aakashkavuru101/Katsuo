"""Review a synthetic Japanese requirement and two changes with a real local model."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT = "入力金額は0以上と仮定する。表示用の金額は小数点以下を切り捨てる。"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Installed Ollama model tag")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)
        code = repo / "price.py"
        spec = repo / "spec.md"
        spec.write_text(f"# 表示仕様\n\n- AC1. {REQUIREMENT}\n", encoding="utf-8")

        git = ["git", "-c", "user.name=Katsuo Smoke", "-c", "user.email=smoke@example.com",
               "-c", "core.hooksPath=/dev/null", "-C", directory]
        subprocess.run([*git, "init", "-q"], check=True)
        code.write_text("def display_price(amount):\n    return amount\n", encoding="utf-8")
        subprocess.run([*git, "add", "price.py"], check=True)
        subprocess.run([*git, "commit", "-qm", "baseline"], check=True)

        failures = []
        for case, expression in (("rounding regression", "round(amount)"), ("clean change", "int(amount)")):
            code.write_text(f"def display_price(amount):\n    return {expression}\n", encoding="utf-8")
            subprocess.run([*git, "add", "price.py"], check=True)
            result = subprocess.run(
                [sys.executable, str(ROOT / "review.py"), "--model", args.model, "--spec", str(spec)],
                cwd=repo, capture_output=True, encoding="utf-8", timeout=130,
            )
            print(f"{case}\n{result.stdout}", flush=True)
            if result.returncode:
                failures.append(f"{case}: {result.stderr.strip()}")
                continue
            report = json.loads(result.stdout)
            if report.get("unresolved_context") or report.get("unchecked_requirements"):
                failures.append(f"{case}: reviewer left part of the requirement unchecked")
            findings = report["findings"]
            if case == "rounding regression" and not any(
                item["location"] == "price.py:2" and "切り捨て" in item["requirement"]
                and "round(amount)" in item["evidence"] and re.search(r"[ぁ-んァ-ン]", item["impact"])
                for item in findings
            ):
                failures.append("expected a truncation finding in Japanese at price.py:2")
            if case == "clean change" and findings:
                failures.append("expected no finding on the clean change")
        if failures:
            raise SystemExit("FAIL: " + ", ".join(failures))
    print("PASS local model smoke")


if __name__ == "__main__":
    main()
