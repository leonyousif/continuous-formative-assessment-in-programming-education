"""Structured error types and formatting for pipeline validation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# Configuration loading errors
CONFIG_READ_ERROR = "CONFIG_READ_ERROR"
DEPENDENCY_MISSING = "DEPENDENCY_MISSING"
YAML_SYNTAX_ERROR = "YAML_SYNTAX_ERROR"
DUPLICATE_YAML_KEY = "DUPLICATE_YAML_KEY"
UNSAFE_YAML_CONSTRUCT = "UNSAFE_YAML_CONSTRUCT"
INVALID_YAML_DOCUMENT = "INVALID_YAML_DOCUMENT"

# Schema and registry errors
MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
UNSUPPORTED_SCHEMA_VERSION = "UNSUPPORTED_SCHEMA_VERSION"
UNEXPECTED_FIELD = "UNEXPECTED_FIELD"
INVALID_FIELD_TYPE = "INVALID_FIELD_TYPE"
INVALID_FIELD_VALUE = "INVALID_FIELD_VALUE"
INVALID_IDENTIFIER = "INVALID_IDENTIFIER"
INVALID_CONTRACT_FORMAT = "INVALID_CONTRACT_FORMAT"
DUPLICATE_LIST_ENTRY = "DUPLICATE_LIST_ENTRY"
EMPTY_REGISTRY = "EMPTY_REGISTRY"
EMPTY_PIPELINE = "EMPTY_PIPELINE"

# Graph and contract validation errors
UNKNOWN_ADAPTER = "UNKNOWN_ADAPTER"
UNSUPPORTED_ADAPTER_LANGUAGE = "UNSUPPORTED_ADAPTER_LANGUAGE"
MISSING_DEPENDENCY = "MISSING_DEPENDENCY"
SELF_DEPENDENCY = "SELF_DEPENDENCY"
CIRCULAR_DEPENDENCY = "CIRCULAR_DEPENDENCY"
MISSING_INPUT_CONTRACT = "MISSING_INPUT_CONTRACT"
AMBIGUOUS_INPUT_PRODUCER = "AMBIGUOUS_INPUT_PRODUCER"
INCOMPATIBLE_CONTRACT_VERSION = "INCOMPATIBLE_CONTRACT_VERSION"
INCOMPATIBLE_CONTRACT_TYPE = "INCOMPATIBLE_CONTRACT_TYPE"


@dataclass(frozen=True)
class ValidationIssue:
    """A single actionable configuration, schema, graph, or contract error."""

    code: str
    message: str
    path: str | None = None
    line: int | None = None
    column: int | None = None

    def format(self) -> str:
        """Return a readable single-line representation of the issue."""
        location_parts: list[str] = []
        if self.path:
            location_parts.append(self.path)
        if self.line is not None:
            pos = f"line {self.line}"
            if self.column is not None:
                pos = f"{pos}, col {self.column}"
            if location_parts:
                location_parts[-1] = f"{location_parts[-1]} ({pos})"
            else:
                location_parts.append(pos)
        if location_parts:
            return f"[{self.code}] {location_parts[0]}: {self.message}"
        return f"[{self.code}] {self.message}"


class PipelineError(Exception):
    """Base exception for pipeline and registry loading or validation errors."""

    label: str = "Pipeline error"

    def __init__(
        self,
        issues: Sequence[ValidationIssue],
        source: str | None = None,
    ) -> None:
        issue_tuple = tuple(issues)
        if not issue_tuple:
            raise ValueError("PipelineError requires at least one ValidationIssue.")
        self._issues = issue_tuple
        self._source = source
        super().__init__(self.format_report())

    @property
    def issues(self) -> tuple[ValidationIssue, ...]:
        """Immutable sequence of structured validation issues."""
        return self._issues

    @property
    def source(self) -> str | None:
        """Optional file path or label identifying the source document."""
        return self._source

    @property
    def codes(self) -> tuple[str, ...]:
        """Tuple of error codes in reported order."""
        return tuple(issue.code for issue in self._issues)

    def format_report(self) -> str:
        """Render a multi-line human-readable error report."""
        count = len(self._issues)
        noun = "error" if count == 1 else "errors"
        source_suffix = f" for '{self._source}'" if self._source else ""
        lines = [f"{self.label}{source_suffix} ({count} {noun}):"]
        for issue in self._issues:
            lines.append(f"  - {issue.format()}")
        return "\n".join(lines)


class ConfigLoadError(PipelineError):
    """Raised when a YAML configuration cannot be read or safely parsed."""

    label = "Configuration load failed"


class RegistryValidationError(PipelineError):
    """Raised when an adapter contract registry is invalid."""

    label = "Adapter registry validation failed"


class PipelineValidationError(PipelineError):
    """Raised when a pipeline definition fails schema, graph, or contract checks."""

    label = "Pipeline validation failed"


__all__ = [
    "AMBIGUOUS_INPUT_PRODUCER",
    "CIRCULAR_DEPENDENCY",
    "CONFIG_READ_ERROR",
    "ConfigLoadError",
    "DEPENDENCY_MISSING",
    "DUPLICATE_LIST_ENTRY",
    "DUPLICATE_YAML_KEY",
    "EMPTY_PIPELINE",
    "EMPTY_REGISTRY",
    "INCOMPATIBLE_CONTRACT_TYPE",
    "INCOMPATIBLE_CONTRACT_VERSION",
    "INVALID_CONTRACT_FORMAT",
    "INVALID_FIELD_TYPE",
    "INVALID_FIELD_VALUE",
    "INVALID_IDENTIFIER",
    "INVALID_YAML_DOCUMENT",
    "MISSING_DEPENDENCY",
    "MISSING_INPUT_CONTRACT",
    "MISSING_REQUIRED_FIELD",
    "PipelineError",
    "PipelineValidationError",
    "RegistryValidationError",
    "SELF_DEPENDENCY",
    "UNEXPECTED_FIELD",
    "UNKNOWN_ADAPTER",
    "UNSAFE_YAML_CONSTRUCT",
    "UNSUPPORTED_ADAPTER_LANGUAGE",
    "UNSUPPORTED_SCHEMA_VERSION",
    "ValidationIssue",
    "YAML_SYNTAX_ERROR",
]
