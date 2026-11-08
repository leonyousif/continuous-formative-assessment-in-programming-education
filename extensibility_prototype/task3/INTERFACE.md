# Provisional Python interface, version 1

This is an in-process extension boundary over Task 2's captured result envelope. `API_VERSION = 1` is the input-contract version. Definition versions identify a particular metric/presenter implementation; only one registration per identifier is allowed in a registry, with no automatic migration, version negotiation or side-by-side implementation selection.

## Input and result association

`context_from_envelope(envelope, bindings, source_records)` accepts Task 2's fields `schema_version`, `binding_key`, `identity`, `state` and `result`. Bindings and original results come from separately captured, checksummed Task 2 records. The loader checks the full identity, content hash and original result equality. Source errors cannot be relabelled as final available results. A result is copied and recursively frozen before extraction.

The complete identity contains course, course module, assignment, user, submission, zero-based attempt and source modification timestamp. UI attempts are shown as one-based labels. The content hash follows Majordomo's sorted-file concatenation. `source_result_ref` is SHA-256 over canonical JSON of the entire original result; `envelope_ref` also binds identity and state. These local references prevent accidental conflation of identical sources across assignments; they do not authenticate remote callers or enforce server-side concurrency.

`Context` carries contract version, assessment and source-analysis states, immutable identity, content hash, source-result/envelope references and immutable source result. No extractor is permitted to mutate its nested dictionaries/lists through this interface. Trusted Python code can still access the filesystem or process; this is not a sandbox.

## Registration API

`Registry.register_metric(MetricDefinition(...))` takes:

| Field | Meaning |
| --- | --- |
| `identifier`, `version` | Stable namespaced identifier; positive implementation version |
| `label`, `units` | User-facing name and actual measurement unit |
| `counting_basis` | Source scope/denominator; here one concatenated submission |
| `provenance` | Original calculator/result location, version and checksum |
| `explanation` | Interpretation and limits of the measure |
| `input_contract_version` | Required envelope contract; must equal 1 |
| `extract(context)` | Return the existing non-negative integer count or `None` |

Identifiers match `[a-z][a-z0-9_.]*`. Duplicate identifiers, incomplete metadata, nonpositive definition versions, unsupported contract versions and non-callables are rejected with `Incompatible`. This bounded v1 does not support floats, text, distributions or arbitrary score types; those need an explicitly revised contract and checks.

`Registry.register_presentation(PresentationDefinition(identifier, version, metric_ids, render))` declares the registered metric identifiers it accepts. Unknown metric references and duplicate presentation identifiers are rejected. `render(metric_definition, observation)` returns trusted HTML body text. `Registry.render(metric_id, presentation_id, observation)` rejects a mismatched pairing. The host always adds the metric's label, units, counting basis, explanation and provenance; a presenter supplies only its body. Presenters must escape every data-derived value. The supplied presenters do so and are tested against injected markup. This is not a general HTML sanitizer for arbitrary extension code.

`Registry.observe(metric_id, context)` returns an immutable `MetricObservation` containing metric identifier/version, integer value or missing reason, both assessment states, complete identity, content hash, both references and a provisional flag.

| State or condition | Observation and display |
| --- | --- |
| Waiting / processing | Extractor is not called; value is absent and status is shown |
| Available | Existing value is preserved, including zero |
| Error | Existing value may be retained, visibly provisional |
| Missing metric / `None` | Absent value with explicit source-unavailable reason |
| Negative, Boolean, float or text count | Absent value with invalid-value reason |
| Extractor raises an exception | Absent value with exception class; private message is omitted |
| Presenter raises / returns non-string | Host renders explicit presentation-unavailable message |

There is no conversion between unavailable and zero, no automatic score or pass/fail classification, and no cross-attempt aggregation. A renderer cannot supply a final metric while waiting/processing because the host observation has no value. Extensions remain trusted code and must respect this convention rather than invent a replacement number.

## Add another bounded count/presenter

1. Create an extension module with pure `extract(context)` and `render(metric, observation)` functions, plus `register(registry)` declaring both definitions.
2. Add `(module_path, metric_identifier, presentation_identifier)` to `EXTENSIONS` in `prototype/configuration.py`. Declare presentation compatibility by metric identifier; change metric/presentation versions when their meaning changes, and revise the input contract explicitly if required. No core branch should depend on the new identifier.
3. Add known-value, missing/zero/state, association, escaping and compatibility checks. Reconcile calculations with a pinned source implementation. Run the baseline checks and document any core changes honestly.

The actual case follows these steps using `majordomo.max_nesting_depth` and `prototype.brace_depth_table`. It reads a pre-existing value rather than recomputing it in production. `scripts/verify.py` separately checks the pinned calculator; it does not silently substitute a new algorithm. The presentation and extraction contracts prove only this bounded addition, not an arbitrary tool or language adapter.
