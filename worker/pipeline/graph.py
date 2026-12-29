"""Dependency graph validation, contract binding, and deterministic DAG resolution."""

from __future__ import annotations

from collections.abc import Collection
from graphlib import CycleError, TopologicalSorter
import hashlib
import json

from worker.pipeline.errors import (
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
    ValidationIssue,
)
from worker.pipeline.models import (
    DEFAULT_WORKER_INPUTS,
    AdapterRegistry,
    AdapterSpec,
    ContractRef,
    InputBinding,
    PipelineSpec,
    ValidatedPipeline,
    ValidatedTask,
)


def _canonical_cycle(raw_cycle: list[str]) -> list[str]:
    """Rotate a closed cycle so it starts at its lexicographically smallest task name."""
    if len(raw_cycle) > 1 and raw_cycle[0] == raw_cycle[-1]:
        ring = raw_cycle[:-1]
        min_idx = min(range(len(ring)), key=lambda idx: ring[idx])
        return ring[min_idx:] + ring[:min_idx] + [ring[min_idx]]
    return list(raw_cycle)


def _compute_fingerprint(
    spec: PipelineSpec,
    registry: AdapterRegistry,
    adjacency: dict[str, tuple[str, ...]],
    worker_inputs: tuple[ContractRef, ...],
) -> str:
    payload = {
        "schema_version": spec.schema_version,
        "pipeline_id": spec.pipeline_id,
        "revision": spec.revision,
        "language": spec.language,
        "worker_inputs": [str(contract) for contract in worker_inputs],
        "tasks": {
            task_name: {
                "adapter": spec.tasks[task_name].adapter,
                "depends_on": list(adjacency[task_name]),
                "requires": [
                    str(c) for c in sorted(registry.adapters[spec.tasks[task_name].adapter].requires)
                ],
                "produces": [
                    str(c) for c in sorted(registry.adapters[spec.tasks[task_name].adapter].produces)
                ],
            }
            for task_name in sorted(spec.tasks.keys())
        },
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def resolve_pipeline(
    spec: PipelineSpec,
    registry: AdapterRegistry,
    *,
    worker_inputs: Collection[ContractRef] = DEFAULT_WORKER_INPUTS,
    source: str | None = None,
) -> ValidatedPipeline:
    """Validate dependencies, contracts, and acyclicity, then resolve deterministic layers."""
    worker_input_set = frozenset(worker_inputs)
    worker_inputs_sorted = tuple(sorted(worker_input_set))
    task_names = sorted(spec.tasks.keys())

    issues: list[ValidationIssue] = []

    # 1. Validate adapters, language compatibility, and dependency references.
    for task_name in task_names:
        task_spec = spec.tasks[task_name]
        adapter = registry.get(task_spec.adapter)

        if adapter is None:
            available = ", ".join(registry.adapter_names())
            issues.append(
                ValidationIssue(
                    code=UNKNOWN_ADAPTER,
                    path=f"tasks.{task_name}.adapter",
                    message=(
                        f"Task '{task_name}' references unknown adapter '{task_spec.adapter}'. "
                        f"Registered adapters: {available}."
                    ),
                )
            )
        elif not adapter.supports_language(spec.language):
            supported = ", ".join(sorted(adapter.languages))
            issues.append(
                ValidationIssue(
                    code=UNSUPPORTED_ADAPTER_LANGUAGE,
                    path=f"tasks.{task_name}.adapter",
                    message=(
                        f"Task '{task_name}' uses adapter '{adapter.name}', which does not support "
                        f"pipeline language '{spec.language}' (supported languages: {supported})."
                    ),
                )
            )

        for dep in sorted(task_spec.depends_on):
            if dep == task_name:
                issues.append(
                    ValidationIssue(
                        code=SELF_DEPENDENCY,
                        path=f"tasks.{task_name}.depends_on",
                        message=f"Task '{task_name}' cannot depend on itself.",
                    )
                )
            elif dep not in spec.tasks:
                issues.append(
                    ValidationIssue(
                        code=MISSING_DEPENDENCY,
                        path=f"tasks.{task_name}.depends_on",
                        message=f"Task '{task_name}' depends on unknown task '{dep}'.",
                    )
                )

    # 2. Validate typed, versioned input contracts against worker inputs and direct dependencies.
    bindings_by_task: dict[str, tuple[InputBinding, ...]] = {}
    for task_name in task_names:
        task_spec = spec.tasks[task_name]
        adapter = registry.get(task_spec.adapter)
        if adapter is None:
            continue

        direct_dep_adapters: list[tuple[str, AdapterSpec]] = []
        has_unresolved_dep = False
        for dep in sorted(task_spec.depends_on):
            if dep == task_name or dep not in spec.tasks:
                has_unresolved_dep = True
                continue
            dep_adapter = registry.get(spec.tasks[dep].adapter)
            if dep_adapter is None:
                has_unresolved_dep = True
                continue
            direct_dep_adapters.append((dep, dep_adapter))

        task_bindings: list[InputBinding] = []
        for req in sorted(adapter.requires):
            matching_deps = [
                dep_name
                for dep_name, dep_adapter in direct_dep_adapters
                if req in dep_adapter.produces
            ]
            supplied_by_worker = req in worker_input_set

            if supplied_by_worker and matching_deps:
                producers = ", ".join(["worker", *matching_deps])
                issues.append(
                    ValidationIssue(
                        code=AMBIGUOUS_INPUT_PRODUCER,
                        path=f"tasks.{task_name}.depends_on",
                        message=(
                            f"Task '{task_name}' (adapter '{adapter.name}') requires contract "
                            f"'{req}', which has multiple producers ({producers})."
                        ),
                    )
                )
                continue

            if supplied_by_worker:
                task_bindings.append(InputBinding(contract=req, producer=None))
                continue

            if len(matching_deps) == 1:
                task_bindings.append(InputBinding(contract=req, producer=matching_deps[0]))
                continue

            if len(matching_deps) > 1:
                producers = ", ".join(matching_deps)
                issues.append(
                    ValidationIssue(
                        code=AMBIGUOUS_INPUT_PRODUCER,
                        path=f"tasks.{task_name}.depends_on",
                        message=(
                            f"Task '{task_name}' (adapter '{adapter.name}') requires contract "
                            f"'{req}', which is produced by multiple direct dependencies "
                            f"({producers}). Each required input must have exactly one compatible "
                            "direct producer."
                        ),
                    )
                )
                continue

            # len(matching_deps) == 0 and not supplied_by_worker
            if has_unresolved_dep:
                # Root cause already reported as missing/self dependency or unknown adapter.
                continue

            worker_version_mismatches = [
                c for c in worker_inputs_sorted if c.name == req.name and c.version != req.version
            ]
            dep_version_mismatches = [
                (dep_name, c)
                for dep_name, dep_adapter in direct_dep_adapters
                for c in sorted(dep_adapter.produces)
                if c.name == req.name and c.version != req.version
            ]

            if worker_version_mismatches or dep_version_mismatches:
                mismatch_parts: list[str] = []
                if worker_version_mismatches:
                    worker_str = ", ".join(str(c) for c in worker_version_mismatches)
                    mismatch_parts.append(f"worker -> [{worker_str}]")
                for dep_name, contract in dep_version_mismatches:
                    mismatch_parts.append(f"{dep_name} -> [{contract}]")
                issues.append(
                    ValidationIssue(
                        code=INCOMPATIBLE_CONTRACT_VERSION,
                        path=f"tasks.{task_name}.depends_on",
                        message=(
                            f"Task '{task_name}' (adapter '{adapter.name}') requires input "
                            f"contract '{req}', but available contracts with the same name have "
                            f"incompatible versions ({'; '.join(mismatch_parts)})."
                        ),
                    )
                )
            elif direct_dep_adapters:
                available_parts = [
                    f"{dep_name} -> [{', '.join(str(c) for c in sorted(dep_adapter.produces))}]"
                    for dep_name, dep_adapter in direct_dep_adapters
                ]
                issues.append(
                    ValidationIssue(
                        code=INCOMPATIBLE_CONTRACT_TYPE,
                        path=f"tasks.{task_name}.depends_on",
                        message=(
                            f"Task '{task_name}' (adapter '{adapter.name}') requires input "
                            f"contract '{req}', which is not produced by any direct dependency "
                            f"(available: {'; '.join(available_parts)})."
                        ),
                    )
                )
            else:
                worker_avail = ", ".join(str(c) for c in worker_inputs_sorted) or "(none)"
                issues.append(
                    ValidationIssue(
                        code=MISSING_INPUT_CONTRACT,
                        path=f"tasks.{task_name}.depends_on",
                        message=(
                            f"Task '{task_name}' (adapter '{adapter.name}') requires input "
                            f"contract '{req}', which is not supplied by the worker "
                            f"(worker inputs: [{worker_avail}]) and no direct dependencies are declared."
                        ),
                    )
                )

        bindings_by_task[task_name] = tuple(task_bindings)

    # 3. Validate acyclicity and compute deterministic execution layers via graphlib.
    adjacency: dict[str, tuple[str, ...]] = {
        task_name: tuple(
            sorted(
                dep
                for dep in spec.tasks[task_name].depends_on
                if dep in spec.tasks and dep != task_name
            )
        )
        for task_name in task_names
    }
    sorter: TopologicalSorter[str] = TopologicalSorter(adjacency)
    try:
        sorter.prepare()
    except CycleError as exc:
        raw_cycle = [str(node) for node in exc.args[1]] if len(exc.args) > 1 else []
        cycle_path = " -> ".join(_canonical_cycle(raw_cycle))
        issues.append(
            ValidationIssue(
                code=CIRCULAR_DEPENDENCY,
                path="tasks",
                message=f"Circular task dependency detected: {cycle_path}.",
            )
        )

    if issues:
        raise PipelineValidationError(issues, source=source)

    layers: list[tuple[str, ...]] = []
    layer_by_task: dict[str, int] = {}
    while sorter.is_active():
        ready = tuple(sorted(sorter.get_ready()))
        layer_index = len(layers) + 1
        layers.append(ready)
        for task_name in ready:
            layer_by_task[task_name] = layer_index
        sorter.done(*ready)

    execution_layers = tuple(layers)
    execution_order = tuple(task_name for layer in execution_layers for task_name in layer)

    dependents_sets: dict[str, set[str]] = {task_name: set() for task_name in task_names}
    for task_name, deps in adjacency.items():
        for dep in deps:
            dependents_sets[dep].add(task_name)

    validated_tasks: dict[str, ValidatedTask] = {}
    for task_name in execution_order:
        task_spec = spec.tasks[task_name]
        adapter = registry.adapters[task_spec.adapter]
        validated_tasks[task_name] = ValidatedTask(
            name=task_name,
            adapter=adapter.name,
            depends_on=adjacency[task_name],
            dependents=tuple(sorted(dependents_sets[task_name])),
            layer=layer_by_task[task_name],
            requires=adapter.requires,
            produces=adapter.produces,
            input_bindings=bindings_by_task[task_name],
        )

    fingerprint = _compute_fingerprint(spec, registry, adjacency, worker_inputs_sorted)

    return ValidatedPipeline(
        schema_version=spec.schema_version,
        pipeline_id=spec.pipeline_id,
        revision=spec.revision,
        language=spec.language,
        tasks=validated_tasks,
        execution_order=execution_order,
        execution_layers=execution_layers,
        worker_inputs=worker_inputs_sorted,
        fingerprint=fingerprint,
    )


__all__ = ["resolve_pipeline"]
