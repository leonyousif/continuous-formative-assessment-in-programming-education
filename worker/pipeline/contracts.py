"""Adapter contract registry schema validation and contract reference parsing."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from worker.pipeline.errors import (
    DUPLICATE_LIST_ENTRY,
    EMPTY_REGISTRY,
    INVALID_CONTRACT_FORMAT,
    INVALID_FIELD_TYPE,
    INVALID_FIELD_VALUE,
    INVALID_IDENTIFIER,
    MISSING_REQUIRED_FIELD,
    UNEXPECTED_FIELD,
    UNSUPPORTED_SCHEMA_VERSION,
    RegistryValidationError,
    ValidationIssue,
)
from worker.pipeline.models import (
    AdapterRegistry,
    AdapterSpec,
    ContractRef,
    is_valid_identifier,
)

SUPPORTED_REGISTRY_SCHEMA_VERSIONS: frozenset[int] = frozenset({1})
_TOP_LEVEL_KEYS: frozenset[str] = frozenset({"schema_version", "adapters"})
_ADAPTER_KEYS: frozenset[str] = frozenset({"languages", "requires", "produces"})


def _sorted_keys(mapping: Mapping[Any, Any]) -> list[Any]:
    return sorted(mapping.keys(), key=lambda key: (type(key).__name__, str(key)))


def _validate_identifier_list(
    raw: Any,
    path: str,
    issues: list[ValidationIssue],
    *,
    allow_empty: bool,
    item_label: str,
) -> tuple[str, ...]:
    if not isinstance(raw, list):
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_TYPE,
                path=path,
                message=f"Expected a list of {item_label} strings, got {type(raw).__name__}.",
            )
        )
        return ()

    if not allow_empty and not raw:
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_VALUE,
                path=path,
                message=f"Expected at least one {item_label}.",
            )
        )
        return ()

    seen: set[str] = set()
    parsed: list[str] = []
    for index, entry in enumerate(raw):
        entry_path = f"{path}[{index}]"
        if not isinstance(entry, str):
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path=entry_path,
                    message=f"Expected {item_label} string, got {type(entry).__name__}.",
                )
            )
            continue
        if not is_valid_identifier(entry):
            issues.append(
                ValidationIssue(
                    code=INVALID_IDENTIFIER,
                    path=entry_path,
                    message=(
                        f"Invalid {item_label} identifier {entry!r}; expected lowercase "
                        "alphanumeric characters, underscores, or hyphens starting with a letter."
                    ),
                )
            )
            continue
        if entry in seen:
            issues.append(
                ValidationIssue(
                    code=DUPLICATE_LIST_ENTRY,
                    path=entry_path,
                    message=f"Duplicate {item_label} entry {entry!r}.",
                )
            )
            continue
        seen.add(entry)
        parsed.append(entry)
    return tuple(parsed)


def _validate_contract_list(
    raw: Any,
    path: str,
    issues: list[ValidationIssue],
    *,
    allow_empty: bool,
) -> tuple[ContractRef, ...]:
    if not isinstance(raw, list):
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_TYPE,
                path=path,
                message=f"Expected a list of contract strings, got {type(raw).__name__}.",
            )
        )
        return ()

    if not allow_empty and not raw:
        issues.append(
            ValidationIssue(
                code=INVALID_FIELD_VALUE,
                path=path,
                message="Expected at least one contract reference.",
            )
        )
        return ()

    seen: set[ContractRef] = set()
    parsed: list[ContractRef] = []
    for index, entry in enumerate(raw):
        entry_path = f"{path}[{index}]"
        if not isinstance(entry, str):
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path=entry_path,
                    message=f"Expected contract string, got {type(entry).__name__}.",
                )
            )
            continue
        try:
            contract = ContractRef.parse(entry)
        except ValueError as exc:
            issues.append(
                ValidationIssue(
                    code=INVALID_CONTRACT_FORMAT,
                    path=entry_path,
                    message=str(exc),
                )
            )
            continue
        if contract in seen:
            issues.append(
                ValidationIssue(
                    code=DUPLICATE_LIST_ENTRY,
                    path=entry_path,
                    message=f"Duplicate contract reference '{contract}'.",
                )
            )
            continue
        seen.add(contract)
        parsed.append(contract)
    return tuple(parsed)


def validate_registry_data(
    data: Mapping[str, Any],
    source: str | None = None,
) -> AdapterRegistry:
    """Validate raw parsed adapter registry data and return an immutable AdapterRegistry."""
    if not isinstance(data, Mapping):
        raise RegistryValidationError(
            [
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    message=f"Adapter registry root must be a mapping, got {type(data).__name__}.",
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
                    message=f"Expected integer for 'schema_version', got {type(raw_version).__name__}.",
                )
            )
        elif raw_version not in SUPPORTED_REGISTRY_SCHEMA_VERSIONS:
            supported = ", ".join(str(v) for v in sorted(SUPPORTED_REGISTRY_SCHEMA_VERSIONS))
            issues.append(
                ValidationIssue(
                    code=UNSUPPORTED_SCHEMA_VERSION,
                    path="schema_version",
                    message=(
                        f"Unsupported adapter registry schema_version {raw_version}; "
                        f"supported versions: {supported}."
                    ),
                )
            )
        else:
            schema_version = raw_version

    adapters: dict[str, AdapterSpec] = {}
    if "adapters" in data:
        raw_adapters = data["adapters"]
        if raw_adapters is None or (isinstance(raw_adapters, Mapping) and len(raw_adapters) == 0):
            issues.append(
                ValidationIssue(
                    code=EMPTY_REGISTRY,
                    path="adapters",
                    message="Adapter registry must declare at least one adapter.",
                )
            )
        elif not isinstance(raw_adapters, Mapping):
            issues.append(
                ValidationIssue(
                    code=INVALID_FIELD_TYPE,
                    path="adapters",
                    message=f"Expected a mapping for 'adapters', got {type(raw_adapters).__name__}.",
                )
            )
        else:
            allowed_adapter = ", ".join(sorted(_ADAPTER_KEYS))
            for raw_name in _sorted_keys(raw_adapters):
                adapter_path = f"adapters.{raw_name}"
                raw_spec = raw_adapters[raw_name]

                name_valid = True
                if not isinstance(raw_name, str):
                    name_valid = False
                    issues.append(
                        ValidationIssue(
                            code=INVALID_FIELD_TYPE,
                            path=adapter_path,
                            message=f"Adapter name must be a string, got {type(raw_name).__name__}.",
                        )
                    )
                elif not is_valid_identifier(raw_name):
                    name_valid = False
                    issues.append(
                        ValidationIssue(
                            code=INVALID_IDENTIFIER,
                            path=adapter_path,
                            message=(
                                f"Invalid adapter name {raw_name!r}; expected lowercase "
                                "alphanumeric characters, underscores, or hyphens starting with a letter."
                            ),
                        )
                    )

                if not isinstance(raw_spec, Mapping):
                    issues.append(
                        ValidationIssue(
                            code=INVALID_FIELD_TYPE,
                            path=adapter_path,
                            message=(
                                f"Adapter definition for {raw_name!r} must be a mapping, "
                                f"got {type(raw_spec).__name__}."
                            ),
                        )
                    )
                    continue

                for req_field in sorted(_ADAPTER_KEYS):
                    if req_field not in raw_spec:
                        issues.append(
                            ValidationIssue(
                                code=MISSING_REQUIRED_FIELD,
                                path=f"{adapter_path}.{req_field}",
                                message=f"Adapter {raw_name!r} is missing required field '{req_field}'.",
                            )
                        )

                for field_key in _sorted_keys(raw_spec):
                    if field_key not in _ADAPTER_KEYS:
                        issues.append(
                            ValidationIssue(
                                code=UNEXPECTED_FIELD,
                                path=f"{adapter_path}.{field_key}",
                                message=(
                                    f"Unexpected field {field_key!r} on adapter {raw_name!r}. "
                                    f"Allowed fields: {allowed_adapter}."
                                ),
                            )
                        )

                languages = (
                    _validate_identifier_list(
                        raw_spec["languages"],
                        f"{adapter_path}.languages",
                        issues,
                        allow_empty=False,
                        item_label="language",
                    )
                    if "languages" in raw_spec
                    else ()
                )
                requires = (
                    _validate_contract_list(
                        raw_spec["requires"],
                        f"{adapter_path}.requires",
                        issues,
                        allow_empty=True,
                    )
                    if "requires" in raw_spec
                    else ()
                )
                produces = (
                    _validate_contract_list(
                        raw_spec["produces"],
                        f"{adapter_path}.produces",
                        issues,
                        allow_empty=False,
                    )
                    if "produces" in raw_spec
                    else ()
                )

                if name_valid and languages and produces:
                    adapters[raw_name] = AdapterSpec(
                        name=raw_name,
                        languages=frozenset(languages),
                        requires=tuple(sorted(requires)),
                        produces=tuple(sorted(produces)),
                    )

    if issues:
        raise RegistryValidationError(issues, source=source)

    assert schema_version is not None
    return AdapterRegistry(schema_version=schema_version, adapters=adapters)


__all__ = [
    "SUPPORTED_REGISTRY_SCHEMA_VERSIONS",
    "validate_registry_data",
]
