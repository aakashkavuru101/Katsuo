"""Collect local review outputs for pinned public PR snapshots as JSON Lines."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("review_quality_cases.json")
BASELINE = "3597df61e8d27bffd7324341fed846c6fded242c"


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), timeout=60,
    )


def emit(record):
    print(json.dumps(record, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Installed Ollama model tag")
    args = parser.parse_args()
    manifest = MANIFEST.read_bytes()
    cases = json.loads(manifest)
    reviewer = ROOT / "review.py"
    emit({
        "model": args.model,
        "manifest_sha256": sha256(manifest).hexdigest(),
        "adaptive_sha256": sha256(reviewer.read_bytes()).hexdigest(),
        "baseline": BASELINE,
    })
    failed = False
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        baseline = work / "baseline.py"
        baseline.write_bytes(git(ROOT, "show", f"{BASELINE}:review.py"))
        for case in cases:
            repo = work / case["id"]
            repo.mkdir()
            git(repo, "init", "--bare", "-q")
            git(repo, "fetch", "--no-tags", "--no-recurse-submodules", "--depth=20", case["repo"], case["after"])
            spec = work / (case["id"] + ".md")
            spec.write_text("\n".join(case["requirements"]) + "\n", encoding="utf-8")
            for state in ("before", "after"):
                head = case[state]
                if git(repo, "merge-base", case["base"], head).decode().strip() != case["base"]:
                    raise ValueError(f"Unexpected merge base for {case['id']} {state}")
                git(repo, "update-ref", "--no-deref", "HEAD", head)
                for name, script in (("baseline", baseline), ("adaptive", reviewer)):
                    start = time.monotonic()
                    result = subprocess.run(
                        [sys.executable, str(script), "--model", args.model, "--base", case["base"], "--spec", str(spec)],
                        cwd=repo, encoding="utf-8", capture_output=True, timeout=300,
                    )
                    record = {
                        "case": case["id"], "snapshot": state, "head": head, "reviewer": name,
                        "seconds": round(time.monotonic() - start, 2),
                    }
                    if result.returncode:
                        record["error"] = result.stderr.strip()
                        failed = True
                    else:
                        record["report"] = json.loads(result.stdout)
                    emit(record)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
