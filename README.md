# Continuous Formative Assessment in Programming Education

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

## See the results

| Goal | Start here |
| --- | --- |
| Compare two student attempts | Compare the saved Moodle excerpts for [Attempt 1](integration_feasibility/revision_ingestion/evidence/test_student-fec07b204add4e82ad18c647629fda43/a1_main.html) and [Attempt 2](integration_feasibility/revision_ingestion/evidence/test_student-fec07b204add4e82ad18c647629fda43/a2_default.html). See [what happens when the source changes](integration_feasibility/revision_ingestion/STUDENT_VIEW_FINDINGS.md). |
| Try a demo without Moodle | Download or clone the repository. Open [extended.html](extensibility_prototype/task3/output/extended.html) locally in a browser, then compare it with [baseline.html](extensibility_prototype/task3/output/baseline.html). The new table displays an existing nesting-depth measurement. |
| Understand why a plugin was needed | The earlier [Moodle comments experiment](integration_feasibility/task2/FEASIBILITY.md) found that the API retained earlier ungraded feedback while the default history page hid it. |

GitHub shows HTML source. The saved Moodle excerpts contain the main page content only. The standalone metric demo renders locally without a server. An interactive attempt history needs an isolated Moodle installation.

## Offline checks

From the repository root, use Python 3.14 to run the standard-library checks without Docker or Moodle.

```sh
python -B scripts/check.py
```

The [offline runner](scripts/check.py) runs 23 registry and HTML tests, 10 connector tests and two portability tests. It also verifies 12 input checksums and eight frozen baseline files.

## Architecture

Zita and Majordomo analyse four synthetic Processing sketches, including one with a parser error. Three experiments use the captured results.

| Experiment | How it works |
| --- | --- |
| [Moodle assignment comments](integration_feasibility/task2/) | The original connector sends feedback through Moodle's REST API. Students can see the current feedback on the assignment page. |
| [Revision-bound feedback](integration_feasibility/revision_ingestion/) | A [Python connector](integration_feasibility/revision_ingestion/scripts/connector.py) sends the result and submission identity to a [Moodle plugin](integration_feasibility/revision_ingestion/plugin/). The plugin checks the assignment, student, attempt, modification time and source hash. It stores feedback separately from grades and marks analysis errors as provisional. |
| [Metric registry](extensibility_prototype/task3/INTERFACE.md) | A standalone Python demo reads archived results. A [nesting-depth extension](extensibility_prototype/task3/prototype/extensions/nesting_depth.py) registers a metric and a table that displays it. This demo runs independently of Moodle. |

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

The [plugin metadata](integration_feasibility/revision_ingestion/plugin/version.php) declares component `local_revisioningest`, version `2026110702` and required Moodle core `2026042000`. The recorded versions describe the tested environment. Compatibility with other combinations remains unverified. See [analysis provenance](integration_feasibility/task2/evidence/analysis/provenance.json) for source and configuration hashes.

## Reproduce the experiments

- [Run fresh analysis](docs/setup.md#rerun-analysis) with the optional Compose profile and authorised local sources. Compare four sketches, 1,032 rule outcomes and 40 metric values.
- [Review the evidence](docs/evidence.md) for the original comments experiment, plugin checks and standalone registry. New experiment reports go under ignored `runs/` directories. Only use native integration scripts with a disposable site.
- [Install the plugin manually](docs/setup.md#install-on-an-existing-test-site) on a separate test site with synthetic users.

## Scope and reuse

A student can change a submission after the plugin checks it. The plugin cannot guarantee that the revision stays current through storage or display. The experiments assume a trusted producer and trusted Python extensions. They do not establish learning gains, production scalability or support for graded and group assignments. The staff dashboard belongs to [Majordomo](https://github.com/MQ-EdTech/majordomo).

The evidence includes synthetic inputs and selected results, including failed runs. Runtime databases, credentials, tokens, downloaded dependencies and the thesis report are excluded.

This research snapshot has no specified code licence. [Moodle](https://moodle.org/), [Majordomo](https://github.com/MQ-EdTech/majordomo) and [Zita](https://github.com/MQ-EdTech/Zita) are maintained separately.
