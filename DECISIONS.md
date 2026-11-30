# Architectural decisions

| Decision | Reason and consequence |
|---|---|
| Android launcher with a browser tab | A native launcher remembers the private HTTPS origin. The existing responsive frontend, browser-managed sign-in and single account database serve both devices. The self-hosted worker continues after either client closes. |
| Isolated repository | The supplied parent contains other projects. All product source, evidence, local secrets and development state belong to AutoApply. |
| PostgreSQL production, SQLite workstation | A Docker engine was unavailable. The same migrations and domain tests run on both databases. A disposable native PostgreSQL cluster provides database-specific evidence on Windows. |
| Database work queue | Application attempts act as a transactional outbox. One database transaction records the event and work request. This removes Redis and Celery from a personal deployment. Scaling will require review of claim throughput and notification delivery. |
| Semantic Playwright adapters | A shared field engine and five adapter contracts operate local portals. Experimental Workday always needs human approval. Fixture evidence does not establish live employer compatibility. |
| Human verification before tailoring | Each candidate claim needs provenance and user verification. Deterministic DOCX generation prevents invented credentials. PDF/DOCX extraction is conservative and text based. |
| Separate browser and discovery trust zones | Default workers use the fixed simulation origin. The optional submission transport requires operator-approved same-origin contracts and applicant opt-in. A missing company form can select the authorized board before sending candidate data. |
| Local AI by default | The default mock and rules require no credentials. Users can opt into a provider for preference interpretation or evidence-bound requirements. Chat subscriptions and API billing are independent. |
| UTC events and explicit provenance | Timestamps use UTC, daily caps reset on UTC date boundaries, UI filters choose demo or personal jobs, and application snapshots record their simulation or employer destination. |
| Private first-owner registration | Compose disables additional account registration and demo creation by default. Bootstrap the first personal account via a trusted local connection before private remote access. |
| Central encrypted private-data archive | Backups include database content, the storage encryption key and simulator receipts. An independent passphrase protects the archive. Restore requires fresh storage and a matching schema. |
| Employer-controlled MFA | Device authorization or local browser sign-in keeps credential entry on the employer site. Explicit human verification lets unattended processing resume. |
| Private confirmation delivery | Store the receipt and notification before rendering employer proof offline. External email or Chat carries a generic notification and optional private inbox link. Pending image work is encrypted and has the same retention as the finished screenshot. |
| No external deployment | The home server, router, Docker applications and Tailscale settings remain outside session scope. Linux runtime verification remains a separate acceptance gate. |
