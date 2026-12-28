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

"""A self-hosted image captcha for the registration form.

No third-party service and no JavaScript: the site promises anonymity and
its Content-Security-Policy allows no scripts. The server picks a short code,
keeps it in the database, and draws it as a distorted image. Each challenge
is good for one registration and expires after CHALLENGE_TTL.
"""

from __future__ import annotations

import hmac
import io
import secrets
from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .models import CaptchaChallenge, utcnow

# Letters and digits that are hard to confuse with each other (no 0/O, 1/I/7).
ALPHABET = "ABCDEFGHJKLMNPRSTUVWXYZ234568"
LENGTH = 5
CHALLENGE_TTL = timedelta(minutes=30)
WIDTH, HEIGHT = 200, 70
ID_PATTERN = r"^[0-9a-f]{32}$"


def _expired_before() -> datetime:
    return utcnow() - CHALLENGE_TTL


def new_challenge(session: Session) -> CaptchaChallenge:
    """Create and store a challenge; old ones are cleared out on the way."""
    session.execute(
        delete(CaptchaChallenge).where(CaptchaChallenge.created_at < _expired_before())
    )
    challenge = CaptchaChallenge(
        id=secrets.token_hex(16),
        answer="".join(secrets.choice(ALPHABET) for _ in range(LENGTH)),
    )
    session.add(challenge)
    session.commit()
    return challenge


def _created_at(challenge: CaptchaChallenge) -> datetime:
    # SQLite hands datetimes back without a timezone; they are stored in UTC.
    created = challenge.created_at
    return (
        created if created.tzinfo else created.replace(tzinfo=_expired_before().tzinfo)
    )


def check_answer(
    session: Session, challenge_id: str | None, answer: str | None
) -> bool:
    """True if the answer is right; call claim() to use the challenge up.

    A wrong or late answer deletes the challenge.
    """
    challenge = _unused(session, challenge_id)
    if challenge is None or not answer:
        return False
    given = "".join(answer.split()).upper()
    right = hmac.compare_digest(given.encode("utf-8"), challenge.answer.encode("utf-8"))
    if right and _created_at(challenge) >= _expired_before():
        return True
    discard(session, challenge_id)
    return False


def _unused(session: Session, challenge_id: str | None) -> CaptchaChallenge | None:
    if not challenge_id or len(challenge_id) > 64:
        return None
    challenge = session.get(CaptchaChallenge, challenge_id)
    return challenge if challenge is not None and not challenge.used_for else None


def discard(session: Session, challenge_id: str | None) -> None:
    """Delete an unused challenge, so its answer cannot be tried again."""
    session.execute(
        delete(CaptchaChallenge).where(
            CaptchaChallenge.id == challenge_id, CaptchaChallenge.used_for.is_(None)
        )
    )
    session.commit()


def claim(session: Session, challenge_id: str | None, digest: str) -> bool:
    """Mark a challenge as used, without committing; False if it already was.

    One UPDATE, so of two identical requests handled at the same moment by
    different workers only one gets True.
    """
    result = session.execute(
        update(CaptchaChallenge)
        .where(CaptchaChallenge.id == challenge_id, CaptchaChallenge.used_for.is_(None))
        .values(used_for=digest)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def was_used_for(session: Session, challenge_id: str | None, digest: str) -> bool:
    """Whether this challenge already saved this very registration."""
    if not challenge_id:
        return False
    return (
        session.scalar(
            select(CaptchaChallenge.id).where(
                CaptchaChallenge.id == challenge_id,
                CaptchaChallenge.used_for == digest,
            )
        )
        is not None
    )


def find_challenge(session: Session, challenge_id: str) -> CaptchaChallenge | None:
    """A challenge that is still valid, for drawing its image."""
    challenge = session.get(CaptchaChallenge, challenge_id)
    if (
        challenge is None
        or challenge.used_for
        or _created_at(challenge) < _expired_before()
    ):
        return None
    return challenge


def render_png(text: str) -> bytes:
    """Draw the code with per-letter rotation, offset and noise."""
    rng = secrets.SystemRandom()
    image = Image.new("RGB", (WIDTH, HEIGHT), (246, 244, 238))
    draw = ImageDraw.Draw(image)
    for _ in range(6):
        draw.line(
            [(rng.randint(0, WIDTH), rng.randint(0, HEIGHT)) for _ in range(2)],
            fill=(rng.randint(90, 170),) * 3,
            width=2,
        )
    font = ImageFont.load_default(size=38)
    step = (WIDTH - 20) // len(text)
    for index, char in enumerate(text):
        glyph = Image.new("RGBA", (50, 60), (0, 0, 0, 0))
        ImageDraw.Draw(glyph).text((8, 4), char, font=font, fill=(30, 50, 40, 255))
        glyph = glyph.rotate(rng.uniform(-28, 28), resample=Image.Resampling.BICUBIC)
        image.paste(
            glyph, (10 + index * step + rng.randint(-3, 3), rng.randint(0, 12)), glyph
        )
    for _ in range(250):
        draw.point(
            (rng.randrange(WIDTH), rng.randrange(HEIGHT)),
            fill=(rng.randint(60, 200),) * 3,
        )
    image = image.filter(ImageFilter.SMOOTH)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
