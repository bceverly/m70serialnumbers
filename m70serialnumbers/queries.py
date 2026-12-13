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

"""Read-only queries used by the pages."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, select, tuple_
from sqlalchemy.orm import Session

from .models import Pistol

# Digit count assumed for a search that leaves it blank (the common case).
DEFAULT_DIGIT_COUNT = 6

# Listing order, used by the year pages and search: shorter serials first
# (5 digits before 6, which is also numeric order); then serials without a
# letter prefix (123xxx before C-190xxx); then by letter and digits.
_HAS_LETTER = case((Pistol.serial_letter.is_(None), 0), else_=1)
_SERIAL_KEY = (
    Pistol.serial_digit_count,
    _HAS_LETTER,
    func.coalesce(Pistol.serial_letter, ""),
    Pistol.serial_first3,
)


@dataclass(frozen=True)
class YearCount:
    """How many approved pistols are known for a production year."""

    year: int
    count: int


@dataclass(frozen=True)
class Page:
    """One page of a listing."""

    items: list[Pistol | None]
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
        .order_by(*_SERIAL_KEY, Pistol.id)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return Page(list(items), page, total, size)


@dataclass(frozen=True)
class SearchTerm:
    """A searched partial serial, shown as a row among the registrations."""

    letter: str | None
    first3: str
    digit_count: int

    @property
    def masked_serial(self) -> str:
        """Written like a registration, e.g. D-240xxx."""
        hidden = "x" * max(self.digit_count - 3, 0)
        prefix = f"{self.letter}-" if self.letter else ""
        return f"{prefix}{self.first3}{hidden}"


def _rows_before(session: Session, term: SearchTerm) -> int:
    """How many approved pistols sort ahead of the search term."""
    term_key = (
        term.digit_count,
        1 if term.letter else 0,
        term.letter or "",
        term.first3,
    )
    return (
        session.scalar(
            select(func.count(Pistol.id)).where(
                Pistol.approved.is_(True), tuple_(*_SERIAL_KEY) < tuple_(*term_key)
            )
        )
        or 0
    )


def search_page(
    session: Session, term: SearchTerm, page: int | None, size: int
) -> Page:
    """Every approved pistol in listing order, with the search term in its place.

    The term is one extra row (None in the items), placed ahead of any
    registration with the same serial. With no page asked for, the page
    holding the term is shown.
    """
    approved = Pistol.approved.is_(True)
    position = _rows_before(session, term)
    registered = session.scalar(select(func.count(Pistol.id)).where(approved)) or 0
    total = registered + 1
    pages = (total + size - 1) // size
    number = min(max(page or position // size + 1, 1), pages)

    start = (number - 1) * size
    end = min(start + size, total)
    term_here = start <= position < end
    rows = list(
        session.scalars(
            select(Pistol)
            .where(approved)
            .order_by(*_SERIAL_KEY, Pistol.id)
            .offset(start - (1 if start > position else 0))
            .limit(end - start - (1 if term_here else 0))
        )
    )
    items: list[Pistol | None] = rows
    if term_here:
        items.insert(position - start, None)
    return Page(items, number, total, size)
