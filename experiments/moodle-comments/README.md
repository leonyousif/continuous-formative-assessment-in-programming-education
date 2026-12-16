# Task 2 local connector experiment

The original experiment recorded 36 live cases and 10 connector boundary tests. Read [FEASIBILITY.md](FEASIBILITY.md) for the ungraded history limitation. For the current plugin demo and fresh analysis, use the [root setup guide](../../docs/setup.md). The procedures below describe the earlier native experiment.

## Native development prerequisites

Use a disposable checkout on Windows. Record absolute paths in the repository root `.env` using the [example](../../.env.example). Set `MOODLE_SOURCE` to an unconfigured Moodle 5.2.4 tree separate from the runtime, and `POSTGRES_BIN` to the PostgreSQL 18 bin directory if it is outside PATH. The scripts prepare PHP 8.3 locally. The native loader reads literal path values, including quoted paths with spaces. Existing process variables take precedence.

## Optional native analysis

Set `TASK2_MAJORDOMO` and `ZITA_SOURCE` to clean checkouts at the [pinned commits](../../docs/setup.md#rerun-analysis). Use JDK 17 and Maven 3.9.15 on PATH. Set `TASK2_JAVA` to override the analysis executable. From this directory in PowerShell run the following.

```powershell
. ../../scripts/native-env.ps1
mvn -f (Join-Path $env:ZITA_SOURCE 'pom.xml') -B verify
python -B scripts/collect_results.py
python -B -m unittest discover -s scripts -p test_connector.py -v
```

The collector writes fresh results to a unique folder under the repository's ignored `runs/` directory. The native Moodle experiment continues to consume the original captured results.

## Native Moodle setup and first experiment

Stop the root demo first to free port 8080. Run the following only on a fresh task-local runtime. The scripts save new reports in ignored runs/ directories at the repository root. Never publish `runtime/`, which contains generated credentials, tokens and disposable data.

```powershell
python scripts/setup_runtime.py
./scripts/prepare_native.ps1
./scripts/start_native.ps1
. ./scripts/runtime_env.ps1
& $Task2Php -c $Task2PhpIni ./scripts/seed.php
python -B scripts/run_experiment.py
python -B scripts/extended_experiment.py
python -B scripts/verify_existing.py
```

`prepare_native.ps1` downloads PHP 8.3 x64 NTS from the official PHP releases metadata and verifies its SHA-256. It records the exact package and checksum, then copies the existing Moodle source into task-local runtime storage. It never updates the original Moodle files.

`start_native.ps1` uses the installed PostgreSQL 18 binaries with a separate task-local data directory and port **55432**, initializes only database `moodle_task2`, and starts a PHP development server on **127.0.0.1:8080**. It does not use or change the installed PostgreSQL service's data directory. Moodle's test URL is `http://localhost:8080`.

The first experiment publishes processing states and checks roles. The extended experiment creates attempt 2, injects lost client observation after an acknowledged save, and changes/restores one source submission. Its first-run fault-injection scenario expects a fresh course; use the repeat-verification command below after the initial run. `seed.php` preserves existing bindings, including history, when run again.

The nested Task 2 Compose file is a historical alternative. The supported demo uses the repository root Compose file.

## Review, restart and repeat verification

The native startup command serves [local Moodle](http://localhost:8080). Accounts are `task2a`, `task2b`, `task2teacher` and `task2admin`. The generated password fields are `users` and `admin` in `runtime/credentials.json`; no credential values appear in the report. The connector account is for service exchange, not routine administration.

```powershell
# Resume the existing test services and verify persisted results, without creating another attempt:
./scripts/start_native.ps1
python -B scripts/verify_existing.py

# Stop only these test processes while retaining their data:
./scripts/stop_native.ps1
```

`verify_existing.py` performs source/identity preflight, recognizes existing deliveries and reconciles all five current/historical result records. It writes `runs/comments-<id>/final-reconciliation.json` under the repository root alongside the receipts. The normal repeat route does not re-run the one-time interruption injection. Failed extended cases can be targeted with `python -B scripts/extended_experiment.py --retry-failed`. The retry reads `runtime/last-extended-results.json` from this site. Each run keeps its own report under `runs/`.

## Evidence

- `evidence/zita-build.log`, `build-summary.json`: actual dependency build and test results.
- `evidence/analysis/`: original Zita JSON, results from local Majordomo, source/configuration checksums and metrics.
- `evidence/unit-tests.log`: 10 connector boundary checks.
- `evidence/live-results.json`: 20 initial live cases.
- `evidence/extended-results.json`: 16 extended cases after a targeted harness correction; initial failure and retest evidence are retained separately.
- `evidence/final-reconciliation.json`: five records, 141 displayed rule rows and 40 metric values reconciled; zero numeric grades.
- `evidence/screenshots/`: actual native Moodle pages, including the ungraded history limitation.
- `runtime/manifest.json`: trusted synthetic Moodle bindings; `runtime/tokens.json` stays private.

The connector is limited to this local ungraded-assignment experiment. It performs separate preflight/read/write operations; atomic concurrent revision protection requires a stronger server-side interface. There is no full dashboard, automated iLearn intake, rubric scorer, LLM integration or performance benchmark in this task.
