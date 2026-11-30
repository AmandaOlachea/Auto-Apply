"""Inspect a saved employer HTML form offline before defining an authorized route."""

import argparse
import hashlib
import json
from pathlib import Path
from lxml import html
from app.live import form_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path)
    parser.add_argument("--form-id", required=True)
    args = parser.parse_args()
    if args.html_file.stat().st_size > 2_000_000:
        parser.error("Use a saved HTML file of at most 2 MB.")
    tree = html.fromstring(args.html_file.read_bytes())
    nodes = tree.xpath("//form[@id=$id]", id=args.form_id)
    if len(nodes) != 1:
        parser.error("Expected one form with this ID.")
    form = nodes[0]
    print(
        json.dumps(
            dict(
                form_id=args.form_id,
                method=form.get("method", "get"),
                form_text_sha256=hashlib.sha256(form_text(form).encode()).hexdigest(),
                controls=[
                    {"name": e.get("name"), "type": e.get("type", e.tag)}
                    for e in form.xpath(".//input|.//select|.//textarea|.//button")
                ],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
