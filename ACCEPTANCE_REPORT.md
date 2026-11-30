# Acceptance report

**19 passed · 1 blocked.** The demonstrated workflow uses a real browser, persistent application database and local simulated employer. Results refer to the delivered development configuration. [Verification record](evidence/verification.json)

The employer-routing extension has separate fixture coverage for automatic intake, company-first fallback, explicit review, sign-in, revocation and one-time submission. A participating employer and configured notification transport are still needed for external verification. [Regression report](TEST_REPORT.md) · [Workflow guide](EMPLOYER_WORKFLOWS.md)

The mobile browser journey closes the initiating window, signs in again, opens the question from Notifications, approves the application and checks the confirmation image. Testing used a phone-sized Chromium context on the workstation. [Captured mobile confirmation](evidence/mobile-confirmation.png)

| # | Criterion | Status | Supporting evidence |
|---:|---|---|---|
| 1 | User creates an account | Passed | The browser journey submitted the registration form and entered a fresh authenticated workspace. |
| 2 | User completes a candidate profile | Passed | Entered synthetic contact details and explicitly verified the profile in the UI. |
| 3 | User uploads a résumé | Passed | Uploaded a DOCX through the file input. Additional tests extracted PDF text and rejected invalid documents. |
| 4 | Résumé parsed into editable information | Passed | Extracted Python and SQL facts. Opened the Python record in the editor and verified it. |
| 5 | User defines preferences | Passed | Interpreted a natural-language remote role and $85,000 minimum. Inspected the structured salary and saved the criteria. |
| 6 | System imports or discovers jobs | Passed | Imported six fictional jobs through the UI. Public adapter payloads and permitted employer JSON-LD have separate fixture tests. |
| 7 | Jobs normalized and deduplicated | Passed | Reimported the six records and asserted exactly six remained. Separate tests cover tracking URLs, distinct requisition queries, multiple sources and partial expiry. |
| 8 | Matching engine ranks jobs | Passed | Recommended Matches ordered the roles using the verified candidate information. Backend tests checked score, unknown compensation, exclusions and evidence coverage. |
| 9 | User selects a recommended job | Passed | Opened the Application Developer match at fictional Northline Systems. [Ranked jobs](evidence/recommended-matches.png) |
| 10 | System prepares materials | Passed | Chose a résumé version, prepared the application, compared original and tailored text, and verified the downloadable DOCX response. [Review](evidence/approval.png) |
| 11 | Browser worker opens simulated portal | Passed | A separate Playwright process navigated the allowed simulator and produced an encrypted, owner-scoped screenshot. |
| 12 | Worker completes supported fields | Passed | Verified contact text, file attachment, conditional dropdown, multi-page navigation, radio selection, checkbox handling and required-field validation in local fixtures. |
| 13 | Worker pauses for unfamiliar or sensitive questions | Passed | Conditional contact-window prompt paused the UI journey. Separate tests checked voluntary self-identification, unknown questions and challenge interruptions. [Question](evidence/review-question.png) |
| 14 | User reviews the application | Passed | Opened the application timeline and prepared materials, supplied the missing answer and returned to approval. |
| 15 | User approves simulated submission | Passed | Selected the explicitly labeled approval action. The server checked the snapshot revision. Concurrent approval tests accepted only one request. |
| 16 | System verifies confirmation | Passed | The worker compared the page receipt with the simulator ledger. A missing confirmation entered uncertain status and required reconciliation. |
| 17 | Application history updates | Passed | The UI asserted Submitted in history after receipt verification. [History](evidence/history.png) |
| 18 | Analytics reflect recorded activity | Passed | The UI asserted one confirmed submission. API tests checked filtered output, CSV and interview counts. [Analytics](evidence/analytics-recorded.png) |
| 19 | State survives a **container** restart | **Blocked** | Windows process restart, PostgreSQL process restart and encrypted fresh-storage restore passed. The Docker engine was unavailable. A dedicated [container recreation test](scripts/compose_check.py) is ready for a local Linux AMD64 engine. |
| 20 | Project starts using documented commands | Passed | The Windows PowerShell startup script applied migrations and started the web, API, portal, scheduler and worker. Health and the browser journey succeeded on port 8787. Linux startup remains under criterion 19’s deployment gate. |

The [UI journey](scripts/ui_check.py), [workflow tests](tests/test_workflow.py), [policy tests](tests/test_policies.py), [integration tests](tests/test_integrations.py), [source provenance tests](tests/test_provenance.py) and [restart rehearsal](scripts/restart_check.py) contain the assertions. The [test report](TEST_REPORT.md) distinguishes local, mocked and blocked verification.
