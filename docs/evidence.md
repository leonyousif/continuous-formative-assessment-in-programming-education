# Research evidence and retention

This guide covers the synthetic experiments in [Thesis A v0.1.0](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0). Of the original 122 files under evidence directories, 117 remain here alongside five additional demo outputs. Some are executable test inputs. Keep them in place unless a reviewed migration accounts for their readers, links and checksums.

## What the experiments showed

| Question | Evidence to inspect | Interpretation |
| --- | --- | --- |
| Could Moodle retain feedback for earlier attempts? | [Reconciliation](../integration_feasibility/task2/evidence/final-reconciliation.json), [history screenshot](../integration_feasibility/task2/evidence/screenshots/attempt-history.png) and [comments experiment](../integration_feasibility/task2/FEASIBILITY.md) | The API preserved ungraded feedback that the default history page hid. The screenshot shows the original Moodle page. |
| Did the plugin distinguish attempts? | [View checks](../integration_feasibility/revision_ingestion/evidence/test_student-fec07b204add4e82ad18c647629fda43/results.json), [Attempt 1](../integration_feasibility/revision_ingestion/evidence/test_student-fec07b204add4e82ad18c647629fda43/a1_main.html) and [default Attempt 2](../integration_feasibility/revision_ingestion/evidence/test_student-fec07b204add4e82ad18c647629fda43/a2_default.html) | The plugin selected the latest attempt by default. These saved excerpts document the returned content only. |
| What happened when a submission changed? | [State checks](../integration_feasibility/revision_ingestion/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/results.json), [timestamp change](../integration_feasibility/revision_ingestion/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/stale_timestamp.html) and [content change](../integration_feasibility/revision_ingestion/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/stale_content.html) | Both changes hid stale feedback. A submission can still change after the check. |
| How did concurrent deliveries behave? | [Two-worker results](../integration_feasibility/revision_ingestion/evidence/verification-8e4d880e117145e0b12bbfef9918d112.json) and [ingestion findings](../integration_feasibility/revision_ingestion/FINDINGS.md) | The report separates 12 verification groups from ten fresh-key probes. The plugin lock covers plugin writers only. |
| Did the metric extension require changes to the registry core? | [Frozen baseline](../extensibility_prototype/task3/evidence/baseline/manifest.json), [registration diff](../extensibility_prototype/task3/evidence/registration.diff), [verification](../extensibility_prototype/task3/evidence/verification.json) and [extended demo](../extensibility_prototype/task3/output/extended.html) | Of the frozen files, only the active configuration changed. The extension presents an existing brace-depth measurement. |

## Files that code reads

Run `python -B scripts/check.py` from the repository root for read-only checks. The [runner](../scripts/check.py) runs the offline suites and checks the two registry manifests. It does not reproduce live deliveries, benchmark results or external source checks.

### Original connector and Moodle plugin

Paths below start in [Task 2](../integration_feasibility/task2/). The [revision plugin scripts](../integration_feasibility/revision_ingestion/scripts/) also read files from this directory.

- Keep `evidence/analysis/{a1,a2,b1,invalid}.majordomo.json`. The [offline connector tests](../integration_feasibility/task2/scripts/test_connector.py) read a1 and invalid. Both delivery routes and the student checks use the fixture-specific results.
- Keep `fixtures/*/Task2Sketch.pde` for analysis and seeding. The registry capture also reads these sketches, the four analysis results, `evidence/analysis/provenance.json` and `evidence/final-reconciliation.json`.
- Retries use the latest private runtime report. Retain the [initial failure](../integration_feasibility/task2/evidence/extended-results.initial.json) alongside the [corrected results](../integration_feasibility/task2/evidence/extended-results.json) so reviewers can trace the reporting correction.
- Keep delivery receipts, snapshots, synthetic seed records, screenshots and live reports as supporting evidence. Recreating a live test also needs private runtime manifests, database state and credentials. Keep those outside Git.

### Standalone metric registry

Paths below start in [Task 3](../extensibility_prototype/task3/).

- The [input manifest](../extensibility_prototype/task3/inputs/manifest.json) covers ten captured files and two derived files. The [demo](../extensibility_prototype/task3/prototype/demo.py) reads `inputs/bindings.json`, `inputs/envelopes.json` and the four copied analysis results. Preserve these copies independently of Task 2.
- Keep the entire `evidence/baseline/` directory. Its manifest covers eight archived source, test and output files. The [full verifier](../extensibility_prototype/task3/scripts/verify.py) also compares their active counterparts and checks which extension modules were added. Retain the baseline test log and all five files under `output/` for comparison.
- The full verifier reads the calculator location and digest from the captured provenance and checks 102 original paths in `evidence/protected-before.json`. The list includes 91 Task 2 paths. The historical check uses the original external paths. Three of those Task 2 transcripts now live in the release. All three SHA-256 values matched the protected snapshot before removal.
- The [findings generator](../extensibility_prototype/task3/scripts/write_findings.py) reads `verification.json`, `benchmark.json`, `unit-tests.log` and `effort.json` under `evidence/`. Keep the benchmark samples and chronology. New reports go under `runs/<id>/`. The offline registry runner checks the renderer and compares regenerated examples against the archived files.

## Transcripts archived in v0.1.0

These five files remain public at their original paths in the release. Each was compared byte for byte before removal from the active tree. The protected snapshots and failed verification runs remain intact, including [restoration evidence](../integration_feasibility/revision_ingestion/STUDENT_VIEW_FINDINGS.md).

| Original transcript | Why the active tree can omit it | What to use now |
| --- | --- | --- |
| [Moodle copy log](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/moodle-copy.log) | Routine copy progress | [Recorded environment](../integration_feasibility/task2/evidence/native-environment.json) and fresh preparation logs under runs/ |
| [Startup log](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/native-start.log) | Repeated local process messages | [Successful installation](../integration_feasibility/task2/evidence/moodle-install.log) |
| [Command diary](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/commands.md) | Workstation-specific troubleshooting | [Setup guide](setup.md) and the sequence below |
| [PHP lint](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/php_lint_after.txt) | A single historical syntax check | [CI](../.github/workflows/offline-checks.yml) lints all tracked PHP files |
| [Python syntax](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/python_syntax_after.txt) | A single historical syntax check | The same workflow compiles all tracked Python files |

The original run retried a blocked source checkout, built Zita, switched to an isolated native site and corrected a PostgreSQL launcher wait. After seeding, four analyses and ten connector tests passed their checks. The malformed sketch produced parser errors despite a successful process exit. The team captured a snapshot and ran 20 live cases. One of 16 extended checks failed during reporting after the connector correctly rejected a changed source hash. Changing the field from `attempt_number` to `attempt` and retrying only that case confirmed feedback was unchanged. After restoration and student inspection, final reconciliation checked five records and zero numeric grades.

## Machine-specific data

Review these files before republishing evidence. Use relative paths or logical source names for new captures.

- **Task 2** includes local paths in the analysis provenance, archived command diary, native environment report, Moodle installation log, native preparation log and Zita build log.
- **Revision ingestion** includes paths in the archived PHP lint transcript and the three failed verification reports beginning with `2ef4fe94`, `646f188e` and `a63174e5`. Preserve the failure explanations in the findings.
- **Task 3** records source paths in the input manifest, copied provenance, protected before and after snapshots and verification report. Changing the copied provenance invalidates an input checksum and can break calculator lookup. Produce a separately versioned sanitised copy with a new manifest if needed. Keep the original research record intact.
