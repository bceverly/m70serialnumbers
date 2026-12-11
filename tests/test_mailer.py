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


def test_send_uses_starttls_and_login(monkeypatch):
    """Mail goes out over STARTTLS with the configured login."""
    FakeSMTP.instances.clear()
    FakeSMTP.fail_with = None
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    assert mailer.send_review_email(SETTINGS, PISTOL, "https://x/review/t")
    assert len(FakeSMTP.instances) == 1
    smtp = FakeSMTP.instances[0]
    assert smtp.args == ("smtp.example.test", 587, 30)
    assert smtp.calls == ["starttls", "login:user:pw", "to@example.test"]


def test_send_failure_is_reported_not_raised(monkeypatch):
    """A mail failure must not lose the registration."""
    FakeSMTP.fail_with = smtplib.SMTPAuthenticationError(535, b"bad")
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    try:
        assert mailer.send_review_email(SETTINGS, PISTOL, "u") is False
    finally:
        FakeSMTP.fail_with = None


def test_disabled_email_logs_the_link(caplog):
    """With email off the link is logged for development."""
    disabled = EmailSettings(False, "", 0, "", "", "a@b", "a@b")
    assert mailer.send_review_email(disabled, PISTOL, "https://x/review/t")
    assert "https://x/review/t" in caplog.text
