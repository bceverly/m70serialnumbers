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

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import and_, case, func, or_, select, tuple_
from sqlalchemy.orm import Session

from .dating import (
    DatingModel,
    Estimate,
    in_lettered_series,
    serial_position,
)
from .models import CALIBER_765, Pistol, date_code_year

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


def approved_pistols(session: Session) -> list[Pistol]:
    """Every approved pistol, in listing order."""
    return list(
        session.scalars(
            select(Pistol)
            .where(Pistol.approved.is_(True))
            .order_by(*_SERIAL_KEY, Pistol.id)
        )
    )


def dating_model(session: Session) -> DatingModel:
    """The dating model, fitted to the approved pistols as they are now."""
    return DatingModel(
        (
            p.masked_serial,
            p.serial_letter,
            p.serial_first3,
            p.serial_digit_count,
            p.date_code,
        )
        for p in approved_pistols(session)
        if p.caliber == CALIBER_765
    )


def _years_without_entry(
    session: Session, include: Iterable[int] = ()
) -> tuple[dict[int, int], dict[int, Estimate]]:
    """For pistols with no year entered: (read from the code, estimated).

    Worked out each time, never stored: a readable date code gives its year,
    and otherwise the dating model gives a year or a range of years. include
    adds pistols that are not approved yet (the review page); they are
    estimated, but the model is not fitted to them.
    """
    pistols = session.scalars(
        select(Pistol).where(
            Pistol.production_year.is_(None),
            or_(Pistol.approved.is_(True), Pistol.id.in_(list(include))),
        )
    )
    model = dating_model(session)
    decoded: dict[int, int] = {}
    estimates: dict[int, Estimate] = {}
    for pistol in pistols:
        year = date_code_year(pistol.date_code)
        if year is not None:
            decoded[pistol.id] = year
            continue
        estimate = model.estimate(
            pistol.serial_letter,
            pistol.serial_first3,
            pistol.serial_digit_count,
            pistol.caliber,
        )
        if estimate.earliest is not None:
            estimates[pistol.id] = estimate
    return decoded, estimates


def estimated_years(
    session: Session, include: Iterable[int] = ()
) -> dict[int, Estimate]:
    """Estimates for pistols whose date is not known, by pistol id."""
    return _years_without_entry(session, include)[1]


def _derived_years(session: Session) -> dict[int, int]:
    """Every approved pistol with no year entered whose year can be worked out."""
    decoded, estimates = _years_without_entry(session)
    single = {i: e.year for i, e in estimates.items() if e.year is not None}
    return decoded | single


def estimated_count(session: Session) -> int:
    """How many approved pistols are listed under an estimated year."""
    estimates = estimated_years(session).values()
    return sum(estimate.year is not None for estimate in estimates)


def years_with_examples(session: Session) -> list[YearCount]:
    """Production years that have at least one approved example.

    A pistol with no year entered counts under the year its date code gives,
    or its estimated year. One with only a range of years is not counted.
    """
    counts = Counter(
        session.scalars(
            select(Pistol.production_year).where(
                Pistol.approved.is_(True), Pistol.production_year.is_not(None)
            )
        )
    )
    counts.update(_derived_years(session).values())
    return [YearCount(year, counts[year]) for year in sorted(counts)]


# The home page's year grid: one row per decade, 1970s through 2020s.
GRID_FIRST_YEAR = 1970
GRID_LAST_YEAR = 2029


def year_grid(session: Session) -> list[list[YearCount]]:
    """Every year from 1970 through 2029 with its count (0 included), by decade."""
    counts = {y.year: y.count for y in years_with_examples(session)}
    return [
        [YearCount(year, counts.get(year, 0)) for year in range(decade, decade + 10)]
        for decade in range(GRID_FIRST_YEAR, GRID_LAST_YEAR + 1, 10)
    ]


def _year_condition(session: Session, year: int | None) -> tuple:
    """Approved pistols of a year, entered or estimated; None: year unknown."""
    derived = _derived_years(session)
    if year is None:
        return (
            Pistol.approved.is_(True),
            Pistol.production_year.is_(None),
            Pistol.id.not_in(list(derived)),
        )
    estimated = [pistol_id for pistol_id, guess in derived.items() if guess == year]
    return (
        Pistol.approved.is_(True),
        or_(
            Pistol.production_year == year,
            and_(Pistol.production_year.is_(None), Pistol.id.in_(estimated)),
        ),
    )


def unknown_year_count(session: Session) -> int:
    """Approved pistols that cannot be put under a single year."""
    condition = _year_condition(session, None)
    return session.scalar(select(func.count(Pistol.id)).where(*condition)) or 0


def pistols_for_year(session: Session, year: int | None, page: int, size: int) -> Page:
    """Approved pistols made in a year (entered or estimated), a page at a time.

    With year None, the pistols whose year is not known.
    """
    condition = _year_condition(session, year)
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


@dataclass(frozen=True)
class PencilRow:
    """A lettered pistol's electropencil number set against its serial."""

    pistol: Pistol
    number: int

    @property
    def difference(self) -> int:
        """Serial minus number, to the nearest thousand."""
        position = serial_position(
            self.pistol.serial_first3, self.pistol.serial_digit_count
        )
        return round((position - self.number) / 1000) * 1000


def pencil_rows(session: Session) -> list[PencilRow]:
    """Electropencil numbers in the lettered series, in listing order.

    Where the parts disagree, the number found on the most parts is used.
    """
    rows = []
    for pistol in approved_pistols(session):
        position = serial_position(pistol.serial_first3, pistol.serial_digit_count)
        if not in_lettered_series(pistol.serial_letter, position):
            continue
        numbers = Counter(
            int(match[1])
            for _, marking in pistol.markings
            if (match := re.fullmatch(r"[A-Za-z]?(\d{3,5})", marking or "", re.ASCII))
        )
        if numbers:
            rows.append(PencilRow(pistol, numbers.most_common(1)[0][0]))
    return rows
