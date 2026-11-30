import os
import secrets
import subprocess
import sys
from cryptography.exceptions import InvalidTag
import pytest
from scripts.archive import archive, restore


def test_encrypted_portable_restore(account, tmp_path, monkeypatch):
    from .test_live import config, seed

    seed(account, config(monkeypatch, tmp_path))
    data = tmp_path / "fresh"
    secret = secrets.token_urlsafe(24)
    archivefile = tmp_path / "protected.aab"
    archive(archivefile, secret, tmp_path / "portal")
    assert b"test@example.invalid" not in archivefile.read_bytes()
    with pytest.raises(InvalidTag):
        restore(archivefile, secret + "x", tmp_path / "wrong")
    pwd = tmp_path / "key"
    pwd.write_text(secret)
    env = {
        **os.environ,
        "DATABASE_URL": "sqlite:///" + str(tmp_path / "restored.sqlite"),
        "AUTOAPPLY_DATA": str(data),
    }
    env.pop("DATABASE_PASSWORD_FILE", None)
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
    )
    args = [
        sys.executable,
        "-m",
        "scripts.archive",
        "restore",
        str(archivefile),
        "--passphrase-file",
        str(pwd),
        "--portal-dir",
        str(tmp_path / "receipts"),
    ]
    subprocess.run(args, env=env, check=True)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from app import db; from app.workflow import profile; c=db.engine.connect(); u=c.execute(db.users.select()).mappings().one(); assert u['email']=='test@example.invalid'; assert profile(c,u['id'])['verified']; assert not c.execute(db.settings.select()).mappings().one()['options']['live']; assert c.execute(db.apps.select().where(db.apps.c.live==True)).mappings().one()['status']=='submission uncertain'; assert c.execute(db.employer_auth.select()).first() is None",
        ],
        env=env,
        check=True,
    )
    assert subprocess.run(args, env=env, capture_output=True).returncode != 0
