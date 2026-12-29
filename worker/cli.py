"""Command-line interface for validating assessment pipeline configurations."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys
from typing import TextIO

from worker.pipeline.errors import PipelineError
from worker.pipeline.models import ValidatedPipeline
from worker.pipeline.validator import default_registry_path, load_and_validate_pipeline


def format_validated_pipeline(pipeline: ValidatedPipeline) -> str:
    """Format a validated pipeline summary and deterministic execution layers."""
    worker_inputs = ", ".join(str(contract) for contract in pipeline.worker_inputs) or "(none)"
    lines = [
        f"Pipeline valid: {pipeline.pipeline_id} (revision {pipeline.revision})",
        f"Schema version: {pipeline.schema_version}",
        f"Language: {pipeline.language}",
        f"Fingerprint: {pipeline.fingerprint}",
        f"Worker inputs: {worker_inputs}",
        f"Tasks ({len(pipeline.tasks)}):",
    ]
    for task_name in pipeline.execution_order:
        task = pipeline.tasks[task_name]
        deps = ", ".join(task.depends_on) if task.depends_on else "(none)"
        reqs = (
            ", ".join(f"{binding.contract} <- {binding.source_label}" for binding in task.input_bindings)
            if task.input_bindings
            else "(none)"
        )
        prods = ", ".join(str(contract) for contract in task.produces)
        lines.append(f"  - {task.name} [adapter: {task.adapter}, layer {task.layer}]")
        lines.append(f"      depends_on: {deps}")
        lines.append(f"      requires: {reqs}")
        lines.append(f"      produces: {prods}")

    lines.append(f"Execution layers ({len(pipeline.execution_layers)}):")
    for index, layer in enumerate(pipeline.execution_layers, start=1):
        lines.append(f"  Layer {index}: {', '.join(layer)}")

    lines.append(f"Topological order: {' -> '.join(pipeline.execution_order)}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the worker CLI."""
    parser = argparse.ArgumentParser(
        prog="python -m worker",
        description="Validate declarative YAML assessment pipelines and resolve DAG execution layers.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a pipeline YAML file against an adapter contract registry.",
    )
    validate_parser.add_argument(
        "pipeline",
        type=Path,
        help="Path to the pipeline YAML file to validate.",
    )
    validate_parser.add_argument(
        "-r",
        "--registry",
        type=Path,
        default=default_registry_path(),
        help="Path to the adapter contract registry YAML (defaults to bundled v1 registry).",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the CLI and return a POSIX exit status code."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        try:
            validated = load_and_validate_pipeline(args.pipeline, registry=args.registry)
        except PipelineError as exc:
            print(exc.format_report(), file=err)
            return 1
        print(format_validated_pipeline(validated), file=out)
        return 0

    parser.error(f"Unknown command: {args.command}")  # pragma: no cover
    return 2


if __name__ == "__main__":
    sys.exit(main())
