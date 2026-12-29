"""Tests for dependency graph validation, cycles, and data contract compatibility."""

from __future__ import annotations

import unittest

from worker.pipeline import (
    AMBIGUOUS_INPUT_PRODUCER,
    CIRCULAR_DEPENDENCY,
    INCOMPATIBLE_CONTRACT_TYPE,
    INCOMPATIBLE_CONTRACT_VERSION,
    MISSING_DEPENDENCY,
    MISSING_INPUT_CONTRACT,
    SELF_DEPENDENCY,
    UNKNOWN_ADAPTER,
    UNSUPPORTED_ADAPTER_LANGUAGE,
    PipelineValidationError,
    load_adapter_registry,
    load_adapter_registry_text,
    validate_pipeline_text,
)


class GraphAndContractValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_adapter_registry()

    def test_unknown_adapter_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: nonexistent_adapter\n"
            "    depends_on: []\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (UNKNOWN_ADAPTER,))
        self.assertIn("nonexistent_adapter", ctx.exception.issues[0].message)

    def test_unsupported_adapter_language_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  lint:\n"
            "    adapter: ruff\n"
            "    depends_on: [validate]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertIn(UNSUPPORTED_ADAPTER_LANGUAGE, ctx.exception.codes)
        lang_issue = next(
            i for i in ctx.exception.issues if i.code == UNSUPPORTED_ADAPTER_LANGUAGE
        )
        self.assertIn("ruff", lang_issue.message)
        self.assertIn("processing", lang_issue.message)
        self.assertIn("python", lang_issue.message)

    def test_missing_task_dependency_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  zita:\n"
            "    adapter: zita\n"
            "    depends_on: [validate]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (MISSING_DEPENDENCY,))
        self.assertIn("validate", ctx.exception.issues[0].message)

    def test_self_referencing_task_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: [validate]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (SELF_DEPENDENCY,))
        self.assertIn("validate", ctx.exception.issues[0].message)

    def test_circular_dependencies_rejected_deterministically(self) -> None:
        # Synthetic registry whose contracts would otherwise satisfy each other,
        # proving acyclicity is enforced even when contract types match.
        cyclic_registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  step_a:\n"
            "    languages: [demo]\n"
            "    requires: [demo.c.v1]\n"
            "    produces: [demo.a.v1]\n"
            "  step_b:\n"
            "    languages: [demo]\n"
            "    requires: [demo.a.v1]\n"
            "    produces: [demo.b.v1]\n"
            "  step_c:\n"
            "    languages: [demo]\n"
            "    requires: [demo.b.v1]\n"
            "    produces: [demo.c.v1]\n"
        )
        order_1 = (
            "schema_version: 1\n"
            "pipeline_id: cycle_demo\n"
            "revision: 1\n"
            "language: demo\n"
            "tasks:\n"
            "  alpha:\n"
            "    adapter: step_a\n"
            "    depends_on: [gamma]\n"
            "  beta:\n"
            "    adapter: step_b\n"
            "    depends_on: [alpha]\n"
            "  gamma:\n"
            "    adapter: step_c\n"
            "    depends_on: [beta]\n"
        )
        order_2 = (
            "schema_version: 1\n"
            "pipeline_id: cycle_demo\n"
            "revision: 1\n"
            "language: demo\n"
            "tasks:\n"
            "  gamma:\n"
            "    adapter: step_c\n"
            "    depends_on: [beta]\n"
            "  alpha:\n"
            "    adapter: step_a\n"
            "    depends_on: [gamma]\n"
            "  beta:\n"
            "    adapter: step_b\n"
            "    depends_on: [alpha]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx_1:
            validate_pipeline_text(order_1, cyclic_registry)
        with self.assertRaises(PipelineValidationError) as ctx_2:
            validate_pipeline_text(order_2, cyclic_registry)

        self.assertEqual(ctx_1.exception.codes, (CIRCULAR_DEPENDENCY,))
        self.assertEqual(ctx_1.exception.issues, ctx_2.exception.issues)
        self.assertIn("alpha -> ", ctx_1.exception.issues[0].message)

    def test_two_node_cycle_rejected(self) -> None:
        two_node_registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  a_tool:\n"
            "    languages: [demo]\n"
            "    requires: [demo.b.v1]\n"
            "    produces: [demo.a.v1]\n"
            "  b_tool:\n"
            "    languages: [demo]\n"
            "    requires: [demo.a.v1]\n"
            "    produces: [demo.b.v1]\n"
        )
        text = (
            "schema_version: 1\n"
            "pipeline_id: two_cycle\n"
            "revision: 1\n"
            "language: demo\n"
            "tasks:\n"
            "  second:\n"
            "    adapter: b_tool\n"
            "    depends_on: [first]\n"
            "  first:\n"
            "    adapter: a_tool\n"
            "    depends_on: [second]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, two_node_registry)
        self.assertEqual(ctx.exception.codes, (CIRCULAR_DEPENDENCY,))
        self.assertIn("first -> second -> first", ctx.exception.issues[0].message)

    def test_multi_input_task_missing_one_required_contract_rejected(self) -> None:
        multi_registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  prep:\n"
            "    languages: [demo]\n"
            "    requires: [submission.files.v1]\n"
            "    produces: [demo.source.v1]\n"
            "  merge:\n"
            "    languages: [demo]\n"
            "    requires: [demo.source.v1, demo.metrics.v1]\n"
            "    produces: [demo.summary.v1]\n"
        )
        text = (
            "schema_version: 1\n"
            "pipeline_id: partial_inputs\n"
            "revision: 1\n"
            "language: demo\n"
            "tasks:\n"
            "  prep:\n"
            "    adapter: prep\n"
            "    depends_on: []\n"
            "  merge:\n"
            "    adapter: merge\n"
            "    depends_on: [prep]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, multi_registry)
        self.assertEqual(ctx.exception.codes, (INCOMPATIBLE_CONTRACT_TYPE,))
        self.assertIn("demo.metrics.v1", ctx.exception.issues[0].message)
        self.assertIn("prep -> [demo.source.v1]", ctx.exception.issues[0].message)

    def test_acyclic_pipeline_with_incompatible_data_contracts_is_rejected(self) -> None:
        # Architecture regression case: derived_rules connects to metrics instead of zita.
        # Graph is a valid DAG (validate -> metrics -> derived_rules),
        # but majordomo_rules requires zita.analysis.v1 while metrics produces processing.metrics.v1.
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing_bad_wiring\n"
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
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (INCOMPATIBLE_CONTRACT_TYPE,))
        issue = ctx.exception.issues[0]
        self.assertEqual(issue.path, "tasks.derived_rules.depends_on")
        self.assertIn("derived_rules", issue.message)
        self.assertIn("zita.analysis.v1", issue.message)
        self.assertIn("processing.metrics.v1", issue.message)

    def test_incompatible_contract_version_rejected_for_dependency_and_worker(self) -> None:
        versioned_registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  processing_validator:\n"
            "    languages: [processing]\n"
            "    requires: [submission.files.v1]\n"
            "    produces: [processing.source.v1]\n"
            "  zita:\n"
            "    languages: [processing]\n"
            "    requires: [processing.source.v1]\n"
            "    produces: [zita.analysis.v1]\n"
            "  majordomo_rules_v2:\n"
            "    languages: [processing]\n"
            "    requires: [zita.analysis.v2]\n"
            "    produces: [majordomo.rules.v2]\n"
            "  validator_v2:\n"
            "    languages: [processing]\n"
            "    requires: [submission.files.v2]\n"
            "    produces: [processing.source.v2]\n"
        )
        dep_mismatch = (
            "schema_version: 1\n"
            "pipeline_id: processing_v2\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  zita:\n"
            "    adapter: zita\n"
            "    depends_on: [validate]\n"
            "  derived_rules:\n"
            "    adapter: majordomo_rules_v2\n"
            "    depends_on: [zita]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(dep_mismatch, versioned_registry)
        self.assertEqual(ctx.exception.codes, (INCOMPATIBLE_CONTRACT_VERSION,))
        self.assertIn("zita.analysis.v2", ctx.exception.issues[0].message)
        self.assertIn("zita.analysis.v1", ctx.exception.issues[0].message)

        worker_mismatch = (
            "schema_version: 1\n"
            "pipeline_id: processing_worker_v2\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: validator_v2\n"
            "    depends_on: []\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx_worker:
            validate_pipeline_text(worker_mismatch, versioned_registry)
        self.assertEqual(ctx_worker.exception.codes, (INCOMPATIBLE_CONTRACT_VERSION,))
        self.assertIn("submission.files.v2", ctx_worker.exception.issues[0].message)
        self.assertIn("worker -> [submission.files.v1]", ctx_worker.exception.issues[0].message)

    def test_missing_required_input_contract_without_direct_dependency(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing_no_dep\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  zita:\n"
            "    adapter: zita\n"
            "    depends_on: []\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (MISSING_INPUT_CONTRACT,))
        self.assertIn("processing.source.v1", ctx.exception.issues[0].message)

    def test_transitive_dependency_does_not_satisfy_direct_input_contract(self) -> None:
        # validate produces processing.source.v1, zita depends on validate and produces zita.analysis.v1.
        # metrics requires processing.source.v1, so depending only on zita (transitive) must fail.
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing_transitive\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  zita:\n"
            "    adapter: zita\n"
            "    depends_on: [validate]\n"
            "  metrics:\n"
            "    adapter: processing_metrics\n"
            "    depends_on: [zita]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (INCOMPATIBLE_CONTRACT_TYPE,))
        self.assertIn("processing.source.v1", ctx.exception.issues[0].message)
        self.assertIn("zita -> [zita.analysis.v1]", ctx.exception.issues[0].message)

    def test_ambiguous_input_producers_rejected(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing_ambiguous\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: processing_validator\n"
            "    depends_on: []\n"
            "  zita_primary:\n"
            "    adapter: zita\n"
            "    depends_on: [validate]\n"
            "  zita_backup:\n"
            "    adapter: zita\n"
            "    depends_on: [validate]\n"
            "  derived_rules:\n"
            "    adapter: majordomo_rules\n"
            "    depends_on: [zita_primary, zita_backup]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        self.assertEqual(ctx.exception.codes, (AMBIGUOUS_INPUT_PRODUCER,))
        message = ctx.exception.issues[0].message
        self.assertIn("zita_backup", message)
        self.assertIn("zita_primary", message)
        self.assertIn("zita.analysis.v1", message)

    def test_ambiguous_worker_and_dependency_producer_rejected(self) -> None:
        custom_registry = load_adapter_registry_text(
            "schema_version: 1\n"
            "adapters:\n"
            "  file_echo:\n"
            "    languages: [demo]\n"
            "    requires: [submission.files.v1]\n"
            "    produces: [submission.files.v1]\n"
            "  consumer:\n"
            "    languages: [demo]\n"
            "    requires: [submission.files.v1]\n"
            "    produces: [demo.result.v1]\n"
        )
        text = (
            "schema_version: 1\n"
            "pipeline_id: ambiguous_worker\n"
            "revision: 1\n"
            "language: demo\n"
            "tasks:\n"
            "  stage_a:\n"
            "    adapter: file_echo\n"
            "    depends_on: []\n"
            "  stage_b:\n"
            "    adapter: consumer\n"
            "    depends_on: [stage_a]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, custom_registry)
        self.assertEqual(ctx.exception.codes, (AMBIGUOUS_INPUT_PRODUCER,))
        self.assertIn("worker", ctx.exception.issues[0].message)
        self.assertIn("stage_a", ctx.exception.issues[0].message)

    def test_multiple_graph_errors_collected_together(self) -> None:
        text = (
            "schema_version: 1\n"
            "pipeline_id: processing_multi_error\n"
            "revision: 1\n"
            "language: processing\n"
            "tasks:\n"
            "  validate:\n"
            "    adapter: unknown_validator\n"
            "    depends_on: [validate]\n"
            "  lint:\n"
            "    adapter: ruff\n"
            "    depends_on: [missing_stage]\n"
        )
        with self.assertRaises(PipelineValidationError) as ctx:
            validate_pipeline_text(text, self.registry)
        codes = set(ctx.exception.codes)
        self.assertEqual(
            codes,
            {
                UNKNOWN_ADAPTER,
                SELF_DEPENDENCY,
                UNSUPPORTED_ADAPTER_LANGUAGE,
                MISSING_DEPENDENCY,
            },
        )


if __name__ == "__main__":
    unittest.main()
