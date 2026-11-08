# Continuous Formative Assessment in Programming Education

Research prototypes for exploring formative programming feedback in Moodle, using analysis results from Majordomo and Zita. This repository accompanies the thesis and contains source code, synthetic fixtures, tests and selected experimental evidence. It is a research artifact, not a production deployment.

## Where to start

| Area | Contents | Access |
| --- | --- | --- |
| [Moodle student feedback and ingestion](integration_feasibility/revision_ingestion/) | Moodle local plugin, revision-bound result storage, student attempt-history and feedback page, connector, tests and findings | Read the [setup](integration_feasibility/revision_ingestion/README.md) and [student-view findings](integration_feasibility/revision_ingestion/STUDENT_VIEW_FINDINGS.md). A running isolated Moodle environment is needed for the interactive page. |
| [Integration feasibility](integration_feasibility/task2/) | Earlier connector experiment, synthetic Processing submissions, test scripts and analysis evidence | See the [experiment README](integration_feasibility/task2/README.md) and [feasibility findings](integration_feasibility/task2/FEASIBILITY.md). |
| [Metric and presentation extensibility](extensibility_prototype/task3/) | Python registry, nesting-depth extension, tests, captured synthetic inputs, baseline and extended output | Open [extended.html](extensibility_prototype/task3/output/extended.html) in a browser after downloading the repository, or read the [prototype README](extensibility_prototype/task3/README.md) and [interface](extensibility_prototype/task3/INTERFACE.md). |

The [existing Majordomo application](https://github.com/MQ-EdTech/majordomo) contains a separate staff dashboard. This repository does not include a new Moodle staff dashboard. The student view is a bounded experimental page, not a complete production dashboard.

## Getting the files

Use GitHub's **Code → Download ZIP**, extract the archive, and open the folders above; or clone this repository using the URL displayed under **Code**:

```sh
git clone <repository-url>
cd continuous-formative-assessment-in-programming-education
```

The static demonstration works locally without a server. GitHub displays HTML source rather than running it; download the file and its repository first, then open it in a browser. The Moodle view requires a locally configured test instance; there is no hosted dashboard in this repository.

## Quick checks

Python 3.10 or later is required for the extensibility prototype; the recorded experiment used Python 3.14.3 on Windows. From the repository root:

```sh
cd extensibility_prototype/task3
python -B -m unittest discover -s tests -v
```

For connector boundary tests, from the repository root:

```sh
cd integration_feasibility/task2
python -B -m unittest discover -s scripts -p test_connector.py -v
```

These checks use synthetic captured inputs and do not start Moodle. The historical full integration experiments required an isolated local Moodle and PostgreSQL, PHP, Java and Maven; setup and detailed commands are in the individual READMEs. Those scripts were written for the original Windows machine and reference local paths and runtime state. **A fresh, portable end-to-end setup has not been verified.** Do not run the scripts against a production Moodle instance. The Task 3 full integrity/calculator verification additionally requires the exact pinned Majordomo calculator and original external files; see its README for the independent tests and relocation limitations.

## Tools and dependencies

- [Moodle](https://moodle.org/) 5.2.4, PHP 8.3.36 and PostgreSQL 18.3 were used for the local integration experiments.
- [Majordomo](https://github.com/MQ-EdTech/majordomo), application version 4.5.17, supplied the existing analysis and presentation logic. Refer to the experiment provenance for exact source hashes; a later checkout is not necessarily identical.
- [Zita](https://github.com/MQ-EdTech/Zita) v4.2.5, commit `0f479da2b43830195d4d4ae4a805f75e48e636c9`, supplied the Processing analysis; Java 17 and Maven 3.9.15 were used for its build.
- The bounded registry demonstration uses Python's standard library; its captured fixtures and evidence derive from the integration experiment.

Third-party applications and dependencies are not bundled as full source trees. Consult their own licences and terms. The repository's code licence has not yet been specified; publication alone does not grant an open-source licence.

## Evidence and limitations

The evidence directories preserve synthetic inputs and selected recorded results, including unsuccessful attempts where retained. Findings describe what each experiment actually tested. Results do not establish learning gains, participant understanding, production scalability, full rubric scoring or general compatibility with arbitrary tools and courses.

The ingestion prototype detects stale revisions at check time, but independent Moodle submission writers do not share its result lock. A submission can change between validation and storage or after a read. The producer is trusted, and a delivery digest does not prove that analysis is truthful. The extension interface runs trusted Python code and is not a sandbox.

Local runtime databases, credentials, tokens, caches, downloaded dependencies and the thesis report are intentionally excluded. Historical documentation and scripts may contain original local paths, timestamps and references to the original environment; they are evidence of the recorded run, not instructions guaranteed to work unchanged elsewhere.
