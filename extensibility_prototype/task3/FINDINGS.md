# Task 3 findings

Completed on 27 October 2026 (Australia/Sydney). This is a standalone proof over synthetic Task 2 records. It supports a bounded metric and presentation addition through a documented interface; live Moodle integration was not exercised.

## Demonstrated addition

The frozen baseline had one metric (code lines), one scalar presenter and a reusable registry/host. Its **12 baseline tests passed before the depth extension existed**, as recorded by the timestamped archive manifest. The extension adds an extractor for Majordomo's existing `max_nesting_depth` value and a separately registered table presenter. The only changed frozen source file is the explicit entry in `prototype/configuration.py`; the new production files are the extension module and package marker. The frozen core, baseline definition, renderer and baseline output remain byte-for-byte unchanged. This demonstrates adding a capability through the interface, rather than adding a special case to the host.

## Correctness and regressions

The final suite has **23 passing tests**. Separate reconciliation verifies **40 metric values** over four fixtures and all four source hashes. Recorded depths are a1=1, a2=3, b1=1 and invalid=1. Eleven calculator scenarios pass through the registered extension, covering zero, nested blocks, comments, strings, characters, initializer braces and malformed source. Tests also cover duplicate registrations, incompatible versions/presenters, exception handling, escaping, missing/invalid values, state handling and unchanged baseline cards/rules/inputs.

The five captured bindings retain explicit identities and source references, including the same source in two assignments and two distinct attempts for the same student. Waiting/processing are clearly simulated lifecycle variants with no metric value. The invalid-source result retains a provisional depth; it is not promoted to a successful analysis. Synthetic zero/missing examples are separate from the captured attempts.

At verification time, **12 captured files** and **102 protected original files** match their recorded hashes. The protected set includes Task 2 code/evidence outside runtime/vendor/cache, the relevant original source files and the canonical report pair. This does not audit every file in the original repositories, but none of this task's writes target them. Source drift relative to Task 2 provenance was zero before calculator loading.

Automated browser preview was blocked by its local-file protocol policy. No bypass was attempted. Static HTML checks confirm balanced structure, correct metric counts, association/state text and escaped data. Browser layout and interactive disclosure behavior remain visually unverified; the self-contained HTML files are available for local inspection.

## Retained calculator limits

The calculation counts brace nesting, including function, class and initializer braces. It is not equivalent to control-flow nesting, a rubric score or evidence of learning. Strings, character literals and comments are handled heuristically. Unclosed braces still produce a value; unmatched closing braces clamp the running depth to zero. Empty source returns zero.

An observed limitation is preserved explicitly: in `void f(){ String s="\\"; if(true){ } }`, a closing quote preceded by an even run of backslashes is treated as escaped because the calculator checks only the immediately preceding character. The subsequent block is ignored; the recorded heuristic depth is 1, while manually counting braces outside that string gives 2. This is a source-level heuristic example, not an independently executed parser verdict. Exact input text and output are in `evidence/verification.json`. The compatibility check expects the existing calculator output; it does not certify Java lexical correctness or repair the algorithm.

## Observed effort and changes

| Phase | Observed seconds |
| --- | ---: |
| core_and_baseline | 126.08 |
| extension_module_and_registration | 79.91 |
| evaluation_documentation_and_delivery | 338.07 |

These intervals are agent-session wall time, including thinking, commands and review, not human hours. The core phase starts at the observed clock read before inspection/authoring, rather than at the later input-copy command. The extension phase includes the module, explicit registration and extension tests. Evaluation/reporting is recorded separately. No general maintainability, developer productivity or effort-ceiling conclusion follows from one case by one agent already familiar with the context.

Outside the extension directory, the production change is one registration entry. New tests, verification/measurement tools, documentation and evidence are additional task-local work and are not hidden as zero extension effort. No runtime dependency was installed. No test or implementation failure needed correction in the recorded passing runs; the effort log's start boundary was corrected from capture time to the earlier observed session start, and that correction is retained by the phase-closing script. The failed browser preview is recorded separately as an execution limitation.

## Local overhead

Numbers below are **microseconds per in-memory workload**, not per student. Registration builds both definitions; extraction/rendering process seven contexts and two metrics (14 observations/cards). The combined workload registers, extracts and renders. All direct/registered observations and HTML strings were checked equal before timing.

| Stage | Registry median (µs) | Direct median (µs) | Paired delta median (µs) | Paired delta p05–p95 (µs) |
| --- | ---: | ---: | ---: | ---: |
| combined_register_extract_render | 76.579 | 69.609 | 6.438 | -0.445 to 17.011 |
| extraction_7_records_2_metrics | 17.801 | 16.924 | 0.909 | -1.924 to 3.139 |
| registration | 8.127 | 3.584 | 4.538 | 3.804 to 6.223 |
| rendering_14_cards | 49.670 | 48.086 | 1.474 | -3.610 to 9.659 |

Method: 31 paired samples, 200 workload iterations per timed batch, 30 warm-up calls per path, alternating measurement order and disabled cyclic garbage collection during each stage. The comparator bypasses registration validation/registry method dispatch while calling the same observation and HTML body/host functions. Imports are warm and definition construction is included in registration. Raw batch-average samples, standard deviations and ranges are retained in `evidence/benchmark.json`; the percentile interval is descriptive, not a confidence interval, and negative deltas reflect timing noise.

These small local measurements isolate registry wrapper cost. They exclude I/O, source validation/freezing, calculator execution, cold imports, browser rendering, Moodle and scheduled waiting. They establish no production latency, throughput, significant speed advantage or acceptable overhead threshold.

## Reproduction and boundary

See `README.md` for commands and `INTERFACE.md` for the provisional version-1 API. The present contract supports non-negative integer source metrics and synchronous trusted Python/HTML extensions. It has no remote API, persistent storage, sandbox or timeout enforcement. Exceptions are handled, but a hanging/malicious extension is outside this proof.

This case supports metric/presentation extensibility only. It does not establish arbitrary assessment-tool/language support, a Moodle plugin, participant understanding, educational benefit, complete game-behaviour verification, numeric rubric scoring or a scheduling improvement. Methodology consolidation remains the report-owning task's work.
