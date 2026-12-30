"""Deterministically promote verified production files from testing to a release branch."""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST_REL = "release/production-manifest.json"
REQUIRED_KEYS = frozenset({"schema_version", "sync_paths", "exclude_patterns", "main_only_paths", "forbidden_on_main"})
HEX40 = re.compile(r"^[0-9a-f]{40}$")


@cache
def compile_glob(pattern: str) -> re.Pattern[str]:
    """Compile a POSIX-style path glob supporting '*', '?', and '**' segments."""
    if not pattern or pattern.startswith("/") or "\\" in pattern:
        raise ValueError(f"Invalid POSIX relative glob pattern: {pattern!r}")
    i = 0
    n = len(pattern)
    parts = ["^"]
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    parts.append("(?:.*/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif ch == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(ch))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def match_path(rel_path: str, pattern: str) -> bool:
    """Return True if POSIX relative path matches the given glob pattern."""
    return compile_glob(pattern).match(rel_path) is not None


def matches_any(rel_path: str, patterns: Iterable[str]) -> str | None:
    """Return the first matching pattern for rel_path, or None."""
    for pattern in patterns:
        if match_path(rel_path, pattern):
            return pattern
    return None


def validate_manifest_schema(manifest: Any) -> list[str]:
    """Validate structure and types of production-manifest.json."""
    errors: list[str] = []
    if not isinstance(manifest, Mapping):
        return ["Manifest root must be a JSON object."]

    keys = set(manifest.keys())
    missing = sorted(REQUIRED_KEYS - keys)
    extra = sorted(keys - REQUIRED_KEYS)
    if missing:
        errors.append(f"Missing required manifest keys: {', '.join(missing)}")
    if extra:
        errors.append(f"Unexpected manifest keys: {', '.join(extra)}")

    version = manifest.get("schema_version")
    if isinstance(version, bool) or version != 1:
        errors.append(f"Unsupported schema_version: {version!r} (expected integer 1)")

    lists_valid = True
    for key in ("sync_paths", "exclude_patterns", "main_only_paths", "forbidden_on_main"):
        value = manifest.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            errors.append(f"{key} must be a list of non-empty POSIX path strings.")
            lists_valid = False
            continue
        if len(set(value)) != len(value):
            errors.append(f"{key} contains duplicate entries.")
        for item in value:
            if item.startswith("/") or "\\" in item or ".." in item.split("/"):
                errors.append(f"Invalid path pattern in {key}: {item!r}")
                lists_valid = False
            else:
                try:
                    compile_glob(item)
                except ValueError as exc:
                    errors.append(f"Invalid glob in {key}: {exc}")
                    lists_valid = False

    if lists_valid:
        for path in manifest["main_only_paths"]:
            if any(ch in path for ch in "*?"):
                errors.append(f"main_only_paths must name concrete files, not globs: {path!r}")
            bad = matches_any(path, manifest["forbidden_on_main"])
            if bad:
                errors.append(f"main_only_paths entry {path!r} matches forbidden_on_main pattern {bad!r}")
            bad_excl = matches_any(path, manifest["exclude_patterns"])
            if bad_excl:
                errors.append(f"main_only_paths entry {path!r} matches exclude_patterns entry {bad_excl!r}")

    return errors


def load_manifest_text(text: str) -> dict[str, Any]:
    """Parse and validate manifest JSON text."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed manifest JSON: {exc}") from exc
    errors = validate_manifest_schema(data)
    if errors:
        raise ValueError("Invalid production manifest:\n- " + "\n- ".join(errors))
    return data


def resolve_sync_files(tracked_files: Sequence[str], manifest: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Resolve exact tracked files selected by sync_paths and validate against policy."""
    errors: list[str] = []
    selected: set[str] = set()
    all_files = sorted(set(tracked_files))
    main_only = set(manifest["main_only_paths"])

    for pattern in manifest["sync_paths"]:
        matched = [p for p in all_files if match_path(p, pattern)]
        if not matched:
            errors.append(f"sync_paths entry {pattern!r} matched zero tracked files.")
            continue
        for path in matched:
            excl = matches_any(path, manifest["exclude_patterns"])
            if excl:
                errors.append(f"sync_paths entry {pattern!r} matched excluded path {path!r} ({excl!r}).")
                continue
            forb = matches_any(path, manifest["forbidden_on_main"])
            if forb:
                errors.append(f"sync_paths entry {pattern!r} matched forbidden path {path!r} ({forb!r}).")
                continue
            if path in main_only:
                errors.append(f"Path {path!r} appears in both sync_paths and main_only_paths.")
                continue
            selected.add(path)

    return sorted(selected), errors


def run_git(repo: Path, *args: str, text: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    """Run a git command in repo."""
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=text,
        check=check,
    )


def git_tree_entries(repo: Path, ref: str) -> dict[str, tuple[str, str]]:
    """Return {posix_path: (mode, blob_sha)} for all blobs in ref."""
    proc = run_git(repo, "ls-tree", "-r", "-z", ref, text=False)
    entries: dict[str, tuple[str, str]] = {}
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        meta, path_bytes = raw.split(b"\t", 1)
        mode_b, obj_type_b, sha_b = meta.split(b" ")
        if obj_type_b != b"blob":
            continue
        entries[path_bytes.decode("utf-8")] = (mode_b.decode("ascii"), sha_b.decode("ascii"))
    return entries


def git_working_tracked_files(repo: Path) -> list[str]:
    """Return sorted tracked relative paths in repo's index."""
    proc = run_git(repo, "ls-files", "-z", text=False)
    return sorted(p.decode("utf-8") for p in proc.stdout.split(b"\0") if p)


def git_blob_bytes(repo: Path, blob_sha: str) -> bytes:
    """Read exact raw bytes of a git blob object."""
    return run_git(repo, "cat-file", "blob", blob_sha, text=False).stdout


def read_manifest_from_ref(repo: Path, ref: str, manifest_rel: str = DEFAULT_MANIFEST_REL) -> dict[str, Any]:
    """Read and validate the production manifest stored at a specific Git ref."""
    proc = run_git(repo, "show", f"{ref}:{manifest_rel}", text=False)
    return load_manifest_text(proc.stdout.decode("utf-8"))


def check_manifest_command(repo: Path, ref: str | None, manifest_path: Path | None) -> int:
    """Validate manifest syntax and resolution against tracked files."""
    if ref is not None:
        manifest = read_manifest_from_ref(repo, ref)
        tracked = sorted(git_tree_entries(repo, ref).keys())
        label = f"ref {ref}"
    else:
        path = manifest_path or (repo / DEFAULT_MANIFEST_REL)
        manifest = load_manifest_text(path.read_text(encoding="utf-8"))
        tracked = git_working_tracked_files(repo)
        label = "working tree"

    selected, errors = resolve_sync_files(tracked, manifest)
    if errors:
        print("Manifest validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"Manifest OK ({label}): {len(selected)} synced production files, "
        f"{len(manifest['main_only_paths'])} main-only paths, "
        f"{len(manifest['forbidden_on_main'])} forbidden patterns."
    )
    return 0


def remove_empty_parents(path: Path, stop_at: Path) -> None:
    """Remove empty parent directories up to (not including) stop_at."""
    current = path.parent
    stop = stop_at.resolve()
    while current.resolve() != stop:
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


def promote_release(
    *,
    source_repo: Path,
    from_sha: str,
    target_dir: Path,
    testing_ref: str = "origin/testing",
    skip_ancestor_check: bool = False,
    allow_dirty: bool = False,
    manifest_rel: str = DEFAULT_MANIFEST_REL,
) -> dict[str, Any]:
    """Sync manifest-approved production files from from_sha into target_dir."""
    if not HEX40.match(from_sha):
        raise ValueError(f"--from-sha must be a full 40-character lowercase hex SHA, got: {from_sha!r}")

    commit_check = run_git(source_repo, "cat-file", "-t", from_sha, check=False)
    if commit_check.returncode != 0 or commit_check.stdout.strip() != "commit":
        raise ValueError(f"Commit {from_sha} not found in {source_repo}")

    if not skip_ancestor_check:
        anc = run_git(source_repo, "merge-base", "--is-ancestor", from_sha, testing_ref, check=False)
        if anc.returncode != 0:
            raise ValueError(f"Commit {from_sha} is not an ancestor of {testing_ref}.")

    branch = run_git(target_dir, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in {"main", "testing", "HEAD"} or not branch.startswith("release/"):
        raise ValueError(
            f"Target worktree must be checked out on a release/* branch (found {branch!r})."
        )

    if not allow_dirty:
        dirty = run_git(target_dir, "status", "--porcelain").stdout.strip()
        if dirty:
            raise ValueError(f"Target worktree {target_dir} is not clean. Commit or stash changes first.")

    target_base_sha = run_git(target_dir, "rev-parse", "HEAD").stdout.strip()
    manifest = read_manifest_from_ref(source_repo, from_sha, manifest_rel=manifest_rel)
    source_entries = git_tree_entries(source_repo, from_sha)
    selected_paths, errors = resolve_sync_files(sorted(source_entries.keys()), manifest)
    if errors:
        raise ValueError("Manifest resolution failed:\n- " + "\n- ".join(errors))

    target_entries = git_tree_entries(target_dir, "HEAD")
    main_only = set(manifest["main_only_paths"])
    selected_set = set(selected_paths)

    added: list[str] = []
    modified: list[str] = []
    unchanged: list[str] = []
    hashes: dict[str, str] = {}

    for rel in selected_paths:
        src_mode, src_blob = source_entries[rel]
        data = git_blob_bytes(source_repo, src_blob)
        hashes[rel] = hashlib.sha256(data).hexdigest()

        prev = target_entries.get(rel)
        if prev is None:
            added.append(rel)
        elif prev != (src_mode, src_blob):
            modified.append(rel)
        else:
            unchanged.append(rel)

        dest = target_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        if os.name != "nt":
            os.chmod(dest, 0o755 if src_mode == "100755" else 0o644)

    if selected_paths:
        run_git(target_dir, "add", "--", *selected_paths)
        if os.name == "nt":
            for rel in selected_paths:
                src_mode, _ = source_entries[rel]
                if src_mode == "100755":
                    run_git(target_dir, "update-index", "--chmod=+x", "--", rel)

    to_remove = sorted(
        rel for rel in target_entries.keys()
        if rel not in selected_set and rel not in main_only
    )
    if to_remove:
        # Remove in chunks to stay well under Windows command-line length limits.
        chunk_size = 50
        for idx in range(0, len(to_remove), chunk_size):
            chunk = to_remove[idx:idx + chunk_size]
            run_git(target_dir, "rm", "--quiet", "--", *chunk)
        for rel in to_remove:
            remove_empty_parents(target_dir / rel, target_dir)

    remaining = git_working_tracked_files(target_dir)
    for rel in remaining:
        forb = matches_any(rel, manifest["forbidden_on_main"])
        if forb:
            raise RuntimeError(f"Post-promotion guard tripped: {rel!r} matches forbidden pattern {forb!r}")
        excl = matches_any(rel, manifest["exclude_patterns"])
        if excl:
            raise RuntimeError(f"Post-promotion guard tripped: {rel!r} matches excluded pattern {excl!r}")

    main_only_present = sorted(p for p in main_only if p in remaining)
    main_only_missing = sorted(p for p in main_only if p not in remaining)

    return {
        "source_testing_sha": from_sha,
        "target_branch": branch,
        "target_base_sha": target_base_sha,
        "synced_total": len(selected_paths),
        "added": added,
        "modified": modified,
        "unchanged": unchanged,
        "removed": to_remove,
        "main_only_present": main_only_present,
        "main_only_missing": main_only_missing,
        "sha256": hashes,
    }


def format_report_markdown(report: Mapping[str, Any]) -> str:
    """Format a promotion summary suitable for a release PR description."""
    lines = [
        "### Production Promotion Summary",
        "",
        f"- **Source `testing` SHA:** `{report['source_testing_sha']}`",
        f"- **Target branch:** `{report['target_branch']}` (base `{report['target_base_sha']}`)",
        f"- **Synced production files:** {report['synced_total']} "
        f"(added: {len(report['added'])}, modified: {len(report['modified'])}, unchanged: {len(report['unchanged'])})",
        f"- **Removed non-manifest files:** {len(report['removed'])}",
    ]
    if report["added"]:
        lines.append("- **Added:** " + ", ".join(f"`{p}`" for p in report["added"]))
    if report["modified"]:
        lines.append("- **Modified:** " + ", ".join(f"`{p}`" for p in report["modified"]))
    if report["removed"]:
        preview = report["removed"][:15]
        suffix = f" ... (+{len(report['removed']) - len(preview)} more)" if len(report["removed"]) > len(preview) else ""
        lines.append("- **Removed:** " + ", ".join(f"`{p}`" for p in preview) + suffix)
    lines.append(
        "- **Main-only files to review:** "
        + (", ".join(f"`{p}`" for p in report["main_only_present"]) or "(none)")
    )
    if report["main_only_missing"]:
        lines.append(
            "- **Main-only files not yet present in target:** "
            + ", ".join(f"`{p}`" for p in report["main_only_missing"])
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate production-manifest.json or promote verified production files into a release/* branch."
    )
    parser.add_argument("--repo", type=Path, default=ROOT, help="Repository root containing the testing commit.")
    parser.add_argument("--check-manifest", action="store_true", help="Validate manifest against tracked files and exit.")
    parser.add_argument("--ref", help="Optional Git ref to check when using --check-manifest.")
    parser.add_argument("--from-sha", help="Full 40-char verified testing commit SHA to promote from.")
    parser.add_argument("--target-dir", type=Path, help="Path to a clean release/* worktree originating from origin/main.")
    parser.add_argument("--testing-ref", default="origin/testing", help="Reference used to verify ancestry of --from-sha.")
    parser.add_argument("--skip-ancestor-check", action="store_true", help="Skip origin/testing ancestry check (tests only).")
    parser.add_argument("--allow-dirty", action="store_true", help="Allow promoting into a worktree with uncommitted edits.")
    parser.add_argument("--report-json", type=Path, help="Optional path to write full JSON promotion report.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo = args.repo.resolve()

    try:
        if args.check_manifest:
            return check_manifest_command(repo, args.ref, None)

        if not args.from_sha or not args.target_dir:
            parser.error("Specify either --check-manifest or both --from-sha and --target-dir.")

        report = promote_release(
            source_repo=repo,
            from_sha=args.from_sha,
            target_dir=args.target_dir.resolve(),
            testing_ref=args.testing_ref,
            skip_ancestor_check=args.skip_ancestor_check,
            allow_dirty=args.allow_dirty,
        )
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(format_report_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
