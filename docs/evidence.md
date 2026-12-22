# Research evidence and retention

This guide covers the synthetic experiments in [Thesis A v0.1.0](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0). Of the original 122 files under evidence directories, 117 remain here alongside five additional demo outputs. Some are executable test inputs. Keep them in place unless a reviewed migration accounts for their readers, links and checksums.

## Finding the original experiments

| Directory in v0.1.0 | Current location |
| --- | --- |
| `extensibility_prototype/task3/` | [Standalone metric registry](../experiments/metric-registry/) |
| `integration_feasibility/task2/` | [Moodle comments experiment](../experiments/moodle-comments/) |
| `integration_feasibility/revision_ingestion/plugin/` | [Moodle plugin](../moodle/local/revisioningest/) |
| Remaining `integration_feasibility/revision_ingestion/` files | [Connector and revision tests](../connector/) |

Original paths inside recorded manifests describe the research environment. The active scripts resolve inputs relative to this checkout. Native runtime state belongs under the corresponding component's ignored `runtime/` directory. Keep existing private runtimes separate when changing branches.

## What the experiments showed

| Question | Evidence to inspect | Interpretation |
| --- | --- | --- |
| Could Moodle retain feedback for earlier attempts? | [Reconciliation](../experiments/moodle-comments/evidence/final-reconciliation.json), [history screenshot](../experiments/moodle-comments/evidence/screenshots/attempt-history.png) and [comments experiment](../experiments/moodle-comments/FEASIBILITY.md) | The API preserved ungraded feedback that the default history page hid. The screenshot shows the original Moodle page. |
| Did the plugin distinguish attempts? | [View checks](../connector/evidence/test_student-fec07b204add4e82ad18c647629fda43/results.json), [Attempt 1](../connector/evidence/test_student-fec07b204add4e82ad18c647629fda43/a1_main.html) and [default Attempt 2](../connector/evidence/test_student-fec07b204add4e82ad18c647629fda43/a2_default.html) | The plugin selected the latest attempt by default. These saved excerpts document the returned content only. |
| What happened when a submission changed? | [State checks](../connector/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/results.json), [timestamp change](../connector/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/stale_timestamp.html) and [content change](../connector/evidence/test_student_states-e58ddf821de64e6c9716faa97b943371/stale_content.html) | Both changes hid stale feedback. A submission can still change after the check. |
| How did concurrent deliveries behave? | [Two-worker results](../connector/evidence/verification-8e4d880e117145e0b12bbfef9918d112.json) and [ingestion findings](../connector/FINDINGS.md) | The report separates 12 verification groups from ten fresh-key probes. The plugin lock covers plugin writers only. |
| Did the metric extension require changes to the registry core? | [Frozen baseline](../experiments/metric-registry/evidence/baseline/manifest.json), [registration diff](../experiments/metric-registry/evidence/registration.diff), [verification](../experiments/metric-registry/evidence/verification.json) and [extended demo](../experiments/metric-registry/output/extended.html) | Of the frozen files, only the active configuration changed. The extension presents an existing brace-depth measurement. |

## Files that code reads

Run `python -B scripts/check.py` from the repository root for read-only checks. The [runner](../scripts/check.py) runs the offline suites and checks the two registry manifests. It does not reproduce live deliveries, benchmark results or external source checks.

### Original connector and Moodle plugin

Paths below start in [Task 2](../experiments/moodle-comments/). The [revision plugin scripts](../connector/scripts/) also read files from this directory.

- Keep `evidence/analysis/{a1,a2,b1,invalid}.majordomo.json`. The [offline connector tests](../experiments/moodle-comments/scripts/test_connector.py) read a1 and invalid. Both delivery routes and the student checks use the fixture-specific results.
- Keep `fixtures/*/Task2Sketch.pde` for analysis and seeding. The registry capture also reads these sketches, the four analysis results, `evidence/analysis/provenance.json` and `evidence/final-reconciliation.json`.
- Retries use the latest private runtime report. Retain the [initial failure](../experiments/moodle-comments/evidence/extended-results.initial.json) alongside the [corrected results](../experiments/moodle-comments/evidence/extended-results.json) so reviewers can trace the reporting correction.
- Keep `evidence/evolved-manifest.json` for the [offline envelope test](../connector/scripts/test_envelope.py), along with delivery receipts, snapshots, synthetic seed records, screenshots and live reports as supporting evidence. Recreating a live test also needs private runtime manifests, database state and credentials. Keep those outside Git.

