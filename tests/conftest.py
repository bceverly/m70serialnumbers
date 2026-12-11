"""Shared fixtures, and the rule that a skipped test fails the run."""

from __future__ import annotations

import io
import secrets
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image

from m70serialnumbers import db
from m70serialnumbers.app import create_app
from m70serialnumbers.config import load_settings
from m70serialnumbers.models import Pistol
from m70serialnumbers.views import hash_token

ROOT = Path(__file__).resolve().parent.parent
SECRET = secrets.token_urlsafe(48)


def write_config(folder: Path, *, email_enabled: bool = False) -> Path:
    """Write a settings file into folder and return its path."""
    path = folder / "config.yaml"
    path.write_text(
        f"""
database:
  path: m70.db
uploads:
  path: photos
  max_upload_mb: 5
site:
  public_url: https://example.test
  secret_key: {SECRET}
  page_size: 2
email:
  enabled: {str(email_enabled).lower()}
  smtp_host: smtp.example.test
  smtp_port: 587
  username: sender@example.test
  password: app-password
  admin_address: admin@example.test
""",
        encoding="utf-8",
    )
    return path


def alembic_config(database_url: str) -> Config:
    """An Alembic config pointed at a given database."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def settings(tmp_path):
    """Settings for a fresh database with the schema built by Alembic."""
    loaded = load_settings(write_config(tmp_path))
    command.upgrade(alembic_config(loaded.database_url), "head")
    return loaded


@pytest.fixture
def app(settings):
    """The application under test, with CSRF off so forms can be posted."""
    application = create_app(settings)
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    yield application
    db.dispose(application)


@pytest.fixture
def client(app):
    """A test client."""
    return app.test_client()


@pytest.fixture
def add_pistol(app):
    """Insert a pistol directly; returns a factory."""
    factory_state = {"n": 0}

    def factory(**fields) -> Pistol:
        factory_state["n"] += 1
        values = {
            "serial_letter": "D",
            "serial_first3": "240",
            "serial_digit_count": 6,
            "approved": True,
            "review_token_hash": hash_token(f"token-{factory_state['n']}"),
        }
        values.update(fields)
        maker = app.extensions["m70_sessionmaker"]
        with maker() as session:
            pistol = Pistol(**values)
            session.add(pistol)
            session.commit()
            return pistol

    return factory


def jpeg_bytes(size=(64, 48), fmt="JPEG") -> io.BytesIO:
    """A small, valid image file in memory."""
    buffer = io.BytesIO()
    Image.new("RGB", size, (120, 60, 30)).save(buffer, fmt)
    buffer.seek(0)
    return buffer


def pytest_sessionfinish(session, exitstatus):
    """Skipped, xfailed and xpassed tests are failures here."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is None:
        return
    flagged = {
        kind: len(reporter.stats.get(kind, []))
        for kind in ("skipped", "xfailed", "xpassed")
    }
    if any(flagged.values()) and exitstatus == 0:
        found = ", ".join(f"{n} {k}" for k, n in flagged.items() if n)
        reporter.write_line(f"Skipped tests are not allowed: {found}", red=True)
        session.exitstatus = 1
