# Assessment Worker — Pipeline Validation

Standalone Python component for loading, validating, and deterministically resolving declarative YAML assessment pipelines against a metadata-only adapter contract registry.

This package establishes the validated DAG foundation for the Thesis B university-hosted assessment worker. It performs static configuration, dependency, and data-contract validation only; it does not execute assessment tools, pull jobs from Moodle, or schedule runtime tasks.

## Architecture and responsibilities

The core logic lives under [`worker/pipeline/`](pipeline/) and is usable independently of the CLI.

```mermaid
flowchart LR
    P[Pipeline YAML] --> L[loader.py]
    R[Adapter Registry YAML] --> L
    L --> S[schema.py]
    L --> C[contracts.py]
    S --> V[validator.py]
    C --> V
    V --> G[graph.py]
    G --> M[models.py]
    V -.-> E[errors.py]
    M --> CLI[cli.py]
    E --> CLI
```

| Module | Responsibility |
| --- | --- |
| [`pipeline/loader.py`](pipeline/loader.py) | Safe single-document YAML loading using a strict `PyYAML` `SafeLoader` subclass that rejects duplicate keys, unsafe or custom tags, merge keys, non-scalar keys, and recursive aliases. |
| [`pipeline/models.py`](pipeline/models.py) | Immutable dataclasses (`ContractRef`, `AdapterSpec`, `AdapterRegistry`, `TaskSpec`, `PipelineSpec`, `InputBinding`, `ValidatedTask`, `ValidatedPipeline`) with graph query helpers (`dependencies_of`, `dependents_of`, `ancestors_of`, `descendants_of`, `independent_tasks`, `are_independent`). |
| [`pipeline/contracts.py`](pipeline/contracts.py) | Schema validation for the metadata-only adapter contract registry (`schema_version: 1`) and versioned contract parsing. |
| [`pipeline/schema.py`](pipeline/schema.py) | Schema, type, and identifier validation for declarative pipeline definitions (`schema_version: 1`). |
| [`pipeline/graph.py`](pipeline/graph.py) | Adapter lookup, language compatibility checks, missing/self dependency checks, direct-dependency contract binding, cycle detection, and deterministic layer resolution via `graphlib.TopologicalSorter`. |
| [`pipeline/errors.py`](pipeline/errors.py) | Structured `ValidationIssue` records, stable error codes, and `PipelineError` subclasses (`ConfigLoadError`, `RegistryValidationError`, `PipelineValidationError`). |
| [`pipeline/validator.py`](pipeline/validator.py) | High-level public API (`load_adapter_registry`, `validate_pipeline_data`, `validate_pipeline_text`, `load_and_validate_pipeline`). |
| [`cli.py`](cli.py) / [`__main__.py`](__main__.py) | Command-line interface for validating pipeline files and displaying deterministic execution layers. |

## Installation

Worker dependencies are declared separately in [`requirements.txt`](requirements.txt) so the repository's existing standard-library offline runner (`python -B scripts/check.py`) continues to work without installing third-party packages.

From the repository root with Python 3.10+ (tested on Python 3.14):

```sh
python -m pip install -r worker/requirements.txt
```

Only `PyYAML>=6.0,<7` is required. All graph resolution, validation, CLI parsing, and unit tests use the Python standard library.

## Configuration format

Bundled v1 pipeline examples live in [`config/pipelines/processing.yaml`](config/pipelines/processing.yaml) and [`config/pipelines/python.yaml`](config/pipelines/python.yaml).

```yaml
schema_version: 1
pipeline_id: processing
revision: 1
language: processing

tasks:
  validate:
    adapter: processing_validator
    depends_on: []
  zita:
    adapter: zita
    depends_on: [validate]
  metrics:
    adapter: processing_metrics
    depends_on: [validate]
  derived_rules:
    adapter: majordomo_rules
    depends_on: [zita]
```

### Pipeline schema rules (v1)

- **Top-level fields (all required, no extras allowed):**
  - `schema_version`: positive integer equal to `1` (booleans are rejected).
  - `pipeline_id`: lowercase identifier matching `^[a-z][a-z0-9_-]*$`.
  - `revision`: positive integer (`>= 1`).
  - `language`: lowercase language identifier matching `^[a-z][a-z0-9_-]*$`.
  - `tasks`: non-empty mapping of task name to task definition.
- **Task fields (all required, no extras allowed):**
  - `adapter`: registered adapter identifier matching `^[a-z][a-z0-9_-]*$`.
  - `depends_on`: list of unique direct prerequisite task names (`[]` for root tasks).
- **Security constraints:** YAML files are parsed as plain data only. Arbitrary YAML tags (including `!!python/*`), merge keys (`<<`), recursive aliases, duplicate keys, executable command fields, and dynamic Python import paths are rejected.
- **Declaration order independence:** Reordering tasks or `depends_on` entries in YAML does not change dependency semantics, execution layers, topological order, or the canonical pipeline fingerprint.

