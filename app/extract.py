"""Constrain untrusted parsers in a short-lived child process."""

import json
import os
import subprocess
import sys


def isolated_parse(filename, data):
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.extract",
                os.path.splitext(filename)[1].lower(),
            ],
            input=data,
            capture_output=True,
            timeout=12,
            check=False,
            env={
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "TEMP",
                    "TMP",
                    "LANG",
                    "LC_ALL",
                    "VIRTUAL_ENV",
                }
            },
            cwd=os.path.dirname(os.path.dirname(__file__)),
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Document extraction exceeded the time limit.")
    if result.returncode:
        raise ValueError(
            "Choose a readable, unlocked PDF or DOCX within the file limits."
        )
    return json.loads(result.stdout)


if __name__ == "__main__":
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (320 * 1024 * 1024, 320 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    from .domain import LIMIT, parse_resume

    try:
        parsed = parse_resume("upload" + sys.argv[1], sys.stdin.buffer.read(LIMIT + 1))
        sys.stdout.buffer.write(json.dumps(parsed).encode())
    except Exception:
        sys.exit(2)
