"""Rehearse the SSH installer without contacting a home server or a Docker daemon."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile

import pytest


ROOT = Path(__file__).resolve().parents[1]
INSTALL = (ROOT / "scripts/install-zima.sh").read_text()


def shell():
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            for parent in Path(git).parents:
                candidate = parent / "usr/bin/sh.exe"
                if candidate.exists():
                    return str(candidate)
    elif shutil.which("sh"):
        return shutil.which("sh")
    pytest.skip("POSIX shell required")


@pytest.fixture
def setup(tmp_path):
    commands = tmp_path / "bin"
    commands.mkdir()
    with tarfile.open(tmp_path / "source.tgz", "w:gz") as bundle:
        for name in (
            ".env.example",
            "scripts/bootstrap.py",
            "compose.yaml",
            "compose.ollama.yaml",
        ):
            bundle.add(ROOT / name, "release/" + name)
    fixtures = {
        "curl": """
case "$*" in
    *codeload.github.com*) for last do :; done; cp "$QA_DIR/source.tgz" "$last";;
    */api/v1/health*) exit 0;;
    *) exit 1;;
esac
""",
        "docker": """
printf '%s\n' "$*" >> "$QA_DIR/docker.log"
case "$*" in
    'wait init-test') echo "${TEST_MODEL_RESULT:-0}";;
    *'ps -a -q model-init') echo init-test;;
    'ps -aq --filter '*) echo "${TEST_PROJECT_OWNER:-}";;
    'inspect -f '*) echo /another/app;;
esac
""",
        "python3": "exec " + shlex.quote(Path(sys.executable).as_posix()) + ' "$@"\n',
    }
    for name, body in fixtures.items():
        exe = commands / name
        exe.write_text("#!/bin/sh\n" + body, newline="\n")
        exe.chmod(0o755)

    def run(ip="100.64.1.2", **environ):
        prefix = 'export QA_DIR="$PWD" PATH="$PWD/bin:$PATH" AUTOAPPLY_INSTALL_DIR="$PWD/workspace"\n'
        return subprocess.run(
            [shell(), "-s", "--", ip],
            cwd=tmp_path,
            input=prefix + INSTALL,
            text=True,
            capture_output=True,
            timeout=40,
            env={**os.environ, **environ},
        )

    return run, tmp_path


def test_one_command_installs_and_resumes_after_failed_model_download(setup):
    run, path = setup
    first = run(TEST_MODEL_RESULT="1")
    assert first.returncode != 0 and "Model download failed" in first.stderr
    secret = path / "workspace/.runtime/secrets/app-db"
    original = secret.read_bytes()
    assert len(original) == 64
    retry = run()
    assert retry.returncode == 0, retry.stderr
    assert "AutoApply is ready: http://100.64.1.2:8787" in retry.stdout
    assert secret.read_bytes() == original
    assert "AUTOAPPLY_BIND=100.64.1.2" in (path / "workspace/.env").read_text()
    assert "ollama show qwen2.5:0.5b" in (path / "docker.log").read_text()


def test_installer_declines_public_bind_and_existing_foreign_project(setup):
    run, path = setup
    assert run("0.0.0.0").returncode != 0
    assert not (path / "workspace").exists()
    result = run(TEST_PROJECT_OWNER="foreign-container")
    assert result.returncode != 0 and "Another directory owns" in result.stderr
    assert "up -d" not in (path / "docker.log").read_text()
