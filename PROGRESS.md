# Development progress

## Public GitHub release and SSH installer

Added a fresh-install command for the public Auto-Apply repository. It downloads the source archive, isolates its Compose project, preserves existing database passwords on retries, and reports success after checking the dashboard and model. Local shell rehearsals covered a failed model pull, a successful retry and a conflicting project. Container startup on ZimaOS remains a field check.

## Verified career answers and optional local model

The phone review can now draft from still-verified application facts and show its sources. The AI-enabled Compose configuration downloads Qwen2.5 0.5B on the server. A real local Ollama run chose the relevant SQL project and a phone-browser test exercised automatic drafting, editing controls and explicit approval. The desktop project has no public Git remote. [Verification details](TEST_REPORT.md)

## ZimaOS custom-app packaging

Added an offline Compose import generator, local image preparation script and transferable source ZIP. The package binds only the web service to the chosen tailnet IP. The generated import keeps the worker, database, secrets and migrations. A Linux engine and ZimaOS importer run remain outstanding. [Installation steps](DEPLOYMENT.md#zimaos-custom-app-import)

## Android client and shared accounts

Delivered a signed Android 10+ APK and installed it on a disposable Android 15 emulator. The native setup accepted a private HTTPS origin, displayed a validation error for an empty address and reopened the stored workspace on relaunch. A separate two-session browser test approved a simulated application from the phone viewport and confirmed that the open PC dashboard updated automatically. User-owned phone installation and home-server access remain field checks. [Android guide](ANDROID.md)

## Milestone record

| Milestone | Delivered | Verification at the milestone |
|---|---|---|
| Repository and architecture | Created AutoApply in a new sibling directory, initialized Git, created the ten tracking files and chose the local development path. | Git, Node, npm and Compose CLI available. Docker daemon unavailable. Bundled Python supported a project-local virtual environment. |
| Foundation, candidate and discovery | Added schema, migrations, authentication, file extraction, candidate facts, modular imports, matching rules, state transitions and the simulator. | Eight initial backend domain tests and three frontend model tests passed. |
| First end-to-end workflow | Implemented the responsive workspace, template answers, review, browser execution and verified receipts. | Browser registered a user, uploaded a document, resolved a conditional question, approved and observed history and analytics. Fixed the screenshot download join uncovered by backend testing. |
| Worker and integration hardening | Added per-owner locking, exact-question reuse, automatic-mode gates, stale-fact protection, five fixture adapter contracts, reminders, OAuth and generic notification dispatch. | Cross-database suite, interruption and concurrency cases passed. Fixture browser contracts, mock OAuth exchanges and notification payloads exercised. |
| Data retention and deployment | Added encrypted backups, fresh-storage restore, provenance-aware expiry, structured fact attributes, Linux Compose files and service heartbeats. | Final 50-test backend suite passed on SQLite and PostgreSQL. Process restart and fresh-storage restore retained document checksum, events, analytics and matching simulator receipt. |
| Delivery | Captured desktop, dark and mobile evidence, generated architecture and schema diagrams, documented setup, security, deployment and remaining work. | Production frontend build, three frontend unit tests, complete UI journey, all 14 mobile pages and 15 automated accessibility surfaces passed. Compose configuration passed. |
| Employer-first automation | Added About me, exact-answer reuse, automatic intake, scoped company/board contracts, authenticated submission and email or Google Chat alerts. | Fixture tests cover direct and fallback routes, desktop MFA in both modes, device authorization and receipt uncertainty. The enhanced browser journey includes About me. Restored employer work is locked for reconciliation. |

## Phone workflow

Added a persistent inbox for pasted job links, mobile review controls and confirmation notifications. Chromium captures the simulator page or renders the employer receipt response offline. A browser failure leaves the verified receipt intact. The read-only image job can resume on another worker run. A separate authenticated mobile browser context exercised the outstanding question, approval and screenshot after the desktop window closed.

## Current status

| Status | Work |
|---|---|
| Implemented and verified | Local account-to-receipt journey, both database engines, transactional approvals, worker recovery, deterministic matching, sample discovery, file parsing, restart and encrypted restore. |
| Implemented with mocked dependencies | Public boards, optional model protocols, Gmail read-only exchange and message classification, external notification payload. Five platform form contracts verified against local simulations. |
| Implemented but unverified in target environment | Linux AMD64 image startup, named-volume behavior during container recreation, Compose backup/restore invocation, live authorized provider connections and ZimaOS private access. |
| Partially implemented | Résumé parsing supports text-based documents and known headings. Discovery uses configured public boards and approved employer JSON-LD. Automated accessibility coverage needs manual assistive-technology evaluation. |
| Blocked | Acceptance criterion 19 needs a running local Linux-container engine. |
| Not started | Commercial organizations and billing, large-scale queue tuning, independent security audit, operator credential recovery and the first employer-specific authorized production rollout. |

[Acceptance report](ACCEPTANCE_REPORT.md) · [Verification record](evidence/verification.json) · [Prioritized backlog](ROADMAP.md)
