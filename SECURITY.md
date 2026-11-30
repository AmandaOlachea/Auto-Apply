# Security and privacy

## Threat boundaries

The application handles private employment information. Access uses Argon2id password hashes, random opaque session tokens, hashed session lookup, 24-hour expiration, HttpOnly/SameSite cookies, per-session CSRF tokens, cross-site request rejection and authentication throttling. Production HTTPS requires `SECURE_COOKIES=1`. PostgreSQL locks first-owner registration. Database queries use SQLAlchemy bound parameters.

Sensitive profile fields, candidate facts and attributes, original and extracted résumés, reusable answers, prepared snapshots, screenshots, interview notes and stored OAuth/API credentials use authenticated Fernet encryption. The encryption key lives in the private-data volume, separate from PostgreSQL. Jobs, account email, timelines, source identifiers and activity metadata are readable to a database administrator. A host administrator or compromised API process can read the application key. Use access-controlled storage and encrypted host disks for personal data.

## Content and network controls

- Requests and uploads have bounded sizes. Upload validation checks signatures, extensions, archive structure, uncompressed size, entry counts and PDF page limits. Parsing runs in a separate short-lived process with a timeout. Linux applies additional memory and CPU limits. The parser has no OCR or full malware scanner.
- Public discovery uses HTTPS, checks resolved IP addresses, pins the connection to a validated address and verifies TLS for the original hostname. Redirects are rejected. Direct employer URLs need an operator allowlist and a robots permission check. Manual entries can be stored without fetching their URLs.
- AI output is untrusted. Only small typed preference fields and exact phrases from a job description can enter analysis. No model receives execution tools or policy-changing authority. The provider key is cleared on a provider or origin change. Remote providers receive explicitly requested preference or job text.
- The simulated browser runs a fresh context per attempt. Its request interceptor permits only the local fixture URL. Service workers are blocked. Simulator-generated receipts require format and server verification. Local challenges pause processing. Base deployments isolate the worker and simulator on internal networks. Explicitly enabling the employer override grants the worker outbound access. Its HTTP client pins validated public TLS endpoints, rejects unapproved redirects, and sends once to the approved destination. Employer MFA grants expire and are excluded from backups. Desktop sign-in contexts are ephemeral. Only application-origin cookies enter the private in-memory HTTP client. The preview uses a separate offline context. Operator contracts and approved identity providers are trusted inputs. External-site permissions and compatibility require employer-specific verification.
- Source, OAuth and provider errors avoid printing bodies, tokens or candidate material. Startup commands disable Uvicorn access logs. Session snapshots and account exports are available only to the owner. Keep downloaded exports private.
- Email and Google Chat alerts send fixed generic text to operator-configured destinations. Gmail access uses a read-only scope, PKCE and a session-bound, expiring OAuth state. The user selects the application to search and confirms a message association before a status change. Disconnecting removes the local refresh token. Revoke the OAuth grant in Google to invalidate it remotely.

## Retention and deletion

Screenshot retention is configurable per account. Scheduler cleanup clears both the encrypted image and any encrypted pending render source. A native employer confirmation is rendered offline in a fresh Chromium context. The receipt is committed independently of the image. Alerts can include an operator-configured private HTTPS inbox link. Opening the link requires a normal authenticated session. Follow-up reminders are idempotent. Deleting an account cascades through its application data, answers, credentials and files. An existing encrypted backup has an independent lifecycle. Simulator receipts contain opaque identifiers and persist in the separate fixture store.

## Findings and residual risk

The test run found an ambiguous SQL join on screenshot retrieval. The fix uses explicit foreign-key joins and has an owner-scoped binary-download regression test. Other hardening includes revocation checks against prepared facts, provider-origin secret isolation, authenticated archive restore, immutable approval revisions and uncertain-outcome reconciliation.

The app has a personal-use security baseline. Commercial multi-tenancy, disk-level protection, production browser sandbox behavior, Linux image scanning, third-party integration permissions and a manual accessibility audit still require review. Resource limits bound each parser process, while system-wide upload quotas and a dedicated containerized scanning service remain backlog items. Password recovery and key rotation procedures need further work.

## Reproduce dependency checks

```powershell
npm.cmd audit --prefix web --omit=dev
.\.venv\Scripts\python -m pip install pip-audit
.\.venv\Scripts\python -m pip_audit -r requirements.lock
```

See [the test report](TEST_REPORT.md) for the scan snapshot. Advisory results change over time. Before operating a built image, scan the resulting image and its OS packages on the intended Linux runtime.
