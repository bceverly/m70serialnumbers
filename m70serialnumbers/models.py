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

"""Database models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Current time in UTC."""
    return datetime.now(UTC)


POUND_IN_KG = 0.45359237
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")  # fmt: skip


def decode_date_code(code: str | None) -> str | None:
    """The manufacture date a date code stands for, or None.

    Two digits are a year: "76" is 1976. Four digits are month and year
    (MMYY): "1287" is Dec 1987. Anything else, including a month outside
    01-12, is not decoded.
    """
    code = (code or "").strip()
    if not code.isascii() or not code.isdigit():
        return None
    if len(code) == 2:
        return f"19{code}"
    if len(code) == 4 and 1 <= int(code[:2]) <= 12:
        return f"{MONTHS[int(code[:2]) - 1]} 19{code[2:]}"
    return None


class Base(DeclarativeBase):  # pylint: disable=too-few-public-methods
    """Declarative base for every model."""


class Pistol(Base):
    """One registered pistol.

    Only a partial serial number is kept: the letter prefix (if any), the first
    three digits and how many digits the full number has.
    """

    __tablename__ = "pistols"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    serial_letter: Mapped[str | None] = mapped_column(String(1), index=True)
    serial_first3: Mapped[str] = mapped_column(String(3), index=True)
    serial_digit_count: Mapped[int] = mapped_column(Integer)
    date_code: Mapped[str | None] = mapped_column(String(32))
    production_year: Mapped[int | None] = mapped_column(Integer, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    # Measured trigger pull in pounds, to two decimal places.
    trigger_pull_lb: Mapped[float | None] = mapped_column(Float)
    # Electropencil numbers on the major parts, as written (matching or not).
    frame_marking: Mapped[str | None] = mapped_column(String(32))
    slide_marking: Mapped[str | None] = mapped_column(String(32))
    barrel_marking: Mapped[str | None] = mapped_column(String(32))
    fire_control_marking: Mapped[str | None] = mapped_column(String(32))
    left_photo: Mapped[str | None] = mapped_column(String(64))
    right_photo: Mapped[str | None] = mapped_column(String(64))
    approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    review_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def masked_serial(self) -> str:
        """The partial serial with the unknown digits shown as x, e.g. D-240xxx."""
        hidden = "x" * max(self.serial_digit_count - 3, 0)
        prefix = f"{self.serial_letter}-" if self.serial_letter else ""
        return f"{prefix}{self.serial_first3}{hidden}"

    @property
    def manufacture_date(self) -> str | None:
        """The date decoded from the date code, e.g. "Dec 1987" or "1976"."""
        return decode_date_code(self.date_code)

    @property
    def trigger_pull(self) -> str | None:
        """The trigger pull for display, e.g. "5.5 lb (2.49 kg)"."""
        if self.trigger_pull_lb is None:
            return None
        kilograms = self.trigger_pull_lb * POUND_IN_KG
        return f"{self.trigger_pull_lb:g} lb ({kilograms:.2f} kg)"

    @property
    def markings(self) -> list[tuple[str, str | None]]:
        """(where, what) for each electropencil marking, in display order."""
        return [
            ("Frame (inside the magazine well)", self.frame_marking),
            ("Slide (underside, barrel channel)", self.slide_marking),
            ("Barrel (top, ahead of the hood)", self.barrel_marking),
            ("Fire control group (side of the housing)", self.fire_control_marking),
        ]

    def photo_name(self, side: str) -> str | None:
        """Stored file name of the left or right photo."""
        if side == "left":
            return self.left_photo
        if side == "right":
            return self.right_photo
        return None


class CaptchaChallenge(Base):  # pylint: disable=too-few-public-methods
    """A captcha shown on the registration form; deleted once answered."""

    __tablename__ = "captcha_challenges"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    answer: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
