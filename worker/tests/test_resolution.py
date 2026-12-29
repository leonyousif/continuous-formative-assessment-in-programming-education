"""Tests for deterministic DAG resolution, reordering invariance, and extensibility."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from worker.pipeline import (
    ContractRef,
    InputBinding,
    load_adapter_registry,
    load_and_validate_pipeline,
    validate_pipeline_data,
    validate_pipeline_text,
    validate_registry_data,
)

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


class GraphResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_adapter_registry()

    def test_processing_pipeline_layers_order_contracts_and_independence(self) -> None:
        validated = load_and_validate_pipeline(
            CONFIG_DIR / "pipelines" / "processing.yaml",
            self.registry,
        )
        self.assertEqual(validated.pipeline_id, "processing")
        self.assertEqual(validated.revision, 1)
        self.assertEqual(validated.language, "processing")
        self.assertEqual(validated.root_tasks, ("validate",))
        self.assertEqual(
            validated.execution_layers,
            (
                ("validate",),
                ("metrics", "zita"),
                ("derived_rules",),
            ),
        )
        self.assertEqual(
            validated.execution_order,
            ("validate", "metrics", "zita", "derived_rules"),
        )

        # Dependency and reverse-dependency inspection.
        self.assertEqual(validated.dependencies_of("validate"), ())
        self.assertEqual(validated.dependents_of("validate"), ("metrics", "zita"))
        self.assertEqual(validated.dependencies_of("derived_rules"), ("zita",))
        self.assertEqual(validated.ancestors_of("derived_rules"), frozenset({"validate", "zita"}))
        self.assertEqual(
            validated.descendants_of("validate"),
            frozenset({"metrics", "zita", "derived_rules"}),
        )
        self.assertEqual(validated.layer_of("validate"), 1)
        self.assertEqual(validated.layer_of("metrics"), 2)
        self.assertEqual(validated.layer_of("zita"), 2)
        self.assertEqual(validated.layer_of("derived_rules"), 3)

        # Independence queries: metrics is independent of both zita and derived_rules.
        self.assertEqual(validated.independent_tasks("validate"), ())
        self.assertEqual(validated.independent_tasks("zita"), ("metrics",))
        self.assertEqual(validated.independent_tasks("metrics"), ("derived_rules", "zita"))
        self.assertEqual(validated.independent_tasks("derived_rules"), ("metrics",))
        self.assertTrue(validated.are_independent("metrics", "zita"))
        self.assertTrue(validated.are_independent("metrics", "derived_rules"))
        self.assertFalse(validated.are_independent("zita", "derived_rules"))
        self.assertFalse(validated.are_independent("zita", "zita"))

        # Contract provenance bindings.
        validate_task = validated.task("validate")
        self.assertIsNone(validate_task.producer_for("submission.files.v1"))
        self.assertEqual(
            validate_task.input_bindings,
            (InputBinding(ContractRef("submission.files", 1), None),),
        )
        self.assertTrue(validate_task.input_bindings[0].is_worker_supplied)
        self.assertEqual(validate_task.produces, (ContractRef("processing.source", 1),))

        derived_task = validated.task("derived_rules")
        self.assertEqual(derived_task.producer_for("zita.analysis.v1"), "zita")
        self.assertEqual(derived_task.requires, (ContractRef("zita.analysis", 1),))
        self.assertEqual(derived_task.produces, (ContractRef("majordomo.rules", 1),))

        with self.assertRaises(KeyError):
            derived_task.producer_for("processing.source.v1")
        with self.assertRaises(KeyError):
            validated.task("missing")
        with self.assertRaises(TypeError):
            validated.tasks["injected"] = validate_task  # type: ignore[index]

        summary = validated.to_summary_dict()
        self.assertEqual(summary["execution_layers"], [["validate"], ["metrics", "zita"], ["derived_rules"]])

    def test_python_pipeline_layers_and_order(self) -> None:
        validated = load_and_validate_pipeline(
            CONFIG_DIR / "pipelines" / "python.yaml",
            self.registry,
        )
        self.assertEqual(validated.pipeline_id, "python")
        self.assertEqual(validated.language, "python")
        self.assertEqual(
            validated.execution_layers,
            (
                ("validate",),
                ("lint", "metrics"),
            ),
        )
        self.assertEqual(validated.execution_order, ("validate", "lint", "metrics"))
        self.assertEqual(validated.independent_tasks("lint"), ("metrics",))
        self.assertEqual(validated.independent_tasks("metrics"), ("lint",))

    def test_reordering_yaml_task_declarations_preserves_semantics(self) -> None:
        original = load_and_validate_pipeline(
            CONFIG_DIR / "pipelines" / "processing.yaml",
            self.registry,
        )
        reordered_yaml = (
            "schema_version: 1\n"
            "pipeline_id: processing\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  derived_rules:\n"
            "    depends_on: [zita]\n"
            "    adapter: majordomo_rules\n"
            "  metrics:\n"
            "    depends_on: [validate]\n"
            "    adapter: processing_metrics\n"
            "  zita:\n"
            "    depends_on: [validate]\n"
            "    adapter: zita\n"
            "  validate:\n"
            "    depends_on: []\n"
            "    adapter: processing_validator\n"
        )
        reordered = validate_pipeline_text(reordered_yaml, self.registry)

        self.assertEqual(reordered.execution_layers, original.execution_layers)
        self.assertEqual(reordered.execution_order, original.execution_order)
        self.assertEqual(reordered.fingerprint, original.fingerprint)
        self.assertEqual(dict(reordered.tasks), dict(original.tasks))
        for task_name in original.execution_order:
            self.assertEqual(
                reordered.independent_tasks(task_name),
                original.independent_tasks(task_name),
            )

    def test_synthetic_language_and_diamond_dag_without_engine_changes(self) -> None:
        # Demonstrates configuration-driven extensibility for an entirely new language
        # and multi-input diamond DAG with zero changes to the validation engine.
        registry_yaml = (
            "schema_version: 1\n"
            "adapters:\n"
            "  mapped_java_prepare:\n"
            "    languages: [java_mapped]\n"
            "    requires: [submission.files.v1]\n"
            "    produces: [java_mapped.source.v1]\n"
            "  checkstyle_runner:\n"
            "    languages: [java_mapped, java]\n"
            "    requires: [java_mapped.source.v1]\n"
            "    produces: [checkstyle.findings.v1]\n"
            "  complexity_calc:\n"
            "    languages: [java_mapped]\n"
            "    requires: [java_mapped.source.v1]\n"
            "    produces: [java.complexity.v2]\n"
            "  summary_merger:\n"
            "    languages: [java_mapped]\n"
            "    requires: [checkstyle.findings.v1, java.complexity.v2]\n"
            "    produces: [assessment.summary.v1]\n"
        )
        pipeline_yaml = (
            "schema_version: 1\n"
            "pipeline_id: java_mapped_formative\n"
            "revision: 3\n"
            "language: java_mapped\n"
            "tasks:\n"
            "  merge_summary:\n"
            "    adapter: summary_merger\n"
            "    depends_on: [complexity, checkstyle]\n"
            "  complexity:\n"
            "    adapter: complexity_calc\n"
            "    depends_on: [prepare]\n"
            "  checkstyle:\n"
            "    adapter: checkstyle_runner\n"
            "    depends_on: [prepare]\n"
            "  prepare:\n"
            "    adapter: mapped_java_prepare\n"
            "    depends_on: []\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            reg_path = Path(tmpdir) / "custom_registry.yaml"
            pipe_path = Path(tmpdir) / "java_mapped.yaml"
            reg_path.write_text(registry_yaml, encoding="utf-8")
            pipe_path.write_text(pipeline_yaml, encoding="utf-8")

            validated = load_and_validate_pipeline(pipe_path, registry=reg_path)

        self.assertEqual(validated.language, "java_mapped")
        self.assertEqual(validated.revision, 3)
        self.assertEqual(
            validated.execution_layers,
            (
                ("prepare",),
                ("checkstyle", "complexity"),
                ("merge_summary",),
            ),
        )
        self.assertEqual(
            validated.execution_order,
            ("prepare", "checkstyle", "complexity", "merge_summary"),
        )
        self.assertEqual(validated.independent_tasks("checkstyle"), ("complexity",))
        merge = validated.task("merge_summary")
        self.assertEqual(merge.depends_on, ("checkstyle", "complexity"))
        self.assertEqual(merge.producer_for("checkstyle.findings.v1"), "checkstyle")
        self.assertEqual(merge.producer_for("java.complexity.v2"), "complexity")

    def test_multiple_root_tasks_and_ordering_only_dependency(self) -> None:
        pipeline_yaml = (
            "schema_version: 1\n"
            "pipeline_id: processing_multi_root\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate_b:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  validate_a:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  metrics:\n"
            "    adapter: processing_metrics\n"
            "    depends_on: [validate_a]\n"
            "  zita:\n"
            "    adapter: zita\n"
            "    depends_on: [validate_a]\n"
            "  derived_rules:\n"
            "    adapter: majordomo_rules\n"
            "    depends_on: [zita, metrics]\n"
        )
        validated = validate_pipeline_text(pipeline_yaml, self.registry)
        self.assertEqual(validated.root_tasks, ("validate_a", "validate_b"))
        self.assertEqual(
            validated.execution_layers,
            (
                ("validate_a", "validate_b"),
                ("metrics", "zita"),
                ("derived_rules",),
            ),
        )
        self.assertEqual(validated.task("derived_rules").producer_for("zita.analysis.v1"), "zita")

    def test_core_validation_api_works_independently_of_cli_and_yaml(self) -> None:
        registry = validate_registry_data(
            {
                "schema_version": 1,
                "adapters": {
                    "validate_src": {
                        "languages": ["c"],
                        "requires": ["submission.files.v1"],
                        "produces": ["c.source.v1"],
                    },
                    "static_check": {
                        "languages": ["c"],
                        "requires": ["c.source.v1"],
                        "produces": ["c.findings.v1"],
                    },
                },
            }
        )
        validated = validate_pipeline_data(
            {
                "schema_version": 1,
                "pipeline_id": "c_intro",
                "revision": 1,
                "language": "c",
                "tasks": {
                    "check": {"adapter": "static_check", "depends_on": ["prepare"]},
                    "prepare": {"adapter": "validate_src", "depends_on": []},
                },
            },
            registry,
        )
        self.assertEqual(validated.execution_layers, (("prepare",), ("check",)))
        self.assertEqual(validated.task("check").producer_for("c.source.v1"), "prepare")


if __name__ == "__main__":
    unittest.main()
