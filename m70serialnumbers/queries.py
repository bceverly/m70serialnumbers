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
        # Shorter serials first (5 digits before 6); then serials without a
        # letter prefix (123xxx before C-190xxx); then by letter and digits.
        .order_by(
            Pistol.serial_digit_count,
            Pistol.serial_letter.is_not(None),
            Pistol.serial_letter,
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
