"""Minimal authenticated TLS SMTP delivery for one-time identity emails."""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr


def smtp_sender_from_env():
    host = os.environ.get("LW_EMAIL_SMTP_HOST", "").strip()
    sender = os.environ.get("LW_EMAIL_FROM", "").strip()
    username = os.environ.get("LW_EMAIL_SMTP_USERNAME", "")
    password = os.environ.get("LW_EMAIL_SMTP_PASSWORD", "")
    raw_port = os.environ.get("LW_EMAIL_SMTP_PORT", "587")
    if not host and not sender and not username and not password:
        return None
    if not host or not sender or bool(username) != bool(password):
        raise RuntimeError("Email delivery requires SMTP host, sender and paired optional credentials")
    if parseaddr(sender)[1] != sender or "@" not in sender or any(ch in sender for ch in "\r\n"):
        raise RuntimeError("LW_EMAIL_FROM must be a single valid email address")
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise RuntimeError("LW_EMAIL_SMTP_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("LW_EMAIL_SMTP_PORT is outside the valid range")

    def send(recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(body)
        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=10, context=context) as smtp:
                smtp.ehlo()
                if username:
                    smtp.login(username, password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                if username:
                    smtp.login(username, password)
                smtp.send_message(message)
    return send
