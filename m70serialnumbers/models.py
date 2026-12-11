"""Database models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Current time in UTC."""
    return datetime.now(UTC)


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

    def photo_name(self, side: str) -> str | None:
        """Stored file name of the left or right photo."""
        if side == "left":
            return self.left_photo
        if side == "right":
            return self.right_photo
        return None
