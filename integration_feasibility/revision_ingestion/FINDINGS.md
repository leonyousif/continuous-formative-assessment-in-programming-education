# Outstanding verification completed — 7 November 2026

All requested checks were exercised against the copied synthetic environment. Twelve new verification groups passed. Existing timestamp-staleness/restoration and all 19 existing live checks passed after the implementation change. Same-result plugin writers serialized correctly in the two-worker PostgreSQL test. **The submission validation/storage race remains:** an independent submission writer can change the submission while the plugin holds its result lock. Readback detects the tested change after storage but supplies only a point-in-time observation.

## Scope and setup

This initial ingestion work was confined to `D:\compTHESISagy\integration_feasibility\revision_ingestion`. The original Moodle and Majordomo source trees, Task 2 environment and archived Task 2 evidence were used as read-only references and tools. No Moodle core file was edited. The subsequent synthetic student view is described in [STUDENT_VIEW_FINDINGS.md](STUDENT_VIEW_FINDINGS.md). Numeric grading, the staff view, automated intake and participant evaluation remain outside this evidence.

The already-running copied database uses `127.0.0.1:55433`, database `moodle_task2`, copied `runtime/pgdata` and copied `runtime/moodledata`. Its configured web root is `http://localhost:8081`. The ordinary PHP development server on 8081 has one HTTP worker and was not treated as a concurrent server.

Observed versions: Moodle **5.2.4 (Build: 20261005)**, portable PHP **8.3.36**, PostgreSQL **18.3** on Windows. The selected lock factory was `\core\lock\postgres_lock_factory`; the result table also has a unique `resultkey` index. The analysis inputs remain the pinned Task 2 Majordomo 4.5.17 / Zita v4.2.5 result fixtures, commit and configuration accepted by the prototype.

`test_verification.py` starts two separate PHP development-server processes, on loopback 8082 and 8083, sharing this copied Moodle instance and database. The successful run used PHP PIDs **21824** and **21720**. Requests connect directly to 127.0.0.1, with `Host: localhost:8081`. Moodle separately checks `SERVER_PORT`, so the narrowly scoped development-server router supplies port 8081 and the normal REST script metadata. The router accepts only a loopback POST to `/webservice/rest/server.php` with the expected host and test-directory environment. It invokes the unmodified Moodle REST server, including normal token and capability checks. Redirects are rejected by the test client so a request cannot silently fall back to the single-worker service.

The harness inserts barriers only into the **installed copied plugin**, never the source plugin or Moodle core. The hook is loaded from `scripts/verification_barrier.php`, outside the public directory. It requires the isolated runtime directory, copied dataroot, localhost URL and port 55433, and matches one test result identifier. File gates pause requests after successful revision validation, before lock acquisition, and after lock acquisition but before row lookup/storage. Marker files contain process IDs, database backend IDs and timestamps, not credentials. Each barrier has a 25-second deadline. New result identifiers are generated for each run, and the database is checked to contain zero rows for each identifier before delivery.

The separate CLI fixture helper requires PHP CLI, the exact copied Moodle root/dataroot, loopback database port, database name and `TASK2_COURSE`. It changes only synthetic submission 1 (assignment 1, user 3). Actual file bytes are replaced through Moodle's File API; the helper does not merely change a recorded content hash. Original bytes and all file/submission metadata are backed up privately before mutation. No mutation or synchronization HTTP endpoint was added to the source plugin.

## Reproduction and evidence

The original README's copied-runtime prerequisites still apply. Use the existing copy; do not recopy or overwrite it. If the copied service is stopped, start it once with `scripts/start.ps1`; do not start a second server on 8081. The database must be running before the new suite. Do not mutate the fixture from another process or reinstall the plugin during the suite.

Commands used from PowerShell:

