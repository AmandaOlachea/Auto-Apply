"""Single-user smoke measurement with fictional data in an isolated SQLite database."""

import os
from pathlib import Path
import statistics
import tempfile
import time

root = Path(tempfile.mkdtemp(prefix="autoapply-perf-"))
os.environ.update(
    AUTOAPPLY_DATA=str(root), DATABASE_URL="sqlite:///" + str(root / "bench.sqlite")
)
os.environ.pop("DATABASE_PASSWORD_FILE", None)
from alembic import command
from alembic.config import Config
from app import db
from app.discovery import demo_records, ingest
from app.service import initialize, get_state, analytics
from app.workflow import rank


def main():
    command.upgrade(Config("alembic.ini"), "head")
    with db.transaction() as c:
        uid = db.insert(
            c,
            db.users,
            email="benchmark@example.invalid",
            password="disabled",
            demo=True,
        )
        initialize(c, uid, True)
        templates = demo_records()
        jobs = [
            {
                **templates[i % len(templates)],
                "url": f"https://example.invalid/bench/{i}",
            }
            for i in range(500)
        ]
        start = time.perf_counter()
        ingest(c, uid, jobs, "benchmark", True)
        rank(c, uid)
        elapsed = time.perf_counter() - start
    times = []
    with db.engine.connect() as c:
        for _ in range(20):
            start = time.perf_counter()
            a = analytics(get_state(c, uid))
            times.append((time.perf_counter() - start) * 1000)
    print(
        f"506 jobs; import and full rerank {elapsed:.2f}s; workspace read + analytics median {statistics.median(times):.1f} ms, p95 {sorted(times)[18]:.1f} ms (20 warm database reads)."
    )


if __name__ == "__main__":
    main()
