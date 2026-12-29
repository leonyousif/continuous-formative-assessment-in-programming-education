"""Schema validation for declarative YAML assessment pipeline definitions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from worker.pipeline.errors import (
    DUPLICATE_LIST_ENTRY,
    EMPTY_PIPELINE,
    INVALID_FIELD_TYPE,
    INVALID_FIELD_VALUE,
    INVALID_IDENTIFIER,
    MISSING_REQUIRED_FIELD,
    UNEXPECTED_FIELD,
    UNSUPPORTED_SCHEMA_VERSION,
    PipelineValidationError,
    ValidationIssue,
)
from worker.pipeline.models import PipelineSpec, TaskSpec, is_valid_identifier

SUPPORTED_PIPELINE_SCHEMA_VERSIONS: frozenset[int] = frozenset({1})
_TOP_LEVEL_KEYS: frozenset[str] = frozenset(
    {"schema_version", "pipeline_id", "revision", "language", "tasks"}
)
_TASK_KEYS: frozenset[str] = frozenset({"adapter", "depends_on"})


def _sorted_keys(mapping: Mapping[Any, Any]) -> list[Any]:
    return sorted(mapping.keys(), key=lambda key: (type(key).__name__, str(key)))


def _validate_identifier_field(
    raw: Any,
    path: str,
    label: str,
    issues: list[ValidationIssue],
) -> str | None:
    if not isinstance(raw, str):
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_TYPE,
                path=path,
                message=f"Expected string for '{label}', got {type(raw).__name__}.",
            )
        )
        return None
    if not is_valid_identifier(raw):
        issues.append(
            ValidationIssue(
                code=INVALID_IDENTIFIER,
                path=path,
                message=(
                    f"Invalid {label} identifier {raw!r}; expected lowercase alphanumeric "
                    "characters, underscores, or hyphens starting with a letter."
                ),
            )
        )
        return None
    return raw


def _validate_depends_on(
    raw: Any,
    path: str,
    issues: list[ValidationIssue],
) -> tuple[str, ...]:
    if not isinstance(raw, list):
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_TYPE,
                path=path,
                message=f"Expected a list of task names for 'depends_on', got {type(raw).__name__}.",
            )
        )
        return ()

    seen: set[str] = set()
    deps: list[str] = []
    for index, entry in enumerate(raw):
        entry_path = f"{path}[{index}]"
        if not isinstance(entry, str):
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path=entry_path,
                    message=f"Expected dependency task name string, got {type(entry).__name__}.",
                )
            )
            continue
        if not is_valid_identifier(entry):
            issues.append(
                ValidationIssue(
                    code=INVALID_IDENTIFIER,
                    path=entry_path,
                    message=(
                        f"Invalid dependency task name {entry!r}; expected lowercase alphanumeric "
                        "characters, underscores, or hyphens starting with a letter."
                    ),
                )
            )
            continue
        if entry in seen:
            issues.append(
                ValidationIssue(
                    code=DUPLICATE_LIST_ENTRY,
                    path=entry_path,
                    message=f"Duplicate dependency {entry!r} in 'depends_on'.",
                )
            )
            continue
        seen.add(entry)
        deps.append(entry)
    return tuple(deps)


def validate_pipeline_schema(
    data: Mapping[str, Any],
    source: str | None = None,
) -> PipelineSpec:
    """Validate raw parsed pipeline YAML data against schema version 1."""
    if not isinstance(data, Mapping):
        raise PipelineValidationError(
            [
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    message=f"Pipeline root must be a mapping, got {type(data).__name__}.",
                )
            ],
            source=source,
        )

    issues: list[ValidationIssue] = []

    for required_key in sorted(_TOP_LEVEL_KEYS):
        if required_key not in data:
            issues.append(
                ValidationIssue(
                    code=MISSING_REQUIRED_FIELD,
                    path=required_key,
                    message=f"Missing required top-level field '{required_key}'.",
                )
            )

    allowed_top = ", ".join(sorted(_TOP_LEVEL_KEYS))
    for key in _sorted_keys(data):
        if key not in _TOP_LEVEL_KEYS:
            issues.append(
                ValidationIssue(
                    code=UNEXPECTED_FIELD,
                    path=str(key),
                    message=f"Unexpected top-level field {key!r}. Allowed fields: {allowed_top}.",
                )
            )

    schema_version: int | None = None
    if "schema_version" in data:
        raw_version = data["schema_version"]
        if type(raw_version) is not int:
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path="schema_version",
                    message=(
                        f"Expected integer for 'schema_version', got {type(raw_version).__name__}."
                    ),
                )
            )
        elif raw_version not in SUPPORTED_PIPELINE_SCHEMA_VERSIONS:
            supported = ", ".join(str(v) for v in sorted(SUPPORTED_PIPELINE_SCHEMA_VERSIONS))
            issues.append(
                ValidationIssue(
                    code=UNSUPPORTED_SCHEMA_VERSION,
                    path="schema_version",
                    message=(
                        f"Unsupported pipeline schema_version {raw_version}; "
                        f"supported versions: {supported}."
                    ),
                )
            )
        else:
            schema_version = raw_version

    pipeline_id = (
        _validate_identifier_field(data["pipeline_id"], "pipeline_id", "pipeline_id", issues)
        if "pipeline_id" in data
        else None
    )

    revision: int | None = None
    if "revision" in data:
        raw_revision = data["revision"]
        if type(raw_revision) is not int:
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path="revision",
                    message=f"Expected integer for 'revision', got {type(raw_revision).__name__}.",
                )
            )
        elif raw_revision < 1:
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_VALUE,
                    path="revision",
                    message=f"Pipeline 'revision' must be a positive integer (>= 1), got {raw_revision}.",
                )
            )
        else:
            revision = raw_revision

    language = (
        _validate_identifier_field(data["language"], "language", "language", issues)
        if "language" in data
        else None
    )

    tasks: dict[str, TaskSpec] = {}
    if "tasks" in data:
        raw_tasks = data["tasks"]
        if raw_tasks is None or (isinstance(raw_tasks, Mapping) and len(raw_tasks) == 0):
            issues.append(
                ValidationIssue(
                    code=EMPTY_PIPELINE,
                    path="tasks",
                    message="Pipeline must declare at least one task under 'tasks'.",
                )
            )
        elif not isinstance(raw_tasks, Mapping):
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path="tasks",
                    message=f"Expected a mapping for 'tasks', got {type(raw_tasks).__name__}.",
                )
            )
        else:
            allowed_task = ", ".join(sorted(_TASK_KEYS))
            for raw_task_name in _sorted_keys(raw_tasks):
                task_path = f"tasks.{raw_task_name}"
                raw_task = raw_tasks[raw_task_name]

                name_valid = True
                if not isinstance(raw_task_name, str):
                    name_valid = False
                    issues.append(
                        ValidationIssue(
                            code=INVALID_FIELD_TYPE,
                            path=task_path,
                            message=(
                                f"Task name must be a string, got {type(raw_task_name).__name__}."
                            ),
                        )
                    )
                elif not is_valid_identifier(raw_task_name):
                    name_valid = False
                    issues.append(
                        ValidationIssue(
                            code=INVALID_IDENTIFIER,
                            path=task_path,
                            message=(
                                f"Invalid task name {raw_task_name!r}; expected lowercase "
                                "alphanumeric characters, underscores, or hyphens starting with a letter."
                            ),
                        )
                    )

                if not isinstance(raw_task, Mapping):
                    issues.append(
                        ValidationIssue(
                            code=INVALID_FIELD_TYPE,
                            path=task_path,
                            message=(
                                f"Task definition for {raw_task_name!r} must be a mapping, "
                                f"got {type(raw_task).__name__}."
                            ),
                        )
                    )
                    continue

                for req_field in sorted(_TASK_KEYS):
                    if req_field not in raw_task:
                        issues.append(
                            ValidationIssue(
                                code=MISSING_REQUIRED_FIELD,
                                path=f"{task_path}.{req_field}",
                                message=(
                                    f"Task {raw_task_name!r} is missing required field '{req_field}'."
                                ),
                            )
                        )

                for field_key in _sorted_keys(raw_task):
                    if field_key not in _TASK_KEYS:
                        issues.append(
                            ValidationIssue(
                                code=UNEXPECTED_FIELD,
                                path=f"{task_path}.{field_key}",
                                message=(
                                    f"Unexpected field {field_key!r} on task {raw_task_name!r}. "
                                    f"Allowed fields: {allowed_task}."
                                ),
                            )
                        )

                adapter_name = (
                    _validate_identifier_field(
                        raw_task["adapter"],
                        f"{task_path}.adapter",
                        "adapter",
                        issues,
                    )
                    if "adapter" in raw_task
                    else None
                )
                depends_on = (
                    _validate_depends_on(
                        raw_task["depends_on"],
                        f"{task_path}.depends_on",
                        issues,
                    )
                    if "depends_on" in raw_task
                    else ()
                )

                if name_valid and adapter_name is not None:
                    tasks[raw_task_name] = TaskSpec(
                        name=raw_task_name,
                        adapter=adapter_name,
                        depends_on=depends_on,
                    )

    if issues:
        raise PipelineValidationError(issues, source=source)

    assert schema_version is not None
    assert pipeline_id is not None
    assert revision is not None
    assert language is not None
    return PipelineSpec(
        schema_version=schema_version,
        pipeline_id=pipeline_id,
        revision=revision,
        language=language,
        tasks=tasks,
    )


__all__ = [
    "SUPPORTED_PIPELINE_SCHEMA_VERSIONS",
    "validate_pipeline_schema",
]
