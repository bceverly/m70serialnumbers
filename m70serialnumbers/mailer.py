"""Send the administrator a link to review a new registration."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import EmailSettings
from .models import Pistol

log = logging.getLogger(__name__)


def build_review_message(
    settings: EmailSettings, pistol: Pistol, review_url: str
) -> EmailMessage:
    """The email that asks the administrator to approve a listing."""
    message = EmailMessage()
    message["Subject"] = f"New M70 registration to review: {pistol.masked_serial}"
    message["From"] = settings.sender
    message["To"] = settings.admin_address
    lines = [
        "A new pistol was registered and is waiting for review.",
        "",
        f"Serial:          {pistol.masked_serial} "
        f"({pistol.serial_digit_count} digits)",
        f"Date code:       {pistol.date_code or '-'}",
        f"Production year: {pistol.production_year or '-'}",
        f"Photos:          left={'yes' if pistol.left_photo else 'no'}, "
        f"right={'yes' if pistol.right_photo else 'no'}",
        "",
        "Notes:",
        pistol.notes or "-",
        "",
        "Review, approve or delete it here:",
        review_url,
    ]
    message.set_content("\n".join(lines))
    return message


def send_review_email(settings: EmailSettings, pistol: Pistol, review_url: str) -> bool:
    """Send the review email; return False instead of raising on failure."""
    if not settings.enabled:
        log.warning("Email is disabled; review link: %s", review_url)
        return True
    message = build_review_message(settings, pistol, review_url)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(settings.username, settings.password)
            smtp.send_message(message)
    except smtplib.SMTPException, OSError:
        log.exception("Could not send the review email for pistol %s", pistol.id)
        return False
    return True