## Adapter contract metadata

The bundled v1 registry is [`config/adapter_contracts.yaml`](config/adapter_contracts.yaml). In this component, the registry stores metadata only; executable adapter implementations will be introduced in later branches.

```yaml
schema_version: 1
adapters:
  processing_validator:
    languages: [processing]
    requires: [submission.files.v1]
    produces: [processing.source.v1]
```

### Contract matching rules

- Every contract reference has the form `<name>.v<positive-int>` (for example, `zita.analysis.v1` or `python.ast_metrics.v1`). Both contract name and version must match exactly.
- The worker supplies `submission.files.v1` as the initial input for a verified submission.
- Every other required input contract must be produced by **exactly one** compatible **direct** dependency listed in `depends_on`:
  - **Missing producer or transitive-only dependency:** rejected (`MISSING_INPUT_CONTRACT` or `INCOMPATIBLE_CONTRACT_TYPE`).
  - **Version mismatch** (same contract name, different version): rejected (`INCOMPATIBLE_CONTRACT_VERSION`), including mismatches against `submission.files.v1`.
  - **Multiple direct producers** (or a direct dependency also producing `submission.files.v1`): rejected (`AMBIGUOUS_INPUT_PRODUCER`).
- Extra direct dependencies that do not supply a required contract are allowed as explicit ordering constraints as long as all required contracts have a unique compatible producer.

## CLI usage

Run from the repository root using either `python -m worker` or `python -m worker.cli`:

```sh
python -B -m worker validate worker/config/pipelines/processing.yaml
python -B -m worker validate worker/config/pipelines/python.yaml
python -B -m worker validate path/to/pipeline.yaml --registry path/to/adapter_contracts.yaml
```

If `--registry` is omitted, the bundled [`config/adapter_contracts.yaml`](config/adapter_contracts.yaml) is used.

- **Exit code `0`:** pipeline is valid; prints a readable validation summary, resolved input bindings, execution layers, and deterministic topological order to `stdout`.
- **Exit code `1`:** configuration load, registry validation, or pipeline validation failed; prints structured error codes, paths/line numbers, and actionable diagnostics to `stderr`.
- **Exit code `2`:** invalid command-line arguments.

### Using the Python API directly

```python
from worker.pipeline import load_adapter_registry, load_and_validate_pipeline

registry = load_adapter_registry()
validated = load_and_validate_pipeline("worker/config/pipelines/processing.yaml", registry)

print(validated.execution_layers)          # (('validate',), ('metrics', 'zita'), ('derived_rules',))
print(validated.independent_tasks("zita")) # ('metrics',)
print(validated.task("derived_rules").producer_for("zita.analysis.v1"))  # 'zita'
```

In-memory Python dictionaries can also be validated without reading YAML files via `validate_registry_data(...)` and `validate_pipeline_data(...)`.

## Testing

Automated test suites reside on the `testing` integration branch. From a `testing` checkout at the repository root, run the worker unit tests explicitly:

```sh
python -B -m unittest discover -s worker/tests -v
```

Run the repository's standard-library offline regression suite (38 tests and 20 archive integrity checks) and documentation link checker:

```sh
python -B scripts/check.py
python -B scripts/check_docs.py
```

## Adding a pipeline

1. **Reuse existing adapters:** Create a new v1 pipeline YAML file under [`config/pipelines/`](config/pipelines/) (or any path) referencing registered adapters that support the pipeline's `language`.
2. **Introduce a new language or adapter metadata:** Add metadata entries under `adapters:` in an adapter contract registry YAML specifying `languages`, `requires`, and `produces`. No changes to the validation engine are required.
3. **Validate with the CLI:**

```sh
python -B -m worker validate path/to/new_pipeline.yaml --registry path/to/registry.yaml
```

## Validation limitations

- **Static configuration checks only:** Validation confirms YAML safety, schema structure, adapter language support, DAG acyclicity, and contract name/version compatibility. It does not execute adapters, inspect real student files, or verify runtime tool installation.
- **No payload schema inspection yet:** Data contracts identify typed, versioned artifact names (such as `zita.analysis.v1`) rather than validating runtime JSON field schemas. Runtime payload validators belong to the future adapter execution branches.
- **Single-cycle reporting per pass:** When a pipeline contains multiple disconnected dependency cycles, `graphlib.TopologicalSorter` reports one canonical cycle per validation pass alongside all other collected adapter, dependency, and contract errors.
- **No runtime scheduling or skipping:** Execution layers identify mutually independent tasks that may run concurrently in a future executor, but concurrency limits, claim freshness checks, retries, and dependency-aware skipping are implemented in subsequent Thesis B branches.