```powershell
Set-Location D:\compTHESISagy\integration_feasibility\revision_ingestion

# Before the delivery-contract change:
python -B scripts/test_live.py
python -B scripts/test_first_delivery_baseline.py

# Current implementation; this also installs/upgrades the copied plugin/service:
python -B scripts/test_verification.py

# Existing regressions, after temporary instrumentation has been removed:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_stale.ps1
python -B scripts/test_live.py

# Syntax verification without writing Python bytecode:
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('scripts').glob('*.py')]"
$php = '..\task2\runtime\php\php.exe'
$ini = '..\task2\runtime\php\php.ini'
Get-ChildItem -LiteralPath '../../moodle/local/revisioningest','scripts' -Recurse -Filter '*.php' |
    ForEach-Object { & $php -c $ini -l $_.FullName; if ($LASTEXITCODE -ne 0) { throw 'PHP lint failed' } }
```

The sandbox initially rejected loopback sockets with WinError 10013. Live commands were subsequently run with permission outside that restriction; their only network targets were the copied loopback service/database and temporary loopback workers. The portable PHP executable and its ini were read from Task 2; all Moodle runtime writes used this prototype's copy.

Evidence in this directory:

| File | Meaning |
| --- | --- |
| [Successful verification run](evidence/verification-047904ffcd084bbfba881fd55304a041.json) | All 12 groups, both concurrent responses, process/backend markers, lock-attempt activity, row counts/hashes, readbacks, restoration and cleanup flags; no failures |
| [Original first-delivery baseline](evidence/first_delivery_baseline.json) | Before the digest change: corrupted first delivery accepted, current readback and correct retry rejected |
| [Existing live regression](evidence/existing_live_after.json) | All 19 existing cases passed after the change and after the timestamp test restored the fixture |
| [Existing timestamp regression](evidence/existing_stale_after.txt) | Changed timestamp reported stale; command exited 0 and the following live check verified current restored fixtures |
| [PHP lint](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/php_lint_after.txt), [Python syntax](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/blob/v0.1.0/integration_feasibility/revision_ingestion/evidence/python_syntax_after.txt) | All plugin/script PHP files and all five Python scripts passed |

JSON evidence timestamps are UTC. The successful suite ran **04:11:29–04:11:50 AEDT, 7 November 2026**. Each rerun saves a new UUID-named report instead of overwriting evidence. Runtime-only logs, gates and the full fixture backup are under `runtime/verification/<run-id>/` and remain ignored. Credentials and tokens are not included in evidence. Test-specific synthetic result rows are retained; the deliberately fabricated baseline/result rows are experimental evidence, not trustworthy feedback.

`test_first_delivery_baseline.py` is a historical, pre-upgrade check: it intentionally omits the newly required digest. Its original acceptance assertion is expected to fail against version 2026110701. Use the current suite's corruption and recomputed-digest cases for repeatable verification of the current contract.

## Concurrent writes

Two client threads are released by one Python barrier and send requests to separate PHP processes. Both PHP requests must reach the revision-validation barrier before either is released. With both validated, the row count is still zero. After release, one request acquires the result lock and is held before storage. The other reaches `get_lock`; its PostgreSQL backend's last query is observed as `SELECT pg_try_advisory_lock($1, $2) AS locked`. At that point only the first request has a lock-acquired marker, both HTTP calls are unfinished and the row count is still zero. Releasing the first request allows both calls to finish.

This establishes actual overlapping execution and lock contention, not merely concurrent client launches against a one-worker server. The backend state `idle` in the evidence reflects the factory's polling between unsuccessful advisory-lock queries; it is not a PostgreSQL blocking-lock wait.

Successful-run responses, in client order (8082, then 8083):

