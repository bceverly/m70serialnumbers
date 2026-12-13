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


def test_csrf_tokens_expire(app):
    """Form tokens are time limited, not valid forever."""
    assert app.config["WTF_CSRF_TIME_LIMIT"] == 4 * 60 * 60
