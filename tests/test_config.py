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

"""Settings file loading."""

import pytest

from m70serialnumbers.config import ConfigError, find_config_file, load_settings
from tests.conftest import ROOT, SECRET, write_config


def test_loads_and_resolves_relative_paths(tmp_path):
    """Relative paths are taken from the settings file's own directory."""
    settings = load_settings(write_config(tmp_path))
    assert settings.database_path == tmp_path / "m70.db"
    assert settings.upload_path == tmp_path / "photos"
    assert settings.database_url == f"sqlite:///{tmp_path / 'm70.db'}"
    assert settings.page_size == 2
    assert settings.email.enabled is False


def test_email_settings_when_enabled(tmp_path):
    """The sender defaults to the login name."""
    settings = load_settings(write_config(tmp_path, email_enabled=True))
    assert settings.email.enabled is True
    assert settings.email.smtp_host == "smtp.example.test"
    assert settings.email.sender == "sender@example.test"


def test_env_var_names_the_file(tmp_path, monkeypatch):
    """M70_CONFIG points at the file."""
    path = write_config(tmp_path)
    monkeypatch.setenv("M70_CONFIG", str(path))
    assert find_config_file() == path


def test_missing_file(tmp_path, monkeypatch):
    """A clear error when there is no file."""
    monkeypatch.delenv("M70_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="No settings file"):
        find_config_file()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("- a list\n", "mapping"),
        ("database: [unclosed\n", "not valid YAML"),
        ("site: {}\n", "'database'"),
    ],
)
def test_invalid_files(tmp_path, text, message):
    """Malformed files are reported, not crashed on."""
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_settings(path)


def test_placeholder_secret_is_refused(tmp_path):
    """The sample's placeholder secret cannot be used."""
    path = write_config(tmp_path)
    text = path.read_text(encoding="utf-8").replace(SECRET, "CHANGE-ME")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="secret_key"):
        load_settings(path)


def test_missing_required_value(tmp_path):
    """A required value that is empty is named in the error."""
    path = write_config(tmp_path)
    text = path.read_text(encoding="utf-8").replace("path: m70.db", 'path: ""')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="database.path"):
        load_settings(path)


def test_sample_config_parses_apart_from_its_secret(tmp_path):
    """The shipped sample is valid once a real secret is put in."""
    sample = (
        (ROOT / "config.yaml.sample")
        .read_text(encoding="utf-8")
        .replace("CHANGE-ME-CHANGE-ME-CHANGE-ME-CHANGE-ME", "x" * 48)
    )
    path = tmp_path / "config.yaml"
    path.write_text(sample, encoding="utf-8")
    settings = load_settings(path)
    assert settings.email.enabled is False
    assert settings.public_url == "http://localhost:5000"
