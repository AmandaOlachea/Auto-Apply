# AutoApply

AutoApply is a private job-search workspace with a verified discovery-to-application-review workflow. It imports listings, explains compatibility, prepares materials from verified candidate facts, and records receipt-verified applications. The default demo uses a local employer simulator. An optional deployment can deliver to explicitly configured, permitted company and job-board forms.

![AutoApply dashboard with synthetic candidate data](evidence/dashboard.png)

## Install on ZimaOS over SSH

On a Linux AMD64 ZimaOS host with Docker Compose, run the command below. Replace `YOUR_TAILSCALE_IPV4` with the Tailscale IPv4 address assigned to the server. The installer downloads the release to `/DATA/AppData/autoapply-ssh`, builds the application, downloads the local model, and checks both the web service and the model before printing the phone-browser URL.

```sh
curl -fsSL https://raw.githubusercontent.com/AmandaOlachea/Auto-Apply/main/scripts/install-zima.sh | sudo sh -s -- YOUR_TAILSCALE_IPV4
```

## Start on Android

The optional local AI package downloads a small language model on the server. When you open an unfamiliar career question, it selects supporting statements from your verified résumé and About me, then fills an editable response with its sources. You can approve that answer once or allow exact-question reuse. [Answer workflow](EMPLOYER_WORKFLOWS.md#draft-an-answer-on-the-phone) · [Local model and Git installation](DEPLOYMENT.md#install-from-a-git-repository-with-a-local-model)

Install the signed APK on Android 10 or later. Enter your private HTTPS AutoApply address and sign in with the same personal account on each device. Your phone and PC share the dashboard, queue and confirmed application history. The server and worker stay online while the phone is closed. [Download the APK](web/public/downloads/AutoApply.apk) · [Phone setup and private access](ANDROID.md)

## Start on Windows

From the AutoApply repository, run the following command. A fresh workstation needs Python 3.12+, Node 24, npm, and either Microsoft Edge or a Playwright Chromium installation. The launcher installs the locked dependencies into the project and applies database migrations.

```powershell
.\scripts\start.ps1
```

Open **http://127.0.0.1:8787**. Select **Explore demo** to create an isolated workspace with six fictional roles, verified profile facts and a sample résumé. Select **Create an account** for an empty workspace. A demo requires no password or external account. Each new demo is a separate account.

For a nonstandard Python installation, pass its executable with `-Python`. Use `-Port 8887` to choose another frontend port. The prepared repository can also start directly with `.\.venv\Scripts\python -m scripts.dev`. The supervisor starts the web UI, API, portal, queue worker and scheduler. Stop a foreground run with Ctrl+C. For the background demonstration on this workstation, create the project-local file `.runtime/stop-8787` to request a shutdown.

In **Discover Jobs → Import jobs**, you can paste up to 25 public posting links. The scheduler reads them after the browser closes. From a phone on your private network, review a question or open a confirmation screenshot in **Notifications**. The worker host must stay online. [Mobile workflow, employer MFA and portal coverage](EMPLOYER_WORKFLOWS.md)

## Try the review workflow

1. Open **Recommended Matches** in the demo and select **Application Developer** at Northline Systems. Inspect the weighted breakdown and missing requirements.
2. Choose the résumé version and select **Prepare application**. In **Application Queue**, open the application. The browser uploads the tailored document and encounters a conditional question about the preferred contact window.
3. Supply an answer, then compare the original and prepared résumé. Select **Approve simulated submission**. The worker reconstructs the reviewed form and checks both the confirmation page and the simulator’s receipt record.
4. Open **Application History** and **Analytics**. The receipt, timeline and confirmed count persist. **Browser Sessions** holds encrypted captures until their retention deadline.

On an empty account, save and verify a name and contact email, upload a text-based PDF or DOCX, and verify at least one extracted fact in **Candidate Profile**. Use **Discover Jobs → Preferences** for natural-language interpretation and editable weights. **Import jobs → Fictional sample listings** supplies the same safe test jobs.

## Included

- Fourteen responsive sections, light and dark themes, keyboard controls and a mobile review inbox.
- Editable structured profile, versioned documents, factual answer provenance, encrypted uploads, account export and deletion.
- Manual, CSV, permitted employer JSON-LD, Greenhouse, Lever and Ashby discovery. Public board discovery needs employer board identifiers. Scheduled refreshes record source history and expiry.
- Deterministic matching and optional model-assisted requirement extraction. Scores estimate compatibility. Evidence coverage measures the fraction of configured scoring weight with available inputs.
- Manual, assisted and opt-in automatic execution. Automatic intake selects eligible matches using your preferences and newest résumé. Personal deployments can enable company-first delivery and employer sign-in handoff. Priority, pause, cancel, retry, reconciliation, an approval inbox, and application events.
- Optional read-only Gmail OAuth, synthetic email classification, follow-up reminders and generic email or Google Chat notifications. The mock provider and simulator operate without external credentials.

## Guides and evidence

| Artifact | Contents |
|---|---|
| [Employer workflows](EMPLOYER_WORKFLOWS.md) | About me, unattended intake, company-first routing, MFA and alert setup |
| [Morning handoff](HANDOFF.md) | Results, screenshots, open issues and next session |
| [Acceptance report](ACCEPTANCE_REPORT.md) | All 20 criteria and evidence |
| [Test report](TEST_REPORT.md) | Commands, outcomes and verification limits |
| [Architecture](ARCHITECTURE.md) and [schema](SCHEMA.md) | Service topology, data model and state transitions |
| [Deployment](DEPLOYMENT.md) | Windows, Compose, ZimaOS, Tailscale, backup, restore and rollback |
| [Security](SECURITY.md) | Trust boundaries, data handling, findings and residual risks |
| [Decisions](DECISIONS.md), [progress](PROGRESS.md), [roadmap](ROADMAP.md) and [next steps](NEXT_STEPS.md) | Implementation history and remaining priorities |

The public reference informed the journey from written preferences to form completion and human approval. AutoApply uses original screens, code, copy and fixtures. [Pinloop public workflow](https://pinloop.ai/)
