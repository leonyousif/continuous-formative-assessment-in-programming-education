"""Summarise measured evidence without claiming unmeasured outcomes."""
from datetime import datetime, timezone
import json
import re

from prototype.demo import ROOT
from scripts.capture_inputs import write_json
from scripts.run_output import run_dir


def run():
    evidence = ROOT / 'evidence'
    verification = json.loads((evidence / 'verification.json').read_text())
    benchmark = json.loads((evidence / 'benchmark.json').read_text())
    test_log = (evidence / 'unit-tests.log').read_text(encoding='utf-8-sig')
    match = re.search(r'Ran (\d+) tests', test_log)
    if match is None or '\nOK' not in test_log:
        raise RuntimeError('A passing recorded unit-test run is required')
    test_count = int(match.group(1))
    limitation_source = next(case['source'] for case in verification['calculator_cases']
                             if case['case'] == 'even_backslash_quote_limitation')
    effort = json.loads((evidence / 'effort.json').read_text())
    if not any(p['phase'] == 'evaluation_documentation_and_delivery' for p in effort['phases']):
        effort['phases'].append({'phase': 'evaluation_documentation_and_delivery',
                                 'started_at_utc': effort['phases'][-1]['ended_at_utc'],
                                 'ended_at_utc': datetime.now(timezone.utc).isoformat()})
    for phase in effort['phases']:
        phase['elapsed_seconds'] = (datetime.fromisoformat(phase['ended_at_utc']) -
                                    datetime.fromisoformat(phase['started_at_utc'])).total_seconds()
    write_json(run_dir() / 'effort.json', effort)
    phases = '\n'.join(f"| {p['phase']} | {p['elapsed_seconds']:.2f} |" for p in effort['phases'])
    rows = []
    for name, stage in benchmark['stages'].items():
        registered, direct, delta = stage['registry'], stage['direct'], stage['paired_delta']
        rows.append(f"| {name} | {registered['median_us']:.3f} | {direct['median_us']:.3f} | "
                    f"{delta['median_us']:.3f} | {delta['p05_us']:.3f} to {delta['p95_us']:.3f} |")
    text = f'''# Task 3 findings

Completed on 27 October 2026 (Australia/Sydney). This is a standalone proof over synthetic Task 2 records. It supports a bounded metric and presentation addition through a documented interface; live Moodle integration was not exercised.

## Demonstrated addition

The frozen baseline had one metric (code lines), one scalar presenter and a reusable registry/host. Its **12 baseline tests passed before the depth extension existed**, as recorded by the timestamped archive manifest. The extension adds an extractor for Majordomo's existing `max_nesting_depth` value and a separately registered table presenter. The only changed frozen source file is the explicit entry in `prototype/configuration.py`; the new production files are the extension module and package marker. The frozen core, baseline definition, renderer and baseline output remain byte-for-byte unchanged. This demonstrates adding a capability through the interface, rather than adding a special case to the host.

## Correctness and regressions

The final suite has **{test_count} passing tests**. Separate reconciliation verifies **40 metric values** over four fixtures and all four source hashes. Recorded depths are a1=1, a2=3, b1=1 and invalid=1. Eleven calculator scenarios pass through the registered extension, covering zero, nested blocks, comments, strings, characters, initializer braces and malformed source. Tests also cover duplicate registrations, incompatible versions/presenters, exception handling, escaping, missing/invalid values, state handling and unchanged baseline cards/rules/inputs.

The five captured bindings retain explicit identities and source references, including the same source in two assignments and two distinct attempts for the same student. Waiting/processing are clearly simulated lifecycle variants with no metric value. The invalid-source result retains a provisional depth; it is not promoted to a successful analysis. Synthetic zero/missing examples are separate from the captured attempts.

At verification time, **{verification['captured_files_verified']} captured files** and **{verification['protected_external_files_unchanged']} protected original files** match their recorded hashes. The protected set includes Task 2 code/evidence outside runtime/vendor/cache, the relevant original source files and the canonical report pair. This does not audit every file in the original repositories, but none of this task's writes target them. Source drift relative to Task 2 provenance was zero before calculator loading.

Automated browser preview was blocked by its local-file protocol policy. No bypass was attempted. Static HTML checks confirm balanced structure, correct metric counts, association/state text and escaped data. Browser layout and interactive disclosure behavior remain visually unverified; the self-contained HTML files are available for local inspection.

## Retained calculator limits

The calculation counts brace nesting, including function, class and initializer braces. It is not equivalent to control-flow nesting, a rubric score or evidence of learning. Strings, character literals and comments are handled heuristically. Unclosed braces still produce a value; unmatched closing braces clamp the running depth to zero. Empty source returns zero.

An observed limitation is preserved explicitly: in `{limitation_source}`, a closing quote preceded by an even run of backslashes is treated as escaped because the calculator checks only the immediately preceding character. The subsequent block is ignored; the recorded heuristic depth is 1, while manually counting braces outside that string gives 2. This is a source-level heuristic example, not an independently executed parser verdict. Exact input text and output are in `evidence/verification.json`. The compatibility check expects the existing calculator output; it does not certify Java lexical correctness or repair the algorithm.

## Observed effort and changes

| Phase | Observed seconds |
| --- | ---: |
{phases}

These intervals are agent-session wall time, including thinking, commands and review, not human hours. The core phase starts at the observed clock read before inspection/authoring, rather than at the later input-copy command. The extension phase includes the module, explicit registration and extension tests. Evaluation/reporting is recorded separately. No general maintainability, developer productivity or effort-ceiling conclusion follows from one case by one agent already familiar with the context.

Outside the extension directory, the production change is one registration entry. New tests, verification/measurement tools, documentation and evidence are additional task-local work and are not hidden as zero extension effort. No runtime dependency was installed. No test or implementation failure needed correction in the recorded passing runs; the effort log's start boundary was corrected from capture time to the earlier observed session start, and that correction is retained by the phase-closing script. The failed browser preview is recorded separately as an execution limitation.

## Local overhead

Numbers below are **microseconds per in-memory workload**, not per student. Registration builds both definitions; extraction/rendering process seven contexts and two metrics (14 observations/cards). The combined workload registers, extracts and renders. All direct/registered observations and HTML strings were checked equal before timing.

| Stage | Registry median (µs) | Direct median (µs) | Paired delta median (µs) | Paired delta p05–p95 (µs) |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

Method: {benchmark['samples']} paired samples, {benchmark['batch_iterations']} workload iterations per timed batch, {benchmark['warmup_iterations_per_path']} warm-up calls per path, alternating measurement order and disabled cyclic garbage collection during each stage. The comparator bypasses registration validation/registry method dispatch while calling the same observation and HTML body/host functions. Imports are warm and definition construction is included in registration. Raw batch-average samples, standard deviations and ranges are retained in `evidence/benchmark.json`; the percentile interval is descriptive, not a confidence interval, and negative deltas reflect timing noise.

These small local measurements isolate registry wrapper cost. They exclude I/O, source validation/freezing, calculator execution, cold imports, browser rendering, Moodle and scheduled waiting. They establish no production latency, throughput, significant speed advantage or acceptable overhead threshold.

## Reproduction and boundary

See `README.md` for commands and `INTERFACE.md` for the provisional version-1 API. The present contract supports non-negative integer source metrics and synchronous trusted Python/HTML extensions. It has no remote API, persistent storage, sandbox or timeout enforcement. Exceptions are handled, but a hanging/malicious extension is outside this proof.

This case supports metric/presentation extensibility only. It does not establish arbitrary assessment-tool/language support, a Moodle plugin, participant understanding, educational benefit, complete game-behaviour verification, numeric rubric scoring or a scheduling improvement. Methodology consolidation remains the report-owning task's work.
'''
    (run_dir() / 'FINDINGS.md').write_text(text, encoding='utf-8')
    write_json(run_dir() / 'visual-qa.json', {
        'status': 'browser_visual_inspection_blocked',
        'reason': 'Browser URL policy disallowed file: protocol; no workaround attempted.',
        'fallback': 'Static balanced-tag, metric-count, state/association text and escaping checks.',
        'limitations': ['Browser layout', 'interactive details disclosure', 'responsive layout'],
    })
    print('Exported historical FINDINGS.md from recorded verification, timings and effort.')


if __name__ == '__main__':
    run()
