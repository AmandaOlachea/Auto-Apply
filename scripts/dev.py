"""Run the private workstation stack as one stoppable process."""

import argparse
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--api-port", type=int, default=8791)
    ap.add_argument("--portal-port", type=int, default=8792)
    args = ap.parse_args()
    os.chdir(ROOT)
    for port in (args.port, args.api_port, args.portal_port):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                sys.exit(f"Port {port} unavailable. Select an unused port.")
    env = {
        **os.environ,
        "API_INTERNAL_URL": f"http://127.0.0.1:{args.api_port}",
        "SIMULATOR_URL": f"http://127.0.0.1:{args.portal_port}",
        "NEXT_TELEMETRY_DISABLED": "1",
        "PYTHONUNBUFFERED": "1",
        "PLAYWRIGHT_BROWSERS_PATH": str(ROOT / ".runtime/browsers"),
    }
    edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    if edge.exists():
        env.setdefault("BROWSER_EXECUTABLE", str(edge))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
    )
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js is required.")
    commands = [
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.api:api",
            "--host",
            "127.0.0.1",
            "--port",
            str(args.api_port),
            "--no-access-log",
        ],
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.portal:portal",
            "--host",
            "127.0.0.1",
            "--port",
            str(args.portal_port),
            "--no-access-log",
        ],
        [sys.executable, "-m", "app.worker"],
        [sys.executable, "-m", "app.scheduler"],
        [
            node,
            str(ROOT / "web/node_modules/next/dist/bin/next"),
            "dev",
            str(ROOT / "web"),
            "--hostname",
            "127.0.0.1",
            "--port",
            str(args.port),
        ],
    ]
    stopfile = ROOT / ".runtime" / f"stop-{args.port}"
    stopfile.parent.mkdir(exist_ok=True)
    stopfile.unlink(missing_ok=True)
    children = []

    def stop(*_):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, stop)
    try:
        for cmd in commands:
            children.append(subprocess.Popen(cmd, env=env))
        print(f"AutoApply: http://127.0.0.1:{args.port}", flush=True)
        while all(p.poll() is None for p in children):
            if stopfile.exists():
                stopfile.unlink()
                return
            time.sleep(0.5)
        raise SystemExit("A local service exited. See the output above.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(children):
            if p.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/T", "/PID", str(p.pid), "/F"],
                        capture_output=True,
                    )
                else:
                    p.terminate()
        for p in children:
            try:
                p.wait(timeout=7)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    main()
