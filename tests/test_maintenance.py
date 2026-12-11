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
