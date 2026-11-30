# Next session

Start with the Docker deployment gate. The working Windows demo already exercises the product journey. Repeating its feature implementation would provide less evidence than running the same journey in containers.

1. Use an isolated Linux AMD64 Docker engine. Run `python -m scripts.compose_check` and save its project name, service health and restart comparison.
2. Perform the encrypted Compose backup and fresh-project restore from [DEPLOYMENT.md](DEPLOYMENT.md). Verify the document checksum and simulator receipt. Measure image size, startup latency and peak worker memory.
3. Resolve any platform-specific build, file permission, browser sandbox or network issues in the disposable project. Repeat both checks before marking acceptance criterion 19 passed.
4. Onboard an authorized employer sandbox and test the real sign-in provider, receipt contract, and intended email or Google Chat notification destination. The unattended worker is fixture-verified. Integration complexity depends on the employer. [Setup guide](EMPLOYER_WORKFLOWS.md)
5. With the owner’s authorization, verify private staging access on ZimaOS and optional provider connections. External account creation, employer submissions, email sending and calendar modification are separate decisions.

With an always-on private host, validate the full path from a physical phone on the tailnet, including the SMTP or Chat inbox link. If ordinary employer browser MFA is needed, verify a separately authenticated personal desktop viewer on that host. Device-flow sign-in is available for participating employers.

The [roadmap](ROADMAP.md) ranks remaining work and estimates complexity.
