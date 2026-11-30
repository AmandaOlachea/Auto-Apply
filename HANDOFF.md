# AutoApply morning handoff

## Android installation

The signed APK runs on Android 10 or later. Use the same private workspace address and personal account on the phone and PC. Android 15 emulator installation and separate cross-device application counts were verified. [Download the APK](web/public/downloads/AutoApply.apk) · [Setup and release verification](ANDROID.md)

## Phone workflow update

Pasted posting links are now durable. The simulated browser journey includes closing the initiating window, signing in from a fresh phone-sized browser, answering a new question, approving and opening the receipt image from the notification inbox. [Mobile confirmation screenshot](evidence/mobile-confirmation.png) · [Portal and MFA coverage](EMPLOYER_WORKFLOWS.md)

## Employer workflow update

The current build adds automatic queueing, About me import, employer-first routing, a scoped job-board fallback and human MFA continuity. Email and Google Chat can notify the owner. Employer delivery is off on the running workstation. All submission and notification tests used local or mocked services. [Operator and applicant instructions](EMPLOYER_WORKFLOWS.md) · [Current regression results](TEST_REPORT.md)

## Executive summary

AutoApply is running at **http://127.0.0.1:8787** on the Windows workstation. Select **Explore demo** for a private synthetic workspace. The complete discovery-to-reviewed-simulated-submission journey passed in the browser. Nineteen acceptance criteria passed. Container restart is the one blocked criterion.

To start the application again from the AutoApply directory:

```powershell
.\scripts\start.ps1
```

The initial setup can accept `-Python` for a specific Python executable. The prepared environment also starts with `.\.venv\Scripts\python -m scripts.dev`. [Startup, persistence and deployment details](DEPLOYMENT.md)

## Implemented and verified

- Accounts, protected sessions, profile verification, structured fact attributes, account import/export and deletion.
- Versioned PDF/DOCX intake, extracted-text preview, editable facts, selected résumé version, grounded tailored DOCX and cover letter, original-versus-tailored comparison.
- Public source adapters with mocked upstreams, permitted direct-page and CSV/manual import, normalized jobs, per-source attribution and expiry, weighted matching, editable preferences and scheduled searches.
- Assisted execution by default. The worker handles standard, multi-page, conditional, sensitive and interrupted simulated forms. Queue controls, review, exact-question answer reuse, revision-bound approval, daily caps and verified receipts are enforced server-side.
- Database-backed analytics, date filters and CSV, interview tracking, follow-up reminders, mock correspondence, read-only Gmail adapter and privacy-preserving external alerts.
- Encrypted archive and fresh-storage restore, schema migrations, diagrams, separate development and production Compose configurations, and Windows startup tooling.

## Screenshots and diagrams

| Workspace | Evidence |
|---|---|
| Overview | [Desktop](evidence/dashboard.png) · [Dark theme](evidence/dark-dashboard.png) · [Mobile](evidence/mobile-dashboard.png) |
| Discovery | [Discover Jobs](evidence/discover-jobs.png) · [Recommended Matches](evidence/recommended-matches.png) |
| Preparation and review | [Queue](evidence/application-queue.png) · [Question requiring input](evidence/review-question.png) · [Approval and materials](evidence/approval.png) |
| Candidate management | [Résumé Manager](evidence/resume-manager.png) · [Candidate Profile](evidence/candidate-profile.png) · [Answer Library](evidence/answer-library.png) |
| Activity | [Confirmed history](evidence/history.png) · [Browser Sessions](evidence/browser-sessions.png) · [Interview Tracker](evidence/interview-tracker.png) · [Recorded analytics](evidence/analytics-recorded.png) |
| Operations | [Notifications](evidence/notifications.png) · [Settings](evidence/settings.png) · [System Health](evidence/system-health.png) |
| Architecture | [Service diagram](evidence/architecture.svg) · [Database relationships](evidence/entity-relationships.svg) · [31-table schema](SCHEMA.md) |

## Results and security findings

The backend suite passed all 74 tests on SQLite and all 74 on PostgreSQL 18.7. The strengthened backup test also passed independently on both engines. Three frontend unit tests, the production build, full browser journey and all 14 mobile page checks passed. Axe reported zero violations on its 15 tested surfaces. The application preserved the uploaded résumé checksum, history and verified receipt through a service restart and an encrypted restore. [Test report](TEST_REPORT.md) · [Acceptance matrix](ACCEPTANCE_REPORT.md)

The screenshot permission query was repaired and retested. Snapshot changes invalidate previous approval, uncertain submissions require receipt reconciliation, and provider-origin changes clear stored keys. Dependency scans reported zero known advisories at the time of verification. Host access, full malware scanning, long-term key rotation, production browser isolation, quotas and commercial tenancy remain security review items. [Security assessment](SECURITY.md)

## External dependencies and deployment readiness

The demo runs with no external credentials. Public board discovery needs a board identifier, and direct employer discovery needs operator permission for the domain. Live provider testing requires a running local model or a separately billed cloud API configuration. Gmail requires an operator OAuth client and account consent. Email alerts require an operator SMTP sender. Google Chat alerts require a space webhook. The account chooses its channel. Verification used simulated submissions and mock delivery.

**ZimaOS readiness is conditional.** The repository contains Linux AMD64 Dockerfiles, private service networks, named volumes, health checks, resource limits, migrations, backup/restore tooling and a deployment guide. The Compose files passed static validation. The workstation’s Docker daemon was unreachable. Image build, browser startup in the production container, volume recreation and a ZimaOS staging install still need runtime evidence. The existing home server was untouched.

## Git checkpoints

| Checkpoint | Work |
|---|---|
| `6dd956b` | Isolated repository and initial delivery backlog |
| `42e5793` | Candidate workspace, sources and simulated application lifecycle |
| `a161490` | Responsive UI and first complete browser journey |
| `0fa7ed6` | Worker hardening, integration interfaces, deployment and cross-database regression suite |
| `8687f4f` | Initial acceptance evidence and morning handoff |
| `8a8993c` | Employer-first intake, optional employer transport, MFA continuation, About me, email and Google Chat |
| `ae0efc1` | Reconciliation and renewed consent for employer work after archive restore |
| `2350b89` | Employer workflow instructions and Windows delivery evidence |
| `e6694a2` | Pasted-link queue, private phone reviews, confirmation alerts and read-only image recovery |

Run `git log --oneline --reverse` for all checkpoints.

## Recommended next session

Run the disposable Linux AMD64 container acceptance test, restore an archive into a second Compose project, and measure startup, memory and browser stability before deploying to ZimaOS. This is a medium-complexity operational verification. The [prioritized backlog](ROADMAP.md) lists remaining tasks and complexity. The [next-session checklist](NEXT_STEPS.md) gives the execution order.
