# Task 2: local Moodle–Majordomo connector feasibility

**Date:** 27 October 2026, Australia/Sydney. **Status:** bounded connector feasibility demonstrated. Fresh local results were transferred through Moodle's authenticated REST service, with source reconciliation and role/attempt checks. The default Moodle history view has a verified limitation described below.

## Agreed scope

Use the existing local Majordomo and Moodle copies, with dependency downloads allowed. Require freshly generated local analysis and try authenticated automatic transfer first. Moodle is a barebones synthetic test instance. Full student/staff dashboards, university iLearn/Okta authentication, automated submission intake, numeric rubric scoring, complete game-behaviour verification and participant evaluation are outside this experiment. No canonical report edits are owned by this task.

## Inspected baseline and provenance

- Majordomo source: `C:\Users\leony\Desktop\majordomo`; `engine/VERSION` reports **4.5.17** and `.zita-version` pins **v4.2.5**. The Python package metadata is older (4.2.0); it is not used as the application version.
- Moodle source: `D:\moodle`; `public/version.php` reports **5.2.4 (Build: 20261005)**, core version **2026042004.00**. Its environment matrix requires PHP >=8.3 and PostgreSQL >=16. No root installation config was present when inspected.
- Existing feedback return: Majordomo's `engine/ilearn/upload.py:upload_feedback` already posts feedback to Moodle's grading form, including extracted attemptnumber. Its surrounding iLearn authentication is institution-specific. This experiment investigates an alternative local transfer route; it does not claim to introduce Moodle feedback return for the first time.
- Cloned dependency after the user's review: `MQ-EdTech/Zita`, tag **v4.2.5**, detached commit **0f479da2b43830195d4d4ae4a805f75e48e636c9**. The upstream tag's instructions and pom confirm Java sources, PMD 7.22.0, Java 11 main target and Java 17 test target. The older instructions in Majordomo's bundled source snapshot disagree; the reviewed clone was used for the build.
- Source checksums, actual Java/Python versions, JAR checksum and analysis configuration are in [analysis/provenance.json](evidence/analysis/provenance.json). Source inspection did not read Majordomo's private database or credentials.

## Environment observations and tested alternatives

The installed JDK 17 and Maven 3.9.15 successfully built and tested the pinned clone using an isolated Maven cache. Maven reports 294 tests, zero failures/errors and one skipped test; this is `mvn verify`, not a claim that every upstream shell/black-box suite was run. See [zita-build.log](evidence/zita-build.log) and [build-summary.json](evidence/build-summary.json). The sandbox could not reach GitHub; the identical reviewed clone succeeded with host network access.

Docker Desktop's Linux engine was initially stopped. Starting Desktop exposed a startup crash before the engine became available: `initializing Inference manager ... dockerInference ... The file cannot be accessed by the system`. The user approved repairing only this stale socket. Moving it, querying its Windows reparse data, and removing the verified zero-byte reparse point all failed with Windows error 1920 / the same inaccessible-file condition. No Docker factory reset or database/volume deletion was attempted. Docker could not build the proposed test runtime.

The user then approved isolated native runtimes. The successful environment is:

| Component | Actual configuration |
|---|---|
| Host | Windows 11 build 26200; AMD Ryzen 7 5700X, 8 cores / 16 logical processors; 34,243,227,648 bytes physical memory reported by Windows |
| PHP | PHP 8.3.36 x64 NTS; official Windows package version 8.3.36-1; task-local extracted runtime; memory_limit 512M, max_input_vars 5000 |
| PostgreSQL | Installed 18.3 binaries; separate task-local cluster and database `moodle_task2`; TCP 127.0.0.1:55432; 128MB shared_buffers, max_connections 100 |
| Moodle | Existing local 5.2.4 source copied to `runtime/moodle`; original `D:\moodle` unchanged; separate `runtime/moodledata`; successful CLI installation |
| HTTP | PHP built-in development server, single worker; 127.0.0.1:8080; site URL http://localhost:8080 |
| Test data | One course, two individual file-submission assignments, two students, one teacher, one restricted connector account and one unenrolled account; numeric grading disabled; email disabled |

