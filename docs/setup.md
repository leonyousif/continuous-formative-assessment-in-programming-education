# Setup and reproduction

Choose the [disposable Moodle demo](#start-the-demo) to try student feedback, [fresh analysis](#rerun-analysis) to check Zita and Majordomo independently, or [manual installation](#install-on-an-existing-test-site) to evaluate the plugin on a separate test site. All three use synthetic data. The public demonstration does not need an upstream analysis account.

## Start the demo

Use Docker Desktop with Linux containers on Windows or macOS, or Docker Engine with the Compose plugin on Linux. Use a recent version of `docker compose` with `up --wait` support. Check `docker version` for a running server and `docker compose version` for the CLI. The first build needs internet access to download images, Moodle, PHP extensions and Composer dependencies. No host PHP, Java, Python or database installation is required.

Clone this repository or extract its GitHub ZIP. Open a terminal in the repository root, alongside [compose.yaml](../compose.yaml). If you already have a local `.env`, keep it and compare its settings to the [example](../.env.example).

On macOS or Linux, create the file once.

```sh
cp -n .env.example .env
```

On Windows, use PowerShell.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Run the same commands on all three platforms.

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec moodle demo-info
```

Allow several minutes for a fresh build and installation. The database starts first. Moodle installs the plugin, creates synthetic submissions, delivers the captured results and verifies both students' pages before reporting healthy.

**Keep the output of `demo-info` private.** It shows student passwords and site-specific links. Open [localhost:8080](http://localhost:8080) or the address shown for your chosen port. Use separate browser profiles or sign out between accounts.

| Sign in as | Open | Expected feedback |
| --- | --- | --- |
| `task2a` | Main assignment → Programming feedback | Attempt 2 by default, with 36 checks. Select Attempt 1 for 35 checks. |
| `task2b` | Main assignment → Programming feedback | Only this student's single attempt, with 34 checks. |
| `task2b` | Second assignment → Programming feedback | A provisional parser error with no final measurements. |

The links printed by `demo-info` also open the feedback pages directly. No grades are assigned. The two students have distinct passwords. The administrator and restricted connector have separate generated credentials.

## Verify, pause and resume

```sh
docker compose exec moodle demo-verify
docker compose ps
docker compose down
docker compose up -d --wait
docker compose exec moodle demo-verify
```

Verification checks five REST readbacks, two real login sessions, the selected attempts, visible rule names, ownership isolation and the provisional error. On restart, identical deliveries return `existing`. Use `docker compose exec moodle demo-verify --deliver` to replay explicitly. Editing the seeded submissions can intentionally invalidate these checks.

`down` keeps the named volumes. **Only for a disposable project you intend to erase**, `docker compose down -v` removes this project's volumes, including the local database, users, submissions and passwords. The next startup generates new credentials. Never mix individual volumes from different runs. Host files under `runs/` are separate.

## Configuration

Compose reads the root `.env`. Shell variables take priority. Edit the file before first startup. Keep the project and database names stable across restarts. Passwords and REST tokens are generated inside the local stack and stay out of Git. Do not publish the service, copy its private volumes into the repository or paste credentials into issues.

| Variable | Default | Purpose |
| --- | --- | --- |
| `COMPOSE_PROJECT_NAME` | `formative-assessment` | Isolates containers, network and volumes. Use a new project and a free port for an independent demo. |
| `MOODLE_PORT` | `8080` | Loopback HTTP port, 1024–65535. Use the same port in your browser. |
| `MOODLE_TIMEZONE` | `Australia/Sydney` | Time zone identifier for Moodle and PHP. |
| `POSTGRES_DB`, `POSTGRES_USER` | `formative_assessment`, `moodle` | Lowercase database and role identifiers, starting with a letter. |
| `MAJORDOMO_SOURCE`, `ZITA_SOURCE` | Empty | Absolute paths to authorised Git clones for the optional analysis profile. |
| `MOODLE_SOURCE`, `POSTGRES_BIN` | Empty | Native Windows only. Clean source directory and PostgreSQL 18 binary directory. |
| `TASK2_MAJORDOMO`, `TASK2_JAVA` | Empty | Native analysis checkout and Java executable. Java defaults to the executable on PATH. |
| `TASK3_CALCULATOR` | Empty | Optional exact calculator file for the historical registry verifier. |

The Moodle image builds [Moodle 5.2.4](https://github.com/moodle/moodle/tree/2df605b1e093248e8f8d1e2fc081fb3b1f65665f) with its locked Composer dependencies, Apache and PHP 8.3. PostgreSQL uses 18.3. Patch releases of the PHP image may differ from the original Windows setup. See [architecture](architecture.md) for service boundaries.

## Rerun analysis

This separate experiment requires authorised local Git clones of [Majordomo](https://github.com/MQ-EdTech/majordomo) and [Zita](https://github.com/MQ-EdTech/Zita). If you cannot access either repository, the demo and offline checks still work. Use full clones with a `.git` directory and the following commit objects available locally.

| Source | Revision fetched from the mounted clone |
| --- | --- |
| Majordomo 4.5.17 | `8ab12c4a1ac1d3c23e861f5ca9951e6cd3848115` |
| Zita v4.2.5 | `0f479da2b43830195d4d4ae4a805f75e48e636c9` |

Set both paths in `.env`. Use forward slashes on Windows, for example `MAJORDOMO_SOURCE="C:/Research Tools/majordomo"`. On Linux or macOS use absolute paths such as `ZITA_SOURCE=/opt/research/Zita`. Docker Desktop must be able to share both directories. Use dedicated clean clones without private runtime data. Never put access tokens in these paths.

```sh
docker compose --profile analysis run --rm --build analysis
```

The container mounts the clones read-only and fetches the pinned commits into temporary checkouts. It builds Zita with Java 17 and Maven 3.9.15, then runs Python 3.14.3 over four sketches. Maven downloads dependencies on first use. No running Moodle instance is needed.

Inspect the new `runs/analysis-*/comparison.json` and `provenance.json`. Success means all 1,032 rule outcomes, 40 metrics, visible rule selections and outcomes, source hashes, versions, states and parser diagnostics matched. A mismatch returns a nonzero exit code and names the changed fields. The invalid sketch must produce a parser error.

The collector verifies the original Windows source digests using CRLF line endings and records actual source hashes separately. It reproduces the original overlay bytes before checking the plugin's pinned digest. Comparison ignores timestamps and platform line endings in error messages. The new results stay separate from the archived evidence and the demo.

For maintainers, the **Moodle demo** GitHub Actions workflow offers an optional analysis checkbox on manual runs from `main`. It needs an `ANALYSIS_READ_TOKEN` repository secret with read access to both upstream sources. Enable this only if authorised to build them on a hosted runner. Pull requests run the captured demo without that secret.

## Install on an existing test site

This optional route is for a Moodle administrator with a backed-up, isolated test site. It does not recreate the synthetic demo automatically. Use Moodle 5.2.4 as the reference environment. [Plugin metadata](../integration_feasibility/revision_ingestion/plugin/version.php) declares Moodle core build `2026042000` as the minimum. Other combinations remain unverified.

1. Copy the **contents** of [plugin](../integration_feasibility/revision_ingestion/plugin/) into `public/local/revisioningest/` under the Moodle 5.2 installation root. Confirm `version.php` sits directly in that directory. Keep the site configuration, database and files under the administrator's control.
2. Follow your normal plugin upgrade procedure. From the Moodle root run `php admin/cli/upgrade.php` as the site service user, or complete the upgrade through Site administration → Notifications. Confirm `local_revisioningest` appears in the plugin overview.
3. Create a synthetic test course and two enrolled test students. Add a visible individual file assignment with grading disabled, no group submissions and manual reopening allowed. Submit an unchanged [a1 sketch](../integration_feasibility/task2/fixtures/a1/Task2Sketch.pde) as the first student. Preserve its UTF-8 bytes and LF line endings.
4. Enable web services and REST through Moodle site administration. Create a restricted external service with only `local_revisioningest_put` and `local_revisioningest_verify`. Authorise a dedicated connector user. Grant REST transport access with `webservice/rest:use`, then grant course access, assignment viewing and `local/revisioningest:exchange` only for the intended test context. Generate a token for that service and user. Keep it in private storage.
5. Use the site's authenticated test integration to obtain the live course ID, course-module ID, assignment ID, student ID, submission ID, zero-based attempt number and exact submission modification timestamp. Map these integer values to the [identity fields](../integration_feasibility/revision_ingestion/plugin/classes/external.php). The demo's IDs and timestamps cannot be reused.
6. Use the [Python connector](../integration_feasibility/revision_ingestion/scripts/connector.py) as the reference serializer. Its `envelope` function accepts a local manifest with a `bindings` object keyed by a chosen binding name. Each binding contains `fixture` (for example `a1`), `identity` and `content_hash`. Use the hash and captured result for the exact submitted sketch. The server verifies both the submission and pinned analysis configuration.
7. POST form fields to the test site's `/webservice/rest/server.php` over HTTPS. Include `wstoken`, `moodlewsrestformat=json`, `wsfunction=local_revisioningest_put`, the serialised `envelope` and `payloadsha256` of its exact UTF-8 bytes. Use the returned `resultkey` with `local_revisioningest_verify` and confirm `current` plus byte-identical readback. The bundled transport targets localhost. Use your test site's client for remote requests.
8. Open **Programming feedback** as the owner. Confirm the second student cannot view the owner's results. Reopen the assignment and repeat with the a2 fixture and its own binding. Verify attempt selection and that changed content hides outdated feedback. Revoke the test token after evaluation.

Do not run the Docker seeders, native setup scripts, mutation tests or database-copy instructions against an existing site. The demo service and users are specific to disposable installations.

## Troubleshooting and verification scope

| Symptom | Next check |
| --- | --- |
| Docker server unavailable | Start Docker Desktop or the Linux daemon. Check `docker version` and Linux container mode. |
| Port unavailable | Choose an unused `MOODLE_PORT` and rerun Compose. Use the new URL from `demo-info`. |
| Slow or failed build | Check access to the image registry, GitHub, Debian, Composer and, for fresh analysis, Maven repositories. Retry the build. |
| Service unhealthy | Inspect `docker compose ps -a` and `docker compose logs --tail 80 db moodle`. Check port, timezone and database settings. Keep diagnostics private. |
| Interrupted install or inconsistent state | Restore the matching volumes and original settings. To start independently, choose a new project name and port. Reset only a disposable project using the explicit removal command above. |
| Analysis source unavailable | Check both clone paths, access permissions and pinned revisions. The captured demo remains independent. |
| Unexpected feedback or checksum drift | Check the exact fixture bytes and [evidence inventory](evidence.md). Do not overwrite archived files to make a comparison pass. |

The Compose demo and the optional analysis profile were exercised on Windows with Docker Desktop running Linux containers. Manual installation on an independently administered site, macOS host operation and the full historical concurrency and mutation suites remain separate checks. See the [original Windows connector](../integration_feasibility/task2/README.md), [copied-site plugin experiment](../integration_feasibility/revision_ingestion/README.md) and [standalone registry](../extensibility_prototype/task3/README.md) for their respective procedures.
