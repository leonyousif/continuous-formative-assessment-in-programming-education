"""Verify a release/* production candidate against a pinned testing commit.

Performs three independent checks without modifying any repository worktree:
  1. Manifest, policy, and exact Git blob parity check.
  2. Disposable hybrid checkout: candidate production files overlaid onto the
     full testing tree (retaining tests, fixtures, and frozen archives).
  3. Disposable clean candidate checkout: candidate tree alone (no test tree).
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from typing import Any

from promote_release import (
    DEFAULT_MANIFEST_REL,
    HEX40,
    ROOT,
    git_blob_bytes,
    git_tree_entries,
    matches_any,
    read_manifest_from_ref,
    resolve_sync_files,
    run_git,
)


def audit_candidate_tree(
    repo: Path,
    testing_sha: str,
    candidate_ref: str,
    manifest_rel: str = DEFAULT_MANIFEST_REL,
) -> tuple[dict[str, Any], list[str]]:
    """Verify exact blob parity, policy exclusions, and accounted paths."""
    errors: list[str] = []
    if not HEX40.match(testing_sha):
        errors.append(f"--testing-sha must be a full 40-char lowercase hex SHA, got {testing_sha!r}")
        return {}, errors

    candidate_sha = run_git(repo, "rev-parse", f"{candidate_ref}^{{commit}}").stdout.strip()
    manifest = read_manifest_from_ref(repo, testing_sha, manifest_rel=manifest_rel)
    testing_entries = git_tree_entries(repo, testing_sha)
    candidate_entries = git_tree_entries(repo, candidate_sha)

    synced, manifest_errors = resolve_sync_files(sorted(testing_entries.keys()), manifest)
    if manifest_errors:
        errors.extend(manifest_errors)
        return {}, errors

    synced_set = set(synced)
    main_only = set(manifest["main_only_paths"])

    for rel in synced:
        if rel not in candidate_entries:
            errors.append(f"Missing synced production file in candidate: {rel}")
        elif candidate_entries[rel] != testing_entries[rel]:
            errors.append(
                f"Byte/mode drift on synced file {rel}: "
                f"testing={testing_entries[rel]} vs candidate={candidate_entries[rel]}"
            )

    for rel in sorted(candidate_entries.keys()):
        forb = matches_any(rel, manifest["forbidden_on_main"])
        if forb:
            errors.append(f"Forbidden non-production path present in candidate: {rel} ({forb})")
        excl = matches_any(rel, manifest["exclude_patterns"])
        if excl:
            errors.append(f"Excluded path present in candidate: {rel} ({excl})")
        if rel not in synced_set and rel not in main_only:
            errors.append(f"Unclassified path present in candidate (neither sync_paths nor main_only_paths): {rel}")

    summary = {
        "testing_sha": testing_sha,
        "candidate_ref": candidate_ref,
        "candidate_sha": candidate_sha,
        "synced_count": len(synced),
        "candidate_file_count": len(candidate_entries),
        "main_only_present": sorted(p for p in main_only if p in candidate_entries),
        "synced_paths": synced,
    }
    return summary, errors


def extract_git_archive(repo: Path, ref: str, dest: Path) -> None:
    """Extract a Git tree into dest via git archive + Python tarfile."""
    proc = run_git(repo, "archive", "--format=tar", ref, text=False)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
        archive.extractall(dest, filter="data")


def run_step(
    command: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run a verification command and capture status and bounded output."""
    proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    return {
        "command": " ".join(command),
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def prepare_worker_python(temp_root: Path, requirements: Path, supplied: Path | None) -> Path:
    """Return a Python executable with worker requirements installed."""
    if supplied is not None:
        return supplied.resolve()
    venv_dir = temp_root / ".verify-venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True, capture_output=True, text=True)
    py_exe = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [str(py_exe), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(requirements)],
        check=True,
        capture_output=True,
        text=True,
    )
    return py_exe


def lint_php_files(directory: Path, php_exe: str | None) -> dict[str, Any]:
    """Lint all .php files under directory if a PHP interpreter is available."""
    php_files = sorted(str(p.relative_to(directory)) for p in directory.rglob("*.php"))
    if not php_files:
        return {"status": "failed", "detail": "No PHP files found under candidate tree."}
    if not php_exe:
        return {
            "status": "skipped",
            "detail": f"PHP interpreter not on PATH; skipped local lint of {len(php_files)} PHP files (verified in GitHub Actions PHP 8.3 job).",
            "file_count": len(php_files),
        }
    failures: list[str] = []
    for rel in php_files:
        res = subprocess.run([php_exe, "-n", "-l", rel], cwd=directory, capture_output=True, text=True)
        if res.returncode != 0:
            failures.append(f"{rel}: {(res.stdout + res.stderr).strip()}")
    if failures:
        return {"status": "failed", "detail": "; ".join(failures), "file_count": len(php_files)}
    return {"status": "passed", "detail": f"Linted {len(php_files)} PHP files cleanly.", "file_count": len(php_files)}