The PHP archive checksum matched the [official PHP release metadata](https://downloads.php.net/~windows/releases/releases.json). The exact URL, package revision and SHA-256 are retained in [php-download.json](evidence/php-download.json); runtime extensions are in [php-modules.txt](evidence/php-modules.txt). Resources and endpoints are recorded in [native-environment.json](evidence/native-environment.json). Setup logs: [native-prepare.log](evidence/native-prepare.log), [moodle-install.log](evidence/moodle-install.log), [moodle-seed.log](evidence/moodle-seed.log).

The first native launcher waited for the PostgreSQL process tree rather than just its control process. The launcher was corrected to wait only for pg_ctl; installation then completed successfully. The installed PostgreSQL service's database directory and port were not used or altered.

## Fresh analysis evidence

The experiment runs Zita directly and through the unmodified local Majordomo `run_zita_detailed`, comparing outcomes, diagnostics and derived matches. It uses Majordomo's actual rule registry, ruleset overlay generator, derived-rule logic, metric calculator and student disclosure filter. It does not invoke Flask, iLearn authentication or an LLM. All sketches were authored for this test and contain no real student data.

| Fixture | pass | fail | N/A | Visible rules after existing filter | Maximum nesting depth |
|---|---:|---:|---:|---:|---:|
| a1 | 180 | 78 | 0 | 35 | 1 |
| a2 | 196 | 62 | 0 | 36 | 3 |
| b1 | 179 | 79 | 0 | 34 | 1 |
| invalid | 1 | 2 | 255 | 1 | 1 |

All four runs returned 258 rule outcomes. The invalid fixture generated real parser errors and is explicitly an error/provisional result, not successful analysis. Zita returned process exit code 0 even for this malformed input; the connector therefore checks `buildErrors` rather than equating exit success with valid assessment. Counts are tool outputs, not rubric scores. The source filter's smaller visible set is intentional disclosure, not lost source results.

Original tool JSON, Majordomo results, stderr, configuration and summary are retained in [evidence/analysis](evidence/analysis). The real N/A case is not fabricated or substituted for fresh analysis.

## Demonstrated connector route

The Python connector uses a restricted Moodle REST service and built-in `mod_assign_save_grade` feedback-comments fields. It checks live assignment metadata and rejects numeric grading being enabled, then passes grade=-1, an explicit attempt number, addattempt=false and applytoall=false. The before/after snapshots confirm zero numeric grades. This result does not establish preservation of existing numeric marks in a graded assignment; that configuration is explicitly rejected.

The task-local envelope adds a schema version, trusted Moodle binding, processing state and original generated result. It does not change Zita's or Majordomo's contracts. Binding metadata identifies the course, course module, assignment instance, user, submission, explicit attempt and modification timestamp, alongside source content hash. Source hashes use Majordomo's filename ordering and concatenation. The connector checks both live assessment metadata and downloaded submission content before writing.

Students receive only the existing student-filtered rule set. Full source records remain separate evidence. Rule guidance, outcomes, source lines and metrics retain their origin. Waiting, processing, available and error text are explicit; parser-error diagnostics are provisional and N/A is not converted to fail. Credentials and service tokens are held under ignored runtime storage and sent in POST bodies, including authenticated file downloads, not recorded in evidence.

The service is restricted to named synthetic users and five functions: assignment metadata, submission status, grades, submissions and saving feedback. The connector's grading/view capabilities are assigned only within the test course; a separate system role permits REST transport. Student and unenrolled tokens are included solely for denial tests. No account is granted institution-level access.

Batch states are exercised through controlled harness invocations. Majordomo's actual scheduled iLearn intake is not replaced, executed or redesigned. The state checks do not demonstrate a new automatic scheduler or measure time waiting for a real scheduled run.

This is a single-writer feasibility harness. Live preflight checks and feedback writes are separate operations: core REST does not atomically bind a write to a content hash. The user/assignment/attempt checks cannot establish production-grade concurrency safety. A dedicated plugin would need server-side revision checks and structured event storage for that stronger guarantee.

## Extension and exchange alternatives

| Alternative | Assessment for this task | What still needs verification |
|---|---|---|
| Built-in assignment feedback comments + REST | Demonstrated smallest transfer route: installed feedback display, context permissions and explicit-attempt saves. Current ungraded feedback is visible, with no custom Moodle plugin. | Default ungraded historical feedback is hidden in the student history view; check/write is non-atomic. Generic feedback text is not a structured result store. |
| Dedicated assignment feedback plugin | Candidate for future structured feedback, independent revision-checked ingestion, provenance and an explicit attempt-history view. | Merely creating a new feedback plugin will not bypass the core history renderer's grade=-1 gate. Its own history presentation, lifecycle, privacy/export and concurrency behaviour need implementation and tests. Not implemented here. |
| Local plugin with assessment links | Can own asynchronous processing records independently of grading and serve staff/student views through module-context checks. | Navigation and visibility must be implemented explicitly; weaker automatic integration with assignment feedback/history. Not implemented here. |
| Authenticated service exchange | Demonstrated primary route; local role checks, explicit attempts, source revision/hash checks, readback and retry passed without institution-specific SSO. | Non-atomic check/write limitation; no production credential lifecycle or deployment evaluation. |
| Controlled import/export | Assessed fallback. A Moodle-side CLI importer could share validation and call assignment APIs instead of writing grade tables directly. It was not needed because authenticated transfer succeeded. | No standalone import/export connector was executed. The controlled seeding/mutation scripts are test setup, not evidence of that alternative transfer route. |
| Existing form-based upload | Observed local Majordomo capability and comparison baseline. | Local manual-session adaptation and compatibility with this Moodle version are not established by reading the code. |

## Verification status

[unit-tests.log](evidence/unit-tests.log): **10 boundary tests passed**. These reject changed identity/revision fields, tampered source outcomes or metrics, unknown schema/state, numeric grading being enabled, and attempts to label the real parse-error case as available. They also check text escaping, explicit zero-based attempt encoding and reference separation.

| Live check group | Result and evidence |
|---|---|
| Initial transfer, states, permissions and association | **20 passed, 0 failed**: [live-results.json](evidence/live-results.json), [live-run.log](evidence/live-run.log). Waiting, processing, available and parser-error feedback saved/read back; another assignment isolated; students read their own feedback and were denied each other's; teacher read both; anonymous and unenrolled access denied. |
| Source fidelity, reopened attempts, student write denial, retry and content changes | **16 passed, 0 failed after targeted retest**: [extended-results.json](evidence/extended-results.json). A new attempt retained the original API feedback history; old/new/other-assignment records remained distinct; a changed source within the same attempt was rejected without changing feedback. |
| Final persisted-record reconciliation | **5 result records, 141 displayed rule rows and 40 metric values reconciled** against the original source records: [final-reconciliation.json](evidence/final-reconciliation.json). This count includes the same a1 source on two distinct assignments; it is not a cohort statistic or score. |
| Numeric-grade check | Before: 0 grade records. After: 5 assignment grade-carrier records with grade=-1 and 5 feedback records, **0 numeric grades**. See [before](evidence/moodle-snapshot-before.json) and [final](evidence/moodle-snapshot-final.json) snapshots. |

The initial extended run had one harness reporting failure: it read the mutation helper's `attempt` field as `attempt_number` after the connector had correctly rejected changed content. The original [initial result](evidence/extended-results.initial.json) and [log](evidence/extended-run.initial.log) remain. That field-name error was corrected; only the failed scenario was rerun, and unchanged feedback was also checked. See [extended-retest.log](evidence/extended-retest.log). Final records were reconciled again after restoration.

Retry evidence uses a declared fault injection: the client raises an error after Moodle has acknowledged the save. A retry recognizes the already-stored result reference and performs no second save. This demonstrates recovery from lost client observation, not an independently measured network outage or distributed exactly-once delivery.

## Native UI observations and remaining design work

Browser checks used the synthetic student accounts on the local site:

- Current feedback is visible while Moodle reports **Not graded**. Native feedback comments initially show a shortened summary; **View full** expands the rule table and metrics. [Student screenshot](evidence/screenshots/student-feedback-current.png), [initial student DOM](evidence/student-feedback-dom.txt).
- The malformed sketch is labelled **Processing error — results are provisional**, with 255 unassessed checks and no conversion of N/A into a successful result. [Error screenshot](evidence/screenshots/error-feedback.png), [error DOM](evidence/error-feedback-dom.txt).
- On reopening, Moodle shows attempt 2 and the previous attempt's source submission. **It does not display the previous ungraded feedback in that history table**, although `mod_assign_get_submission_status` returns its unchanged feedback plugins and the source reconciliation passes. [History screenshot](evidence/screenshots/attempt-history.png), [history DOM](evidence/attempt-history-dom.txt). The local core renderer explains the observation: `public/mod/assign/classes/output/renderer.php:930` accepts a history grade only when it differs from `ASSIGN_GRADE_NOT_SET`; `public/mod/assign/locallib.php:57` defines that value as -1. This is an observed limitation in this local version/configuration, not a claim about all Moodle deployments.

These observations support retaining the demonstrated service route as a baseline while designing a dedicated, context-checked history presentation. Future student/staff dashboards must not depend on core ungraded history automatically showing prior feedback. No core Moodle patch, fabricated numeric mark or completed dashboard is presented as the solution here.

## Conclusion and evidence boundary

A reproducible local result-transfer route is demonstrated: fresh pinned Zita analysis consumed through local Majordomo, trusted mapping and live source checks, authenticated Moodle feedback save, and readback with correct role/assignment/attempt association. [README.md](README.md) provides setup, fresh-run and repeat-verification commands. The test site is left running for review.

This is connector feasibility evidence on one Windows machine and a single-worker development server. It does not establish production deployment compatibility, atomic concurrency protection, benchmark timing, rubric coverage/validity, full game behaviour, participant understanding or educational benefit. The Snake rubric, learning-outcome mapping and later tool/language demonstrations were not implemented. A dedicated plugin and staff dashboard remain proposed work. The canonical thesis report and original local Moodle/Majordomo source files were not edited; only the methodology task owns consolidation into the report.
