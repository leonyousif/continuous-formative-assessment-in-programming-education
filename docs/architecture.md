# Architecture and component boundaries

This repository contains two production components on `main`: the Moodle revision-bound ingestion plugin ([`moodle/local/revisioningest/`](../moodle/local/revisioningest/)) and the declarative assessment worker pipeline validator ([`worker/`](../worker/README.md)).

## System overview

A student can submit the same sketch twice or submit identical code across two assignments; a source hash alone cannot distinguish those submissions. The Moodle plugin combines a SHA-256 content hash with Moodle's course, course-module, assignment, user, submission, attempt number and modification timestamp so each learner sees feedback bound to the right attempt.

```mermaid
flowchart LR
    subgraph Worker ["Assessment Worker (worker/)"]
        P[Pipeline YAML] --> L[Strict YAML Loader]
        R[Adapter Registry YAML] --> L
        L --> V[Schema & Contract Validator]
        V --> G[Deterministic DAG Layers]
    end

    subgraph Moodle ["Moodle Local Plugin (local_revisioningest)"]
        API["REST API: put / verify"] --> REV["revision::check()"]
        REV --> DB[(local_revisioningest_result)]
        STU["student.php + student_view"] --> REV
        DB --> STU
    end
```

*(Note: Runtime adapter execution and automated Moodle queue polling are planned for subsequent releases; the current worker package provides static YAML, schema, contract and DAG validation only.)*

## Moodle delivery and display lifecycle

```mermaid
sequenceDiagram
    participant C as Authenticated producer
    participant P as local_revisioningest
    participant D as Moodle DB and File API
    participant S as Student
    C->>P: put(envelope, payloadsha256)
    P->>P: Check SHA-256 digest, schema, versions and capability
    P->>D: Match assignment, student, attempt, timestamp and source hash
    alt Current revision
        P->>D: Acquire per-result lock; store or recognise identical delivery
        P-->>C: stored or existing
        C->>P: verify(resultkey)
        P->>D: Recheck revision and stored digest
        P-->>C: status and original envelope
    else Stale or unverifiable
        P-->>C: Reject delivery
    end
    S->>P: Open Programming feedback
    P->>D: Select logged-in student's attempt and recheck revision
    P-->>S: Visible rules and measurements, or status notice
```

- [`classes/external.php`](../moodle/local/revisioningest/classes/external.php): Validates `payloadsha256`, decodes the JSON envelope, enforces `local/revisioningest:exchange`, checks current revision freshness, acquires a per-result Moodle lock, and stores or verifies records idempotently.
- [`classes/revision.php`](../moodle/local/revisioningest/classes/revision.php): Performs point-in-time verification against Moodle's assignment, submission record and stored `.pde` file content hashes.
- [`classes/student_view.php`](../moodle/local/revisioningest/classes/student_view.php) and [`student.php`](../moodle/local/revisioningest/student.php): Default to the logged-in student's latest attempt, enforce assignment access and marking-workflow release checks, project only allowlisted display fields, hide stale/malformed/conflicting records, and label parser failures as provisional without final measurements.

## Assessment worker pipeline validation

The [`worker/pipeline/`](../worker/pipeline/) package parses declarative v1 pipeline and adapter-contract YAML files as plain data only (rejecting unsafe tags, merge keys, duplicate keys, recursive aliases and executable command fields), enforces typed versioned input/output contract bindings across direct dependencies, detects cycles, and computes deterministic concurrent execution layers via `graphlib.TopologicalSorter`. See [`worker/README.md`](../worker/README.md) for the module breakdown and contract rules.

## Boundaries and limits

- **Point-in-time freshness:** `revision::check()` observes submission state at check time; Moodle submission writers do not share the plugin's per-result lock, so a submission can change between validation and storage or after page load.
- **Trusted producer:** `payloadsha256` detects byte corruption in transit or storage against an independently retained digest; it does not prove that an authenticated producer ran truthful analysis.
- **Assignment scope:** Individual, ungraded assignments only; group submissions and numeric grades are explicitly rejected.
- **Research history:** The synthetic Docker demo, replay connector, Thesis A experiments and archived evidence are maintained on the [`testing` branch](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/tree/testing) and the [Thesis A `v0.1.0` release](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/releases/tag/v0.1.0). See [installation and setup](setup.md) for deployment steps.
