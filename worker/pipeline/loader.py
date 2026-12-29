"""Safe YAML configuration loader with duplicate-key and unsafe-tag rejection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from worker.pipeline.errors import (
    CONFIG_READ_ERROR,
    DEPENDENCY_MISSING,
    DUPLICATE_YAML_KEY,
    INVALID_YAML_DOCUMENT,
    UNSAFE_YAML_CONSTRUCT,
    YAML_SYNTAX_ERROR,
    ConfigLoadError,
    ValidationIssue,
)

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only when PyYAML is absent
    yaml = None  # type: ignore[assignment]

_MAX_YAML_NODES = 10_000
_ALLOWED_YAML_TAGS = frozenset(
    {
        "tag:yaml.org,2002:null",
        "tag:yaml.org,2002:bool",
        "tag:yaml.org,2002:int",
        "tag:yaml.org,2002:float",
        "tag:yaml.org,2002:str",
        "tag:yaml.org,2002:seq",
        "tag:yaml.org,2002:map",
        "tag:yaml.org,2002:timestamp",
    }
)


class _StrictYamlAbort(Exception):
    """Internal exception carrying a structured ValidationIssue during YAML parsing."""

    def __init__(self, issue: ValidationIssue) -> None:
        self.issue = issue
        super().__init__(issue.format())


def _require_yaml() -> Any:
    if yaml is None:
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=DEPENDENCY_MISSING,
                    message=(
                        "PyYAML is required to load YAML pipeline configurations. "
                        "Install worker dependencies with: "
                        "python -m pip install -r worker/requirements.txt"
                    ),
                )
            ]
        )
    return yaml


def _mark_coords(mark: Any) -> tuple[int | None, int | None]:
    if mark is None:
        return None, None
    return int(mark.line) + 1, int(mark.column) + 1


def _build_strict_loader_class(yaml_mod: Any) -> type:
    class _StrictSafeLoader(yaml_mod.SafeLoader):
        """SafeLoader that rejects duplicate mapping keys, unsafe tags, and recursion."""

        def __init__(self, stream: str) -> None:
            super().__init__(stream)
            self.duplicate_issues: list[ValidationIssue] = []
            self._constructing: set[int] = set()
            self._node_count: int = 0

        def construct_object(self, node: Any, deep: bool = False) -> Any:
            self._node_count += 1
            if self._node_count > _MAX_YAML_NODES:
                line, col = _mark_coords(getattr(node, "start_mark", None))
                raise _StrictYamlAbort(
                    ValidationIssue(
                        code=UNSAFE_YAML_CONSTRUCT,
                        message=(
                            f"YAML document exceeds maximum allowed node limit ({_MAX_YAML_NODES})."
                        ),
                        line=line,
                        column=col,
                    )
                )

            node_id = id(node)
            if node_id in self._constructing:
                line, col = _mark_coords(getattr(node, "start_mark", None))
                raise _StrictYamlAbort(
                    ValidationIssue(
                        code=UNSAFE_YAML_CONSTRUCT,
                        message="Recursive YAML aliases are not allowed.",
                        line=line,
                        column=col,
                    )
                )

            tag = getattr(node, "tag", None)
            if tag not in _ALLOWED_YAML_TAGS:
                line, col = _mark_coords(getattr(node, "start_mark", None))
                raise _StrictYamlAbort(
                    ValidationIssue(
                        code=UNSAFE_YAML_CONSTRUCT,
                        message=(
                            f"Unsupported or unsafe YAML tag {tag!r}. "
                            "Only plain YAML data structures are permitted."
                        ),
                        line=line,
                        column=col,
                    )
                )

            self._constructing.add(node_id)
            try:
                return super().construct_object(node, deep=deep)
            finally:
                self._constructing.discard(node_id)

        def construct_yaml_map(self, node: Any) -> dict[Any, Any]:
            return self.construct_mapping(node, deep=True)

        def construct_yaml_seq(self, node: Any) -> list[Any]:
            return self.construct_sequence(node, deep=True)

        def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
            if not isinstance(node, yaml_mod.MappingNode):
                line, col = _mark_coords(getattr(node, "start_mark", None))
                raise _StrictYamlAbort(
                    ValidationIssue(
                        code=INVALID_YAML_DOCUMENT,
                        message="Expected a YAML mapping.",
                        line=line,
                        column=col,
                    )
                )

            mapping: dict[Any, Any] = {}
            seen_keys: dict[tuple[type, Any], tuple[int | None, int | None]] = {}

            for key_node, value_node in node.value:
                if not isinstance(key_node, yaml_mod.ScalarNode):
                    line, col = _mark_coords(getattr(key_node, "start_mark", None))
                    raise _StrictYamlAbort(
                        ValidationIssue(
                            code=UNSAFE_YAML_CONSTRUCT,
                            message="Complex (non-scalar) YAML mapping keys are not allowed.",
                            line=line,
                            column=col,
                        )
                    )

                key = self.construct_object(key_node, deep=deep)
                key_identity = (type(key), key)
                key_line, key_col = _mark_coords(getattr(key_node, "start_mark", None))

                if key_identity in seen_keys:
                    first_line, _ = seen_keys[key_identity]
                    first_hint = f" (first defined on line {first_line})" if first_line else ""
                    self.duplicate_issues.append(
                        ValidationIssue(
                            code=DUPLICATE_YAML_KEY,
                            message=f"Duplicate YAML key {key!r}{first_hint}.",
                            line=key_line,
                            column=key_col,
                        )
                    )
                elif key in mapping:
                    raise _StrictYamlAbort(
                        ValidationIssue(
                            code=INVALID_YAML_DOCUMENT,
                            message=(
                                f"YAML key {key!r} collides with an existing key of another type; "
                                "quote string keys explicitly."
                            ),
                            line=key_line,
                            column=key_col,
                        )
                    )
                else:
                    seen_keys[key_identity] = (key_line, key_col)

                # Always construct the value node so nested duplicates and unsafe tags are checked.
                value = self.construct_object(value_node, deep=deep)
                mapping[key] = value

            return mapping

    _StrictSafeLoader.add_constructor(
        "tag:yaml.org,2002:map",
        _StrictSafeLoader.construct_yaml_map,
    )
    _StrictSafeLoader.add_constructor(
        "tag:yaml.org,2002:seq",
        _StrictSafeLoader.construct_yaml_seq,
    )
    return _StrictSafeLoader


def load_yaml_text(text: str, source: str = "<string>") -> dict[str, Any]:
    """Safely parse a single YAML mapping document from text."""
    yaml_mod = _require_yaml()
    loader_cls = _build_strict_loader_class(yaml_mod)
    loader = loader_cls(text)

    try:
        data = loader.get_single_data()
    except _StrictYamlAbort as exc:
        raise ConfigLoadError([exc.issue], source=source) from None
    except yaml_mod.composer.ComposerError as exc:
        line, col = _mark_coords(getattr(exc, "problem_mark", None))
        problem = getattr(exc, "problem", str(exc))
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=INVALID_YAML_DOCUMENT,
                    message=f"Invalid YAML document structure: {problem}",
                    line=line,
                    column=col,
                )
            ],
            source=source,
        ) from None
    except yaml_mod.constructor.ConstructorError as exc:
        line, col = _mark_coords(getattr(exc, "problem_mark", None))
        problem = getattr(exc, "problem", str(exc))
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=UNSAFE_YAML_CONSTRUCT,
                    message=f"Disallowed YAML construct: {problem}",
                    line=line,
                    column=col,
                )
            ],
            source=source,
        ) from None
    except yaml_mod.YAMLError as exc:
        line, col = _mark_coords(getattr(exc, "problem_mark", None))
        problem = getattr(exc, "problem", None) or str(exc)
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=YAML_SYNTAX_ERROR,
                    message=f"Malformed YAML syntax: {problem}",
                    line=line,
                    column=col,
                )
            ],
            source=source,
        ) from None
    finally:
        loader.dispose()

    if loader.duplicate_issues:
        raise ConfigLoadError(loader.duplicate_issues, source=source)

    if data is None:
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=INVALID_YAML_DOCUMENT,
                    message="YAML document is empty; expected a top-level mapping.",
                )
            ],
            source=source,
        )

    if not isinstance(data, dict):
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=INVALID_YAML_DOCUMENT,
                    message=(
                        f"Expected a top-level YAML mapping, got {type(data).__name__}."
                    ),
                )
            ],
            source=source,
        )

    return data


def load_yaml_file(path: str | Path) -> dict[str, Any]:
    """Read a UTF-8 YAML file from disk and parse it safely."""
    file_path = Path(path)
    source = str(file_path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=CONFIG_READ_ERROR,
                    message=f"Could not read configuration file: {exc.strerror or exc}",
                )
            ],
            source=source,
        ) from None
    except UnicodeDecodeError as exc:
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=CONFIG_READ_ERROR,
                    message=f"Configuration file is not valid UTF-8 text: {exc.reason}",
                )
            ],
            source=source,
        ) from None

    return load_yaml_text(text, source=source)


__all__ = ["load_yaml_file", "load_yaml_text"]
