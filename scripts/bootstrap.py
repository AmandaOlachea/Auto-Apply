"""Create project-local Docker secrets without printing or overwriting them."""

import os
from pathlib import Path
import secrets


def create_db_secrets(folder):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in ("app-db", "admin-db"):
        try:
            fd = os.open(folder / name, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o644)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))


def main():
    root = Path(__file__).resolve().parents[1]
    create_db_secrets(root / ".runtime/secrets")
    env = root / ".env"
    if not env.exists():
        env.write_bytes((root / ".env.example").read_bytes())
    print("Project-local Compose configuration is ready.")


if __name__ == "__main__":
    main()
