# Deployment and recovery

## Windows development

Use a project-local Python 3.12 virtual environment and Node 24/npm. On this workstation the environment is already installed. Run `.\scripts\start.ps1` from the AutoApply directory. This applies Alembic migrations and starts a Next.js development server, FastAPI, an isolated portal, a worker and a scheduler on loopback. The default URL is **http://127.0.0.1:8787**. Choose **Explore demo** for an isolated synthetic dataset.

```powershell
# Existing project environment
.\.venv\Scripts\python -m scripts.dev

# Choose unused ports for all three local listeners
.\.venv\Scripts\python -m scripts.dev --port 8887 --api-port 8891 --portal-port 8892

# Apply or inspect migrations separately
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m alembic current
```

The launcher checks ports before starting. It uses a local Edge installation if present. The setup script otherwise installs project-local Playwright Chromium. Set `BROWSER_EXECUTABLE` to a trusted local Chromium executable if needed. Personal state persists in `.data`. A changed `AUTOAPPLY_DATA` path requires the corresponding database, key and backup paths. An installed Python is required for fresh setup. Supply a nonstandard executable with `-Python` on the first run.

## Linux AMD64 and ZimaOS

The supplied Compose stack is a separate project with its own networks, volumes and a configurable loopback listener. Verify a current Docker Engine with Compose and sufficient disk space for PostgreSQL and Chromium. Choose a new project directory on persistent storage. Copy the repository including migrations, both Dockerfiles, the frontend lockfile, scripts and `.env.example`. Preserve LF line endings for the PostgreSQL initialization script. Use the Compose CLI from this directory so relative build contexts, files and secrets resolve correctly.

