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

"""Ranking and counting queries."""

from m70serialnumbers import queries
from m70serialnumbers.queries import Page


def session_for(app):
    """A plain session on the test database."""
    return app.extensions["m70_sessionmaker"]()


def test_closest_prefers_same_letter_then_digits_then_distance(app, add_pistol):
    """Ranking order is letter, then digit count, then numeric distance."""
    near_other_letter = add_pistol(serial_letter="E", serial_first3="241")
    far_same_letter = add_pistol(serial_first3="500")
    near_same_letter = add_pistol(serial_first3="238")
    wrong_digits = add_pistol(serial_first3="240", serial_digit_count=7)
    add_pistol(serial_first3="240", approved=False)

    with session_for(app) as session:
        found = queries.closest_pistols(session, "D", "240", 6)
    assert [p.id for p in found] == [
        near_same_letter.id,
        far_same_letter.id,
        wrong_digits.id,
        near_other_letter.id,
    ]


def test_closest_without_letter_prefers_no_letter(app, add_pistol):
    """With no letter given, serials without a letter rank first."""
    lettered = add_pistol(serial_first3="240")
    plain = add_pistol(serial_letter=None, serial_first3="300")
    with session_for(app) as session:
        found = queries.closest_pistols(session, None, "240")
    assert [p.id for p in found] == [plain.id, lettered.id]


def test_closest_respects_limit(app, add_pistol):
    """At most limit results."""
    for _ in range(4):
        add_pistol()
    with session_for(app) as session:
        assert len(queries.closest_pistols(session, "D", "240", limit=3)) == 3


def test_counts_and_years(app, add_pistol):
    """Only approved pistols with a year are counted per year."""
    add_pistol(production_year=1980)
    add_pistol(production_year=1980)
    add_pistol(production_year=1979)
    add_pistol(production_year=None)
    add_pistol(production_year=1970, approved=False)
    with session_for(app) as session:
        assert queries.approved_count(session) == 4
        years = queries.years_with_examples(session)
    assert [(y.year, y.count) for y in years] == [(1979, 1), (1980, 2)]


def test_page_arithmetic():
    """Page counts round up and never drop below one."""
    assert Page([], 1, 0, 25).pages == 1
    page = Page([], 2, 51, 25)
    assert page.pages == 3
    assert page.has_previous and page.has_next
    assert not Page([], 3, 51, 25).has_next


def test_page_number_below_one_is_page_one(app, add_pistol):
    """Page zero or negative means the first page."""
    add_pistol(production_year=1981)
    with session_for(app) as session:
        page = queries.pistols_for_year(session, 1981, 0, 10)
    assert page.number == 1 and len(page.items) == 1


def test_year_grid_order(app, add_pistol):
    """Digit count first, then no-letter serials, then letter and digits."""
    for letter, first3, digits in [
        ("C", "190", 6),
        (None, "123", 6),
        ("A", "500", 5),
        ("C", "105", 6),
        (None, "999", 5),
        ("B", "001", 6),
        (None, "050", 6),
    ]:
        add_pistol(
            serial_letter=letter,
            serial_first3=first3,
            serial_digit_count=digits,
            production_year=1984,
        )
    with session_for(app) as session:
        page = queries.pistols_for_year(session, 1984, 1, 25)
    assert [p.masked_serial for p in page.items] == [
        "999xx",
        "A-500xx",
        "050xxx",
        "123xxx",
        "B-001xxx",
        "C-105xxx",
        "C-190xxx",
    ]
