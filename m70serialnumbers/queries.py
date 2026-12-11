"""Read-only queries used by the pages."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Integer, case, cast, func, select
from sqlalchemy.orm import Session

from .models import Pistol

SEARCH_LIMIT = 10


@dataclass(frozen=True)
class YearCount:
    """How many approved pistols are known for a production year."""

    year: int
    count: int


@dataclass(frozen=True)
class Page:
    """One page of a listing."""

    items: list[Pistol]
    number: int
    total: int
    size: int

    @property
    def pages(self) -> int:
        """Number of pages; at least one."""
        return max((self.total + self.size - 1) // self.size, 1)

    @property
    def has_previous(self) -> bool:
        """Whether there is a page before this one."""
        return self.number > 1

    @property
    def has_next(self) -> bool:
        """Whether there is a page after this one."""
        return self.number < self.pages


def approved_count(session: Session) -> int:
    """Total approved registrations."""
    return (
        session.scalar(select(func.count(Pistol.id)).where(Pistol.approved.is_(True)))
        or 0
    )


def years_with_examples(session: Session) -> list[YearCount]:
    """Production years that have at least one approved example."""
    rows = session.execute(
        select(Pistol.production_year, func.count(Pistol.id))
        .where(Pistol.approved.is_(True), Pistol.production_year.is_not(None))
        .group_by(Pistol.production_year)
        .order_by(Pistol.production_year)
    )
    return [YearCount(year, count) for year, count in rows]


def pistols_for_year(session: Session, year: int, page: int, size: int) -> Page:
    """Approved pistols made in a year, one page at a time."""
    condition = (Pistol.approved.is_(True), Pistol.production_year == year)
    total = session.scalar(select(func.count(Pistol.id)).where(*condition)) or 0
    page = max(page, 1)
    items = session.scalars(
        select(Pistol)
        .where(*condition)
        .order_by(
            Pistol.serial_letter,
            Pistol.serial_digit_count,
            Pistol.serial_first3,
            Pistol.id,
        )
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return Page(list(items), page, total, size)


def closest_pistols(
    session: Session,
    letter: str | None,
    first3: str,
    digit_count: int | None = None,
    limit: int = SEARCH_LIMIT,
) -> list[Pistol]:
    """Approved pistols nearest to a partial serial.

    Ranked by, in order: the same letter prefix (or the same lack of one), the
    same number of digits when given, and then the numeric distance between
    the first three digits.
    """
    if letter:
        letter_rank = case((Pistol.serial_letter == letter, 0), else_=1)
    else:
        letter_rank = case((Pistol.serial_letter.is_(None), 0), else_=1)
    order = [letter_rank]
    if digit_count:
        order.append(case((Pistol.serial_digit_count == digit_count, 0), else_=1))
    order += [func.abs(cast(Pistol.serial_first3, Integer) - int(first3)), Pistol.id]
    return list(
        session.scalars(
            select(Pistol)
            .where(Pistol.approved.is_(True))
            .order_by(*order)
            .limit(limit)
        )
    )
