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

"""Load the application settings from a YAML file.

The file is looked for, in order, at the path in the ``M70_CONFIG``
environment variable, at ``config.yaml`` in the current directory, and at
``/etc/m70serialnumbers/config.yaml``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ENV_VAR = "M70_CONFIG"
DEFAULT_PATHS = (Path("config.yaml"), Path("/etc/m70serialnumbers/config.yaml"))
SAMPLE_PLACEHOLDER = "CHANGE-ME"


class ConfigError(Exception):
    """Raised when the settings file is missing or invalid."""


@dataclass(frozen=True)
class EmailSettings:
    """How to send the review email to the site administrator."""

    enabled: bool
    smtp_host: str
    smtp_port: int
    username: str
    password: str
    sender: str
    admin_address: str


@dataclass(frozen=True)
class Settings:
    """Everything the application reads from the settings file."""

    database_path: Path
    upload_path: Path
    public_url: str
    secret_key: str
    page_size: int
    max_upload_mb: int
    email: EmailSettings

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL for the SQLite database."""
        return f"sqlite:///{self.database_path}"


def find_config_file(explicit: str | os.PathLike[str] | None = None) -> Path:
    """Return the settings file to use, or raise ConfigError."""
    if explicit:
        candidates: tuple[Path, ...] = (Path(explicit),)
    elif os.environ.get(ENV_VAR):
        candidates = (Path(os.environ[ENV_VAR]),)
    else:
        candidates = DEFAULT_PATHS
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    tried = ", ".join(str(c) for c in candidates)
    raise ConfigError(f"No settings file found (tried: {tried})")


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"Missing '{name}' section in the settings file")
    return value


def _required(section: dict[str, Any], key: str, where: str) -> Any:
    value = section.get(key)
    if value in (None, ""):
        raise ConfigError(f"Missing setting '{where}.{key}'")
    return value


def _resolve(base: Path, value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def _email_settings(data: dict[str, Any]) -> EmailSettings:
    email = _section(data, "email")
    enabled = bool(email.get("enabled", True))
    admin_address = str(_required(email, "admin_address", "email"))
    if not enabled:
        return EmailSettings(False, "", 0, "", "", admin_address, admin_address)
    return EmailSettings(
        enabled=True,
        smtp_host=str(_required(email, "smtp_host", "email")),
        smtp_port=int(email.get("smtp_port", 587)),
        username=str(_required(email, "username", "email")),
        password=str(_required(email, "password", "email")),
        sender=str(email.get("sender") or email["username"]),
        admin_address=admin_address,
    )


def load_settings(path: str | os.PathLike[str] | None = None) -> Settings:
    """Read and validate the settings file."""
    config_file = find_config_file(path)
    try:
        data = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{config_file} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{config_file} does not contain a YAML mapping")

    base = config_file.parent.resolve()
    database = _section(data, "database")
    uploads = _section(data, "uploads")
    site = _section(data, "site")

    secret_key = str(_required(site, "secret_key", "site"))
    if SAMPLE_PLACEHOLDER in secret_key or len(secret_key) < 32:
        raise ConfigError(
            "site.secret_key must be a random value of at least 32 characters"
        )

    return Settings(
        database_path=_resolve(base, str(_required(database, "path", "database"))),
        upload_path=_resolve(base, str(_required(uploads, "path", "uploads"))),
        public_url=str(_required(site, "public_url", "site")).rstrip("/"),
        secret_key=secret_key,
        page_size=int(site.get("page_size", 25)),
        max_upload_mb=int(uploads.get("max_upload_mb", 20)),
        email=_email_settings(data),
    )