def verify_candidate(
    *,
    repo: Path,
    testing_sha: str,
    candidate_ref: str,
    worker_python: Path | None = None,
    php_exe: str | None = None,
    manifest_rel: str = DEFAULT_MANIFEST_REL,
) -> dict[str, Any]:
    """Run parity audit, disposable hybrid checkout tests, and clean candidate checks."""
    audit, audit_errors = audit_candidate_tree(repo, testing_sha, candidate_ref, manifest_rel=manifest_rel)
    if audit_errors:
        return {
            "passed": False,
            "testing_sha": testing_sha,
            "candidate_ref": candidate_ref,
            "audit": audit,
            "audit_errors": audit_errors,
            "hybrid": None,
            "clean": None,
        }

    candidate_sha = audit["candidate_sha"]
    synced_paths: list[str] = audit["synced_paths"]
    candidate_entries = git_tree_entries(repo, candidate_sha)
    php_bin = php_exe if php_exe is not None else shutil.which("php")
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}

    hybrid_results: dict[str, Any] = {}
    clean_results: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="release-verify-") as tmp:
        tmp_path = Path(tmp)

        # --- Phase B: Hybrid disposable checkout ---
        hybrid_dir = tmp_path / "hybrid"
        hybrid_dir.mkdir()
        extract_git_archive(repo, testing_sha, hybrid_dir)

        # Replace synced production paths with exact candidate files (reflecting any deletions).
        for rel in synced_paths:
            target = hybrid_dir / rel
            if target.exists():
                target.unlink()
        for rel in synced_paths:
            mode, blob_sha = candidate_entries[rel]
            target = hybrid_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(git_blob_bytes(repo, blob_sha))
            if os.name != "nt":
                os.chmod(target, 0o755 if mode == "100755" else 0o644)

        hybrid_results["stdlib_check"] = run_step([sys.executable, "-B", "scripts/check.py"], cwd=hybrid_dir, env=clean_env)
        hybrid_worker_py = prepare_worker_python(tmp_path / "hybrid-env", hybrid_dir / "worker/requirements.txt", worker_python)

        import_probe = (
            "import pathlib, worker; "
            f"root = pathlib.Path({str(hybrid_dir.resolve())!r}).resolve(); "
            "mod = pathlib.Path(worker.__file__).resolve(); "
            "assert root in mod.parents, f'Wrong worker import: {mod}'; "
            "print(mod)"
        )
        hybrid_results["worker_import_resolution"] = run_step([str(hybrid_worker_py), "-B", "-c", import_probe], cwd=hybrid_dir, env=clean_env)
        hybrid_results["worker_tests"] = run_step([str(hybrid_worker_py), "-B", "-m", "unittest", "discover", "-s", "worker/tests", "-v"], cwd=hybrid_dir, env=clean_env)
        hybrid_results["pipeline_processing"] = run_step([str(hybrid_worker_py), "-B", "-m", "worker", "validate", "worker/config/pipelines/processing.yaml"], cwd=hybrid_dir, env=clean_env)
        hybrid_results["pipeline_python"] = run_step([str(hybrid_worker_py), "-B", "-m", "worker", "validate", "worker/config/pipelines/python.yaml"], cwd=hybrid_dir, env=clean_env)
        hybrid_results["php_lint"] = lint_php_files(hybrid_dir / "moodle/local/revisioningest", php_bin)

        # --- Phase C: Clean candidate disposable checkout (zero test tree) ---
        clean_dir = tmp_path / "clean"
        clean_dir.mkdir()
        extract_git_archive(repo, candidate_sha, clean_dir)

        absent_paths = [
            "worker/tests", "connector", "experiments", "docker",
            "compose.yaml", ".dockerignore", ".env.example",
            "scripts/check.py", "AGENTS.md", "CONTRIBUTING.md", "TESTING.md",
        ]
        present_forbidden = [p for p in absent_paths if (clean_dir / p).exists()]
        clean_results["no_test_tree"] = {
            "passed": not present_forbidden,
            "detail": "Clean tree verified." if not present_forbidden else f"Unexpected paths: {present_forbidden}",
        }

        py_files = sorted(str(p.relative_to(clean_dir)) for p in clean_dir.rglob("*.py"))
        clean_results["py_compile"] = run_step([sys.executable, "-B", "-m", "py_compile", *py_files], cwd=clean_dir, env=clean_env)

        clean_worker_py = prepare_worker_python(tmp_path / "clean-env", clean_dir / "worker/requirements.txt", worker_python)
        clean_probe = (
            "import pathlib, worker, worker.pipeline; "
            f"root = pathlib.Path({str(clean_dir.resolve())!r}).resolve(); "
            "mod = pathlib.Path(worker.__file__).resolve(); "
            "assert root in mod.parents, f'Wrong worker import: {mod}'; "
            "assert worker.default_registry_path().is_file(); "
            "print(mod)"
        )
        clean_results["worker_import"] = run_step([str(clean_worker_py), "-B", "-c", clean_probe], cwd=clean_dir, env=clean_env)
        clean_results["pipeline_processing"] = run_step([str(clean_worker_py), "-B", "-m", "worker", "validate", "worker/config/pipelines/processing.yaml"], cwd=clean_dir, env=clean_env)
        clean_results["pipeline_python"] = run_step([str(clean_worker_py), "-B", "-m", "worker", "validate", "worker/config/pipelines/python.yaml"], cwd=clean_dir, env=clean_env)

        # Initialize an ephemeral git index in clean_dir so candidate's own scripts/check_docs.py runs verbatim.
        subprocess.run(["git", "init", "-q"], cwd=clean_dir, check=True, capture_output=True)
        subprocess.run(["git", "add", "-A"], cwd=clean_dir, check=True, capture_output=True)
        if (clean_dir / "scripts/check_docs.py").is_file():
            clean_results["check_docs"] = run_step([sys.executable, "-B", "scripts/check_docs.py"], cwd=clean_dir, env=clean_env)
        else:
            clean_results["check_docs"] = {"passed": False, "detail": "scripts/check_docs.py missing from clean candidate."}

        version_php = clean_dir / "moodle/local/revisioningest/version.php"
        plugin_ok = version_php.is_file() and "local_revisioningest" in version_php.read_text(encoding="utf-8")
        clean_results["plugin_metadata"] = {
            "passed": plugin_ok,
            "detail": "moodle/local/revisioningest/version.php verified." if plugin_ok else "Plugin metadata check failed.",
        }
        clean_results["php_lint"] = lint_php_files(clean_dir, php_bin)

    def section_passed(section: Mapping[str, Any]) -> bool:
        for item in section.values():
            if "passed" in item and not item["passed"]:
                return False
            if item.get("status") == "failed":
                return False
        return True

    overall = section_passed(hybrid_results) and section_passed(clean_results)
    return {
        "passed": overall,
        "testing_sha": testing_sha,
        "candidate_ref": candidate_ref,
        "candidate_sha": candidate_sha,
        "audit": audit,
        "audit_errors": [],
        "hybrid": hybrid_results,
        "clean": clean_results,
    }


