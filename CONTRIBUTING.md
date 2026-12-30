# Contributing

Use [the setup guide](docs/setup.md) for the synthetic site and [the architecture guide](docs/architecture.md) for the boundaries between experiments. Read the [licence status](docs/third-party.md) before proposing code or third-party material. Discuss new dependencies, evidence changes and changes to feedback ownership with the maintainer first.

## Report a problem

Use the issue templates for a reproducible bug or a proposal. Include the commit, operating system, relevant versions and the smallest synthetic example that shows the problem. Keep passwords, tokens, session cookies, personal paths, database dumps and real submissions out of issues and pull requests. Report sensitive issues privately to the maintainer.

## Prepare a change

1. Start a focused branch from the latest `testing`. Use `feat/*` for new functionality, `fix/*` for bug fixes, `refactor/*` for structural improvements and `test/*` for additional test coverage. Use `docs/*`, `ci/*`, `build/*` or `chore/*` for supporting changes.
2. Follow the nearby code style. Use Moodle APIs and preserve capability, ownership and revision checks. Keep offline tests compatible with the Python standard library.
3. Add a regression test for a behaviour change. Never refresh historical fixtures to make a failing check pass. See [evidence retention](docs/evidence.md).
4. Stage specific files. Review `git diff --cached` and run `git diff --cached --check` before committing. Use a short summary such as `test: cover a second submission attempt`.
5. Open a PR against `testing`, the permanent branch for integration, experimentation and verification. Include test results, limitations and any changes to installation, evidence or privacy. The maintainer promotes verified changes from `testing` to `main` through a reviewed PR and keeps `testing` for the next cycle.

## Choose checks for your changes

| Change | Check from the repository root |
| --- | --- |
| Every PR | `python -B scripts/check.py` |
| Registry or rendering | `python -B experiments/metric-registry/scripts/run_checks.py` and inspect the new report in `runs/` |
| PHP | Run `php -n -l path/to/file.php` with PHP 8.3 on each affected file |
| Moodle, connector or containers | Follow the [demo setup](docs/setup.md), run `docker compose exec moodle demo-verify`, restart and check redelivery with `docker compose exec moodle demo-verify --deliver` |
| Analysis | Follow [fresh analysis](docs/setup.md#rerun-analysis) with authorised checkouts, or explain which checks were unavailable |
| Documentation | Run `python -B scripts/check_docs.py` for tracked Markdown links and images. Preview diagrams on GitHub. Validate citation changes with `cffconvert --validate`. |

Use only disposable synthetic sites for live tests. Avoid broad test discovery in `connector/scripts/` because historical scripts can mutate a running site. Automated agents should also read the local `AGENTS.md` when available.

For the next release, see the [v0.2.0 notes and maintainer checklist](docs/releases/v0.2.0.md).