| Case | Previously unused result identifier | Response on 8082 | Response on 8083 | Final database/readback |
| --- | --- | --- | --- | --- |
| Identical envelope bytes | `12f6724d1d14b3b428103cce1f5622a5cbaa6ed64527b24c08b09b90fe0d7af7` | HTTP 200, `{"resultkey":"12f6724d1d14b3b428103cce1f5622a5cbaa6ed64527b24c08b09b90fe0d7af7","status":"existing"}` | HTTP 200, same result key, `status: stored` | Exactly one row; exact submitted envelope and SHA-256 retained; readback `current` |
| Conflicting `metrics.code_lines`, same identifier; both have their own valid delivery digest | `fe54d9a893106142d3ce0780c89171774a2382e4479fc74c6483606b97b29a08` | HTTP 200, `core\exception\invalid_parameter_exception`, `errorcode: invalidparameter`, `message: Invalid parameter value detected` | HTTP 200, same result key, `status: stored` | Exactly one row containing the winning envelope, with its correct hash; readback `current` |

The full JSON response bodies are in the report. For the conflict, the changed payload on 8083 won; the test accepts either winner, verifies that only one was stored, and compares the retained bytes with the actual winner. This confirms first-writer behavior, not that the winning result is truthful. Moodle deliberately returns a generic invalid-parameter message at the configured debug level; the test does not claim a more specific wire error. The new required digest did not eliminate the conflicting-write test: each conflicting envelope had a matching digest and reached the shared lock.

## Submission revision race

The race used a fresh identifier `34c95b0c31b02783ebbd79792cbac8195c5bd467ea8ac90c2ffc81e8b7dcb51d`. The PHP request first completed its normal revision check, then acquired the normal plugin result lock, then paused before row lookup/insert. While it held that lock, a separate CLI process changed the actual synthetic `.pde` bytes by appending `// isolated verification mutation` and changed `assign_submission.timemodified` from **1793076944** to **1793076945**. The CLI writer did not acquire the plugin lock. The changed bytes and timestamp were read back independently; the result row was still absent while the request was paused.

After release, the put response was `stored`. Exactly one result row contained the **original validated envelope**, with its original timestamp, source hash and exact envelope bytes. Restricted readback returned **`stale`** while returning that unchanged original envelope. The file SHA-256 changed from `695f2539de49e13ad4254268984d5fc459a51d0039d318cff34a36260e7dc308` to `b24832b3090193506867f0d2c4d5ce558085ec379de34e0e1551e39af32ee7c6`.

The test restored original bytes through the File API, restored original file metadata and submission timestamp, and compared the entire fixture snapshot with the backup. Stable file identifiers, all original file-record fields, file bytes/hashes and submission fields matched exactly. A fresh restricted readback then returned **`current`** with the same stored envelope.

This demonstrates a reachable validation-to-storage interleaving in the present implementation, even while the result lock is held. The transaction protects the result insert; the per-result lock protects competing plugin writers. Moodle's submission writers do not share that lock. Moving validation inside it, or adding another check immediately before insert, would not establish atomic protection against independent submission writers. The CLI writer uses the File API plus an explicit submission timestamp update; this is a controlled independent writer, not a full browser upload or evaluation of Moodle's complete submission workflow.

## Access and actual file integrity

The copied service's administrator was identified through `get_admin()`, explicitly authorized for this restricted service, and issued a token kept only in ignored runtime. With that administrator token, a fresh put returned **`stored`**, and verify returned **`current`** with the exact envelope. The connector's existing course-limited token also passed normal ingestion/readback checks.

Student and unenrolled accounts have test-only service/REST transport access so the plugin and context checks are actually exercised. The student received **`required_capability_exception` / `nopermissions`** on both put and verify. The unenrolled account received **`require_login_exception` / `requireloginerror`** on both functions. These are HTTP 200 Moodle REST error envelopes. A fresh denied-put identifier for each account remained absent from the result table. No capabilities were granted to either denied account.

A separate file test stored a valid result, then changed the **actual stored synthetic file content while keeping the submission timestamp unchanged**. The file hash changed to the value above. Ingestion of an envelope for the old file bytes under a new identifier was rejected (`invalidparameter`) and created no row. Readback of the already stored result returned **`stale`** with the unchanged stored envelope. This isolates source-content checking from timestamp checking.

