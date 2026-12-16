"""Run offline tests and verify archived files without regenerating evidence."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "experiments/metric-registry"
COMMENTS = ROOT / "experiments/moodle-comments"
CONNECTOR = ROOT / "connector"


def run_tests(directory, *args):
    command = [sys.executable, "-B", "-m", "unittest", "discover", *args]
    return subprocess.run(command, cwd=directory).returncode == 0


def verify_archive(directory, expected_count):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if "files" in manifest:
        hashes = {name: info["sha256"] for name, info in manifest["files"].items()}
        hashes.update(manifest["derived_files"])
    else:
        hashes = manifest["sha256"]

    if len(hashes) != expected_count:
        raise ValueError(f"Expected {expected_count} checksums, found {len(hashes)}")
    for name, expected in hashes.items():
        path = directory / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch in {path.relative_to(ROOT)}")
    return True


def main():
    checks = [
        ("Registry and HTML tests", run_tests, REGISTRY, "-s", "tests"),
        ("Comments and analysis tests", run_tests, COMMENTS, "-s", "scripts", "-p", "test_*.py"),
        # Other connector scripts require a live disposable site and can change submissions.
        ("Revision envelope tests", run_tests, CONNECTOR, "-s", "scripts", "-p", "test_envelope.py"),
        ("Captured and derived inputs (12)", verify_archive, REGISTRY / "inputs", 12),
        ("Frozen baseline (8)", verify_archive, REGISTRY / "evidence/baseline", 8),
    ]
    failures = []
    for label, check, *args in checks:
        print(f"Running {label}...", flush=True)
        try:
            passed = check(*args)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"{label}: {error}", file=sys.stderr)
            passed = False
        if not passed:
            failures.append(label)

    if failures:
        print("Failed checks:", ", ".join(failures), file=sys.stderr)
        return 1
    print("All offline checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
