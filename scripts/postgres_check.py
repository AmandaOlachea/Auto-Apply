"""Windows QA against a new disposable PostgreSQL cluster with generated credentials."""

import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import psycopg


def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    binpath = (
        root / ".runtime/pg/node_modules/@embedded-postgres/windows-x64/native/bin"
    )
    folder = root / ".runtime" / ("qa-pg-" + secrets.token_hex(6))
    folder.mkdir(parents=True)
    pwd = secrets.token_urlsafe(32)
    pwfile = folder / "qa.pw"
    pwfile.write_text(pwd)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    subprocess.run(
        [
            str(binpath / "initdb.exe"),
            "-D",
            str(folder / "db"),
            "-U",
            "qa",
            "--pwfile",
            str(pwfile),
            "-A",
            "scram-sha-256",
            "--locale=C",
            "--encoding=UTF8",
        ],
        check=True,
    )
    pwfile.unlink()
    (folder / "qa.json").write_text(json.dumps(dict(password=pwd, port=port)))

    def start():
        log = open(folder / "server.log", "ab")
        proc = subprocess.Popen(
            [
                str(binpath / "postgres.exe"),
                "-D",
                str(folder / "db"),
                "-h",
                "127.0.0.1",
                "-p",
                str(port),
            ],
            stdout=log,
            stderr=log,
        )
        log.close()
        for _ in range(80):
            try:
                with connect("postgres"):
                    return proc
            except psycopg.Error:
                if proc.poll() is not None:
                    raise RuntimeError("Test cluster exited.")
                time.sleep(0.15)
        raise RuntimeError("Test cluster startup timed out.")

    def connect(name):
        return psycopg.connect(
            dbname=name,
            host="127.0.0.1",
            user="qa",
            password=pwd,
            port=port,
            connect_timeout=2,
            autocommit=True,
        )

    def stop(proc):
        subprocess.run(
            [
                str(binpath / "pg_ctl.exe"),
                "-D",
                str(folder / "db"),
                "stop",
                "-m",
                "fast",
                "-w",
            ],
            check=True,
        )
        proc.wait(timeout=10)

    proc = start()
    try:
        with connect("postgres") as c:
            c.execute("CREATE DATABASE autoapply_qa")
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--disable-warnings"],
            env={**os.environ, "AUTOAPPLY_QA_PG_DIR": str(folder)},
        )
        if result.returncode:
            return result.returncode
        with connect("autoapply_qa") as c:
            marker = c.execute("SELECT count(*) FROM users").fetchone()[0]
            assert marker > 0
        stop(proc)
        proc = start()
        with connect("autoapply_qa") as c:
            assert c.execute("SELECT count(*) FROM users").fetchone()[0] == marker
        print(
            "PostgreSQL process restart retained migrated tables and fixture account.",
            flush=True,
        )
    finally:
        if proc.poll() is None:
            stop(proc)
        (folder / "qa.json").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
