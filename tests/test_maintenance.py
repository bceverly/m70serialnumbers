"""The database reset command."""

from m70serialnumbers import maintenance
from m70serialnumbers.models import Pistol


def count(app):
    """Number of stored pistols."""
    with app.extensions["m70_sessionmaker"]() as session:
        return session.query(Pistol).count()


def test_reset_removes_rows_and_only_our_photos(app, settings, add_pistol):
    """Every row and every app-named photo goes; other files stay."""
    add_pistol()
    add_pistol(approved=False)
    ours = settings.upload_path / ("a" * 32 + ".jpg")
    other = settings.upload_path / "keep-me.txt"
    ours.write_bytes(b"x")
    other.write_text("not a photo", encoding="utf-8")

    result = maintenance.reset_data(settings)

    assert result == maintenance.ResetResult(pistols=2, photos=1)
    assert count(app) == 0
    assert not ours.exists()
    assert other.exists()


def test_reset_without_photo_folder(settings):
    """A missing photo folder is not an error."""
    assert not settings.upload_path.exists()
    assert maintenance.reset_data(settings) == maintenance.ResetResult(0, 0)


def test_cli_asks_and_aborts(settings, monkeypatch, capsys, tmp_path):
    """Anything but YES deletes nothing."""
    monkeypatch.setenv("M70_CONFIG", str(tmp_path / "config.yaml"))
    monkeypatch.setattr("builtins.input", lambda _prompt: "no")
    assert maintenance.main(["reset"]) == 1
    assert "Aborted" in capsys.readouterr().out
    assert settings.database_path.exists()


def test_cli_confirmed(app, add_pistol, monkeypatch, capsys, tmp_path):
    """Typing YES (or passing --yes) resets."""
    add_pistol()
    monkeypatch.setenv("M70_CONFIG", str(tmp_path / "config.yaml"))
    monkeypatch.setattr("builtins.input", lambda _prompt: "YES")
    assert maintenance.main(["reset"]) == 0
    assert "Deleted 1 registration(s)" in capsys.readouterr().out
    assert count(app) == 0
    add_pistol()
    assert maintenance.main(["reset", "--yes"]) == 0
    assert count(app) == 0


def test_cli_without_settings(monkeypatch, capsys, tmp_path):
    """A missing settings file is reported."""
    monkeypatch.setenv("M70_CONFIG", str(tmp_path / "missing.yaml"))
    assert maintenance.main(["reset", "--yes"]) == 1
    assert "No settings file" in capsys.readouterr().err
