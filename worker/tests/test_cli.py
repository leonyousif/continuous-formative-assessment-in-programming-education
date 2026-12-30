"""Tests for the worker pipeline validation CLI."""

from __future__ import annotations

import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from worker.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "worker" / "config"


class CliTests(unittest.TestCase):
    def _run_cli(self, *args: str, module: str = "worker") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", module, *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_validates_processing_pipeline_with_exit_zero(self) -> None:
        result = self._run_cli("validate", str(CONFIG_DIR / "pipelines" / "processing.yaml"))
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("Pipeline valid: processing (revision 1)", result.stdout)
        self.assertIn("Layer 1: validate", result.stdout)
        self.assertIn("Layer 2: metrics, zita", result.stdout)
        self.assertIn("Layer 3: derived_rules", result.stdout)

    def test_cli_module_entry_point_validates_python_pipeline(self) -> None:
        result = self._run_cli(
            "validate",
            str(CONFIG_DIR / "pipelines" / "python.yaml"),
            "--registry",
            str(CONFIG_DIR / "adapter_contracts.yaml"),
            module="worker.cli",
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("Pipeline valid: python (revision 1)", result.stdout)
        self.assertIn("Layer 1: validate", result.stdout)
        self.assertIn("Layer 2: lint, metrics", result.stdout)

    def test_cli_rejects_invalid_pipeline_with_nonzero_exit_and_actionable_stderr(self) -> None:
        bad_pipeline = (
            "schema_version: 1\n"
            "pipeline_id: processing_bad\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  metrics:\n"
            "    adapter: processing_metrics\n"
            "    depends_on: [validate]\n"
            "  derived_rules:\n"
            "    adapter: majordomo_rules\n"
            "    depends_on: [metrics]\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "bad_processing.yaml"
            bad_path.write_text(bad_pipeline, encoding="utf-8")

            result = self._run_cli("validate", str(bad_path))

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Pipeline validation failed", result.stderr)
        self.assertIn("INCOMPATIBLE_CONTRACT_TYPE", result.stderr)
        self.assertIn("zita.analysis.v1", result.stderr)
        self.assertIn("processing.metrics.v1", result.stderr)

    def test_cli_in_process_handles_duplicate_keys_and_custom_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            dup_path = Path(tmpdir) / "dup.yaml"
            dup_path.write_text(
                "schema_version: 1\nschema_version: 1\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            stderr = io.StringIO()
            code = cli_main(["validate", str(dup_path)], stdout=stdout, stderr=stderr)
            self.assertEqual(code, 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("DUPLICATE_YAML_KEY", stderr.getvalue())

            custom_reg = Path(tmpdir) / "reg.yaml"
            custom_reg.write_text(
                "schema_version: 1\n"
                "adapters:\n"
                "  only_step:\n"
                "    languages: [rust]\n"
                "    requires: [submission.files.v1]\n"
                "    produces: [rust.report.v1]\n",
                encoding="utf-8",
            )
            custom_pipe = Path(tmpdir) / "rust.yaml"
            custom_pipe.write_text(
                "schema_version: 1\n"
                "pipeline_id: rust_basic\n"
                "revision: 1\n"
                "language: rust\n"
                "tasks:\n"
                "  check:\n"
                "    adapter: only_step\n"
                "    depends_on: []\n",
                encoding="utf-8",
            )
            stdout_ok = io.StringIO()
            stderr_ok = io.StringIO()
            code_ok = cli_main(
                ["validate", str(custom_pipe), "--registry", str(custom_reg)],
                stdout=stdout_ok,
                stderr=stderr_ok,
            )
            self.assertEqual(code_ok, 0)
            self.assertEqual(stderr_ok.getvalue(), "")
            self.assertIn("Pipeline valid: rust_basic (revision 1)", stdout_ok.getvalue())
            self.assertIn("Layer 1: check", stdout_ok.getvalue())

    def test_cli_reports_missing_file_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "missing.yaml"
            stdout = io.StringIO()
            stderr = io.StringIO()
            code = cli_main(["validate", str(missing)], stdout=stdout, stderr=stderr)
        self.assertEqual(code, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("CONFIG_READ_ERROR", stderr.getvalue())

    def test_cli_reports_malformed_yaml_scalars_and_nul_without_traceback(self) -> None:
        cases = {
            "invalid_timestamp": (
                "schema_version: 1\nrevision: 2026-02-30\n",
                "INVALID_YAML_DOCUMENT",
                "line 2, col 11",
                "2026-02-30",
            ),
            "invalid_int_tag": (
                "schema_version: 1\nrevision: !!int nope\n",
                "INVALID_YAML_DOCUMENT",
                "line 2, col 11",
                "nope",
            ),
            "embedded_nul": (
                "schema_version: 1\nrevision: 1\x00\n",
                "YAML_SYNTAX_ERROR",
                "line 2, col 12",
                "#x0000",
            ),
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            for label, (content, expected_code, expected_loc, expected_detail) in cases.items():
                with self.subTest(case=label):
                    bad_path = Path(tmpdir) / f"{label}.yaml"
                    bad_path.write_text(content, encoding="utf-8")

                    result = self._run_cli("validate", str(bad_path))

                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertIn("Configuration load failed", result.stderr)
                    self.assertIn(str(bad_path), result.stderr)
                    self.assertIn(expected_code, result.stderr)
                    self.assertIn(expected_loc, result.stderr)
                    self.assertIn(expected_detail, result.stderr)


if __name__ == "__main__":
    unittest.main()
