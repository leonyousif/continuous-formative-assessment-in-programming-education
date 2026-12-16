# Working on the formative assessment prototypes

This repository accompanies a thesis on connecting programming feedback to the correct Moodle submission attempt. The experiments use synthetic Processing sketches and individual, ungraded assignments. Start with the [README](README.md) for recorded versions and the [evidence guide](docs/evidence.md) for dependencies and research claims.

## Find the relevant component

- [Revision ingestion](integration_feasibility/revision_ingestion/) contains the Python delivery and student tests. The [Moodle plugin](moodle/local/revisioningest/) implements ingestion and student attempt history. Preserve the checks on student identity, assignment, attempt, timestamp and source hash. The plugin checks freshness at a point in time.
- [Task 2](integration_feasibility/task2/) is the earlier assignment comments experiment. Its fixtures and captured Majordomo results also feed the revision tests.
- [Task 3](experiments/metric-registry/) is a standalone Python metric registry and HTML demo. Follow the [extension interface](experiments/metric-registry/INTERFACE.md) when adding metrics. Edit the active implementation in `prototype/`, never the frozen baseline.

## Work in small changes

1. Check `git status --short --branch` and read the component README. Respect the assigned branch and review checkpoints. For a new task without an assigned branch, start a short-lived branch from current `main` with a prefix such as `fix/`, `docs/` or `test/`. Use separate worktrees for concurrent agents.
2. Follow the surrounding code style. Keep the offline runner and tests compatible with the Python standard library. Use Moodle APIs and existing capability checks for plugin changes. Add focused regression tests for changed behaviour.
3. Stage only the assigned files. Inspect `git diff --cached` and run `git diff --cached --check`. Preserve unrelated edits. Use a focused commit message such as `fix: hide stale feedback on attempt selection`.
4. Report changed files, tests run, failures, skipped checks and any remaining limitations. Include the branch and commit if created. Follow the maintainer's instructions for committing, pushing, opening a PR and merging. Leave unrequested publishing and merging to the maintainer.

## Verify from the repository root

```sh
python -B scripts/check.py
```

This runs both offline test suites and checks the captured inputs and frozen baseline. It needs no Moodle installation. Investigate checksum failures before changing any expected values. For PHP changes, run `php -n -l path/to/file.php` on each changed file with PHP 8.3. The [CI workflow](.github/workflows/offline-checks.yml) checks all tracked PHP files and runs the offline suite on Python 3.14.

Offline checks do not exercise live Moodle. Only run integration scripts for an assigned integration task, using a disposable isolated site with synthetic data. Some scripts change submissions, enrolments and stored feedback. Report live checks separately.

## Protect the research record

- Preserve the [v0.1.0 release](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0), tag and history. Keep changes in new commits.
- Treat archived inputs, evidence and example outputs as read-only during routine work. Preserve byte-level hashes and the repository's Git attributes. Check readers and links before proposing any move or removal.
- Run `python -B experiments/metric-registry/scripts/run_checks.py` to regenerate and compare registry examples. Keep new reports in ignored `runs/<id>/` directories and private site state in ignored `runtime/` directories.
- Keep runtime directories, tokens, credentials, database copies, real student data and unpublished thesis files out of Git. Avoid personal machine paths in new code and documentation.
