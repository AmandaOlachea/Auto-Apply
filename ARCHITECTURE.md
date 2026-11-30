# System architecture

![AutoApply service architecture](evidence/architecture.svg)

## Components

Next.js serves the interface and proxies the same-origin `/api/v1` routes to FastAPI. SQLAlchemy Core handles bound queries. Alembic owns schema migration. PostgreSQL is the Compose database, while SQLite with foreign keys and WAL supports the Windows workstation. Both use the same domain and worker code.

The scheduler reads the public source registry, leases due refreshes, stores normalized listings and recomputes matches. It also delivers reminders, expires screenshots, clears expired authentication records and dispatches opted-in generic email or Google Chat notices. A complete board fetch is required before marking a source listing expired. Multiple source origins can attest to one canonical job.

The worker polls the database for pending attempts. Creating an application, changing its status and requesting work are transactional. PostgreSQL serializes policy decisions for each owner and locks candidate work before claiming it. SQLite uses immediate write transactions. The personal-use default is one worker. Prepare leases can recover after interruption. An expired submit lease enters reconciliation.

## Candidate and AI data flow

1. A bounded upload enters a separate parser process. Extracted paragraphs become unverified candidate facts with source-version provenance. The original bytes and extracted text are encrypted.
2. A user verifies profile contact details and candidate facts. Tailoring selects verified facts from the chosen résumé and manual profile records. Each generated résumé and cover letter is reproducible from the application snapshot.
3. Rules compare skills, role, geography, compensation, education, experience and exclusions. Unknown values reduce evidence coverage. Optional AI processing can extract quoted requirements from a job description or propose search preferences. Model output cannot call tools, change policy or supply verified candidate facts.
4. Browser preparation uses the frozen snapshot. Unknown questions create central review requests. Explicit exact-question answers may be reused. Changed contact details or changed/revoked facts invalidate submission eligibility. Regenerating materials advances the revision and resets approval.

Pasted links enter an owner-scoped persistent inbox. The scheduler leases them before reading published listings. Unsupported links can be completed manually. Each verified submission creates a private confirmation notification in the same transaction. Employer confirmation rendering uses encrypted pending work and never reissues the application POST.

## Employer execution

The base Compose worker runs on internal networks. The optional employer profile gains egress and a read-only route registry. An account chooses unattended intake, delivery and approval independently. The scheduler creates one application per canonical job. A route fingerprint binds the selected company or board form to the prepared revision. The worker checks current eligibility and consent again before issuing the single submission request. An encrypted, expiring authorization row supports device-flow polling. On an attended workstation the applicant can use a fresh sign-in browser and inspect the prepared payload locally. [Employer workflow and limitations](EMPLOYER_WORKFLOWS.md)

## Application transitions

```mermaid
flowchart LR
  D[Discovered] --> E[Evaluated]
  E --> R[Recommended]
  E --> Q[Queued]
  R --> Q
  Q --> P[Preparing]
  P --> U[Awaiting user input]
  U --> Q
  P --> A[Awaiting approval]
  A --> T[Ready to submit]
  T --> S[Submitting]
  S --> C[Submitted with receipt]
  S --> X[Submission uncertain]
  X -->|Receipt reconciliation| C
  P --> F[Failed]
  F -->|Safe retry| Q
  C --> I[Interview requested]
  C --> J[Rejected]
  I --> O[Offer received]
```

Pause, resume, skip, withdrawal and priority changes are guarded server-side. A repeated enqueue returns the existing application. An approval names its revision. The worker checks eligibility, reservations, daily limits and revision again at dispatch. A lost response never schedules another submit automatically. The simulator stores one unique receipt per attempt token.

## Service interfaces

| Interface | Typical input and output |
|---|---|
| Authentication and state | Registration, sign-in, logout and demo creation issue an opaque session cookie. The authenticated state response includes a CSRF token and owner-scoped records. |
| Candidate and search actions | Profile, fact, answer, preference and job-source changes validate input in one transaction. Document upload accepts multipart PDF/DOCX and returns a version ID. |
| Application actions | Queue a job with a selected version, approve a revision, respond, regenerate, prioritize, pause, resume, retry, cancel, withdraw or reconcile. |
| Documents, analytics and export | Authenticated downloads serve original files, tailored DOCX, screenshots, account JSON and filtered CSV metrics. |
| Mail | Session-bound OAuth with PKCE, read-only search and explicit message association. Synthetic correspondence follows a local classification path. |
| Provider configuration | Mock, Ollama and OpenAI-compatible chat interfaces. Allowlisted bases, encrypted keys, explicit request budgets, connection tests and deterministic fallback. |

The desktop build uses one state response and periodic refresh for a personal workspace. A larger multi-user product will need pagination, incremental updates and retention policies sized for larger histories.

## Data model

The [entity relationship diagram](evidence/entity-relationships.svg) and [column reference](SCHEMA.md) cover all application tables. Candidate fact kind and encrypted attributes represent employment, education, skill and other credential types. User-owned tables have foreign keys or derive ownership through an application or résumé. Sessions store only token digests. The simulator stores opaque receipt tokens in a separate SQLite database.

## Discovery references

Greenhouse, Lever and Ashby adapters use public listing interfaces. Direct employer imports require an operator-approved HTTPS host, an allowed robots path, and structured JobPosting data. Repeated failure preserves the last successful source snapshot. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) · [Lever postings API](https://github.com/lever/postings-api) · [Ashby public job postings](https://developers.ashbyhq.com/docs/public-job-posting-api)
