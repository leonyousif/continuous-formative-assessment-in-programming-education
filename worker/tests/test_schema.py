"""Tests for pipeline YAML schema, type, identifier, and field validation."""

from __future__ import annotations

import unittest

from worker.pipeline import (
    DUPLICATE_LIST_ENTRY,
    EMPTY_PIPELINE,
    INVALID_FIELD_TYPE,
    INVALID_FIELD_VALUE,
    INVALID_IDENTIFIER,
    MISSING_REQUIRED_FIELD,
    UNEXPECTED_FIELD,
    UNSUPPORTED_SCHEMA_VERSION,
    PipelineValidationError,
    load_adapter_registry,
    validate_pipeline_schema,
    validate_pipeline_text,
)


class PipelineSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_adapter_registry()

    def test_non_mapping_root_rejected(self) -> None:
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_schema(["bad"])  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.codes, (INVALID_FIELD_TYPE,))

    def test_missing_required_top_level_fields(self) -> None:
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text("schema_version: 1\n", self.registry)
        self.assertEqual(
            ctx.exception.codes,
            (
                MISSING_REQUIRED_FIELD,
                MISSING_REQUIRED_FIELD,
                MISSING_REQUIRED_FIELD,
                MISSING_REQUIRED_FIELD,
            ),
        )

    def test_unsupported_schema_version(self) -> None:
        for version in (0, 2, -1):
            with self.subTest(version=version):
                text = (
                    f"schema_version: {version}\n"
                    "pipeline_id: python\n"
                    "revision: 1\n"
                    "language: python\n"
                    "tasks:\n"
                    "  validate:\n"
                    "    adapter: python_validator\n"
                    "    depends_on: []\n"
                )
                with self.assertRaises(PipelineValidationError) as ctx:
                    validate_pipeline_text(text, self.registry)
                self.assertEqual(ctx.exception.codes, (UNSUPPORTED_SCHEMA_VERSION,))

    def test_unexpected_fields_reject_executable_commands_and_imports(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: python\n"
            "revision: 1\n"
            "language: python\n"
            "python_import: os.system\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: python_validator\n"
            "    depends_on: []\n"
            "    command: ruff check .\n"
            "    shell: true\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(
            ctx.exception.codes,
            (UNEXPECTED_FIELD, UNEXPECTED_FIELD, UNEXPECTED_FIELD),
        )

    def test_invalid_field_types_including_booleans_for_ints(self) -> None:
        text = (
            "schema_version: true\n"
            "pipeline_id: 42\n"
            "revision: true\n"
            "language: [python]\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: 99\n"
            "    depends_on: validate\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertTrue(all(code == INVALID_FIELD_TYPE for code in ctx.exception.codes))
        self.assertEqual(len(ctx.exception.issues), 6)

    def test_non_positive_revision_rejected(self) -> None:
        for rev in (0, -2):
            with self.subTest(revision=rev):
                text = (
                    "schema_version: 1\n"
                    "pipeline_id: python\n"
                    f"revision: {rev}\n"
                    "language: python\n"
                    "tasks:\n"
                    "  validate:\n"
                    "    adapter: python_validator\n"
                    "    depends_on: []\n"
                )
                with self.assertRaises(PipelineValidationError) as ctx:
                    validate_pipeline_text(text, self.registry)
                self.assertEqual(ctx.exception.codes, (INVALID_FIELD_VALUE,))

    def test_empty_pipeline_rejected(self) -> None:
        for tasks_block in ("tasks: {}\n", "tasks:\n"):
            with self.subTest(tasks_block=tasks_block):
                text = (
                    "schema_version: 1\n"
                    "pipeline_id: python\n"
                    "revision: 1\n"
                    "language: python\n"
                    f"{tasks_block}"
                )
                with self.assertRaises(PipelineValidationError) as ctx:
                    validate_pipeline_text(text, self.registry)
                self.assertEqual(ctx.exception.codes, (EMPTY_PIPELINE,))

    def test_missing_task_fields_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: python\n"
            "revision: 1\n"
            "language: python\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: python_validator\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (MISSING_REQUIRED_FIELD,))
        self.assertEqual(ctx.exception.issues[0].path, "tasks.validate.depends_on")

    def test_invalid_identifiers_and_duplicate_depends_on_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: Invalid.Path\n"
            "revision: 1\n"
            "language: Python!\n"
            "tasks:\n"
            "  123:\n"
            "    adapter: worker.adapters.ruff\n"
            "    depends_on: [validate, validate]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        codes = set(ctx.exception.codes)
        self.assertIn(INVALID_IDENTIFIER, codes)
        self.assertIn(INVALID_FIELD_TYPE, codes)
        self.assertIn(DUPLICATE_LIST_ENTRY, codes)

    def test_non_mapping_task_definition_and_non_string_dependency_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: python\n"
            "revision: 1\n"
            "language: python\n"
            "tasks:\n"
            "  validate: python_validator\n"
            "  lint:\n"
            "    adapter: ruff\n"
            "    depends_on: [123]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (INVALID_FIELD_TYPE, INVALID_FIELD_TYPE))


if __name__ == "__main__":
    unittest.main()
