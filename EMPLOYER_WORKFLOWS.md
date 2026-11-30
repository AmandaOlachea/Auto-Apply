# Employer applications, review and sign-in

The normal startup opens a private simulator. This release also includes an opt-in submission worker for a narrow class of authorized native HTML forms. All verification used local fixtures. The repository ships with zero real employer routes.

## Paste links and continue from a phone

In **Discover Jobs → Import jobs → Paste posting links**, paste up to 25 public HTTPS listings, one per line. After the queue acknowledges them, you can close the browser. The scheduler claims each link from the database and resumes interrupted reads. **Pasted job links** shows the result. The host running AutoApply must stay awake. Running it on the laptop that you power off also stops the worker.

| Link or interruption | What AutoApply does |
|---|---|
| Greenhouse, Lever or Ashby public posting | Resolves the requisition against the publisher feed, imports that posting, and ranks it. When automatic intake is enabled, an eligible match enters the queue. [Greenhouse](https://docs.greenhouse.io/job-board.html) · [Lever](https://github.com/lever/postings-api) · [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) |
| Another public posting, including Workday, iCIMS, Oracle or a custom site | Saves the link. For an operator-permitted site it looks for published JobPosting data after checking robots permissions. Where extraction is unavailable, **Enter details** lets you complete the record. Live submission still needs a verified, permitted workflow for that site. |
| New question or approval | Sign in on your phone, open **Notifications**, and select **Review** on the relevant item. Submit the answer or approve. A stale question response prompts you to reopen the review. |
| Employer device sign-in | Follow the employer verification link and complete MFA directly on the employer’s page. The server polls for confirmation and resumes when authorized. |
| Ordinary employer browser sign-in | Use the worker's graphical desktop. A private remote-desktop gateway on that same host lets you interact with the running browser from a phone. Setup is described below. |
| Verified receipt | Open **View confirmation** in Notifications, then **Confirmation screenshot**. The simulator captures its confirmation screen. For an authorized native employer form, Chromium renders the verified employer response offline, using its text and document structure. The capture strips scripts, styling and external assets. |

If Chromium cannot capture the image immediately, the worker retries image creation after five minutes from encrypted source. The verified receipt is recorded first. Existing receipts from releases before this feature may lack screenshots. Retention applies to images and pending captures. Email and Google Chat alerts link back to the authenticated workspace when a private origin is configured. Screenshots, answers, verification codes and employer details stay in AutoApply.

## Applicant workflow

1. Create a personal account. Open **Candidate Profile** and verify your contact details. **Add About me** imports paragraphs as editable background facts. You can explicitly reuse the introduction for the exact question “Tell us about yourself.” Upload a CV or résumé in **Résumé Manager** and verify the extracted facts you want to use.
2. In **Discover Jobs**, set preferences, a minimum score, salary, work arrangement, geography, role and exclusions. Add a permitted company careers page or a public Greenhouse, Lever or Ashby board. The scheduler can refresh these sources. Manual URLs and CSV files can also supply jobs. Search runs against the sources you configure.
3. Under **Settings**, enable automatic queueing to take qualifying matches in score order. This uses the newest résumé at queue time. **Assisted** stops for approval. **Automatic** needs explicit opt-in. Both modes honor the daily limit. A configured role, work arrangement or location without a positive match moves a job to review.
4. In a deployment with operator-verified routes, separately enable employer delivery. The worker reads the company route first. It tries the configured board route only when the company route is absent or its initial read returns 404 or 410. After choosing a destination, approval stays bound to that route. A denial, redirect to sign-in, unexplained failure or lost receipt never triggers a board submission.
5. **Application Queue** shows destination, contact email, résumé version, tailored text, cover letter, reviewed answers and timeline. For an unfamiliar supported question, supply an answer. You can permit exact-question reuse. A changed form, unsupported control or automation disclosure may require completing the employer process personally.
6. The worker sends the approved payload once. It checks the configured receipt before recording a submission. An uncertain outcome locks automatic retry. Inspect the employer’s account history before taking any further action. Analytics separates employer submissions from simulations.

## Draft an answer on the phone

For an unfamiliar career question, open **Notifications → Review**. The bundled local Ollama model starts drafting when the review opens. With any other provider, tap **Draft from my verified facts**. The configured model receives the question and up to ten eligible facts from the application snapshot. Each fact must still be verified and unchanged in the current profile. The model selects evidence by ID. AutoApply builds an editable answer from up to two whole verified statements and shows their sources. It discards model-written claims. This works best when About me includes short first-person accounts of actual projects, teamwork and results.

If there is insufficient evidence, write the answer or add a verified fact and regenerate the application materials. Sensitive declarations and unsupported topics stay in manual review. With the mock provider or a connection failure, a word-match fallback can suggest relevant excerpts. **Save answer and resume** approves this application’s text. Checking **Save as an approved reusable answer** also permits the worker to reuse the approved response to the same question on a later form.

## Employer MFA

- A participating employer may support the OAuth device authorization grant. Configure its registered public client, scope and actual authorization, token and verification endpoints. On a 401, the private application review displays a short-lived code and the approved verification address. Complete sign-in and MFA on the employer site. The worker polls at the specified interval and resumes after authorization. The private code shown here initiates the employer’s device flow. Employer-issued passwords, push approvals and one-time authentication codes stay with the employer. [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628/)
- For an authorized browser-based sign-in on an attended Windows workstation, set `AUTOAPPLY_DESKTOP_HANDOFF=1` and list the exact permitted identity-provider origins in the route. Select **Open employer browser** from the review request. The worker launches a fresh visible browser. Complete MFA and return to the registered form within five minutes. The worker validates the form, carries scoped application-site cookies in memory, closes sign-in and builds a local read-only preview. An assisted run waits for approval in AutoApply. An authorized automatic run proceeds. Cookie-bound native form workflows are supported. Sites requiring a JavaScript client, a different tab, device-bound session proof, or an unlisted identity origin can require manual completion.
- The desktop handoff needs a worker running in your graphical desktop session. The headless ZimaOS profile supports registered device flow. Browser sign-in on a separate computer cannot transfer a desktop session to the headless worker. Each interruption needs a fresh human verification. No mailbox reader collects employer login codes.

### Optional phone access to a graphical worker

For a personal worker that already has an authenticated HTTPS remote-desktop gateway reachable privately, set `AUTOAPPLY_DESKTOP_HANDOFF=1`, `AUTOAPPLY_WORKER_DESKTOP_URL` to its viewer address and `AUTOAPPLY_DESKTOP_OWNER` to the personal AutoApply account email. Set these variables for the API and worker processes. The viewer URL must contain no embedded credentials, authentication query or fragment. Keep the desktop and gateway dedicated to the owner. The gateway manages its own network access, authentication and session isolation.

From your phone select **Open employer browser**, then **Open private worker desktop**. Complete the challenge in that browser and return to the application form. In assisted mode, approve in the AutoApply inbox. The desktop handoff is available only to the configured owner when the viewer address is set. The ordinary headless Compose stack has no graphical gateway. The automated tests used a fixture employer and checked owner-scoped routing. A real gateway and a real phone were not connected during verification.

## Registering permitted routes

Use this only for a workflow the employer or board permits automating. Verify the form, requisition mapping, declarations, supported controls and confirmation contract against authorized documentation or a staging fixture. Public access to listings establishes discovery access only.

The example in [examples/employer-routes.json](examples/employer-routes.json) uses fictional destinations. Each entry matches an exact employer and source. Manual, CSV and direct listings also need their exact listing URL. Board-wide entries use an exact source such as `lever:example` and include `{id}` in each form, submission and confirmation address. The three resolved addresses stay on the same public HTTPS origin for each destination. Company and board entries can have distinct origins.

Use the following command on a locally saved, reviewed form. It prints control names and the digest of normalized form text. The report omits field values. The inspector operates offline.

```powershell
.\.venv\Scripts\python -m scripts.review_form .runtime\approved-form.html --form-id apply
```

Map each control to a verified name, email, résumé, cover letter, approved exact-question answer, CSRF token, fixed hidden value, or reviewed submitter value. For hidden routing and other non-CSRF controls, specify the literal approved `value`. The inspector omits hidden values. Supply the visible label of every applicant-facing control. A new control, label or visible declaration invalidates the contract. A separate confirmation URL must be readable, applicant/requisition-specific, and expose the agreed receipt identifier only after successful submission. An existing receipt pauses the run. A direct receipt in the submission response is also supported.

For **Windows**, store the reviewed registry in `.runtime/live-routes.json`. Launch a separate explicitly configured session only when ready to enable employer traffic.

```powershell
$env:AUTOAPPLY_ENABLE_LIVE = "1"
$env:AUTOAPPLY_ROUTES_FILE = (Resolve-Path .runtime/live-routes.json).Path
# Only for an attended worker with approved browser sign-in routes
$env:AUTOAPPLY_DESKTOP_HANDOFF = "1"
.\scripts\start.ps1
```

For **Compose**, the opt-in override mounts that file read-only and grants the worker outbound access. Validate configuration with `docker compose -f compose.yaml -f compose.live.yaml config --quiet`. Use the same file pair for a later, explicitly authorized startup. Removing the override returns to the simulator-only worker network. Disable employer delivery in Settings to revoke pending dispatch. After revocation, check any operation already in flight with the employer.

## Email or Google Chat alerts

The personal workspace can use one delivery channel at a time. Select it under **Settings → Review notifications**. Previously queued notices are excluded when the channel changes. Messages contain only a generic prompt to open AutoApply. All application details and verification instructions stay in the private workspace.

| Channel | Operator configuration |
|---|---|
| Email | `AUTOAPPLY_SMTP_HOST`, `AUTOAPPLY_SMTP_PORT` (465 by default), `AUTOAPPLY_SMTP_FROM`, `AUTOAPPLY_NOTIFY_TO`. Authenticated SMTP additionally uses `AUTOAPPLY_SMTP_USER` and `AUTOAPPLY_SMTP_PASSWORD`. The transport uses implicit TLS and certificate verification. |
| Google Chat | `AUTOAPPLY_CHAT_WEBHOOK` with a private incoming webhook for the intended space. The scheduler sends the fixed message directly to Google Chat. [Google Chat webhook setup](https://developers.google.com/workspace/chat/quickstart/webhooks) |

Set the scheduler’s optional `AUTOAPPLY_WORKSPACE_URL` to your private HTTPS origin to include the inbox link in alerts. The link contains no application ID or sign-in token. Keep secrets in the ignored deployment configuration. Alerts are one-way. Review and approval require signing in to AutoApply. Read-only Gmail correspondence tracking is a separate integration.

## Reference discussions

The five additional Reddit threads describe applicant and recruiter experiences. They informed the focus on matching constraints, inspectable applications, user-owned contact details, and employer disclosure prompts. They provide no controlled measurement of interview success.

- [Applicant experiences with automatic searching](https://www.reddit.com/r/jobsearchhacks/s/3fP2f3krSt)
- [Applicant comparison and application visibility](https://www.reddit.com/r/jobs/s/GyB38nHyUh)
- [Trade-offs between manual review and volume](https://www.reddit.com/r/jobsearchhacks/s/8GvYPx2Vii)
- [Career guidance discussion](https://www.reddit.com/r/careerguidance/s/ckteGdkrGp)
- [Recruiter discussion of AI disclosure](https://www.reddit.com/r/recruiting/s/8HbRAVkkxk)

Reddit displayed a removal notice for the original SideProject link. The owner later supplied the post text. Its descriptions of an always-on worker, phone interventions and confirmation screenshots informed the mobile workflow above. [SideProject reference](https://www.reddit.com/r/SideProject/s/aoX8VSzhya)