After exact snapshot restoration, readback returned **`current`**. The previously rejected envelope then stored successfully under its still-unused identifier and read back current. The existing five-binding live regression later verified that historical and other-assignment fixtures also remained current.

## Corrupted first delivery and minimal contract change

Before changing the implementation, the baseline altered `result.metrics.code_lines` to **999999** in a structurally valid envelope before its first delivery. The original plugin returned **`stored`**; restricted readback returned **`current`** and the exact corrupted bytes. Retrying the intended envelope under the same identifier was rejected as `invalidparameter`. The original storage hash was calculated only after receipt, so it faithfully retained the already-corrupted payload. The identifier was checked for format, not independently recomputed from the result. Schema checks and the independently verified source hash did not validate arbitrary metric truth.

The smallest change made was one required REST argument, **`payloadsha256`**, computed by the connector from the exact UTF-8 envelope string before sending. The plugin requires 64 lowercase hexadecimal characters, compares the received bytes against that digest before decoding/storage, then retains the same verified hash as its existing `payloadhash`. The plugin version is now **2026110701**; there is no database schema change, new secret, signature system or new production endpoint. Other callers must supply the new argument. Existing stored rows are not retroactively authenticated or certified by this change.

Current-suite outcomes:

| Delivery | Observed result |
| --- | --- |
| Metric changed after calculating the original digest; original digest supplied | Rejected with `invalidparameter`; zero rows for the identifier |
| Correct original envelope/digest sent after that rejection | `stored`; one exact row and `current` readback |
| Missing digest | Rejected; zero rows |
| Non-hexadecimal digest | Rejected; zero rows |
| Validly formatted but incorrect digest | Rejected; zero rows |
| Fabricated metric **and recomputed matching digest** from the authenticated connector | **Accepted**, exact fabricated payload stored, `current` readback |

The last case is intentional evidence of the limit. An unkeyed digest detects accidental byte changes only when an independently calculated original digest survives. It does not detect corruption before digest calculation, coordinated changes to both fields, malicious rewriting, dishonest producers or semantically false analysis. Moodle token/capability checks authorize the caller; they do not prove that Majordomo produced a truthful result. No producer authenticity or analysis truth is claimed. The pre-existing stored-hash comparison detects a changed stored envelope if its hash remains unchanged; coordinated database changes are outside that protection and were not tested here.

## Failures encountered and resolved

Failed runs were retained rather than counted as passes:

| Attempt | Failure | Correction and verified cleanup |
| --- | --- | --- |
| Initial sandbox live command | Loopback socket rejected, WinError 10013 | Reran authorized copied-site commands outside the socket restriction; original 19 cases passed |
| Initial baseline using 127.0.0.1 without configured Host | Moodle returned non-JSON URL-mismatch output | Sent `Host: localhost:8081`; baseline then captured the expected original-contract gap |
| [Run a63174e55fb843dca8a9b4f57fdc40ab](evidence/verification-a63174e55fb843dca8a9b4f57fdc40ab.json) | Two native PHP ports caused HTTP 303 redirects; neither reached the validation barrier | Added isolated router port metadata and disabled client redirect following; fixture unchanged/restored, workers stopped and hooks removed |
| [Run 2ef4fe943d8642a7b6be58e8e641ab1d](evidence/verification-2ef4fe943d8642a7b6be58e8e641ab1d.json) | Router did not supply the REST script working directory, so the response was non-JSON | Supplied the ordinary REST working directory/script metadata; fixture unchanged/restored, workers stopped and hooks removed |
| [Run 646f188eae954055899f903a9cc09063](evidence/verification-646f188eae954055899f903a9cc09063.json) | Both concurrency cases passed, but the race assertion attempted arithmetic on a database timestamp returned as a string | Converted timestamps to integers in the assertion; the mutated fixture was restored exactly and hooks/workers cleaned up before the successful full rerun |

