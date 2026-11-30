# Prioritized development backlog

| Priority | Task | Current state | Complexity | Completion evidence |
|---|---|---|---|---|
| P0 | Linux AMD64 Compose creation, restart and archive rehearsal | Blocked by missing local engine | Medium | Disposable stack passes acceptance 19, encrypted backup restores to a fresh Compose project, and Chromium runs under the target security settings. |
| P0 | Validate ZimaOS and private tailnet access | Unverified, intentionally undeployed | Medium | Owner-approved staging install passes authenticated mobile access, backup rehearsal and resource checks. |
| P1 | Validate optional OAuth, Ollama/cloud and email or Google Chat delivery | Implemented with local or mocked transport evidence | Medium | Operator-authorized integrations pass with restricted permissions, explicit consent and verified billing settings. |
| P1 | Physical phone and private worker desktop rehearsal | Fresh mobile-size browser context verified, private viewer integration tested with a fixture | Medium | On an owner-authorized always-on host, verify an inbox alert, employer device authorization or gateway sign-in, and private receipt image from a phone. |
| P1 | Live public-board compatibility checks | Adapter contracts verified with fixtures | Small | Approved board identifiers yield expected attribution, location, refresh and expiry. |
| P1 | Independent accessibility and security review | Automated coverage verified | Medium | Keyboard/screen-reader evaluation, dependency/image scans, operational retention and threat review. |
| P2 | Large-history pagination, incremental state updates and work-queue load testing | Single-user benchmark verified | Medium | Measured throughput and bounded memory on representative data and target hardware. |
| P2 | Richer résumé extraction and multilingual preference interpretation | Conservative English text parsing implemented | Medium | Labeled document corpus and accuracy targets, including source traceability. |
| P2 | Operator password recovery, key rotation, storage quotas and parser isolation | Partially implemented | High | Recovery drills, rate tests and isolation review. |
| P3 | Commercial organization accounts, billing and tenant administration | Not started | High | Separate product scope and security review. |
| P1 | Verify the first permitted employer staging workflow | Operator-configured native form transport and MFA tested on local fixtures | Medium per employer | Obtain platform permission, verify the contract and confirmation semantics in staging, then review opt-in for that specific route. |

Small means a focused change or rehearsal. Medium spans multiple components or an integration environment. High requires a separate design and verification cycle.
