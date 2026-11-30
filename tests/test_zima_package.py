import json
import os
import shutil
import subprocess
from pathlib import PurePosixPath

import pytest

from scripts import prepare_zima as zima
from scripts.bootstrap import create_db_secrets


def test_import_retains_private_services_and_uses_prepared_images(monkeypatch):
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI required for offline validation")
    monkeypatch.setenv("AUTOAPPLY_SMTP_PASSWORD", "synthetic-must-not-be-exported")
    folder = PurePosixPath("/DATA/AppData/AutoApply")
    yaml, builds = zima.render("100.64.0.8", 18787, folder)
    assert "synthetic-must-not-be-exported" not in yaml
    model = json.loads(
        zima.compose(
            ["-f", "-", "config", "--no-path-resolution", "--format", "json"], text=yaml
        )
    )
    services = model["services"]
    assert set(services) == {
        "api",
        "worker",
        "scheduler",
        "migrate",
        "simulator",
        "web",
        "db",
    }
    assert model["x-casaos"]["main"] == "web"
    assert set(builds) == {
        "autoapply-local/" + target + ":zima-1" for target in ["web", "core", "browser"]
    }
    for name, svc in services.items():
        assert svc["image"] and "build" not in svc
        if name != "db":
            assert svc["image"] in builds and svc["pull_policy"] == "never"
        if name != "web":
            assert not svc.get("ports")
    (port,) = services["web"]["ports"]
    assert (port["host_ip"], port["published"], port["target"]) == (
        "100.64.0.8",
        "18787",
        3000,
    )
    assert all(
        s["file"].startswith(str(folder) + "/.runtime/secrets/")
        for s in model["secrets"].values()
    )
    assert services["db"]["volumes"][1]["source"] == str(folder / "scripts/init-db.sh")
    assert (
        services["api"]["depends_on"]["migrate"]["condition"]
        == "service_completed_successfully"
    )
    script = zima.preparation(folder, builds)
    assert script.count("docker build ") == 3
    assert "docker compose up" not in script
    if os.name == "posix":
        subprocess.run(["sh", "-n"], input=script, text=True, check=True)


def test_repeating_preparation_preserves_the_database_passwords(tmp_path):
    folder = tmp_path / "secrets"
    create_db_secrets(folder)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert (
        set(before) == {"admin-db", "app-db"} and before["admin-db"] != before["app-db"]
    )
    create_db_secrets(folder)
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}


def test_zima_local_model_downloads_on_server_without_publishing_a_port():
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI required")
    yaml, builds = zima.render(
        "100.64.0.8", 8787, PurePosixPath("/DATA/AppData/AutoApply"), True
    )
    model = json.loads(
        zima.compose(
            ["-f", "-", "config", "--no-path-resolution", "--format", "json"], text=yaml
        )
    )
    services = model["services"]
    assert len(builds) == 3 and not services["ollama"].get("ports")
    assert services["model-init"]["command"] == ["pull", "qwen2.5:0.5b"]
    assert set(services["api"]["networks"]) == {
        "frontend",
        "database",
        "outbound",
        "portal",
        "model",
    }
    assert services["api"]["environment"]["AUTOAPPLY_LOCAL_MODEL"] == "qwen2.5:0.5b"
    assert services["ollama"]["volumes"][0]["source"] == "model-data"


@pytest.mark.parametrize(
    "host,port,path",
    [
        ("0.0.0.0", 8787, "/DATA/AppData/AutoApply"),
        ("100.64.0.8", 0, "/DATA/AppData/AutoApply"),
        ("100.64.0.8", 8787, "../AutoApply"),
    ],
)
def test_import_rejects_invalid_destination(host, port, path):
    with pytest.raises(ValueError):
        zima.render(host, port, PurePosixPath(path))
