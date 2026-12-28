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

"""The dating model: which series a serial is in, and what it says."""

import pytest

from m70serialnumbers.dating import DatingModel, likely_digit_count, serial_position


def model(*pistols):
    """A model fitted to (letter, first3, digits, code) rows."""
    return DatingModel((f"{p[0]}-{p[1]}", *p) for p in pistols)


MAIN = [
    (None, "200", 5, "0172"),
    (None, "500", 5, "1174"),
    ("C", "100", 6, "0680"),
    ("C", "150", 6, "0685"),
    ("C", "200", 6, "0690"),
    ("C", "260", 6, "94"),
]


def test_serial_position():
    """The middle of the block, whatever the number of digits."""
    assert serial_position("173", 6) == 173_500
    assert serial_position("617", 5) == 61_750
    assert serial_position("123", 3) == 123


def test_likely_digit_count():
    """Six, unless that would be higher than any known serial."""
    assert likely_digit_count("264") == 6
    assert likely_digit_count("549") == 5


@pytest.mark.parametrize(
    "letter, first3, digits, expected",
    [
        ("C", "125", 6, (1982, 1981, 1983)),
        (None, "100", 5, (1972, 1970, 1972)),  # before the first dated one
        ("C", "262", 6, (1994, 1993, 1995)),  # just past the last dated one
        ("C", "290", 6, (None, None, None)),  # too far past it
        (None, "262", 6, (None, None, None)),  # the prefix is missing
        ("C", "118", 5, (None, None, None)),  # not the main series
        ("G", "638", 5, (None, None, None)),  # not a known series
        ("A", "210", 6, (None, None, None)),  # no dated lettered pistols
    ],
)
def test_main_series(letter, first3, digits, expected):
    """Between dated neighbors there is a year; elsewhere, a reason."""
    estimate = model(*MAIN).estimate(letter, first3, digits)
    assert (estimate.year, estimate.earliest, estimate.latest) == expected
    assert estimate.note


def test_empty_model():
    """No data, no estimate, and nothing to report."""
    empty = model()
    assert empty.estimate("C", "150", 6).earliest is None
    assert empty.accuracy().tested == 0
    assert empty.year_table() == []


@pytest.mark.parametrize(
    "first3, text",
    [
        ("205", "1974"),
        ("201", "1970–1974"),
        ("225", "1974–1980"),
        ("255", "1980"),
        ("320", "1980–1985"),
    ],
)
def test_lettered_series(first3, text):
    """Near a dated pistol a year, elsewhere the range its neighbors allow."""
    fitted = model(
        ("A", "206", 6, "0674"),
        ("D", "240", 6, "0380"),
        ("G", "270", 6, "0980"),
        ("E", "257", 6, "17"),
        ("G", "262", 6, "94"),  # two digits are not a year here
    )
    assert len(fitted.lettered_line) == 3
    assert fitted.estimate("D", first3, 6).text == text


def test_one_odd_pistol_does_not_move_the_line():
    """A date far from its neighbors is left out, and reported."""
    fitted = model(*MAIN, ("C", "125", 6, "0675"))
    assert [p.stamped for p in fitted.outliers] == ["0675"]
    assert fitted.estimate("C", "125", 6).year == 1982


def test_dates_that_go_backward_are_averaged():
    """The line never falls, and pistols in one block count together."""
    fitted = model(
        ("C", "100", 6, "0682"),
        ("C", "110", 6, "0684"),
        ("C", "120", 6, "0683"),
        ("C", "120", 6, "0683"),
        ("C", "130", 6, "0686"),
    )
    dates = [date for _, date in fitted.main_line]
    assert dates == sorted(dates)
    assert dates[1] == dates[2] == pytest.approx(1983 + 5.5 / 12 + 1 / 3)


def test_accuracy_and_year_table():
    """Ends cannot be tested; the table covers the dated stretch in order."""
    fitted = model(*MAIN)
    accuracy = fitted.accuracy()
    assert accuracy.tested == 4
    assert accuracy.same_year <= accuracy.within_a_year <= 4
    table = fitted.year_table()
    assert table[0] == (1972, 20, 29)
    assert [year for year, _, _ in table] == sorted(year for year, _, _ in table)
