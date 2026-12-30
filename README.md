# Continuous Formative Assessment in Programming Education

[![Offline checks](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/offline-checks.yml/badge.svg?branch=testing)](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/offline-checks.yml) [![Moodle demo](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/moodle-demo.yml/badge.svg?branch=testing)](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/actions/workflows/moodle-demo.yml)

When a student resubmits code, how can Moodle show which feedback belongs to each attempt? This thesis project tests a Moodle plugin that matches analysis results to a specific submission and hides feedback when the source changes.

**Research snapshot** · [Thesis A v0.1.0](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0) · Individual, ungraded assignments · Synthetic data only

## Try it in Moodle

With Docker Desktop in Linux container mode or Docker Engine and Compose, run these commands in a terminal. Skip the first two lines if you are already in the repository. On PowerShell use `Copy-Item .env.example .env` instead of `cp -n` for first setup. Keep any existing `.env`.

```sh
git clone https://github.com/leonyousif/continuous-formative-assessment-in-programming-education.git
cd continuous-formative-assessment-in-programming-education
cp -n .env.example .env
docker compose up -d --build --wait
docker compose exec moodle demo-info
```

Use the generated student logins at [localhost:8080](http://localhost:8080). Open the main assignment as `task2a` and select **Programming feedback** to switch between attempts. Run `docker compose exec moodle demo-verify` to check the five results, then `docker compose down` to stop the demo and keep its data.

This demo replays captured results. It requires no private repositories or host language runtimes. See the [setup guide](docs/setup.md) for fresh analysis, configuration and manual test-site installation, and the [architecture diagrams](docs/architecture.md) for the feedback lifecycle.

## What students see

The main assignment opens on Attempt 2. Choosing Attempt 1 retrieves feedback for the earlier submission.

![Programming feedback showing both attempts and the selected second attempt](docs/images/attempt-history.png)

When Zita cannot parse a sketch, the plugin labels the checks provisional and hides final measurements.

![Student feedback showing the provisional warning for a parser error](docs/images/parser-error.png)

## See the results

| Goal | Start here |
| --- | --- |
| Compare two student attempts | Compare the saved Moodle excerpts for [Attempt 1](connector/evidence/test_student-fec07b204add4e82ad18c647629fda43/a1_main.html) and [Attempt 2](connector/evidence/test_student-fec07b204add4e82ad18c647629fda43/a2_default.html). See [what happens when the source changes](connector/STUDENT_VIEW_FINDINGS.md). |
| Try a demo without Moodle | Download or clone the repository. Open [extended.html](experiments/metric-registry/output/extended.html) locally in a browser, then compare it with [baseline.html](experiments/metric-registry/output/baseline.html). The new table displays an existing nesting-depth measurement. |
| Understand why a plugin was needed | The earlier [Moodle comments experiment](experiments/moodle-comments/FEASIBILITY.md) found that the API retained earlier ungraded feedback while the default history page hid it. |

GitHub shows HTML source. The saved Moodle excerpts contain the main page content only. The standalone metric demo renders locally without a server. An interactive attempt history needs an isolated Moodle installation.

## Offline checks

From the repository root, use Python 3.14 to run the standard-library checks without Docker or Moodle.

```sh
python -B scripts/check.py
```

The [offline runner](scripts/check.py) runs 23 registry and HTML tests, 13 comments and analysis tests and two offline revision tests. It also verifies 12 input checksums and eight frozen baseline files.

To run the [assessment worker](worker/README.md) unit tests and validate the bundled example pipelines, install its dependencies in an isolated Python 3.14 environment:

```sh
python -m pip install -r worker/requirements.txt
python -B -m unittest discover -s worker/tests -v
python -B -m worker validate worker/config/pipelines/processing.yaml
python -B -m worker validate worker/config/pipelines/python.yaml
```

## Architecture

Zita and Majordomo analyse four synthetic Processing sketches, including one with a parser error. Three experiments use the captured results.

```mermaid
flowchart LR
    A[Four sketches] --> B[Zita and Majordomo]
    B --> C[Captured results]
    C --> D[Python connector]
    D -->|REST| E[Moodle plugin]
    F[Submission attempt] -->|Identity and source hash| E
    E --> G[Student feedback]
    C --> H[Standalone metric registry]
```

| Experiment | How it works |
| --- | --- |
| [Moodle assignment comments](experiments/moodle-comments/) | The original connector sends feedback through Moodle's REST API. Students can see the current feedback on the assignment page. |
| [Revision-bound feedback](connector/) | A [Python connector](connector/scripts/connector.py) sends the result and submission identity to a [Moodle plugin](moodle/local/revisioningest/). The plugin checks the assignment, student, attempt, modification time and source hash. It stores feedback separately from grades and marks analysis errors as provisional. |
| [Metric registry](experiments/metric-registry/INTERFACE.md) | A standalone Python demo reads archived results. A [nesting-depth extension](experiments/metric-registry/prototype/extensions/nesting_depth.py) registers a metric and a table that displays it. This demo runs independently of Moodle. |

## Languages and recorded versions

| Component | Version used in the research | When needed |
| --- | --- | --- |
| Python | 3.14.3 on Windows | Offline tests, connectors and metric demo. The registry uses Python 3.10+ syntax. |
| Moodle | 5.2.4, build 20261005 | Interactive plugin and original comments experiment |
| PHP | 8.3.36 x64 NTS | Moodle and the local plugin |
| PostgreSQL | 18.3 | Native integration experiments |
| Majordomo | 4.5.17 | Fresh analysis and source-dependent checks |
| Zita | v4.2.5, commit `0f479da2b43830195d4d4ae4a805f75e48e636c9` | Processing analysis |
| Java JDK and Apache Maven | 17.0.12 and 3.9.15 | Build and verify Zita |
| Windows and PowerShell | Windows 11 build 26200 | Native setup scripts |

The [plugin metadata](moodle/local/revisioningest/version.php) declares component `local_revisioningest`, version `2026110702` and required Moodle core `2026042000`. The recorded versions describe the tested environment. Compatibility with other combinations remains unverified. See [analysis provenance](experiments/moodle-comments/evidence/analysis/provenance.json) for source and configuration hashes.

## Reproduce the experiments

- [Run fresh analysis](docs/setup.md#rerun-analysis) with the optional Compose profile and authorised local sources. Compare four sketches, 1,032 rule outcomes and 40 metric values.
- [Review the evidence](docs/evidence.md) for the original comments experiment, plugin checks and standalone registry. New experiment reports go under ignored `runs/` directories. Only use native integration scripts with a disposable site.
- [Install the plugin manually](docs/setup.md#install-on-an-existing-test-site) on a separate test site with synthetic users.

## Citation

**LEON YOUSIF**. *Continuous Formative Assessment in Programming Education* [software]. Use the [citation metadata](CITATION.cff) and include the version you evaluated. Cite the [original thesis snapshot](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0) for the recorded experiments. For a development checkout, record the commit from `git rev-parse HEAD`.

## Scope and reuse

A student can change a submission after the plugin checks it. The plugin cannot guarantee that the revision stays current through storage or display. The experiments assume a trusted producer and trusted Python extensions. They do not establish learning gains, production scalability or support for graded and group assignments. The staff dashboard belongs to [Majordomo](https://github.com/MQ-EdTech/majordomo).

The evidence includes synthetic inputs and selected results, including failed runs. Runtime databases, credentials, tokens, downloaded dependencies and the thesis report are excluded.

This repository has no declared project-wide licence. See [third-party credits and licence status](docs/third-party.md) for Moodle, Majordomo, Zita and the tools used to run the experiments.
