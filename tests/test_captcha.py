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

"""The registration captcha."""

from __future__ import annotations

import io
import re
from datetime import timedelta

from PIL import Image

from m70serialnumbers import captcha
from m70serialnumbers.models import CaptchaChallenge, Pistol, utcnow
from tests.conftest import solved_captcha

BASE = {"serial_first3": "240", "serial_digit_count": "6"}


def session_for(app):
    """A plain session on the test database."""
    return app.extensions["m70_sessionmaker"]()


def pistols(app) -> int:
    """Number of stored registrations."""
    with session_for(app) as session:
        return session.query(Pistol).count()


def challenges(app) -> list[CaptchaChallenge]:
    """Every open challenge."""
    with session_for(app) as session:
        return session.query(CaptchaChallenge).all()


def test_form_shows_a_captcha_image(app, client):
    """The form carries a challenge id and an image for it."""
    body = client.get("/register").get_data(as_text=True)
    match = re.search(r'name="captcha_id" type="hidden" value="([0-9a-f]{32})"', body)
    assert match
    assert f"/captcha/{match.group(1)}.png" in body
    (challenge,) = challenges(app)
    assert challenge.id == match.group(1)
    assert len(challenge.answer) == captcha.LENGTH
    assert set(challenge.answer) <= set(captcha.ALPHABET)


def test_image_is_a_png_and_not_cached(app, client):
    """The picture is served as an uncacheable PNG."""
    fields = solved_captcha(app)
    response = client.get(f"/captcha/{fields['captcha_id']}.png")
    assert response.status_code == 200
    assert response.mimetype == "image/png"
    assert response.headers["Cache-Control"] == "no-store"
    with Image.open(io.BytesIO(response.data)) as image:
        assert image.size == (captcha.WIDTH, captcha.HEIGHT)


def test_image_for_unknown_or_malformed_ids(client):
    """Only open challenges have pictures."""
    assert client.get("/captcha/" + "0" * 32 + ".png").status_code == 404
    assert client.get("/captcha/not-an-id.png").status_code == 404


def test_correct_answer_ignores_case_and_spaces(app, client):
    """'ab cde' matches 'ABCDE'."""
    fields = solved_captcha(app)
    answer = fields["captcha"]
    fields["captcha"] = f" {answer[:2]} {answer[2:]} "
    assert client.post("/register", data={**BASE, **fields}).status_code == 302
    assert pistols(app) == 1


def test_wrong_answer_is_refused_with_a_new_challenge(app, client):
    """A wrong answer stores nothing and shows a different picture."""
    fields = solved_captcha(app)
    first_id = fields["captcha_id"]
    fields["captcha"] = "wrong"
    response = client.post("/register", data={**BASE, **fields})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "did not match the picture" in body
    assert pistols(app) == 0
    assert first_id not in body
    assert [c.id for c in challenges(app)] != [first_id]


def test_missing_answer(app, client):
    """The answer is required."""
    fields = solved_captcha(app)
    fields["captcha"] = ""
    body = client.post("/register", data={**BASE, **fields}).get_data(as_text=True)
    assert "Type the characters from the picture" in body
    assert pistols(app) == 0


def test_a_challenge_works_only_once(app, client):
    """Replaying a solved challenge with another registration fails."""
    fields = solved_captcha(app)
    assert client.post("/register", data={**BASE, **fields}).status_code == 302
    replay = client.post("/register", data={**BASE, **fields, "date_code": "88"})
    assert "did not match the picture" in replay.get_data(as_text=True)
    assert pistols(app) == 1


def test_unknown_challenge_id(client):
    """An invented id fails."""
    data = {**BASE, "captcha_id": "f" * 32, "captcha": "ABCDE"}
    assert "did not match" in client.post("/register", data=data).get_data(as_text=True)


def test_expired_challenges_fail_and_are_cleared(app):
    """Old challenges are refused, have no picture and get deleted."""
    with session_for(app) as session:
        old = captcha.new_challenge(session)
        old.created_at = utcnow() - captcha.CHALLENGE_TTL - timedelta(minutes=1)
        session.commit()
        old_id, old_answer = old.id, old.answer
        assert captcha.find_challenge(session, old_id) is None
        assert not captcha.check_answer(session, old_id, old_answer)

        stale = captcha.new_challenge(session)
        stale.created_at = utcnow() - timedelta(days=1)
        session.commit()
        stale_id = stale.id
        captcha.new_challenge(session)
        assert session.get(CaptchaChallenge, stale_id) is None


def test_check_answer_rejects_empty_and_oversized_input(app):
    """Nothing to look up means a failed check."""
    with session_for(app) as session:
        assert not captcha.check_answer(session, None, "ABCDE")
        assert not captcha.check_answer(session, "x" * 65, "ABCDE")
        assert not captcha.check_answer(session, "a" * 32, None)


def test_render_png_varies():
    """The same code is drawn differently each time."""
    first = captcha.render_png("ABCDE")
    second = captcha.render_png("ABCDE")
    assert first != second


def test_challenge_id_is_rendered_once(client):
    """hidden_tag() already renders the hidden field; no duplicate id."""
    body = client.get("/register").get_data(as_text=True)
    assert body.count('name="captcha_id"') == 1
