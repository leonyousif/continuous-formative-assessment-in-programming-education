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


def _position_coords(text: str, position: int | None) -> tuple[int | None, int | None]:
    if not isinstance(text, str) or position is None or position < 0 or position > len(text):
        return None, None
    line = 1
    column = 1
    for index in range(position):
        ch = text[index]
        if ch in "\n\x85\u2028\u2029" or (
            ch == "\r" and (index + 1 >= len(text) or text[index + 1] != "\n")
        ):
            line += 1
            column = 1
        elif ch != "\uFEFF":
            column += 1
    return line, column


def _preview_scalar(value: str, max_length: int = 80) -> str:
    if len(value) > max_length:
        return repr(f"{value[: max_length - 3]}...")
    return repr(value)


def _format_reader_error(exc: Any) -> str:
    character = getattr(exc, "character", None)
    reason = getattr(exc, "reason", None)
    if isinstance(character, int) and not isinstance(character, bool):
        detail = f"unacceptable character #x{character:04x}"
        if reason:
            detail = f"{detail}: {reason}"
        return f"Malformed YAML syntax: {detail}"
    if isinstance(character, (bytes, bytearray)) and len(character) == 1:
        encoding = getattr(exc, "encoding", "unknown")
        detail = f"{encoding!r} codec cannot decode byte #x{character[0]:02x}"
        if reason:
            detail = f"{detail}: {reason}"
        return f"Malformed YAML syntax: {detail}"
    return f"Malformed YAML syntax: {exc}"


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

        def _invalid_scalar_error(
            self,
            node: Any,
            scalar_type: str,
            value: str,
            detail: str,
        ) -> _StrictYamlAbort:
            line, col = _mark_coords(getattr(node, "start_mark", None))
            clean_detail = detail.rstrip(".")
            return _StrictYamlAbort(
                ValidationIssue(
                    code=INVALID_YAML_DOCUMENT,
                    message=(
                        f"Invalid YAML {scalar_type} value {_preview_scalar(value)}: "
                        f"{clean_detail}."
                    ),
                    line=line,
                    column=col,
                )
            )

        def construct_scalar(self, node: Any) -> Any:
            if not isinstance(node, yaml_mod.ScalarNode):
                line, col = _mark_coords(getattr(node, "start_mark", None))
                node_kind = getattr(node, "id", type(node).__name__)
                raise _StrictYamlAbort(
                    ValidationIssue(
                        code=INVALID_YAML_DOCUMENT,
                        message=f"Expected a YAML scalar, got {node_kind}.",
                        line=line,
                        column=col,
                    )
                )
            return node.value

        def construct_yaml_bool(self, node: Any) -> bool:
            value = self.construct_scalar(node)
            normalized = value.lower()
            if normalized not in self.bool_values:
                raise self._invalid_scalar_error(
                    node,
                    "boolean",
                    value,
                    "expected a valid YAML boolean literal",
                )
            return self.bool_values[normalized]

        def construct_yaml_int(self, node: Any) -> int:
            value = self.construct_scalar(node)
            cleaned = value.replace("_", "")
            unsigned = cleaned[1:] if cleaned[:1] in "+-" else cleaned
            if not unsigned:
                raise self._invalid_scalar_error(
                    node,
                    "integer",
                    value,
                    "empty integer literal",
                )
            try:
                return super().construct_yaml_int(node)
            except ValueError as exc:
                raise self._invalid_scalar_error(node, "integer", value, str(exc)) from None

        def construct_yaml_float(self, node: Any) -> float:
            value = self.construct_scalar(node)
            cleaned = value.replace("_", "").lower()
            unsigned = cleaned[1:] if cleaned[:1] in "+-" else cleaned
            if not unsigned:
                raise self._invalid_scalar_error(
                    node,
                    "float",
                    value,
                    "empty float literal",
                )
            try:
                return super().construct_yaml_float(node)
            except (ValueError, OverflowError) as exc:
                raise self._invalid_scalar_error(node, "float", value, str(exc)) from None

        def construct_yaml_timestamp(self, node: Any) -> Any:
            value = self.construct_scalar(node)
            if self.timestamp_regexp.match(value) is None:
                raise self._invalid_scalar_error(
                    node,
                    "timestamp",
                    value,
                    "does not match YAML timestamp syntax",
                )
            try:
                return super().construct_yaml_timestamp(node)
            except ValueError as exc:
                raise self._invalid_scalar_error(node, "timestamp", value, str(exc)) from None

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
        "tag:yaml.org,2002:bool",
        _StrictSafeLoader.construct_yaml_bool,
    )
    _StrictSafeLoader.add_constructor(
        "tag:yaml.org,2002:int",
        _StrictSafeLoader.construct_yaml_int,
    )
    _StrictSafeLoader.add_constructor(
        "tag:yaml.org,2002:float",
        _StrictSafeLoader.construct_yaml_float,
    )
    _StrictSafeLoader.add_constructor(
        "tag:yaml.org,2002:timestamp",
        _StrictSafeLoader.construct_yaml_timestamp,
    )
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
    loader: Any = None

    try:
        loader = loader_cls(text)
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
    except yaml_mod.reader.ReaderError as exc:
        line, col = _position_coords(text, getattr(exc, "position", None))
        raise ConfigLoadError(
            [
                ValidationIssue(
                    code=YAML_SYNTAX_ERROR,
                    message=_format_reader_error(exc),
                    line=line,
                    column=col,
                )
            ],
            source=source,
        ) from None
    except yaml_mod.YAMLError as exc:
        line, col = _mark_coords(
            getattr(exc, "problem_mark", None) or getattr(exc, "context_mark", None)
        )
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
        if loader is not None:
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