```sh
python3 scripts/bootstrap.py
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

The standard-library bootstrap creates two random database secrets under the ignored `.runtime/secrets` directory and a local `.env`. It preserves existing entries. The database administrator initializes a restricted application role. Migrations run as a one-shot service before the API and workers. API, worker, scheduler, simulator and web processes use unprivileged accounts. PostgreSQL owns a named data volume. Its port has no host mapping.

The first account becomes the personal owner through the first registration. Keep the initial listener local and create that account from a trusted connection. Additional registration and demo creation default to disabled in Compose. The development override enables demonstration and registration:

```sh
docker compose -f compose.yaml -f compose.dev.yaml up -d --build --wait
```

Use distinct project names with `docker compose -p NAME` when running multiple instances. Named volumes and networks are project scoped. Pick distinct ports. ZimaOS installation on the existing server requires an operator-run acceptance check in a disposable Linux environment first.

## Configuration

### ZimaOS custom-app import

For a fresh installation, the import ZIP contains the source, a server-specific `AutoApply-ZimaOS.yaml` and `prepare-zima.sh`. Extract the ZIP into the **parent** of the selected project directory. The default package expects `/DATA/AppData/AutoApply/prepare-zima.sh`. In a terminal on the Linux AMD64 machine, run the following command.

```sh
sh /DATA/AppData/AutoApply/prepare-zima.sh
```

The script builds three local images and creates private database passwords once. Docker needs access to download base images and dependencies during preparation. After the ready message, open **Install a customized app → Import → Docker Compose**, paste the complete generated YAML, and review the service list. The primary service is `web`. The single published port binds to the specified Tailscale address. The generated dashboard shortcut uses HTTP over that tailnet. A private HTTPS frontend is required for the Android APK. The host must own the specified IP and the chosen port must be available.

The custom-app file preserves the canonical health checks, migration dependency, secret files and internal networks. If the importer removes these settings or requires pulling the local AutoApply images, use Docker Compose directly with the prepared file from the extracted directory. Use one installation method for the stack. Local checks validate the Compose model. Dashboard installation and container startup still require verification on ZimaOS. [ZimaOS dashboard metadata](https://www.zimaspace.com/docs/developer/app-store-compose-x-casaos)

To generate a bundle for a different address, port or directory, use a clean Git checkout with Python 3.12 and the Docker Compose CLI on the packaging workstation. Run `python scripts/prepare_zima.py --tailnet-ip YOUR_TAILNET_IPV4 --port 8787 --render-for /DATA/AppData/AutoApply`. The generator writes the ZIP and its two installation files to `.runtime/zima-import/`. It archives the committed source and renders public defaults. Configure optional credentials separately on the server.

| Option | Effect |
|---|---|
| AUTOAPPLY_PORT / AUTOAPPLY_BIND | Host listener, default 8787 on 127.0.0.1. Choose an existing tailnet address for tailnet-only publishing. |
| SECURE_COOKIES | Set to 1 behind private HTTPS. Keep at 0 for loopback HTTP development. The HTTPS origin must proxy both the UI and API. |
| ENABLE_DEMO / ALLOW_REGISTRATION | Production defaults are 0. The first personal registration is still available for private bootstrap. |
| API_MEMORY / WORKER_MEMORY / WORKER_CPUS | Defaults are 512 MiB, 1 GiB and 1.5 CPU shares of capacity expressed as a CPU limit. Chromium has a 256 MiB shared-memory setting. |
| BROWSER_TIMEOUT_MS | Per-step browser timeout. The worker has a 180-second lease and bounds the number of form pages. |
| PERMITTED_EMPLOYERS | Comma-separated HTTPS employer hostnames explicitly approved for read-only direct imports. |
| AI_ALLOWED_BASES | Additional trusted provider base URLs. Ollama and OpenAI settings, models, retries, per-million-token prices and spending limits are configured in Settings. |
| AUTOAPPLY_CHAT_WEBHOOK / AUTOAPPLY_SMTP_* / AUTOAPPLY_NOTIFY_TO | Optional scheduler-only destinations. Select email or Google Chat in the personal account. Messages use fixed generic text. |
| GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET / GMAIL_REDIRECT_URI | Optional OAuth web client. Register the exact private callback ending in `/api/v1/mail/callback`. Read-only authorization starts from Interview Tracker. |

Loopback inside a container points to that container. To use an existing local Ollama server, configure its reachable private base URL in the operator allowlist and the account’s provider settings. There is no mandatory Ollama service or paid provider. Credentials are unnecessary for the full demonstration. Provider cost estimates depend on the configured price. A ChatGPT subscription does not fund API usage.

Optional employer delivery has a separate Compose override, per-site registration, and account controls. [Employer worker setup, alerts and approved routes](EMPLOYER_WORKFLOWS.md)

Set `AUTOAPPLY_WORKSPACE_URL` on the scheduler to the private HTTPS workspace origin if email or Google Chat should open the phone inbox. Ordinary browser MFA on a remote worker requires a graphical session and an independently authenticated private desktop gateway. The base stack supports employer device sign-in without a desktop. [Private viewer setup](EMPLOYER_WORKFLOWS.md)

## Install from a Git repository with a local model

For the one-command SSH setup use [the installer in the README](README.md#install-on-zimaos-over-ssh). It uses the public GitHub source archive and works without Git or host Python. It checks out a fresh installation in `/DATA/AppData/autoapply-ssh` with the Compose project `autoapply-ssh`. Repeating the command resumes that installation with its existing passwords and volumes. The installer binds the dashboard to the supplied Tailscale IP on port 8787. The phone browser can use this private HTTP address. The APK uses a private HTTPS address. The script leaves network and Tailscale configuration to the operator.

Run these commands in a terminal on the Linux AMD64 host from the parent directory where you want a fresh checkout. The GitHub repository's main branch must contain `compose.ollama.yaml` and `scripts/bootstrap.py` before installation. This path requires Git, Python 3 and Docker Compose. The custom-app form's `image` field takes a container image reference.

```sh
git clone --branch main --depth 1 https://github.com/AmandaOlachea/Auto-Apply.git AutoApply
cd AutoApply
python3 scripts/bootstrap.py
docker compose -f compose.yaml -f compose.ollama.yaml up -d --build
docker compose -f compose.yaml -f compose.ollama.yaml logs model-init
```

This defaults to the loopback web listener. Configure your private HTTPS route as described below for phone access. The same model option is available in the custom-app ZIP produced by `scripts/prepare_zima.py --local-model`. It builds the application images locally, starts a CPU-based Ollama service, downloads `qwen2.5:0.5b` from the public model registry and retains it in a named volume. The model API has no host port. The API can reach it at `http://ollama:11434`. A new personal account in this configuration starts with Ollama selected. For an existing account, select those provider, model and base URL values in Settings.

