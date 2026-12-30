# Continuous Formative Assessment in Programming Education

[![Production checks](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/production-checks.yml/badge.svg?branch=main)](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/production-checks.yml)

When a student resubmits code, how can Moodle show which feedback belongs to each attempt? This project provides a Moodle local plugin that binds analysis results to a specific submission revision and a standalone Python assessment worker foundation for validating declarative analysis pipelines.

**Branch layout** · `main` holds the production implementation only · Automated tests, synthetic Docker demo, experiments and Thesis A evidence live on the [`testing` branch](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/tree/testing) · Original thesis snapshot: [Thesis A v0.1.0](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0)

## Components

| Component | Path | Purpose |
| --- | --- | --- |
| Moodle local plugin (`local_revisioningest`) | [`moodle/local/revisioningest/`](moodle/local/revisioningest/) | Stores revision-bound analysis envelopes separately from numeric grades, verifies assignment, student, attempt, modification timestamp and source hash, and displays student attempt history while hiding stale feedback and marking parser errors provisional. |
| Assessment worker (`worker`) | [`worker/`](worker/README.md) | Loads, validates and deterministically resolves declarative YAML assessment pipelines (`schema_version: 1`) against a metadata-only adapter contract registry ([`adapter_contracts.yaml`](worker/config/adapter_contracts.yaml)). |

See the [installation guide](docs/setup.md) for Moodle plugin deployment and worker setup, and the [architecture guide](docs/architecture.md) for delivery checks, data contracts and current boundaries.

## Quick start (assessment worker CLI)

From the repository root using Python 3.10+ (tested on Python 3.14):

```sh
python -m pip install -r worker/requirements.txt
python -B -m worker validate worker/config/pipelines/processing.yaml
python -B -m worker validate worker/config/pipelines/python.yaml
```

Only `PyYAML>=6.0,<7` (declared in [`worker/requirements.txt`](worker/requirements.txt)) is required. See [`worker/README.md`](worker/README.md) for schema rules, contract matching, and Python API usage.

## What students see

In Moodle, the assignment opens on Attempt 2 by default. Selecting Attempt 1 retrieves feedback bound to the earlier submission.

![Programming feedback showing both attempts and the selected second attempt](docs/images/attempt-history.png)

When static analysis cannot parse a sketch, the plugin labels the checks provisional and hides final source measurements.

![Student feedback showing the provisional warning for a parser error](docs/images/parser-error.png)

## Languages and recorded versions

| Component | Recorded version | Role |
| --- | --- | --- |
| Moodle | 5.2.4, build `20261005` (`requires` `2026042000`) | Hosts `local_revisioningest` |
| PHP | 8.3 | Moodle local plugin runtime |
| Python | 3.14 (3.10+ compatible) | Assessment worker package |
| PyYAML | `>=6.0,<7` | Strict YAML pipeline and registry loading |

The [plugin metadata](moodle/local/revisioningest/version.php) declares component `local_revisioningest`, version `2026110702` and required Moodle core `2026042000`. Compatibility with other Moodle or runtime versions remains unverified.

## Testing, synthetic demo and research evidence

To keep `main` strictly focused on releasable production source and configuration, all test suites, fixtures, synthetic demonstrations and historical research artifacts are maintained on the permanent [`testing` branch](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/tree/testing):

- **Automated test suites:** worker unit tests (`worker/tests/`), standard-library offline regression suite and archive integrity checks (`scripts/check.py`).
- **Disposable Moodle Docker demo and analysis reproducibility profile:** `compose.yaml`, `docker/`, synthetic fixtures and replay connector (`connector/`).
- **Historical Thesis A experiments and evidence:** `experiments/moodle-comments/`, `experiments/metric-registry/` and `docs/evidence.md`.

## Citation

**LEON YOUSIF**. *Continuous Formative Assessment in Programming Education* [software]. Use the [citation metadata](CITATION.cff) and include the release tag or commit from `git rev-parse HEAD`. Cite [Thesis A v0.1.0](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0) for the original thesis snapshot.

## Scope and licence status

A student can modify a submission after the plugin checks it; the plugin performs point-in-time revision checks and assumes a trusted authenticated producer. Individual ungraded assignments are supported; group assignments, numeric grading, runtime adapter execution and Moodle job queueing remain outside the current production release.

This repository has no declared project-wide licence. See [third-party software and attribution](docs/third-party.md) before redistributing code or dependencies.
