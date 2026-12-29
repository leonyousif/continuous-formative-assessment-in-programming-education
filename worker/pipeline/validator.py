"""High-level public API for loading and validating assessment pipelines."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from worker.pipeline.contracts import validate_registry_data
from worker.pipeline.graph import resolve_pipeline
from worker.pipeline.loader import load_yaml_file, load_yaml_text
from worker.pipeline.models import (
    DEFAULT_WORKER_INPUTS,
    AdapterRegistry,
    ContractRef,
    ValidatedPipeline,
)
from worker.pipeline.schema import validate_pipeline_schema


def default_registry_path() -> Path:
    """Return the path to the bundled v1 adapter contract registry."""
    return Path(__file__).resolve().parents[1] / "config" / "adapter_contracts.yaml"


def load_adapter_registry_text(text: str, source: str = "<registry>") -> AdapterRegistry:
    """Parse and validate an adapter contract registry from YAML text."""
    raw = load_yaml_text(text, source=source)
    return validate_registry_data(raw, source=source)


def load_adapter_registry(path: str | Path | None = None) -> AdapterRegistry:
    """Load and validate an adapter contract registry YAML file from disk."""
    registry_path = Path(path) if path is not None else default_registry_path()
    raw = load_yaml_file(registry_path)
    return validate_registry_data(raw, source=str(registry_path))


def validate_pipeline_data(
    data: Mapping[str, Any],
    registry: AdapterRegistry,
    *,
    worker_inputs: Collection[ContractRef] = DEFAULT_WORKER_INPUTS,
    source: str | None = None,
) -> ValidatedPipeline:
    """Validate parsed pipeline data against a loaded adapter registry."""
    spec = validate_pipeline_schema(data, source=source)
    return resolve_pipeline(spec, registry, worker_inputs=worker_inputs, source=source)


def validate_pipeline_text(
    text: str,
    registry: AdapterRegistry,
    *,
    worker_inputs: Collection[ContractRef] = DEFAULT_WORKER_INPUTS,
    source: str = "<pipeline>",
) -> ValidatedPipeline:
    """Parse and validate a pipeline YAML string against an adapter registry."""
    raw = load_yaml_text(text, source=source)
    return validate_pipeline_data(raw, registry, worker_inputs=worker_inputs, source=source)


def load_and_validate_pipeline(
    pipeline_path: str | Path,
    registry: AdapterRegistry | str | Path | None = None,
    *,
    worker_inputs: Collection[ContractRef] = DEFAULT_WORKER_INPUTS,
) -> ValidatedPipeline:
    """Load a pipeline YAML file and validate it against a registry instance or path."""
    loaded_registry = (
        registry if isinstance(registry, AdapterRegistry) else load_adapter_registry(registry)
    )
    resolved_path = Path(pipeline_path)
    raw = load_yaml_file(resolved_path)
    return validate_pipeline_data(
        raw,
        loaded_registry,
        worker_inputs=worker_inputs,
        source=str(resolved_path),
    )


__all__ = [
    "default_registry_path",
    "load_adapter_registry",
    "load_adapter_registry_text",
    "load_and_validate_pipeline",
    "validate_pipeline_data",
    "validate_pipeline_text",
]
