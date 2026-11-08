# Task 2 local connector experiment

**Transfer demonstrated:** 36 live cases and 10 connector boundary tests passed. Read [FEASIBILITY.md](FEASIBILITY.md) for the evidence and limitations. In particular, current ungraded feedback is visible, while Moodle's default history page hides previous ungraded feedback that remains readable through the API. The canonical thesis report is not edited here. All data is synthetic.

## Source and credentials

The existing local Majordomo and Moodle source directories are inputs. Zita v4.2.5 was cloned after user review, at commit `0f479da2b43830195d4d4ae4a805f75e48e636c9`. Experimental code and dependencies remain in this directory. `runtime/` contains private synthetic credentials/tokens and disposable local state; do not publish it. No external LLM or university endpoint is used.

The tested host has Python 3.14.3, JDK 17, Maven 3.9.15 and PostgreSQL 18.3 binaries in the paths recorded by the scripts. The connector itself uses Python's standard library. Moodle source is read from `D:\moodle`; Majordomo modules are read from `C:\Users\leony\Desktop\majordomo`. PHP 8.3.36 is installed portably under this task's runtime directory.

## Fresh analysis and boundary checks

From this directory in PowerShell:

```powershell
python scripts/setup_runtime.py
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17'
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH
mvn -f vendor/Zita/pom.xml "-Dmaven.repo.local=$PWD\runtime\m2" -B verify
python -B scripts/collect_results.py
python -B -m unittest discover -s scripts -p test_connector.py -v
```

Analysis is real and local. `invalid` deliberately produces parser errors and N/A outcomes. This is not a numeric rubric scorer or a full Majordomo deployment.

## Native Moodle setup and first experiment

The user approved this alternative after Docker failed. Installation and the full experiment completed successfully. From this directory, the following sequence reproduces the setup on a **fresh task-local instance**:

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

The prepared Docker configuration remains an unvalidated alternative because Docker cannot start. It is not needed for the demonstrated native route. Both alternatives use the same HTTP port and should not be started together.

## Review, restart and repeat verification

The site is left running at [local Moodle](http://localhost:8080). Accounts are `task2a`, `task2b`, `task2teacher` and `task2admin`. The generated password fields are `users` and `admin` in `runtime/credentials.json`; no credential values appear in the report. The connector account is for service exchange, not routine administration.

```powershell
# Resume the existing test services and verify persisted results, without creating another attempt:
./scripts/start_native.ps1
python -B scripts/verify_existing.py

# Stop only these test processes while retaining their data:
./scripts/stop_native.ps1
```

`verify_existing.py` performs source/identity preflight, recognizes existing deliveries and reconciles all five current/historical result records. It writes `evidence/final-reconciliation.json`. The normal repeat route does not re-run the one-time interruption injection. Failed extended cases can be targeted with `python -B scripts/extended_experiment.py --retry-failed`; preserve the prior evidence before retesting.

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
