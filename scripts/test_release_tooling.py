"""Standard-library unit tests for release manifest validation, promotion, and auditing."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import promote_release as pr
import verify_release_candidate as vrc


def git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class GlobAndManifestTests(unittest.TestCase):
    def test_glob_matching_supports_double_star_and_root_files(self):
        self.assertTrue(pr.match_path("worker/tests/test_cli.py", "**/tests/**"))
        self.assertTrue(pr.match_path("tests/test_cli.py", "**/tests/**"))
        self.assertTrue(pr.match_path("test_root.py", "**/test_*.py"))
        self.assertTrue(pr.match_path("scripts/test_release_tooling.py", "**/test_*.py"))
        self.assertTrue(pr.match_path("moodle/local/revisioningest/classes/external.php", "moodle/local/revisioningest/**"))
        self.assertFalse(pr.match_path("worker/cli.py", "**/tests/**"))
        self.assertFalse(pr.match_path("worker/pipeline/loader.py", "**/test_*.py"))

    def test_manifest_schema_rejects_overlap_and_bad_patterns(self):
        bad = {
            "schema_version": 2,
            "sync_paths": ["worker/**"],
            "exclude_patterns": ["**/tests/**"],
            "main_only_paths": ["README.md", "worker/tests/test_a.py"],
            "forbidden_on_main": ["worker/tests/**"],
        }
        errors = pr.validate_manifest_schema(bad)
        self.assertTrue(any("schema_version" in e for e in errors))
        self.assertTrue(any("forbidden_on_main" in e for e in errors))

    def test_resolve_rejects_excluded_or_forbidden_matches(self):
        manifest = {
            "schema_version": 1,
            "sync_paths": ["worker/**"],
            "exclude_patterns": ["**/tests/**"],
            "main_only_paths": ["README.md"],
            "forbidden_on_main": ["worker/tests/**"],
        }
        _, errors = pr.resolve_sync_files(["worker/cli.py", "worker/tests/test_cli.py"], manifest)
        self.assertTrue(any("excluded path" in e for e in errors))

    def test_repository_manifest_passes_against_live_tree(self):
        manifest_file = pr.ROOT / pr.DEFAULT_MANIFEST_REL
        manifest = pr.load_manifest_text(manifest_file.read_text(encoding="utf-8"))
        tracked = pr.git_working_tracked_files(pr.ROOT)
        selected, errors = pr.resolve_sync_files(tracked, manifest)
        self.assertEqual(errors, [])
        self.assertIn("moodle/local/revisioningest/version.php", selected)
        self.assertIn("worker/pipeline/validator.py", selected)
        self.assertIn(".gitignore", selected)
        self.assertNotIn("worker/tests/test_cli.py", selected)
        self.assertNotIn("scripts/check.py", selected)
        self.assertNotIn("scripts/promote_release.py", selected)
        self.assertNotIn("compose.yaml", selected)
        self.assertEqual(pr.check_manifest_command(pr.ROOT, None, manifest_file), 0)


class PromotionAndAuditWorkflowTests(unittest.TestCase):
    def _create_synthetic_repo(self, base: Path) -> tuple[Path, str, str]:
        repo = base / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "user.email", "synthetic@example.invalid")
        git(repo, "config", "user.name", "Synthetic Test")

        (repo / "README.md").write_text("# Production main README\n", encoding="utf-8")
        (repo / "app").mkdir()
        (repo / "app/core.py").write_text("VERSION = 1\n", encoding="utf-8")
        (repo / "app/obsolete.py").write_text("OLD = True\n", encoding="utf-8")
        (repo / "app/tests").mkdir()
        (repo / "app/tests/test_core.py").write_text("assert True\n", encoding="utf-8")
        (repo / "legacy_demo.txt").write_text("demo\n", encoding="utf-8")
        main_sha = commit_all(repo, "initial baseline")

        git(repo, "checkout", "-q", "-b", "testing")
        (repo / "README.md").write_text("# Testing integration README\n", encoding="utf-8")
        (repo / "app/core.py").write_text("VERSION = 2\n", encoding="utf-8")
        (repo / "app/obsolete.py").unlink()
        (repo / "app/new_mod.py").write_text("NEW = True\n", encoding="utf-8")
        (repo / "release").mkdir()
        manifest = {
            "schema_version": 1,
            "sync_paths": ["app/core.py", "app/new_mod.py"],
            "exclude_patterns": ["**/tests/**"],
            "main_only_paths": ["README.md"],
            "forbidden_on_main": ["app/tests/**", "legacy_demo.txt", "release/**"],
        }
        (repo / "release/production-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        testing_sha = commit_all(repo, "update production modules and manifest on testing")
        return repo, main_sha, testing_sha

    def test_promote_syncs_production_prunes_tests_and_preserves_main_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo, main_sha, testing_sha = self._create_synthetic_repo(base)

            # Refuses to promote onto main directly.
            git(repo, "checkout", "-q", "main")
            with self.assertRaisesRegex(ValueError, "release/\\*"):
                pr.promote_release(
                    source_repo=repo,
                    from_sha=testing_sha,
                    target_dir=repo,
                    skip_ancestor_check=True,
                )

            # Promote onto release/v2 from main.
            git(repo, "checkout", "-q", "-b", "release/v2", main_sha)
            report = pr.promote_release(
                source_repo=repo,
                from_sha=testing_sha,
                target_dir=repo,
                skip_ancestor_check=True,
            )
            self.assertEqual(report["added"], ["app/new_mod.py"])
            self.assertEqual(report["modified"], ["app/core.py"])
            self.assertEqual(report["removed"], ["app/obsolete.py", "app/tests/test_core.py", "legacy_demo.txt"])
            self.assertEqual((repo / "README.md").read_text(encoding="utf-8"), "# Production main README\n")
            self.assertEqual((repo / "app/core.py").read_text(encoding="utf-8"), "VERSION = 2\n")
            self.assertFalse((repo / "app/obsolete.py").exists())
            self.assertFalse((repo / "app/tests/test_core.py").exists())

            cand_sha = commit_all(repo, "promote production changes from testing")
            summary, errors = vrc.audit_candidate_tree(repo, testing_sha, cand_sha)
            self.assertEqual(errors, [])
            self.assertEqual(summary["synced_count"], 2)
            self.assertEqual(summary["candidate_file_count"], 3)

            # Drift on a synced production file must be rejected.
            (repo / "app/core.py").write_text("VERSION = 999\n", encoding="utf-8")
            drifted_sha = commit_all(repo, "drift production file")
            _, drift_errors = vrc.audit_candidate_tree(repo, testing_sha, drifted_sha)
            self.assertTrue(any("Byte/mode drift" in e for e in drift_errors))

            # Reintroducing a forbidden test file must be rejected.
            (repo / "app/core.py").write_text("VERSION = 2\n", encoding="utf-8")
            (repo / "app/tests").mkdir(parents=True, exist_ok=True)
            (repo / "app/tests/test_core.py").write_text("assert True\n", encoding="utf-8")
            leaked_sha = commit_all(repo, "leak test file")
            _, leak_errors = vrc.audit_candidate_tree(repo, testing_sha, leaked_sha)
            self.assertTrue(any("Forbidden non-production path" in e for e in leak_errors))


if __name__ == "__main__":
    unittest.main()