The model measured 397,821,319 bytes in the local smoke test. A fresh Linux AMD64 Docker pull of the pinned Ollama image lists 3,434,954,372 bytes of compressed layers, before shared-layer savings. Both are separate from the application images, unpacked storage and build cache. Local inference requires no API key. [Docker Git build contexts](https://docs.docker.com/build/concepts/context/#git-repositories) · [Ollama container](https://docs.ollama.com/docker) · [Qwen model](https://ollama.com/library/qwen2.5:0.5b)

## Private access through Tailscale

For an existing tailnet setup, set `AUTOAPPLY_BIND` to the ZimaOS machine’s existing Tailscale IP and use an unused port. Open the resulting private HTTP URL from a tailnet device allowed by the existing access policy. For secure cookies, use an existing private HTTPS reverse proxy or tailnet-only Tailscale Serve configuration that forwards to the loopback listener. Set the service’s HTTPS callback URL for OAuth. Public DNS, Funnel, port forwarding and router changes are unnecessary.

This session made no changes to Tailscale, firewall rules, routers or live server containers. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) · [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve)

## Encrypted backup and restore

Quiesce application writes before taking the database and simulator snapshot. Save the backup passphrase separately from the archive. The archive includes encrypted candidate content, the matching storage key, owner records, settings and opaque simulator receipts. Restoring invalidates login sessions and drops short-lived employer grants. Accounts with external delivery enabled return to assisted mode with delivery off. Unfinished employer applications enter reconciliation because the archive cannot establish what happened after it was taken. Review those employer records before re-enabling delivery. Docker bootstrap passwords and operator OAuth/webhook settings are outside the archive and can be provisioned separately.

**Workstation backup.** Stop the project supervisor, then run:

```powershell
.\.venv\Scripts\python -m scripts.archive backup .runtime/personal.aab
```

Choose a new output filename each time. The tool prompts for a passphrase of at least 16 characters. `--passphrase-file` supports unattended operation with a protected file. For a restore rehearsal, select fresh storage in a new PowerShell session:

```powershell
$env:AUTOAPPLY_DATA = (Join-Path $PWD ".runtime/restored-private")
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m scripts.archive restore .runtime/personal.aab --portal-dir .runtime/restored-portal
$env:PORTAL_DATA = (Join-Path $PWD ".runtime/restored-portal")
.\.venv\Scripts\python -m scripts.dev --port 8887 --api-port 8891 --portal-port 8892
```

This sequence assumes the default SQLite database and no pre-existing `DATABASE_URL` in that shell. Restore requires the matching migration revision, an empty database, a fresh key location and an unused receipt directory. Sign in again and compare the profile, downloadable document, history and receipts.

**Compose backup.** Prepare a private `.runtime/backups` directory inside the project that is writable by container UID 10001. Keep writable backup paths specific to this application. Stop only this project’s writers:

```sh
docker compose stop web api worker scheduler simulator
docker compose -f compose.yaml -f compose.maintenance.yaml run --rm --no-deps maintenance python -m scripts.archive backup /backups/personal.aab
docker compose up -d --wait
```

**Compose restore.** Use a fresh project name, available port and new volumes. Bring up the database and migration service for the release that produced the archive. Keep application services stopped until restore completes:

```sh
docker compose -p autoapply-restore up -d db
docker compose -p autoapply-restore run --rm migrate
docker compose -p autoapply-restore -f compose.yaml -f compose.maintenance.yaml run --rm --no-deps maintenance python -m scripts.archive restore /backups/personal.aab
docker compose -p autoapply-restore up -d --wait
```

Check System Health, sign in, download a known résumé and reconcile a known simulated receipt. The archive code has an automated fresh-storage restore test. The container invocation requires verification on a running engine.

## Upgrade and rollback

Record the running commit and image identifiers. Stop project writers and take an encrypted backup. Restore that backup into a fresh project, then build the proposed version and apply migrations there. Run the receipt, download, analytics and restart checks before updating the personal project. Keep old image identifiers, source revision and archive through validation.

For rollback, start the previous source and matching images against a fresh project restored from the pre-upgrade backup. Reuse the private endpoint only after verifying the restored project. Keep the failed project’s volumes for diagnosis. Running a destructive Alembic downgrade or removing volumes is unnecessary for this recovery path.

## Container acceptance gate

From a development environment with a local Linux AMD64 engine, run `python -m scripts.compose_check`. It builds a unique, loopback-only project, prepares and approves a synthetic application, recreates the containers with the volumes retained, and compares the profile, résumé checksum, event history, receipt and analytics. The script stops its own project and leaves its named volumes for inspection. The Windows host in this session passed Compose configuration validation. Runtime status is recorded in [the acceptance report](ACCEPTANCE_REPORT.md).
