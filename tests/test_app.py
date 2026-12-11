"""Application factory."""

from m70serialnumbers import db
from m70serialnumbers.app import create_app
from tests.conftest import write_config


def test_create_app_reads_the_settings_file(tmp_path, monkeypatch):
    """With no settings passed in, the file named by M70_CONFIG is used."""
    monkeypatch.setenv("M70_CONFIG", str(write_config(tmp_path)))
    app = create_app()
    try:
        assert app.config["SESSION_COOKIE_SECURE"] is True
        assert app.config["MAX_CONTENT_LENGTH"] == 5 * 1024 * 1024
        assert (tmp_path / "photos").is_dir()
    finally:
        db.dispose(app)


def test_upload_too_large(client):
    """Oversized uploads are refused by size alone."""
    response = client.post(
        "/register",
        data=b"x" * (6 * 1024 * 1024),
        content_type="application/octet-stream",
    )
    assert response.status_code == 413
