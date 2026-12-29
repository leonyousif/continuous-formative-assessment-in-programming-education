"""Tests for safe YAML loading, duplicate-key rejection, and unsafe-construct guards."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from worker.pipeline import (
    CONFIG_READ_ERROR,
    DEPENDENCY_MISSING,
    DUPLICATE_YAML_KEY,
    INVALID_YAML_DOCUMENT,
    UNSAFE_YAML_CONSTRUCT,
    YAML_SYNTAX_ERROR,
    ConfigLoadError,
    load_yaml_file,
    load_yaml_text,
)
from worker.pipeline import loader as loader_module

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


class LoaderTests(unittest.TestCase):
    def test_loads_bundled_yaml_files(self) -> None:
        registry = load_yaml_file(CONFIG_DIR / "adapter_contracts.yaml")
        processing = load_yaml_file(CONFIG_DIR / "pipelines" / "processing.yaml")
        python_cfg = load_yaml_file(CONFIG_DIR / "pipelines" / "python.yaml")

        self.assertEqual(registry["schema_version"], 1)
        self.assertIn("zita", registry["adapters"])
        self.assertEqual(processing["pipeline_id"], "processing")
        self.assertEqual(python_cfg["pipeline_id"], "python")

    def test_missing_file_raises_config_read_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "does_not_exist.yaml"
            with self.assertRaises(ConfigLoadError) as ctx:
                load_yaml_file(missing)
        self.assertEqual(ctx.exception.codes, (CONFIG_READ_ERROR,))
        self.assertIn("Could not read", str(ctx.exception))

    def test_invalid_utf8_file_raises_config_read_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = Path(tmpdir) / "binary.yaml"
            bad_file.write_bytes(b"\xff\xfe\x00\x01")
            with self.assertRaises(ConfigLoadError) as ctx:
                load_yaml_file(bad_file)
        self.assertEqual(ctx.exception.codes, (CONFIG_READ_ERROR,))
        self.assertIn("UTF-8", str(ctx.exception))

    def test_malformed_yaml_syntax_reports_line_and_column(self) -> None:
        bad_yaml = "schema_version: 1\ntasks:\n  validate: [unclosed\n"
        with self.assertRaises(ConfigLoadError) as ctx:
            load_yaml_text(bad_yaml, source="bad.yaml")
        self.assertEqual(ctx.exception.codes, (YAML_SYNTAX_ERROR,))
        self.assertIsNotNone(ctx.exception.issues[0].line)

    def test_empty_and_non_mapping_documents_rejected(self) -> None:
        for text in ("", "   \n# comment only\n", "- one\n- two\n", "just_a_scalar\n"):
            with self.subTest(text=text):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text)
                self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))

    def test_multi_document_stream_rejected(self) -> None:
        multi_doc = "---\nschema_version: 1\n---\nschema_version: 1\n"
        with self.assertRaises(ConfigLoadError) as ctx:
            load_yaml_text(multi_doc)
        self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))

    def test_duplicate_keys_detected_at_top_level_and_nested(self) -> None:
        cases = {
            "top_level": (
                "schema_version: 1\n"
                "pipeline_id: processing\n"
                "pipeline_id: python\n"
            ),
            "nested_task_name": (
                "schema_version: 1\n"
                "tasks:\n"
                "  validate:\n"
                "    adapter: processing_validator\n"
                "    depends_on: []\n"
                "  validate:\n"
                "    adapter: processing_validator\n"
                "    depends_on: []\n"
            ),
            "nested_task_field": (
                "schema_version: 1\n"
                "tasks:\n"
                "  validate:\n"
                "    adapter: processing_validator\n"
                "    adapter: zita\n"
                "    depends_on: []\n"
            ),
            "nested_registry_adapter": (
                "schema_version: 1\n"
                "adapters:\n"
                "  zita:\n"
                "    languages: [processing]\n"
                "    requires: [processing.source.v1]\n"
                "    produces: [zita.analysis.v1]\n"
                "  zita:\n"
                "    languages: [processing]\n"
                "    requires: [processing.source.v1]\n"
                "    produces: [zita.analysis.v1]\n"
            ),
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (DUPLICATE_YAML_KEY,))
                self.assertIsNotNone(ctx.exception.issues[0].line)
                self.assertIn("first defined on line", ctx.exception.issues[0].message)

    def test_multiple_duplicate_keys_all_reported(self) -> None:
        text = (
            "schema_version: 1\n"
            "schema_version: 1\n"
            "tasks:\n"
            "  a:\n"
            "    adapter: x\n"
            "    adapter: y\n"
        )
        with self.assertRaises(ConfigLoadError) as ctx:
            load_yaml_text(text)
        self.assertEqual(ctx.exception.codes, (DUPLICATE_YAML_KEY, DUPLICATE_YAML_KEY))

    def test_colliding_non_string_scalar_keys_are_rejected(self) -> None:
        # In Python, True == 1 and hash(True) == hash(1); reject rather than silently overwrite.
        with self.assertRaises(ConfigLoadError) as ctx:
            load_yaml_text("1: one\ntrue: yes_bool\n")
        self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))

        with self.assertRaises(ConfigLoadError) as ctx_dup:
            load_yaml_text("1: first\n1: second\n")
        self.assertEqual(ctx_dup.exception.codes, (DUPLICATE_YAML_KEY,))

    def test_unsafe_yaml_tags_and_constructs_rejected(self) -> None:
        unsafe_inputs = {
            "python_apply": "evil: !!python/object/apply:os.system ['echo pwn']\n",
            "python_name": "evil: !!python/name:builtins.eval\n",
            "python_module": "evil: !!python/module:os\n",
            "custom_tag": "evil: !exec 'ls -la'\n",
            "merge_key": "base: &base\n  a: 1\nchild:\n  <<: *base\n",
            "complex_key": "? [a, b]\n: value\n",
            "recursive_map_alias": "loop: &loop\n  self: *loop\n",
            "recursive_seq_alias": "loop: &loop [*loop]\n",
            "yaml_set_tag": "items: !!set\n  ? a\n  ? b\n",
        }
        for label, text in unsafe_inputs.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (UNSAFE_YAML_CONSTRUCT,))

    def test_missing_pyyaml_produces_actionable_error(self) -> None:
        with mock.patch.object(loader_module, "yaml", None):
            with self.assertRaises(ConfigLoadError) as ctx:
                load_yaml_text("schema_version: 1\n")
        self.assertEqual(ctx.exception.codes, (DEPENDENCY_MISSING,))
        self.assertIn("worker/requirements.txt", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