The final successful report has **no failures**, `fixture_restored_exactly: true`, `runtime_instrumentation_removed: true`, and `workers_stopped: true`. The installed runtime `external.php` matched source SHA-256 **01b11303843c53484c7a9972f5b09f25a1e8cb1e3767d5d3b21aed9bf1b76a4d** after cleanup. The source plugin contains no test-hook references. The original 8081 server/database were left running as found; only the temporary workers were stopped.

## Remaining limitations and unverified behavior

No requested verification case remains unexercised. There is no observed duplicate/conflicting-row failure for same-identifier plugin writes with this two-worker PostgreSQL setup. The ordinary server remains single-worker; the suite is a separate concurrent test setup. Other lock backends, multiple hosts, large-scale load, crash recovery/lock-timeout paths, and production deployment were not evaluated.

The submission race is a **demonstrated remaining concurrency limitation**, not an unresolved test. Readback may itself race a later submission change, and a multi-file read could span independent edits; those additional interleavings were not controlled here. Nothing in this work makes publishing or consuming feedback atomic with submission revision changes. Any later publication path still needs authorization and a revision check at use, plus a design appropriate to its consistency requirements.

The digest supplies the bounded corruption detection described above. Analysis-engine provenance, truthful metrics/rules, malicious authenticated producers, coordinated payload/digest modification and broader privacy/retention design remain unverified or unsupported. The prototype remains experimental.

## Follow-up fresh-key boundary verification

The earlier `test_live.py` negative entries can accept any REST exception and reuse the original identifier. The follow-up runs ten isolated cases using the separate `REVISION_STUDENT_VIEW` course, a matching sender digest, and a previously absent key per case. The malformed JSON request is made by truncating its valid same-key envelope. The content case replaces both copies of the claimed hash so it reaches the live file comparison. All other cases change one field.

The normal REST response remains generic `invalidparameter`. A separate CLI probe runs the same unmodified decoder and shared revision check. It records `stale` for the user, assignment, submission, attempt, timestamp and content mismatches, and decoder diagnostics for unsupported configuration or schema, invalid rule outcome and malformed JSON. The CLI probe and REST call are separate observations. Each rejected candidate leaves zero rows. Its valid control then stores and reads back exact bytes under the **same key**. Cleanup removes the temporary control row and verifies that the key is absent. The independent actual-file mutation and the validation-to-storage race are still covered by the existing suite.

The fresh-key cases improve coverage of the pinned contract and fixture bindings. Course and role policy across other deployments, multi-file revisions, concurrent submission writers, truthful producer output and authentic engine provenance remain outside this result.

- [Completed verification](evidence/verification-8e4d880e117145e0b12bbfef9918d112.json) records the same 12 ingestion and race groups plus the ten separately identified fresh-key probes. The installed plugin matched the source after the workers stopped and the race fixture was restored exactly.
- [Successful follow-up launcher result](evidence/followup-386aa5709c8147d69ccee021e8b801c6.json) retains the separate timestamp regression and all 19 existing live results. Both services started by the launcher stopped cleanly.
- [Initial follow-up launcher result](evidence/followup-3547d03c0b454e95b2c5661612db1405.json) retains the failed ordinary-worker suites. That PHP process lacked the copied database environment and returned HTTP 500. The independently configured two-worker [verification](evidence/verification-f5e920b0a1a44ae1a4f030177b96abab.json) passed. The corrected launcher supplies the copied database environment and writes each invocation to new evidence paths.

Report wording for the follow-up: In the copied Moodle 5.2.4 site, all ten single-variable malformed or mismatched envelopes were rejected under previously unused keys and left no rows. Each corresponding valid envelope then stored and read back under the same key. The independent CLI probe distinguished a stale submission binding from a decoder rejection. These are fixture-level results. The repeated race still showed that a previously validated envelope could be stored after a submission changed, and the repeated digest test still accepted a fabricated measurement with a matching digest.
