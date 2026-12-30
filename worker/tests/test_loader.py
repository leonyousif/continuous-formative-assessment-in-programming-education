"""Tests for safe YAML loading, duplicate-key rejection, and unsafe-construct guards."""

from __future__ import annotations

import datetime
import math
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

    def test_invalid_timestamp_scalars_raise_config_load_error_with_location(self) -> None:
        cases = {
            "nonexistent_date": ("revision: 2026-02-30\n", 1, 11, "2026-02-30"),
            "multiline_nonexistent_date": (
                "schema_version: 1\nrevision: 2026-02-30\n",
                2,
                11,
                "2026-02-30",
            ),
            "non_matching_tag": ("revision: !!timestamp nope\n", 1, 11, "nope"),
            "empty_tag": ("revision: !!timestamp\n", 1, 11, "''"),
            "invalid_hour": ("revision: 2026-01-01T25:00:00\n", 1, 11, "2026-01-01T25:00:00"),
            "invalid_tz": ("revision: 2026-01-01T12:00:00+25:00\n", 1, 11, "+25:00"),
        }
        for label, (text, exp_line, exp_col, detail) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))
                self.assertEqual(ctx.exception.source, f"{label}.yaml")
                issue = ctx.exception.issues[0]
                self.assertEqual(issue.line, exp_line)
                self.assertEqual(issue.column, exp_col)
                self.assertIn("timestamp", issue.message)
                self.assertIn(detail, issue.message)

    def test_invalid_int_scalars_raise_config_load_error_with_location(self) -> None:
        cases = {
            "non_numeric": ("revision: !!int nope\n", 1, 11, "nope"),
            "multiline_non_numeric": (
                "schema_version: 1\nrevision: !!int nope\n",
                2,
                11,
                "nope",
            ),
            "empty_quoted": ('revision: !!int ""\n', 1, 11, "empty integer literal"),
            "bare_tag": ("revision: !!int\n", 1, 11, "empty integer literal"),
            "sign_only": ('revision: !!int "-"\n', 1, 11, "empty integer literal"),
            "underscore_only": ('revision: !!int "_"\n', 1, 11, "empty integer literal"),
            "invalid_octal": ("revision: !!int 08\n", 1, 11, "08"),
            "invalid_hex": ("revision: !!int 0xzz\n", 1, 11, "0xzz"),
            "invalid_binary": ("revision: !!int 0b2\n", 1, 11, "0b2"),
            "invalid_sexagesimal": ("revision: !!int 1:nope\n", 1, 11, "1:nope"),
        }
        for label, (text, exp_line, exp_col, detail) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))
                self.assertEqual(ctx.exception.source, f"{label}.yaml")
                issue = ctx.exception.issues[0]
                self.assertEqual(issue.line, exp_line)
                self.assertEqual(issue.column, exp_col)
                self.assertIn("integer", issue.message)
                self.assertIn(detail, issue.message)

    def test_embedded_nul_and_nonprintable_chars_raise_config_load_error(self) -> None:
        cases = {
            "nul_line_1": ("revision: 1\x00\n", 1, 12, "#x0000"),
            "nul_line_2": ("schema_version: 1\nrevision: 1\x00\n", 2, 12, "#x0000"),
            "nul_crlf_line_2": ("schema_version: 1\r\nrevision: 1\x00\r\n", 2, 12, "#x0000"),
            "bell_control_char": ("revision: 1\x07\n", 1, 12, "#x0007"),
        }
        for label, (text, exp_line, exp_col, detail) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (YAML_SYNTAX_ERROR,))
                self.assertEqual(ctx.exception.source, f"{label}.yaml")
                issue = ctx.exception.issues[0]
                self.assertEqual(issue.line, exp_line)
                self.assertEqual(issue.column, exp_col)
                self.assertIn(detail, issue.message)
                self.assertNotIn("<unicode string>", issue.message)

        with tempfile.TemporaryDirectory() as tmpdir:
            nul_file = Path(tmpdir) / "nul.yaml"
            nul_file.write_bytes(b"schema_version: 1\nrevision: 1\x00\n")
            with self.assertRaises(ConfigLoadError) as file_ctx:
                load_yaml_file(nul_file)
        self.assertEqual(file_ctx.exception.codes, (YAML_SYNTAX_ERROR,))
        self.assertEqual(file_ctx.exception.source, str(nul_file))
        self.assertEqual(file_ctx.exception.issues[0].line, 2)
        self.assertEqual(file_ctx.exception.issues[0].column, 12)

    def test_related_invalid_scalar_constructions_raise_config_load_error(self) -> None:
        cases = {
            "bool_invalid": ("flag: !!bool nope\n", 1, 7, "boolean"),
            "bool_empty": ('flag: !!bool ""\n', 1, 7, "boolean"),
            "float_invalid": ("ratio: !!float nope\n", 1, 8, "float"),
            "float_empty": ('ratio: !!float ""\n', 1, 8, "float"),
            "float_sign_only": ('ratio: !!float "+"\n', 1, 8, "float"),
            "float_sexagesimal_overflow": (
                'ratio: !!float "' + ":".join(["1"] * 200) + '"\n',
                1,
                8,
                "float",
            ),
            "invalid_timestamp_key": ("2026-02-30: 1\n", 1, 1, "timestamp"),
            "invalid_int_key": ("!!int nope: 1\n", 1, 1, "integer"),
            "mapping_for_str_value_tag": ("revision: !!str { =: hello }\n", 1, 11, "YAML scalar"),
            "mapping_for_timestamp_value_tag": (
                "revision: !!timestamp { =: 2026-01-01 }\n",
                1,
                11,
                "YAML scalar",
            ),
            "recursive_value_tag_mapping": (
                "revision: !!str &a { =: *a }\n",
                1,
                11,
                "YAML scalar",
            ),
        }
        for label, (text, exp_line, exp_col, detail) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(ConfigLoadError) as ctx:
                    load_yaml_text(text, source=f"{label}.yaml")
                self.assertEqual(ctx.exception.codes, (INVALID_YAML_DOCUMENT,))
                issue = ctx.exception.issues[0]
                self.assertEqual(issue.line, exp_line)
                self.assertEqual(issue.column, exp_col)
                self.assertIn(detail, issue.message)

    def test_valid_typed_scalars_remain_supported(self) -> None:
        parsed = load_yaml_text(
            "int_dec: 42\n"
            "int_hex: 0x10\n"
            "int_bin: 0b101\n"
            "int_oct: 0755\n"
            "int_under: 1_000\n"
            "int_sex: 1:30\n"
            "float_std: 3.14\n"
            "float_inf: .inf\n"
            "float_nan: .nan\n"
            "bool_true: true\n"
            "bool_no: no\n"
            "ts_date: 2026-02-28\n"
            "ts_leap: 2024-02-29\n"
            "ts_utc: 2026-02-28T10:30:00Z\n"
            "null_val: null\n"
            "str_val: hello\n"
        )
        self.assertEqual(parsed["int_dec"], 42)
        self.assertEqual(parsed["int_hex"], 16)
        self.assertEqual(parsed["int_bin"], 5)
        self.assertEqual(parsed["int_oct"], 0o755)
        self.assertEqual(parsed["int_under"], 1000)
        self.assertEqual(parsed["int_sex"], 90)
        self.assertEqual(parsed["float_std"], 3.14)
        self.assertTrue(math.isinf(parsed["float_inf"]))
        self.assertTrue(math.isnan(parsed["float_nan"]))
        self.assertIs(parsed["bool_true"], True)
        self.assertIs(parsed["bool_no"], False)
        self.assertEqual(parsed["ts_date"], datetime.date(2026, 2, 28))
        self.assertEqual(parsed["ts_leap"], datetime.date(2024, 2, 29))
        self.assertEqual(
            parsed["ts_utc"],
            datetime.datetime(2026, 2, 28, 10, 30, tzinfo=datetime.timezone.utc),
        )
        self.assertIsNone(parsed["null_val"])
        self.assertEqual(parsed["str_val"], "hello")

    def test_loader_disposes_resources_when_initialisation_succeeds(self) -> None:
        dispose_calls: list[bool] = []
        real_builder = loader_module._build_strict_loader_class

        def tracked_builder(yaml_mod: object) -> type:
            base_cls = real_builder(yaml_mod)

            class _TrackedLoader(base_cls):  # type: ignore[valid-type, misc]
                def dispose(self) -> None:
                    dispose_calls.append(True)
                    super().dispose()

            return _TrackedLoader

        with mock.patch.object(loader_module, "_build_strict_loader_class", tracked_builder):
            load_yaml_text("schema_version: 1\n")
            self.assertEqual(len(dispose_calls), 1)

            with self.assertRaises(ConfigLoadError):
                load_yaml_text("revision: !!int nope\n")
            self.assertEqual(len(dispose_calls), 2)

            with self.assertRaises(ConfigLoadError):
                load_yaml_text("revision: 1\x00\n")
            self.assertEqual(len(dispose_calls), 2)

    def test_unrelated_programming_errors_are_not_swallowed(self) -> None:
        real_builder = loader_module._build_strict_loader_class

        for exc_cls in (RuntimeError, ValueError, KeyError):
            with self.subTest(exc_cls=exc_cls.__name__):

                def buggy_builder(yaml_mod: object, err_cls: type[Exception] = exc_cls) -> type:
                    base_cls = real_builder(yaml_mod)

                    class _BuggyLoader(base_cls):  # type: ignore[valid-type, misc]
                        def construct_mapping(
                            self,
                            node: object,
                            deep: bool = False,
                        ) -> dict[object, object]:
                            raise err_cls("unexpected internal bug")

                    return _BuggyLoader

                with mock.patch.object(loader_module, "_build_strict_loader_class", buggy_builder):
                    with self.assertRaises(exc_cls):
                        load_yaml_text("schema_version: 1\n")


if __name__ == "__main__":
    unittest.main()
