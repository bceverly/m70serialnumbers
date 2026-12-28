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

"""Estimates when a pistol was made from the start of its serial number.

Fitted afresh from the dated pistols on record, so it improves as more are
registered. Estimates are never stored and never used as input.

Two numbering series are known for the 7.65mm pistol:

* The main series: no prefix at first, then C from about 52,000. Its dates rise
  steadily with the serial, so a serial can be placed between its dated
  neighbors. Checked by hiding each dated pistol in turn, this comes within
  about a year, which is why it gives a year and not a month.
* The other letters (A, B, D, E, G, ...): one series starting a little above
  200,000. Only the first of it has month-and-year codes, so most of it gets a
  range of years.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import pairwise
from statistics import fmean, median

from .models import CALIBER_765, FIRST_PRODUCTION_YEAR, parse_date_code

# No-prefix serials run to about 52,000, where C takes over (the later end is
# loose, as the exact switch is not known). C pistols numbered
# below that belong to something else, probably 9mm.
PREFIX_CHANGE = 52_000
NO_PREFIX_END = 60_000
LETTERED_START = 200_000
# The last letters seen in order (L) end here; nothing dates what follows.
LETTERED_END = 330_000
# The highest six-digit serials on record start with 340.
HIGHEST_FIRST3 = 350
# Tentative: K and L pistols appear to be from about 1983 to 1985.
LETTERED_LATEST_YEAR = 1985

# How far from a dated pistol its year is still used, in serial numbers.
MAIN_REACH = 5_000
LETTERED_REACH = 3_000
# A dated pistol this many years off its neighbors is left out of the fit.
OUTLIER_YEARS = 2.0
# Too few dated pistols to call one of them the odd one out.
MIN_FOR_OUTLIERS = 5
YEAR_MARGIN = 1


@dataclass(frozen=True)
class DatedPistol:
    """A pistol whose date code can be read; date is a decimal year."""

    label: str
    letter: str | None
    position: float
    date: float
    stamped: str


@dataclass(frozen=True)
class Estimate:
    """What the serial says about the date.

    year is the best single year, or None when only the range is known. With
    earliest None too, there is no estimate; note says why in every case.
    """

    note: str
    year: int | None = None
    earliest: int | None = None
    latest: int | None = None

    @property
    def text(self) -> str:
        """The year, or the range of years, for display."""
        if self.year is not None:
            return str(self.year)
        return f"{self.earliest}–{self.latest}"


@dataclass(frozen=True)
class Accuracy:
    """How the main series does when each dated serial is hidden in turn."""

    tested: int
    same_year: int
    within_a_year: int
    typical_months: int


def serial_position(first3: str, digits: int) -> float:
    """The middle of the block a partial serial stands for: 173, 6 is 173,500."""
    size = 10 ** (digits - 3)
    return (int(first3) + 0.5) * size if digits > 3 else float(int(first3))


def likely_digit_count(first3: str) -> int:
    """6, or 5 when six digits would be higher than any serial on record."""
    return 5 if int(first3) > HIGHEST_FIRST3 else 6


def in_main_series(letter: str | None, position: float) -> bool:
    """Whether a serial belongs to the no-prefix and C series."""
    if letter is None:
        return position < NO_PREFIX_END
    return letter == "C" and position >= PREFIX_CHANGE


def in_lettered_series(letter: str | None, position: float) -> bool:
    """Whether a serial belongs to the series of the other letters."""
    return letter not in (None, "C") and LETTERED_START <= position < LETTERED_END


def _dated(
    label: str, letter: str | None, position: float, code: str | None
) -> DatedPistol | None:
    """The pistol as a point to fit, if its date code can be relied on."""
    parsed = parse_date_code(code)
    if parsed is None:
        return None
    month, year = parsed
    if month is None and not in_main_series(letter, position):
        return None  # two digits are a year only in the main series
    date = year + ((month - 0.5) / 12 if month else 0.5)
    return DatedPistol(label, letter, position, date, (code or "").strip())


def _rising(points: Iterable[DatedPistol]) -> list[tuple[float, float]]:
    """(position, date) by position, averaged where dates would go backward."""
    blocks: dict[float, list[float]] = defaultdict(list)
    for point in points:
        blocks[point.position].append(point.date)
    # Each run: its positions, and all of its dates.
    runs: list[tuple[list[float], list[float]]] = []
    for position in sorted(blocks):
        runs.append(([position], blocks[position]))
        while len(runs) > 1 and fmean(runs[-2][1]) > fmean(runs[-1][1]):
            positions, dates = runs.pop()
            runs[-1] = (runs[-1][0] + positions, runs[-1][1] + dates)
    return [(position, fmean(dates)) for run, dates in runs for position in run]


def _between(line: list[tuple[float, float]], position: float) -> float | None:
    """The date at a position on the line, or None outside it."""
    for (left, start), (right, end) in pairwise(line):
        if left <= position <= right:
            return start + (end - start) * (position - left) / (right - left)
    return None


def _misses(points: list[DatedPistol]) -> list[tuple[float, DatedPistol]]:
    """(years off, pistol) for each one that the others can predict."""
    found = []
    for point in points:
        others = _rising(p for p in points if p.position != point.position)
        guess = _between(others, point.position)
        if guess is not None:
            found.append((guess - point.date, point))
    return found


def _without_outliers(
    points: list[DatedPistol],
) -> tuple[list[DatedPistol], list[DatedPistol]]:
    """(kept, left out), dropping the worst one at a time."""
    kept, dropped = list(points), []
    while len(kept) > MIN_FOR_OUTLIERS:
        misses = _misses(kept)
        if not misses:
            break
        miss, worst = max(misses, key=lambda found: abs(found[0]))
        if abs(miss) <= OUTLIER_YEARS:
            break
        kept.remove(worst)
        dropped.append(worst)
    return kept, dropped


class DatingModel:
    """The two series, fitted to (label, letter, first3, digits, date code).

    Give it 7.65mm pistols only: 9mm ones are numbered separately.
    """

    def __init__(
        self, rows: Iterable[tuple[str, str | None, str, int, str | None]]
    ) -> None:
        main: list[DatedPistol] = []
        lettered: list[DatedPistol] = []
        for label, letter, first3, digits, code in rows:
            position = serial_position(first3, digits)
            point = _dated(label, letter, position, code)
            if point is None:
                continue
            if in_main_series(letter, position):
                main.append(point)
            elif in_lettered_series(letter, position):
                lettered.append(point)
        self.main, self.outliers = _without_outliers(main)
        self.main_line = _rising(self.main)
        self.lettered_line = _rising(lettered)

    def estimate(
        self,
        letter: str | None,
        first3: str,
        digits: int,
        caliber: str = CALIBER_765,
    ) -> Estimate:
        """What a partial serial says about when the pistol was made."""
        if caliber != CALIBER_765:
            return Estimate("9mm pistols are numbered separately, and few are known.")
        position = serial_position(first3, digits)
        if in_main_series(letter, position):
            return self._main_estimate(position)
        if in_lettered_series(letter, position):
            return self._lettered_estimate(position)
        if letter is None:
            return Estimate(
                "Serials this high normally have a letter prefix. It may be on the "
                "slide only, so check there and try again with it."
            )
        if letter == "C":
            return Estimate(
                "C serials this low do not belong to the main 7.65mm series. The "
                "ones identified so far are 9mm pistols, numbered separately."
            )
        return Estimate(
            f"No dated pistols are close enough to place this {letter} serial."
        )

    def _main_estimate(self, position: float) -> Estimate:
        line = self.main_line
        if not line:
            return Estimate("There are no dated pistols in this series yet.")
        (first, first_date), (last, last_date) = line[0], line[-1]
        if position < first:
            year = int(first_date)
            return Estimate(
                "Lower than every dated pistol on record, so it is probably from "
                "this year or earlier.",
                year,
                FIRST_PRODUCTION_YEAR,
                year,
            )
        if position > last + MAIN_REACH:
            return Estimate(
                f"Higher than every dated pistol on record, so later than "
                f"{int(last_date)}, but how much later is not known."
            )
        date = _between(line, position)
        year = int(last_date if date is None else date)
        return Estimate(
            "Placed among the dated pistols of the main series (no prefix, then C).",
            year,
            max(year - YEAR_MARGIN, FIRST_PRODUCTION_YEAR),
            year + YEAR_MARGIN,
        )

    def _lettered_estimate(self, position: float) -> Estimate:
        line = self.lettered_line
        if not line:
            return Estimate("There are no dated pistols in this series yet.")
        nearest, nearest_date = min(line, key=lambda point: abs(point[0] - position))
        if abs(nearest - position) <= LETTERED_REACH:
            year = int(nearest_date)
            return Estimate(
                "Very close to a dated pistol in the series of the other letters.",
                year,
                max(year - YEAR_MARGIN, FIRST_PRODUCTION_YEAR),
                year + YEAR_MARGIN,
            )
        before = [int(date) for start, date in line if start < position]
        after = [int(date) for start, date in line if start > position]
        earliest = before[-1] if before else FIRST_PRODUCTION_YEAR
        latest = after[0] if after else max(LETTERED_LATEST_YEAR, earliest)
        broad = Estimate(
            "A broad, tentative range. These letters were used in order, but very "
            "few of these pistols have a date code that can be read.",
            None,
            earliest,
            latest,
        )
        if earliest == latest:
            return replace(
                broad, year=earliest, note="Between two pistols of that year."
            )
        return broad

    def accuracy(self) -> Accuracy:
        """Hide each dated serial of the main series in turn and predict it."""
        misses = _misses(self.main)
        off = [abs(miss) for miss, _ in misses]
        return Accuracy(
            tested=len(off),
            same_year=sum(int(p.date + miss) == int(p.date) for miss, p in misses),
            within_a_year=sum(miss <= 1 for miss in off),
            typical_months=round(median(off) * 12) if off else 0,
        )

    def year_table(self) -> list[tuple[int, int, int]]:
        """(year, first block, last block) of the main series, in thousands."""
        if not self.main_line:
            return []
        first, last = (int(self.main_line[i][0]) // 1000 for i in (0, -1))
        spans: dict[int, tuple[int, int]] = {}
        for block in range(first, last + 1):
            date = _between(self.main_line, block * 1000 + 500)
            if date is not None:
                start = spans.get(int(date), (block, block))[0]
                spans[int(date)] = (start, block)
        return [(year, *span) for year, span in spans.items()]
