# Test report

## One-command SSH installation

Eight installer and packaging tests passed on the workstation. The shell rehearsal used fixture Docker and download commands, a real source tarball and the Python credential bootstrap. It exercised retry after model download failure, readiness reporting, secret preservation, private address validation and refusal to reuse a foreign Compose project. The local Docker Compose CLI also validated the service definitions. A running Linux Docker engine was unavailable for an end-to-end container installation.

## Local model and application questions

The SQLite regression suite passed 86 tests. Its two optional local-model and phone-browser cases were also run with their dependencies enabled. All seven answer tests passed in that run. Real Qwen2.5 0.5B inference selected the SQL project from two verified records and automatically drafted the collaboration answer when a phone-sized Chromium browser opened a review. The test verified the pending application had no saved response until the user approved it. Tests also covered stale review IDs, unverified or changed facts, invalid model citations, insufficient duration evidence and sensitive questions. The frontend unit tests and production build passed. Docker Compose validated the AI-enabled service graph offline. ZimaOS container execution remains unverified.

## Android release 1.0 and cross-device regression

The signed APK passed Android signature and alignment verification and all 17 address-validation cases. The Android 15 AOSP emulator installed the APK, opened its native launcher, exercised the inline error, handed off the HTTPS address to the browser and reopened the saved address after both apps stopped. [Setup screenshot](evidence/android-connect.png)

All 75 backend tests passed on both SQLite and PostgreSQL. In the two-device browser check the desktop stayed signed in during phone approval and its Confirmed count changed from 00 to 01 automatically. All four dashboard counters agreed and both histories showed the submitted application. Three frontend unit tests and the production build passed. Axe reported zero violations on the tested surfaces. The emulator test covers native setup and handoff. The two-browser test covers sign-in and dashboard data. A physical handset and the owner's private network remain untested.

## Earlier platform verification

Verified on Windows AMD64 on November 29, 2026. The [machine-readable results](evidence/verification.json) identify the code checkpoint. Tests used fictional accounts and local employer forms.

| Check | Result | Evidence |
|---|---|---|
| Python domain, API, database, browser, security and integration suite on SQLite | **74 passed**, 126.73 s | `python -m pytest -q` |
| Same suite on PostgreSQL 18.7 | **74 passed**, 130.85 s | Fresh private cluster created by `python -m scripts.postgres_check`. Migrations, locks, concurrent approvals, encrypted documents and database restart exercised. |
| Frontend unit tests | **3 passed** | `npm.cmd test --prefix web` |
| Next.js production build | **Passed** | `npm.cmd run build --prefix web` compiled, type-checked and produced standalone output. |
| Windows startup | **Passed** | The documented PowerShell launcher started the five local processes. Same-origin health returned ready with worker and scheduler heartbeats. |
| Full UI journey | **Passed** | [Browser test](scripts/ui_check.py) signs up, verifies a parsed fact, applies preferences, imports twice, prepares, answers, approves and checks history and analytics. |
| Browser adapter contracts | **Passed on local fixtures** | Generic, Greenhouse, Lever, Ashby and experimental Workday contracts each exercised a multi-page form and verified receipt. |
| Accessibility and responsive layout | **Passed automated checks** | Zero reported axe violations on 14 desktop surfaces and the dark dashboard. All 14 sections visited at 390 px without document overflow. [Axe output](evidence/accessibility.json) |
| Interruption and recovery | **Passed** | CAPTCHA, MFA, sign-in, identity check, unexpected/sensitive question, validation, network failure, interrupted submit, missing confirmation, explicit reconciliation and duplicate approval. |
| Security and privacy regressions | **Passed** | CSRF, account isolation and deletion, login throttling, body limits, malformed uploads, private DNS, provider allowlists, injection containment, stale facts, spending limits and encrypted restore. |
| Optional integrations | **Passed with mocks** | Read-only Gmail token exchange, state replay rejection, message deduplication and human association. SMTP and Google Chat adapters used mock transports. Neither sent an external message. |
| Dependency checks | **Passed at scan time** | pip-audit reported zero known advisories in 42 locked Python distributions. npm reported zero production dependency advisories. Container OS packages await an image build. |
| Workstation restart and encrypted restore | **Passed** | API, worker and portal restarted. Session, profile, résumé SHA-256, timeline, analytics and receipt persisted. Independent archive restore into fresh storage reproduced those records and invalidated sessions. [Rehearsal](scripts/restart_check.py) |
| Compose parsing | **Passed** | Production, development override and maintenance profile validated with Docker Compose 5.1.4. |
| Linux container startup, restart and ZimaOS deployment | **Blocked / undeployed** | Docker CLI was installed. Neither standard local Windows engine pipe responded. The local-only container acceptance runner stopped during engine preflight. |

