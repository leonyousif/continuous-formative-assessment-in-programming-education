# Task 3: metric and presentation registration proof

This standalone Python prototype exposes Majordomo's **existing** maximum nesting-depth value through a new metric/presentation registration interface. It uses synthetic archived Task 2 evidence and makes no network requests. It adds no Moodle plugin, calculator, scoring rule, language backend or service.

Open [the extended demonstration](output/extended.html), [the frozen baseline](evidence/baseline/output/baseline.html), [zero/missing examples](output/edge-cases.html) and [the findings](FINDINGS.md). The HTML files are self-contained and can be opened locally in a normal browser. Automated browser inspection was blocked by the tool's local-file URL policy; structural/text QA is recorded instead, and visual browser layout remains unverified.

## Reproduce on the current machine

Only Python's standard library is used. The recorded run used Python 3.14.3 on Windows. Python 3.10+ syntax is required; other interpreter versions/platforms have not been tested.

```powershell
Set-Location D:\compTHESISagy\extensibility_prototype\task3
python -B scripts/run_checks.py
python -B -m scripts.write_findings
```

The first command runs the tests, regenerates both demonstrations, verifies the archive/calculator/external-file checksums, and measures overhead. The second refreshes FINDINGS.md from the latest evidence without changing the original effort intervals. The frozen baseline and captured inputs are never overwritten by these commands. Measurement results are machine-dependent and may differ on each run; repeat logs/measurement files are overwritten, so copy `evidence/` before a rerun if retaining every measurement run is necessary.

The calculator is read from `C:\Users\leony\Desktop\majordomo\engine\pipeline\metrics\calculator.py` only after verifying its exact Task 2 SHA-256. It is imported as a single module, without starting Majordomo or importing its application. No bytecode is written to its source directory. Set `$env:TASK3_CALCULATOR` to another copy of **the identical file** to relocate it; a changed calculator is rejected.

The full local integrity check also compares 102 original Task 2/source/report files with the session-start snapshot. If another task changes them, it deliberately reports drift: review that change separately. These original files are read-only dependencies of the check, not mutable outputs. For a relocated checkout, the unit tests and demo generation can run independently of that machine-specific external-file check:

```powershell
python -B -m unittest discover -s tests -v
python -B -m prototype.demo
python -B -m prototype.demo --extended
python -B -m scripts.benchmark
```

Do not rerun `capture_inputs.py`, `freeze_baseline.py` or `close_extension_phase.py` for normal verification. They establish one-time capture and chronology, and refuse to overwrite their evidence. `close_extension_phase.py` records the actual start observed in this session; it is not a reusable timing estimator.

## What was added

The baseline contained the version-1 registry, validation and HTML host plus a code-lines definition and scalar presenter. Its code, passing 12-test log, output and checksums were archived before the depth extension existed.

The actual extension is `prototype/extensions/nesting_depth.py`, with a package marker and **one explicit entry** in `prototype/configuration.py`. That entry loads a registration function which adds a metric extractor and its own table presenter. The frozen `core.py`, host renderer and baseline definition are unchanged. This is an actual addition to the interface: enabling a pre-existing depth card is not the demonstration. Adding the registration mechanism itself and adding a capability through it are measured separately.

Read [INTERFACE.md](INTERFACE.md) for contracts, extension steps and trust/compatibility boundaries. `evidence/registration.diff` shows the only changed frozen file; `verification.json` records core and baseline checks.

## Evidence map

- `inputs/manifest.json`: checksums and source paths for four result JSONs, four Processing fixtures, analysis provenance and final reconciliation; also checksums for derived bindings/envelopes. No credentials, runtime database or private manifest is copied.
- `evidence/baseline/`: original pre-extension core, configuration, baseline tests, HTML/JSON output and timestamped checksum manifest.
- `evidence/unit-tests.log`, `checks.json`: current automated checks and exit codes.
- `evidence/verification.json`: all 40 fixture metric values, 11 calculator cases, content hashes, source association and unchanged-file checks.
- `evidence/benchmark.json`: raw samples, median, range, variability, runtime, workload and exclusions.
- `evidence/effort.json`: observed phase intervals; these are agent wall-clock intervals, not human effort estimates or general productivity evidence.
- `evidence/protected-before.json`, `protected-after.json`: hashes for the 102 protected original files, including the canonical report pair and the relevant original Majordomo/Moodle sources. This is a selected-file checksum check, not a recursive audit of all three repositories.

Five captured bindings cover two attempts for the same student, another student, and the same source result in another assignment. Seven demo scenarios add explicitly simulated waiting/processing variants. Synthetic zero/missing examples are separate and use placeholder identities; they are not added to the verified Task 2 evidence.

## Limits

The envelope is Task 2's provisional schema version 1, not an agreed production API. The interface currently supports non-negative integer counts, synchronous trusted Python extractors and trusted HTML presenters. It has no plugin discovery, dependency installation, code isolation, persistent store, authentication, browser client, aggregate/cohort metric or timeout enforcement. A thrown exception is contained; a hanging or malicious extension is not.

Depth counts braces heuristically, including function, class and initializer braces. It is not control-flow depth or a score. The retained calculator can return counts on invalid source and mishandles a closing quote preceded by an even run of backslashes; see the findings. Pending states suppress final values; error-state values are visibly provisional. No learning gain, arbitrary tool/language support, participant interpretation, real schedule wait, production compatibility or live Moodle integration is established.
