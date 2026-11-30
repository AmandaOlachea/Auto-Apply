"""Prepare a private ZimaOS custom-app import from the canonical Compose stack."""

import argparse
import ipaddress
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def compose(args, text=None, env=None):
    return subprocess.run(
        ["docker", "compose", "--env-file", str(ROOT / ".env.example"), *args],
        cwd=ROOT,
        env=env,
        input=text,
        text=True,
        capture_output=True,
        check=True,
    ).stdout


def render(host, port, folder, local_model=False):
    if ipaddress.ip_address(host) not in ipaddress.ip_network("100.64.0.0/10"):
        raise ValueError("Enter the server's Tailscale IPv4 address.")
    if not 1 <= port <= 65535 or not folder.is_absolute() or ".." in folder.parts:
        raise ValueError(
            "Use an absolute Linux project path and a valid listener port."
        )
    base = ROOT / "compose.yaml"
    # Export only public defaults. Local SMTP, OAuth and webhook values must never
    # travel in a downloadable file or be interpolated by a second Compose pass.
    variables = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", base.read_text()))
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in variables and not k.startswith("COMPOSE_")
    }
    env.update(AUTOAPPLY_BIND=host, AUTOAPPLY_PORT=str(port))
    model = json.loads(
        compose(
            [
                "-p",
                "autoapply",
                "-f",
                str(base),
                *(["-f", "compose.ollama.yaml"] if local_model else []),
                "config",
                "--no-path-resolution",
                "--format",
                "json",
            ],
            env=env,
        )
    )
    model = {k: v for k, v in model.items() if not k.startswith("x-")}
    builds = {}
    for service in model["services"].values():
        spec = service.pop("build", None)
        if spec:
            target = spec.get("target", "web")
            tag = "autoapply-local/" + target + ":zima-1"
            service.update(image=tag, pull_policy="never")
            builds[tag] = spec
        for mount in service.get("volumes", []):
            if mount["type"] == "bind":
                mount["source"] = str(folder / mount["source"])
                mount["bind"] = {"create_host_path": False}
    for secret in model["secrets"].values():
        secret["file"] = str(folder / secret["file"])
    model["x-casaos"] = {
        "id": "app.autoapply.workspace",
        "main": "web",
        "scheme": "http",
        "hostname": host,
        "port_map": str(port),
        "index": "/",
        "title": {"custom": "AutoApply", "en_US": "AutoApply"},
    }
    yaml = compose(
        ["-f", "-", "config", "--no-path-resolution"], text=json.dumps(model), env=env
    )
    return yaml, builds


def preparation(folder, builds):
    lines = [
        "#!/bin/sh",
        "set -eu",
        'cd "$(dirname "$0")"',
        f'[ . -ef {shlex.quote(str(folder))} ] || {{ echo "Extract the package into the specified project directory." >&2; exit 1; }}',
        "docker compose --env-file .env.example -f AutoApply-ZimaOS.yaml config --quiet",
    ]
    for tag, spec in builds.items():
        command = ["docker", "build", "--platform", "linux/amd64", "--tag", tag]
        if "target" in spec:
            command.extend(["--target", spec["target"]])
        lines.append(shlex.join([*command, spec["context"]]))
    lines.extend(
        [
            "umask 077",
            "mkdir -p .runtime/secrets",
            "docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true "
            '--user "$(id -u):$(id -g)" --mount "type=bind,source=$PWD/.runtime/secrets,target=/secrets" '
            "autoapply-local/core:zima-1 python -c "
            + shlex.quote(
                'from pathlib import Path; from scripts.bootstrap import create_db_secrets; create_db_secrets(Path("/secrets"))'
            ),
            'echo "Ready to import AutoApply-ZimaOS.yaml in ZimaOS."',
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tailnet-ip", required=True)
    parser.add_argument(
        "--local-model",
        action="store_true",
        help="Include a private Ollama server and download Qwen2.5 0.5B at installation.",
    )
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--render-for",
        type=PurePosixPath,
        metavar="LINUX_PATH",
        default=PurePosixPath("/DATA/AppData/AutoApply"),
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / ".runtime/zima-import"
    )
    args = parser.parse_args()
    folder = args.render_for
    content, builds = render(args.tailnet_ip, args.port, folder, args.local_model)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in [
        ("AutoApply-ZimaOS.yaml", content),
        ("prepare-zima.sh", preparation(folder, builds)),
    ]:
        (args.output_dir / name).write_text(data, encoding="utf8", newline="\n")
    with tempfile.TemporaryDirectory(dir=args.output_dir) as tmp:
        archive = Path(tmp).resolve() / "AutoApply-ZimaOS.zip"
        subprocess.run(
            [
                "git",
                "archive",
                "--prefix=AutoApply/",
                "--format=zip",
                "-o",
                str(archive),
                "HEAD",
            ],
            cwd=ROOT,
            check=True,
        )
        with zipfile.ZipFile(archive, "a", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name in ("AutoApply-ZimaOS.yaml", "prepare-zima.sh"):
                bundle.write(args.output_dir / name, "AutoApply/" + name)
        archive.replace(args.output_dir / archive.name)
    print(f"ZimaOS import files: {args.output_dir}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr or f"Docker exited with status {error.returncode}.")
    except (ValueError, OSError) as error:
        sys.exit(str(error))