def format_verification_markdown(result: Mapping[str, Any]) -> str:
    """Format a verification summary ready to attach to a release PR."""
    lines = [
        "### Release Candidate Verification",
        "",
        f"- **Pinned `testing` SHA:** `{result['testing_sha']}`",
        f"- **Candidate (`{result['candidate_ref']}`) SHA:** `{result.get('candidate_sha', 'unresolved')}`",
        f"- **Overall result:** {'PASS' if result['passed'] else 'FAIL'}",
    ]
    if result["audit_errors"]:
        lines.append("")
        lines.append("**Parity / Policy Audit Errors:**")
        for err in result["audit_errors"]:
            lines.append(f"- {err}")
        return "\n".join(lines)

    audit = result["audit"]
    lines.append(
        f"- **Parity & policy audit:** PASS ({audit['synced_count']} synced files byte-identical; "
        f"{audit['candidate_file_count']} total candidate files; 0 forbidden/unclassified paths)"
    )

    for label, key in (("Hybrid checkout (candidate production + full testing suite)", "hybrid"),
                       ("Clean candidate checkout (no test tree)", "clean")):
        lines.append("")
        lines.append(f"#### {label}")
        for name, item in result[key].items():
            if "status" in item:
                status = item["status"].upper()
                detail = item.get("detail", "")
            else:
                status = "PASS" if item["passed"] else "FAIL"
                detail = item.get("detail") or (item.get("stderr") or item.get("stdout", "")).strip().splitlines()[-1:]
                if isinstance(detail, list):
                    detail = detail[0] if detail else ""
            lines.append(f"- `{name}`: **{status}**" + (f" — {detail}" if detail else ""))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify a release/* production candidate against a pinned testing commit."
    )
    parser.add_argument("--repo", type=Path, default=ROOT, help="Repository root.")
    parser.add_argument("--testing-sha", required=True, help="Full 40-char verified testing commit SHA.")
    parser.add_argument("--candidate-ref", required=True, help="Release branch name or commit SHA to verify.")
    parser.add_argument("--worker-python", type=Path, help="Optional pre-provisioned Python with worker requirements.")
    parser.add_argument("--php", help="Optional path to php executable for local PHP linting.")
    parser.add_argument("--report-json", type=Path, help="Optional path to write full JSON verification output.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = verify_candidate(
            repo=args.repo.resolve(),
            testing_sha=args.testing_sha,
            candidate_ref=args.candidate_ref,
            worker_python=args.worker_python,
            php_exe=args.php,
        )
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(format_verification_markdown(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
