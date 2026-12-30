# Installation and setup

This guide covers installing the production Moodle plugin (`local_revisioningest`) and the assessment worker package (`worker`) from the `main` branch.

For the disposable Docker Compose Moodle demo, automated test suites, synthetic fixtures and Thesis A analysis reproduction, switch to the [`testing` branch setup guide](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/testing/docs/setup.md).

## Install the Moodle plugin

Use Moodle 5.2.4 with PHP 8.3 as the reference environment. [Plugin metadata](../moodle/local/revisioningest/version.php) declares component `local_revisioningest`, version `2026110702` and minimum Moodle core build `2026042000`. Evaluate on a backed-up, isolated test site first.

1. Copy the contents of [`moodle/local/revisioningest/`](../moodle/local/revisioningest/) into `public/local/revisioningest/` under the Moodle 5.2 installation root so `version.php` sits directly in `public/local/revisioningest/version.php`.
2. Upgrade the Moodle database using your normal administration procedure:
   - CLI: run `php admin/cli/upgrade.php` as the Moodle service user from the Moodle installation root; or
   - Web UI: open **Site administration → Notifications** and confirm `local_revisioningest` installs cleanly.
3. Configure a target assignment as an individual, ungraded file submission assignment (`grade = 0`, group submissions disabled, manual or automatic reopening enabled as needed).
4. Enable Moodle web services and the REST protocol under Site administration:
   - Create a restricted external service containing only `local_revisioningest_put` and `local_revisioningest_verify` (declared in [`db/services.php`](../moodle/local/revisioningest/db/services.php)).
   - Authorise a dedicated connector user and grant REST transport (`webservice/rest:use`) plus course/assignment viewing and `local/revisioningest:exchange` (declared in [`db/access.php`](../moodle/local/revisioningest/db/access.php)) only for the intended contexts.
   - Generate a token for that service and user and store it outside version control.
5. Submit analysis envelopes over HTTPS POST to `/webservice/rest/server.php` with form fields `wstoken`, `moodlewsrestformat=json`, `wsfunction=local_revisioningest_put`, `envelope` (UTF-8 JSON), and `payloadsha256` (lowercase hexadecimal SHA-256 of the exact UTF-8 `envelope` bytes). See [`classes/external.php`](../moodle/local/revisioningest/classes/external.php) for required identity, digest and pinned schema fields.
6. Verify stored delivery with `wsfunction=local_revisioningest_verify` and `resultkey`. Students access feedback via **Programming feedback** in the assignment navigation ([`student.php`](../moodle/local/revisioningest/student.php)).

> **Note:** The current `local_revisioningest` release pins Thesis A Majordomo (`4.5.17`), Zita (`v4.2.5`) and ruleset configuration constants in [`classes/external.php`](../moodle/local/revisioningest/classes/external.php) and supports individual ungraded Processing (`.pde`) submissions.

## Install the assessment worker

The assessment worker lives under [`worker/`](../worker/README.md) and requires Python 3.10+ (tested on Python 3.14) with `PyYAML>=6.0,<7` declared in [`worker/requirements.txt`](../worker/requirements.txt).

From the repository root, create an isolated virtual environment and install runtime dependencies:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r worker/requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r worker/requirements.txt
```

Validate the bundled v1 pipeline configurations against the bundled [`adapter_contracts.yaml`](../worker/config/adapter_contracts.yaml):

```sh
python -B -m worker validate worker/config/pipelines/processing.yaml
python -B -m worker validate worker/config/pipelines/python.yaml
```

Each valid configuration exits with code `0` and prints resolved contract bindings, execution layers and deterministic topological order. Invalid YAML, unsafe tags, schema errors, cycles or incompatible contracts exit with code `1` with structured diagnostics on `stderr`.

See [`worker/README.md`](../worker/README.md) for full CLI options, custom registry flags (`--registry`), schema rules and Python API usage, and [architecture](architecture.md) for component boundaries.

## Verification and synthetic demo

Automated tests (63 worker unit tests, 38 regression tests, 20 archive integrity checks) and the disposable Docker Compose Moodle demo are maintained on the [`testing` branch](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/tree/testing). Production releases on `main` are verified against that complete suite prior to promotion.
