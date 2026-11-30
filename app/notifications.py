"""Local-operator notification destinations. External messages never contain applicant data."""

import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit, parse_qs
import httpx

NOTICE = "An item is ready for review in AutoApply. Open your private workspace."


def available(channel):
    if channel == "google_chat":
        return bool(os.getenv("AUTOAPPLY_CHAT_WEBHOOK"))
    if channel == "email":
        return all(
            os.getenv(k)
            for k in (
                "AUTOAPPLY_SMTP_HOST",
                "AUTOAPPLY_SMTP_FROM",
                "AUTOAPPLY_NOTIFY_TO",
            )
        )
    return False


def deliver(channel, confirmed=False):
    message = (
        "An application confirmation is available in your private AutoApply workspace."
        if confirmed
        else NOTICE
    )
    origin = os.getenv("AUTOAPPLY_WORKSPACE_URL", "").strip().rstrip("/")
    if origin:
        u = urlsplit(origin)
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username
            or u.password
            or u.path
            or u.query
            or u.fragment
            or any(ord(ch) < 33 for ch in origin)
        ):
            raise ValueError("Configure the private HTTPS workspace origin.")
        message += "\n" + origin + "/#notifications"
    if channel == "google_chat":
        url = os.environ["AUTOAPPLY_CHAT_WEBHOOK"]
        u = urlsplit(url)
        params = parse_qs(u.query)
        if (
            u.scheme != "https"
            or u.netloc != "chat.googleapis.com"
            or not re.fullmatch(r"/v1/spaces/[A-Za-z0-9_-]+/messages", u.path)
            or set(params) != {"key", "token"}
            or u.fragment
        ):
            raise ValueError("Use a Google Chat incoming webhook URL.")
        with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as c:
            c.post(url, json={"text": message}).raise_for_status()
    elif channel == "email":
        msg = EmailMessage()
        msg["Subject"] = (
            "AutoApply confirmation available"
            if confirmed
            else "AutoApply review requested"
        )
        msg["From"] = os.environ["AUTOAPPLY_SMTP_FROM"]
        msg["To"] = os.environ["AUTOAPPLY_NOTIFY_TO"]
        msg.set_content(message)
        with smtplib.SMTP_SSL(
            os.environ["AUTOAPPLY_SMTP_HOST"],
            int(os.getenv("AUTOAPPLY_SMTP_PORT", "465")),
            timeout=10,
            context=ssl.create_default_context(),
        ) as smtp:
            if os.getenv("AUTOAPPLY_SMTP_USER"):
                smtp.login(
                    os.environ["AUTOAPPLY_SMTP_USER"],
                    os.environ["AUTOAPPLY_SMTP_PASSWORD"],
                )
            smtp.send_message(msg)
    else:
        raise ValueError("Unknown notification channel.")
