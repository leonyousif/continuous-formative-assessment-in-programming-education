# Architecture and feedback lifecycle

A student can submit the same sketch twice or submit identical code in two assignments. A source hash alone cannot tell those submissions apart. The plugin combines a hash with Moodle's assignment, student and attempt identifiers so a learner can select the right feedback.

## Three experiments

```mermaid
flowchart LR
    S[Four synthetic Processing sketches] --> Z[Zita]
    Z --> M[Majordomo rules and metrics]
    M --> A[Captured analysis JSON]
    A --> C[Original comments connector]
    C --> H[Moodle assignment comments]
    A --> R[Revision connector]
    R --> P[Local Moodle plugin]
    P --> V[Student attempt history]
    A --> I[Archived registry inputs]
    I --> T[Standalone HTML demo]
```

- The [original experiment](../integration_feasibility/task2/FEASIBILITY.md) used the assignment comments API. Moodle retained ungraded comments that the default history page hid.
- The [plugin](../integration_feasibility/revision_ingestion/plugin/) stores a separate record for each result. **This is the route the Compose demo runs.** The original experiments used two separate native Moodle installations. Compose needs only one.
- The [metric registry](../extensibility_prototype/task3/INTERFACE.md) renders static HTML using its own frozen input copies. Its extension displays an existing nesting-depth measurement. It runs outside Moodle.

## What starts on a new machine

```mermaid
flowchart TB
    B[Browser on localhost] --> W[Apache and Moodle]
    subgraph Web container
        W --> P[Revision ingestion plugin]
        S[CLI fixture seeder] --> W
        S --> F[Local submission bindings]
        F --> C[Python connector]
        J[Captured JSON] --> C
        C -->|REST put and verify| P
    end
    P --> DB[(PostgreSQL)]
    W --> DB
    W --> D[(Moodle data)]
    subgraph Optional analysis profile
        U[Authorised pinned Git sources] --> Z[Build Zita and run Majordomo]
        Z --> X[Compare with archived results]
        X --> O[Local run report]
    end
```

The web port is bound to loopback. PostgreSQL has no published host port. Named volumes keep database files, the database password, Moodle files and private demo state across container recreation. The web service token belongs to the connector. Students sign in with ordinary Moodle sessions.

The seeder creates two individual, ungraded assignments and records the IDs Moodle actually allocated. Five bindings reuse four captured fixtures. Students A and B submit to the main assignment, A reopens it for a second attempt, and each student also submits to the second assignment. Student B's second-assignment sketch contains a parser error.

## Delivery and display

```mermaid
sequenceDiagram
    participant C as Python connector
    participant P as Moodle plugin
    participant D as Moodle database and files
    participant S as Student
    C->>P: put(envelope, payloadsha256)
    P->>P: Check digest, schema, tool versions and capability
    P->>D: Match assignment, student, attempt, timestamp and source hash
    alt Current revision
        P->>D: Lock result ID and store or recognise identical delivery
        P-->>C: stored or existing
        C->>P: verify(resultkey)
        P->>D: Recheck revision and stored digest
        P-->>C: Status and original envelope
    else Stale or unverifiable
        P-->>C: Reject delivery
    end
    S->>P: Open Programming feedback
    P->>D: Select logged-in student's attempt and recheck revision
    P-->>S: Visible rules and measurements, or a status
```

[The connector](../integration_feasibility/revision_ingestion/scripts/connector.py) computes a deterministic result ID from the envelope before adding the ID. It then hashes the final UTF-8 JSON bytes for transport. An identical retry returns the existing record. Reusing a key for different content fails.

The [student page](../integration_feasibility/revision_ingestion/plugin/student.php) defaults to the latest attempt. It checks assignment access, the logged-in owner and any marking-workflow release condition. Stale, missing or ambiguous records suppress feedback. A parser failure shows provisional checks without final measurements. Neither route assigns numeric grades in the demo.

## What the checks establish

A digest detects byte changes. The plugin still trusts the producer to provide truthful analysis and the intended student-visible rules. The result lock serialises plugin writers only. A student can change a submission after validation or after the page loads.

The optional analysis profile compares four new results with the archive. It does not publish the new results to Moodle. This keeps delivery replay and analysis reproducibility independently testable. See [setup](setup.md) for the commands and [evidence](evidence.md) for the original claims and their limits.