### Standalone metric registry

Paths below start in [Task 3](../experiments/metric-registry/).

- The [input manifest](../experiments/metric-registry/inputs/manifest.json) covers ten captured files and two derived files. The [demo](../experiments/metric-registry/prototype/demo.py) reads `inputs/bindings.json`, `inputs/envelopes.json` and the four copied analysis results. Preserve these copies independently of Task 2.
- Keep the entire `evidence/baseline/` directory. Its manifest covers eight archived source, test and output files. The [full verifier](../experiments/metric-registry/scripts/verify.py) also compares their active counterparts and checks which extension modules were added. Retain the baseline test log and all five files under `output/` for comparison.
- The full verifier reads the calculator location and digest from the captured provenance and checks 102 original paths in `evidence/protected-before.json`. The list includes 91 Task 2 paths. The historical check uses the original external paths. Three of those Task 2 transcripts now live in the release. All three SHA-256 values matched the protected snapshot before removal.
- The [findings generator](../experiments/metric-registry/scripts/write_findings.py) reads `verification.json`, `benchmark.json`, `unit-tests.log` and `effort.json` under `evidence/`. Keep the benchmark samples and chronology. New reports go under `runs/<id>/`. The offline registry runner checks the renderer and compares regenerated examples against the archived files.

## Transcripts archived in v0.1.0

These five files remain public at their original paths in the release. Each was compared byte for byte before removal from the active tree. The protected snapshots and failed verification runs remain intact, including [restoration evidence](../connector/STUDENT_VIEW_FINDINGS.md).

| Original transcript | Why the active tree can omit it | What to use now |
| --- | --- | --- |
| [Moodle copy log](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/moodle-copy.log) | Routine copy progress | [Recorded environment](../experiments/moodle-comments/evidence/native-environment.json) and fresh preparation logs under runs/ |
| [Startup log](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/native-start.log) | Repeated local process messages | [Successful installation](../experiments/moodle-comments/evidence/moodle-install.log) |
| [Command diary](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/task2/evidence/commands.md) | Workstation-specific troubleshooting | [Setup guide](setup.md) and the sequence below |
| [PHP lint](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/php_lint_after.txt) | A single historical syntax check | [CI](../.github/workflows/offline-checks.yml) lints all tracked PHP files |
| [Python syntax](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/python_syntax_after.txt) | A single historical syntax check | The same workflow compiles all tracked Python files |

The original run retried a blocked source checkout, built Zita, switched to an isolated native site and corrected a PostgreSQL launcher wait. After seeding, four analyses and ten connector tests passed their checks. The malformed sketch produced parser errors despite a successful process exit. The team captured a snapshot and ran 20 live cases. One of 16 extended checks failed during reporting after the connector correctly rejected a changed source hash. Changing the field from `attempt_number` to `attempt` and retrying only that case confirmed feedback was unchanged. After restoration and student inspection, final reconciliation checked five records and zero numeric grades.

## Machine-specific data

The publication review covered the current tracked tree. Thirteen historical files still contain workstation paths, including the original Windows account or workspace location. The paths remain public to preserve the archived bytes and checksum chain. Earlier releases and Git history also retain the original transcripts.

A search for embedded credentials, private key headers, token literals and email addresses found no apparent live credentials. The installer addresses use synthetic .invalid domains. This pattern check cannot rule out every secret. Before attaching logs or screenshots to an issue, remove personal paths, session identifiers and any real student data. Keep local settings, generated credentials, runtime databases and rerun reports outside Git.

Use relative paths or logical source names for new captures. Review these groups before republishing evidence.

- **Task 2** includes local paths in the analysis provenance, archived command diary, native environment report, Moodle installation log, native preparation log and Zita build log.
- **Revision ingestion** includes paths in the archived PHP lint transcript and the three failed verification reports beginning with `2ef4fe94`, `646f188e` and `a63174e5`. Preserve the failure explanations in the findings.
- **Task 3** records source paths in the input manifest, copied provenance, protected before and after snapshots and verification report. Changing the copied provenance invalidates an input checksum and can break calculator lookup. Produce a separately versioned sanitised copy with a new manifest if needed. Keep the original research record intact.
