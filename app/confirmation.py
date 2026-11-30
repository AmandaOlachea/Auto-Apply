"""Render the verified confirmation response offline, without employer credentials."""

import json
import os
import time
import re
import httpx
from sqlalchemy import select
from . import db
from .domain import pack, unpack
from lxml import html
from playwright.sync_api import sync_playwright


def offline_document(document):
    tree = html.document_fromstring(document)
    for node in tree.xpath(
        "//script|//style|//meta|//title|//link|//base|//iframe|//object|//embed|//svg|//math|//template|//noscript|//form|//*[@hidden or @aria-hidden='true']"
    ):
        if node.getparent() is not None:
            node.drop_tree()
    for node in tree.xpath("//comment() | //processing-instruction()"):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)
    # Retain the response's text and document structure. Strip fetch-capable markup and attributes.
    tags = {
        "html",
        "body",
        "main",
        "section",
        "article",
        "header",
        "footer",
        "div",
        "span",
        "p",
        "strong",
        "b",
        "em",
        "small",
        "br",
        "hr",
        "h1",
        "h2",
        "h3",
        "h4",
        "ul",
        "ol",
        "li",
        "dl",
        "dt",
        "dd",
        "table",
        "tr",
        "th",
        "td",
    }
    for node in tree.iter():
        if not isinstance(node.tag, str):
            continue
        if node.tag not in tags:
            node.tag = "span"
        for attr in list(node.attrib):
            if attr not in ("id", "dir", "lang"):
                del node.attrib[attr]
    return html.tostring(tree, encoding="unicode")


def capture(document, element_id, reference):
    options = {"headless": True}
    if os.getenv("BROWSER_EXECUTABLE"):
        options["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**options)
        try:
            ctx = browser.new_context(
                offline=True,
                java_script_enabled=False,
                service_workers="block",
                viewport={"width": 960, "height": 600},
            )
            ctx.route("**/*", lambda route: route.abort())
            page = ctx.new_page()
            page.set_content(
                document,
                wait_until="domcontentloaded",
                timeout=4000,
            )
            target = page.locator("[id=" + json.dumps(element_id) + "]")
            if (
                target.count() != 1
                or not target.is_visible()
                or target.inner_text(timeout=2000).strip() != reference
            ):
                return None
            target.scroll_into_view_if_needed(timeout=2000)
            return page.screenshot(timeout=4000)
        finally:
            browser.close()


def source(document=b"", element="reference"):
    try:
        cleaned = offline_document(document) if document else ""
    except (ValueError, TypeError, html.etree.LxmlError):
        return None
    return db.seal(pack({"document": cleaned, "element": element}))


def render_pending(portal, sid=None):
    """Claim only capture work. The only network operation is a local simulator receipt lookup."""
    with db.transaction() as c:
        eligible = (db.browsers.c.capture_source.is_not(None)) & (
            db.browsers.c.next_capture <= time.time()
        )
        query = (
            select(
                db.browsers.c.id,
                db.browsers.c.capture_source,
                db.attempts.c.token,
                db.apps.c.receipt,
                db.apps.c.live,
            )
            .select_from(db.browsers.join(db.attempts).join(db.apps))
            .where(eligible)
        )
        if sid is not None:
            query = query.where(db.browsers.c.id == sid)
        row = (
            c.execute(
                query.order_by(db.browsers.c.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not row:
            return False
        lease = time.time() + 300
        c.execute(
            db.browsers.update()
            .where(db.browsers.c.id == row["id"])
            .values(next_capture=lease)
        )
    try:
        data = unpack(db.unseal(row["capture_source"]))
        document = data["document"]
        if (
            not document
            and not row["live"]
            and re.fullmatch("[a-f0-9]{48}", row["token"])
        ):
            response = httpx.get(
                f"{portal}/receipt/{row['token']}/confirmation",
                timeout=4,
                trust_env=False,
                follow_redirects=False,
            )
            response.raise_for_status()
            document = offline_document(response.content)
        image = capture(document, data["element"], row["receipt"]) if document else None
        if image:
            with db.transaction() as c:
                c.execute(
                    db.browsers.update()
                    .where(
                        db.browsers.c.id == row["id"],
                        db.browsers.c.next_capture == lease,
                        db.browsers.c.capture_source.is_not(None),
                    )
                    .values(image=db.seal(image), capture_source=None, next_capture=0)
                )
    except Exception:
        # Keep the encrypted source eligible for a later, read-only render attempt.
        pass
    return True
