# Copyright (c) 2026 Bryan C. Everly
# All rights reserved.
# SPDX-License-Identifier: BSD-3-Clause
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its
#    contributors may be used to endorse or promote products derived from
#    this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

"""Send the administrator a link to review a new registration."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import EmailSettings
from .models import Pistol

log = logging.getLogger(__name__)
# Well inside gunicorn's 60-second request timeout.
SMTP_TIMEOUT = 20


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
        f"Caliber:         {pistol.caliber_name}",
        f"Date code:       {pistol.date_code or '-'}",
        f"Production year: {pistol.production_year or '-'}",
        f"Trigger pull:    {pistol.trigger_pull or '-'}",
        "Electropencil markings:",
        *(f"  {where}: {what or '-'}" for where, what in pistol.markings),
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


def tls_context() -> ssl.SSLContext:
    """TLS that verifies the mail server's certificate and host name."""
    context = ssl.create_default_context()
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def send_review_email(settings: EmailSettings, pistol: Pistol, review_url: str) -> bool:
    """Send the review email; return False instead of raising on failure."""
    if not settings.enabled:
        log.warning("Email is disabled; review link: %s", review_url)
        return True
    message = build_review_message(settings, pistol, review_url)
    try:
        with smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT
        ) as smtp:
            smtp.starttls(context=tls_context())
            smtp.login(settings.username, settings.password)
            smtp.send_message(message)
    except smtplib.SMTPException, OSError:
        log.exception("Could not send the review email for pistol %s", pistol.id)
        return False
    return True
