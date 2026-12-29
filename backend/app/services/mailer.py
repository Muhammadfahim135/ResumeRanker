"""Outgoing mail. Without SMTP settings, messages are written to var/outbox as .eml files."""

import logging
import smtplib
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger("resumeranker.mail")


def send(to: str, subject: str, body: str) -> None:
    """Deliver a message. Failures are logged, never raised: mail must not break a request."""
    settings = get_settings()
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.mail_from, to, subject
    message.set_content(body)
    try:
        if not settings.smtp_host:
            settings.outbox_dir.mkdir(parents=True, exist_ok=True)
            name = f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.eml"
            (settings.outbox_dir / name).write_bytes(message.as_bytes())
            logger.info("SMTP is not configured; wrote %s to the outbox", name)
            return
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password or "")
            server.send_message(message)
    except Exception:
        logger.exception("Could not send mail with subject %r", subject)


def send_verification(to: str, name: str, token: str) -> None:
    settings = get_settings()
    send(to, "Confirm your email address", (
        f"Hello {name},\n\nConfirm your email address for {settings.app_name}:\n\n"
        f"{settings.public_app_url}/verify-email?token={token}\n\n"
        f"The link works once and expires in {settings.email_verification_hours} hours.\n"
        "If you did not create an account, ignore this message."))


def send_password_reset(to: str, name: str, token: str) -> None:
    settings = get_settings()
    send(to, "Reset your password", (
        f"Hello {name},\n\nChoose a new password for {settings.app_name}:\n\n"
        f"{settings.public_app_url}/reset-password?token={token}\n\n"
        f"The link works once and expires in {settings.password_reset_minutes} minutes.\n"
        "If you did not ask for this, ignore this message. Your password has not changed."))
