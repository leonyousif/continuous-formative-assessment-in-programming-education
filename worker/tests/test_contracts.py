"""Tests for contract reference parsing and adapter registry validation."""

from __future__ import annotations

import unittest

from worker.pipeline import (
    DUPLICATE_LIST_ENTRY,
    EMPTY_REGISTRY,
    INVALID_CONTRACT_FORMAT,
    INVALID_FIELD_TYPE,
    INVALID_FIELD_VALUE,
    INVALID_IDENTIFIER,
    MISSING_REQUIRED_FIELD,
    UNEXPECTED_FIELD,
    UNSUPPORTED_SCHEMA_VERSION,
    ContractRef,
    RegistryValidationError,
    load_adapter_registry,
    load_adapter_registry_text,
    validate_registry_data,
)


class ContractAndRegistryTests(unittest.TestCase):
    def test_bundled_adapter_registry_loads_all_seven_adapters(self) -> None:
        registry = load_adapter_registry()
        self.assertEqual(registry.schema_version, 1)
        self.assertEqual(len(registry), 7)
        self.assertEqual(
            registry.adapter_names(),
            (
                "majordomo_rules",
                "processing_metrics",
                "processing_validator",
                "python_ast",
                "python_validator",
                "ruff",
                "zita",
            ),
        )
        zita = registry.get("zita")
        assert zita is not None
        self.assertEqual(zita.languages, frozenset({"processing"}))
        self.assertEqual(zita.requires, (ContractRef("processing.source", 1),))
        self.assertEqual(zita.produces, (ContractRef("zita.analysis", 1),))

        # Registry mapping is immutable.
        with self.assertRaises(TypeError):
            registry.adapters["injected"] = zita  # type: ignore[index]

    def test_contract_ref_parsing_valid_and_invalid(self) -> None:
        ref = ContractRef.parse("python.ast_metrics.v12")
        self.assertEqual(ref.name, "python.ast_metrics")
        self.assertEqual(ref.version, 12)
        self.assertEqual(str(ref), "python.ast_metrics.v12")

        single_segment = ContractRef.parse("custom.v1")
        self.assertEqual(single_segment, ContractRef("custom", 1))

        invalid_values = [
            "",
            "zita.analysis",
            "zita.analysis.v0",
            "zita.analysis.v01",
            "zita.analysis.v-1",
            "Zita.analysis.v1",
            "zita..analysis.v1",
            "zita.analysis.v1 ",
            "os:system.v1",
        ]
        for raw in invalid_values:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    ContractRef.parse(raw)

        with self.assertRaises(ValueError):
            ContractRef("zita.analysis", True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ContractRef("zita.analysis", 0)

    def test_registry_non_mapping_root_rejected(self) -> None:
        with self.assertRaises(RegistryValidationError) as ctx:
            validate_registry_data(["not", "a", "mapping"])  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.codes, (INVALID_FIELD_TYPE,))

    def test_registry_missing_required_and_unexpected_top_level_fields(self) -> None:
        with self.assertRaises(RegistryValidationError) as ctx:
            load_adapter_registry_text("command: echo hi\n")
        self.assertIn(MISSING_REQUIRED_FIELD, ctx.exception.codes)
        self.assertIn(UNEXPECTED_FIELD, ctx.exception.codes)

    def test_registry_unsupported_and_invalid_schema_version(self) -> None:
        with self.assertRaises(RegistryValidationError) as ctx:
            load_adapter_registry_text(
                "schema_version: 2\n"
                "adapters:\n"
                "  a:\n"
                "    languages: [python]\n"
                "    requires: [submission.files.v1]\n"
                "    produces: [a.out.v1]\n"
            )
        self.assertEqual(ctx.exception.codes, (UNSUPPORTED_SCHEMA_VERSION,))

        for bad_version in ("true", "'1'", "1.5", "null"):
            with self.subTest(version=bad_version):
                with self.assertRaises(RegistryValidationError) as ctx:
                    load_adapter_registry_text(
                        f"schema_version: {bad_version}\n"
                        "adapters:\n"
                        "  a:\n"
                        "    languages: [python]\n"
                        "    requires: [submission.files.v1]\n"
                        "    produces: [a.out.v1]\n"
                    )
                self.assertEqual(ctx.exception.codes, (INVALID_FIELD_TYPE,))

    def test_registry_empty_adapters_rejected(self) -> None:
        for text in ("schema_version: 1\nadapters: {}\n", "schema_version: 1\nadapters:\n"):
            with self.subTest(text=text):
                with self.assertRaises(RegistryValidationError) as ctx:
                    load_adapter_registry_text(text)
                self.assertEqual(ctx.exception.codes, (EMPTY_REGISTRY,))

    def test_registry_adapter_field_validation_and_security_rejections(self) -> None:
        text = (
            "schema_version: 1\n"
            "adapters:\n"
            "  worker.adapters.evil:\n"
            "    languages: [python, python]\n"
            "    requires: [not_versioned]\n"
            "    produces: []\n"
            "    command: rm -rf /\n"
        )
        with self.assertRaises(RegistryValidationError) as ctx:
            load_adapter_registry_text(text)
        codes = set(ctx.exception.codes)
        self.assertIn(INVALID_IDENTIFIER, codes)
        self.assertIn(DUPLICATE_LIST_ENTRY, codes)
        self.assertIn(INVALID_CONTRACT_FORMAT, codes)
        self.assertIn(INVALID_FIELD_VALUE, codes)
        self.assertIn(UNEXPECTED_FIELD, codes)

    def test_registry_allows_empty_requires_list_and_rejects_missing_fields(self) -> None:
        registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  standalone:\n"
            "    languages: [python]\n"
            "    requires: []\n"
            "    produces: [standalone.report.v1]\n"
        )
        self.assertEqual(registry.adapters["standalone"].requires, ())

        with self.assertRaises(RegistryValidationError) as ctx:
            load_adapter_registry_text(
                "schema_version: 1\n"
                "adapters:\n"
                "  incomplete:\n"
                "    languages: [python]\n"
            )
        self.assertEqual(ctx.exception.codes, (MISSING_REQUIRED_FIELD, MISSING_REQUIRED_FIELD))

    def test_registry_rejects_non_string_keys_and_bad_list_types(self) -> None:
        text = (
            "schema_version: 1\n"
            "adapters:\n"
            "  123:\n"
            "    languages: python\n"
            "    requires: [42]\n"
            "    produces: [a.out.v1, a.out.v1]\n"
        )
        with self.assertRaises(RegistryValidationError) as ctx:
            load_adapter_registry_text(text)
        codes = set(ctx.exception.codes)
        self.assertIn(INVALID_FIELD_TYPE, codes)
        self.assertIn(DUPLICATE_LIST_ENTRY, codes)


if __name__ == "__main__":
    unittest.main()
