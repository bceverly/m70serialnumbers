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

"""Review email."""

import smtplib

from m70serialnumbers import mailer
from m70serialnumbers.config import EmailSettings
from m70serialnumbers.models import Pistol

SETTINGS = EmailSettings(
    True, "smtp.example.test", 587, "user", "pw", "from@example.test", "to@example.test"
)
PISTOL = Pistol(
    id=7,
    serial_letter=None,
    serial_first3="123",
    serial_digit_count=6,
    left_photo="a.jpg",
    barrel_marking="17",
    trigger_pull_lb=6.0,
    review_token_hash="x",
)


class FakeSMTP:
    """Records what would have been sent."""

    instances: list["FakeSMTP"] = []
    fail_with: Exception | None = None

    def __init__(self, host, port, timeout):
        self.args = (host, port, timeout)
        self.calls: list[str] = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context):
        """Record the call."""
        assert context is not None
        self.calls.append("starttls")

    def login(self, user, password):
        """Record the call, or fail if told to."""
        if FakeSMTP.fail_with:
            raise FakeSMTP.fail_with
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, message):
        """Record the message."""
        self.calls.append(message["To"])


def test_message_contents():
    """The email names the serial and carries the review link."""
    message = mailer.build_review_message(SETTINGS, PISTOL, "https://x/review/t")
    body = message.get_content()
    assert message["Subject"].endswith("123xxx")
    assert message["To"] == "to@example.test"
    assert "https://x/review/t" in body
    assert "left=yes, right=no" in body
    assert "Barrel (top, ahead of the hood): 17" in body
    assert "Trigger pull:    6 lb (2.72 kg)" in body
    assert "Frame (inside the magazine well): -" in body


def test_send_uses_starttls_and_login(monkeypatch):
    """Mail goes out over STARTTLS with the configured login."""
    monkeypatch.setattr(FakeSMTP, "instances", [])
    monkeypatch.setattr(FakeSMTP, "fail_with", None)
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    assert mailer.send_review_email(SETTINGS, PISTOL, "https://x/review/t")
    assert len(FakeSMTP.instances) == 1
    smtp = FakeSMTP.instances[0]
    assert smtp.args == ("smtp.example.test", 587, mailer.SMTP_TIMEOUT)
    assert smtp.calls == ["starttls", "login:user:pw", "to@example.test"]


def test_send_failure_is_reported_not_raised(monkeypatch):
    """A mail failure must not lose the registration."""
    monkeypatch.setattr(
        FakeSMTP, "fail_with", smtplib.SMTPAuthenticationError(535, b"bad")
    )
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    assert mailer.send_review_email(SETTINGS, PISTOL, "u") is False


def test_disabled_email_logs_the_link(caplog):
    """With email off the link is logged for development."""
    disabled = EmailSettings(False, "", 0, "", "", "a@b", "a@b")
    assert mailer.send_review_email(disabled, PISTOL, "https://x/review/t")
    assert "https://x/review/t" in caplog.text


def test_tls_context_verifies_the_server():
    """STARTTLS checks the certificate and host name, on TLS 1.2 or later."""
    context = mailer.tls_context()
    assert context.verify_mode == mailer.ssl.CERT_REQUIRED
    assert context.check_hostname
    assert context.minimum_version >= mailer.ssl.TLSVersion.TLSv1_2
