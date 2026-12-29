"""Immutable data models for adapter contracts, pipelines, and resolved DAGs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from types import MappingProxyType
from typing import Any

IDENTIFIER_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
CONTRACT_RE = re.compile(r"^([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)\.v([1-9][0-9]*)$")


def is_valid_identifier(value: object) -> bool:
    """Return True if value is a valid lowercase pipeline/adapter/task/language identifier."""
    return isinstance(value, str) and IDENTIFIER_RE.fullmatch(value) is not None


@dataclass(frozen=True, order=True)
class ContractRef:
    """Typed, versioned data contract reference (for example, 'zita.analysis.v1')."""

    name: str
    version: int

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("Contract name must be a non-empty string.")
        if type(self.version) is not int or self.version < 1:
            raise ValueError("Contract version must be a positive integer.")
        if CONTRACT_RE.fullmatch(self.canonical) is None:
            raise ValueError(f"Invalid contract identifier: {self.canonical!r}")

    @property
    def canonical(self) -> str:
        """Canonical string form '<name>.v<version>'."""
        return f"{self.name}.v{self.version}"

    def __str__(self) -> str:
        return self.canonical

    @classmethod
    def parse(cls, value: str) -> ContractRef:
        """Parse a versioned contract string into a ContractRef."""
        if not isinstance(value, str):
            raise ValueError("Contract reference must be a string.")
        match = CONTRACT_RE.fullmatch(value)
        if match is None:
            raise ValueError(
                f"Invalid contract format {value!r}; expected '<name>.v<positive-int>' "
                "(for example, 'zita.analysis.v1')."
            )
        return cls(name=match.group(1), version=int(match.group(2)))


DEFAULT_WORKER_INPUTS: tuple[ContractRef, ...] = (ContractRef("submission.files", 1),)


@dataclass(frozen=True)
class AdapterSpec:
    """Metadata-only definition of a registered assessment adapter."""

    name: str
    languages: frozenset[str]
    requires: tuple[ContractRef, ...]
    produces: tuple[ContractRef, ...]

    def supports_language(self, language: str) -> bool:
        """Return True when this adapter supports the given language identifier."""
        return language in self.languages


@dataclass(frozen=True)
class AdapterRegistry:
    """Immutable collection of registered adapter metadata."""

    schema_version: int
    adapters: Mapping[str, AdapterSpec]

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(sorted(self.adapters.items())))
        object.__setattr__(self, "adapters", frozen)

    def get(self, name: str) -> AdapterSpec | None:
        """Look up an adapter by name."""
        return self.adapters.get(name)

    def adapter_names(self) -> tuple[str, ...]:
        """Return all registered adapter names in deterministic sorted order."""
        return tuple(self.adapters.keys())

    def __contains__(self, name: object) -> bool:
        return name in self.adapters

    def __len__(self) -> int:
        return len(self.adapters)


@dataclass(frozen=True)
class TaskSpec:
    """Schema-validated declaration of a single pipeline task prior to DAG resolution."""

    name: str
    adapter: str
    depends_on: tuple[str, ...]


@dataclass(frozen=True)
class PipelineSpec:
    """Schema-validated declaration of a pipeline prior to DAG resolution."""

    schema_version: int
    pipeline_id: str
    revision: int
    language: str
    tasks: Mapping[str, TaskSpec]

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(sorted(self.tasks.items())))
        object.__setattr__(self, "tasks", frozen)


@dataclass(frozen=True)
class InputBinding:
    """Exact provenance of a required input contract for a validated task."""

    contract: ContractRef
    producer: str | None

    @property
    def is_worker_supplied(self) -> bool:
        """Return True when the worker supplies this contract directly."""
        return self.producer is None

    @property
    def source_label(self) -> str:
        """Readable source label ('worker' or the producing task name)."""
        return "worker" if self.producer is None else self.producer


@dataclass(frozen=True)
class ValidatedTask:
    """Immutable, resolved representation of a task within a validated pipeline."""

    name: str
    adapter: str
    depends_on: tuple[str, ...]
    dependents: tuple[str, ...]
    layer: int
    requires: tuple[ContractRef, ...]
    produces: tuple[ContractRef, ...]
    input_bindings: tuple[InputBinding, ...]

    def producer_for(self, contract: ContractRef | str) -> str | None:
        """Return the producer task name for a required contract, or None if worker-supplied."""
        target = ContractRef.parse(contract) if isinstance(contract, str) else contract
        for binding in self.input_bindings:
            if binding.contract == target:
                return binding.producer
        raise KeyError(f"Task '{self.name}' does not require contract '{target}'.")


@dataclass(frozen=True)
class ValidatedPipeline:
    """Immutable, deterministically resolved pipeline DAG ready for future execution."""

    schema_version: int
    pipeline_id: str
    revision: int
    language: str
    tasks: Mapping[str, ValidatedTask]
    execution_order: tuple[str, ...]
    execution_layers: tuple[tuple[str, ...], ...]
    worker_inputs: tuple[ContractRef, ...]
    fingerprint: str

    def __post_init__(self) -> None:
        ordered = {name: self.tasks[name] for name in self.execution_order}
        object.__setattr__(self, "tasks", MappingProxyType(ordered))

    @property
    def root_tasks(self) -> tuple[str, ...]:
        """Tasks in execution layer 1 (no task dependencies)."""
        return self.execution_layers[0] if self.execution_layers else ()

    def task(self, name: str) -> ValidatedTask:
        """Return the ValidatedTask for the given task name."""
        if name not in self.tasks:
            raise KeyError(f"Unknown task '{name}' in pipeline '{self.pipeline_id}'.")
        return self.tasks[name]

    def dependencies_of(self, name: str) -> tuple[str, ...]:
        """Return sorted direct dependencies of the given task."""
        return self.task(name).depends_on

    def dependents_of(self, name: str) -> tuple[str, ...]:
        """Return sorted direct downstream dependents of the given task."""
        return self.task(name).dependents

    def layer_of(self, name: str) -> int:
        """Return the 1-based execution layer of the given task."""
        return self.task(name).layer

    def ancestors_of(self, name: str) -> frozenset[str]:
        """Return all direct and transitive prerequisite tasks for the given task."""
        visited: set[str] = set()
        stack = list(self.dependencies_of(name))
        while stack:
            current = stack.pop()
            if current not in visited:
                visited.add(current)
                stack.extend(self.tasks[current].depends_on)
        return frozenset(visited)

    def descendants_of(self, name: str) -> frozenset[str]:
        """Return all direct and transitive downstream tasks for the given task."""
        visited: set[str] = set()
        stack = list(self.dependents_of(name))
        while stack:
            current = stack.pop()
            if current not in visited:
                visited.add(current)
                stack.extend(self.tasks[current].dependents)
        return frozenset(visited)

    def independent_tasks(self, name: str) -> tuple[str, ...]:
        """Return sorted tasks that have no dependency path to or from the given task."""
        blocked = self.ancestors_of(name) | self.descendants_of(name) | {name}
        return tuple(sorted(task_name for task_name in self.tasks if task_name not in blocked))

    def are_independent(self, task_a: str, task_b: str) -> bool:
        """Return True when two distinct tasks have no dependency relationship."""
        self.task(task_a)
        self.task(task_b)
        if task_a == task_b:
            return False
        return task_b not in self.ancestors_of(task_a) and task_b not in self.descendants_of(task_a)

    def to_summary_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of the validated pipeline."""
        return {
            "schema_version": self.schema_version,
            "pipeline_id": self.pipeline_id,
            "revision": self.revision,
            "language": self.language,
            "fingerprint": self.fingerprint,
            "worker_inputs": [str(contract) for contract in self.worker_inputs],
            "execution_order": list(self.execution_order),
            "execution_layers": [list(layer) for layer in self.execution_layers],
            "tasks": {
                name: {
                    "adapter": task.adapter,
                    "layer": task.layer,
                    "depends_on": list(task.depends_on),
                    "dependents": list(task.dependents),
                    "requires": [str(c) for c in task.requires],
                    "produces": [str(c) for c in task.produces],
                    "input_bindings": [
                        {
                            "contract": str(binding.contract),
                            "source": binding.source_label,
                        }
                        for binding in task.input_bindings
                    ],
                }
                for name, task in self.tasks.items()
            },
        }


__all__ = [
    "AdapterRegistry",
    "AdapterSpec",
    "CONTRACT_RE",
    "ContractRef",
    "DEFAULT_WORKER_INPUTS",
    "IDENTIFIER_RE",
    "InputBinding",
    "PipelineSpec",
    "TaskSpec",
    "ValidatedPipeline",
    "ValidatedTask",
    "is_valid_identifier",
]
