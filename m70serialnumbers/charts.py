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

"""Positions of the marks in the information page's charts.

The page draws them as SVG in its template: the site runs no scripts.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import ceil

from .dating import (
    DatingModel,
    in_lettered_series,
    in_main_series,
    serial_position,
)
from .models import CALIBER_765, Pistol

WIDTH = 900
RIGHT = WIDTH - 30
TOP = 20


@dataclass(frozen=True)
class Tick:
    """A labeled place on an axis."""

    at: float
    label: str


@dataclass(frozen=True)
class Mark:
    """One pistol; odd ones are drawn hollow."""

    x: float
    y: float
    label: str
    odd: bool


@dataclass(frozen=True)
class DateChart:  # pylint: disable=too-many-instance-attributes
    """Manufacture date against serial number."""

    width: int
    height: int
    left: int
    right: int
    bottom: int
    x_ticks: list[Tick]
    y_ticks: list[Tick]
    line: str
    marks: list[Mark]


@dataclass(frozen=True)
class PrefixRow:
    """One prefix: its pistols, and the stretch its series covers."""

    label: str
    y: float
    count: int
    start: float | None
    end: float | None
    marks: list[Mark]


@dataclass(frozen=True)
class PrefixChart:  # pylint: disable=too-many-instance-attributes
    """Serial numbers on record, a row for each prefix."""

    width: int
    height: int
    left: int
    top: int
    bottom: int
    x_ticks: list[Tick]
    rows: list[PrefixRow]


def _scale(value: float, low: float, high: float, start: float, end: float) -> float:
    return round(start + (value - low) / (high - low) * (end - start), 1)


def date_chart(model: DatingModel) -> DateChart | None:
    """The dated pistols of the main series and the line fitted to them."""
    if not model.main:
        return None
    left, bottom = 60, 400
    points = model.main + model.outliers
    x_step, y_step = 40_000, 5
    x_max = ceil(max(p.position for p in points) / x_step) * x_step
    y_min = int(min(p.date for p in points)) // y_step * y_step
    y_max = (int(max(p.date for p in points)) // y_step + 1) * y_step

    def x_at(position: float) -> float:
        return _scale(position, 0, x_max, left, RIGHT)

    def y_at(date: float) -> float:
        return _scale(date, y_min, y_max, bottom, TOP)

    return DateChart(
        width=WIDTH,
        height=bottom + 60,
        left=left,
        right=RIGHT,
        bottom=bottom,
        x_ticks=[Tick(x_at(n), f"{n:,}") for n in range(0, x_max + 1, x_step)],
        y_ticks=[Tick(y_at(n), str(n)) for n in range(y_min, y_max + 1, y_step)],
        line=" ".join(f"{x_at(p)},{y_at(d)}" for p, d in model.main_line),
        marks=[
            Mark(
                x_at(p.position),
                y_at(p.date),
                f"{p.label}, date code {p.stamped}",
                p in model.outliers,
            )
            for p in points
        ],
    )


def _prefix_row(
    letter: str | None,
    found: list[tuple[float, Pistol]],
    y: float,
    x_at: Callable[[float], float],
) -> PrefixRow:
    marks = [
        Mark(
            x_at(position),
            y,
            f"{pistol.masked_serial}, {pistol.caliber}",
            pistol.caliber != CALIBER_765
            or not (
                in_main_series(letter, position) or in_lettered_series(letter, position)
            ),
        )
        for position, pistol in found
    ]
    placed = [mark.x for mark in marks if not mark.odd]
    return PrefixRow(
        label=letter or "None",
        y=y,
        count=len(marks),
        start=min(placed, default=None),
        end=max(placed, default=None),
        marks=marks,
    )


def prefix_chart(pistols: Iterable[Pistol]) -> PrefixChart | None:
    """Where each prefix's serials fall: no prefix, C, then the other letters."""
    by_letter: dict[str | None, list[tuple[float, Pistol]]] = {}
    for pistol in pistols:
        position = serial_position(pistol.serial_first3, pistol.serial_digit_count)
        by_letter.setdefault(pistol.serial_letter, []).append((position, pistol))
    if not by_letter:
        return None
    left, x_step, row_height = 130, 50_000, 34
    highest = max(position for found in by_letter.values() for position, _ in found)
    x_max = ceil(highest / x_step) * x_step

    def x_at(position: float) -> float:
        return _scale(position, 0, x_max, left, RIGHT)

    letters = sorted(by_letter, key=lambda name: (name is not None, name != "C", name))
    rows = [
        _prefix_row(letter, by_letter[letter], TOP + (index + 0.5) * row_height, x_at)
        for index, letter in enumerate(letters)
    ]
    bottom = TOP + len(rows) * row_height
    return PrefixChart(
        width=WIDTH,
        height=bottom + 40,
        left=left,
        top=TOP,
        bottom=bottom,
        x_ticks=[Tick(x_at(n), f"{n:,}") for n in range(0, x_max + 1, x_step)],
        rows=rows,
    )