The employer regression tests used loopback HTTP servers, in-memory OAuth responses, and real Chromium for a simulated human sign-in. They verified automatic intake, both destination choices, both desktop review modes, device authorization, stopping on a changed form or automation declaration, existing receipts, revocation before dispatch, and locking after an uncertain POST. The full UI journey also exercised About me import and approved introduction reuse. The optional employer Compose configuration parsed. The production frontend build and the local restart/restore rehearsal passed. At the subsequent restore-hardening checkpoint the changed backup test passed independently on SQLite and PostgreSQL. No real employer route has been verified. [Employer tests](tests/test_live.py) · [MFA tests](tests/test_desktop.py) · [Approval and intake tests](tests/test_intake.py)

The mobile regression closed the originating desktop context, signed into the same account from an independent 390×844 Chromium context, opened the pending question in Notifications, supplied an answer, approved, and decoded the confirmation image. A pasted link queued before disconnect remained available for manual completion. Pasted Greenhouse, Lever and Ashby links were normalized against fixture responses. A forced Chromium failure left the employer receipt intact, and a subsequent worker run rendered its image without issuing another POST. Simulator reconciliation also produced a retrievable image. A malformed-head fixture uncovered a receipt-rendering error. Both database runs include the corrected parser. Delivery tests used mock email and Google Chat transports. [Phone and recovery tests](tests/test_phone.py) · [Mobile screenshot](evidence/mobile-confirmation.png)

One warning remains in the Python runs. Starlette deprecates its current httpx-backed test client transport. This affects the test harness. Production API, worker and browser flows completed successfully.

## Reproduce

Run from the repository. Keep the workstation stack running for `scripts.ui_check`. The test suite creates isolated storage, and the PostgreSQL helper provisions a separate test cluster on a random loopback port.

```powershell
.\.venv\Scripts\python -m pytest -q
npm.cmd test --prefix web
npm.cmd run build --prefix web
.\.venv\Scripts\python -m scripts.ui_check
.\.venv\Scripts\python -m scripts.restart_check
.\.venv\Scripts\python -m scripts.benchmark
```

For the optional native Windows PostgreSQL rehearsal:

```powershell
npm.cmd install --prefix .runtime/pg --ignore-scripts --no-fund --no-audit @embedded-postgres/windows-x64@18.7.0-beta.19
.\.venv\Scripts\python -m scripts.postgres_check
```

For the Linux container gate, use [the deployment guide](DEPLOYMENT.md) and `python -m scripts.compose_check`. The UI test creates synthetic demonstration and test accounts on the chosen **loopback** development instance.

## Performance sample

An isolated SQLite fixture contained 506 jobs. Import plus full reranking took 0.52 seconds. Twenty warm workspace reads including analytics had a median of 6.9 ms and a p95 of 10.7 ms. These are application/database timings on this workstation. They exclude network latency, browser rendering and concurrent users. Target hardware and large histories require separate measurement.

## Limits of this evidence

Axe covers machine-detectable accessibility issues. Manual assistive-technology evaluation remains open. Employer adapter results apply to the local fixtures. Third-party permissions, external models, live email delivery, Docker image builds and ZimaOS behavior were not exercised.
