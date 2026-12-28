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


def ids(page):
    """Pistol ids on a page, with None where the search term sits."""
    return [p.id if p else None for p in page.items]


def test_search_places_term_in_listing_order(app, add_pistol):
    """Digits, then no letter, then letters A-Z, then digits; term before equals."""
    six_g = add_pistol(serial_letter="G", serial_first3="000")
    six_c = add_pistol(serial_letter="C", serial_first3="900")
    six_plain = add_pistol(serial_letter=None, serial_first3="999")
    five_g = add_pistol(serial_letter="G", serial_first3="999", serial_digit_count=5)
    same = add_pistol(serial_letter="D", serial_first3="240")
    add_pistol(serial_first3="240", approved=False)
    term = queries.SearchTerm("D", "240", 6)
    with session_for(app) as session:
        page = queries.search_page(session, term, None, 10)
    assert ids(page) == [five_g.id, six_plain.id, six_c.id, None, same.id, six_g.id]
    assert page.total == 6


def test_search_term_without_letter_leads_lettered(app, add_pistol):
    """A plain serial sorts ahead of every lettered one with the same digits."""
    lettered = add_pistol(serial_letter="A", serial_first3="000")
    plain = add_pistol(serial_letter=None, serial_first3="100")
    term = queries.SearchTerm(None, "500", 6)
    with session_for(app) as session:
        page = queries.search_page(session, term, None, 10)
    assert ids(page) == [plain.id, None, lettered.id]
    assert term.masked_serial == "500xxx"


def test_search_pages_around_the_term(app, add_pistol):
    """Pages count the term as a row; the default page is the term's."""
    made = [add_pistol(serial_first3=f"{n:03d}") for n in (1, 2, 4, 5)]
    term = queries.SearchTerm("D", "003", 6)
    with session_for(app) as session:
        default = queries.search_page(session, term, None, 2)
        first = queries.search_page(session, term, 1, 2)
        last = queries.search_page(session, term, 3, 2)
        clamped = queries.search_page(session, term, -1, 2)
    assert default.number == 2
    assert default.pages == 3
    assert ids(default) == [None, made[2].id]
    assert ids(first) == [made[0].id, made[1].id]
    assert ids(last) == [made[3].id]
    assert clamped.number == 1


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


def test_estimated_years(app, add_pistol):
    """A missing year comes from the code, else from the model; never stored."""
    add_pistol(serial_letter="C", serial_first3="150", date_code="0685")
    add_pistol(serial_letter="C", serial_first3="170", date_code="0687")
    between = add_pistol(serial_letter="C", serial_first3="160")
    lone_digit = add_pistol(serial_letter="C", serial_first3="161", date_code="3")
    entered = add_pistol(serial_letter="C", serial_first3="162", production_year=1990)
    add_pistol(serial_letter="A", serial_first3="206", date_code="0674")
    broad = add_pistol(serial_letter="G", serial_first3="262", date_code="03")
    low_c = add_pistol(serial_letter="C", serial_first3="118", serial_digit_count=5)
    pending = add_pistol(
        serial_letter="C", serial_first3="155", date_code=None, approved=False
    )
    with session_for(app) as session:
        estimates = queries.estimated_years(session)
        with_pending = queries.estimated_years(session, include=[pending.id])
        years = {y.year: y.count for y in queries.years_with_examples(session)}
        page_1986 = queries.pistols_for_year(session, 1986, 1, 25)
        page_unknown = queries.pistols_for_year(session, None, 1, 25)
        assert queries.estimated_count(session) == 2
        assert queries.unknown_year_count(session) == 2
        assert session.get(type(between), between.id).production_year is None
    assert set(estimates) == {between.id, lone_digit.id, broad.id}
    assert estimates[between.id].year == estimates[lone_digit.id].year == 1986
    assert estimates[broad.id].year is None
    assert estimates[broad.id].text == "1974–1985"
    assert entered.id not in estimates
    assert with_pending[pending.id].year == 1985
    assert years == {1974: 1, 1985: 1, 1986: 2, 1987: 1, 1990: 1}
    assert ids(page_1986) == [between.id, lone_digit.id]
    assert ids(page_unknown) == [low_c.id, broad.id]


def test_pencil_rows(app, add_pistol):
    """The most common number, for lettered pistols with a usable one."""
    add_pistol(
        serial_letter="A",
        serial_first3="206",
        frame_marking="6935",
        slide_marking="A6935",
        barrel_marking="6335",
    )
    add_pistol(serial_letter="A", serial_first3="207", frame_marking="7K")
    add_pistol(serial_letter="C", serial_first3="207", frame_marking="7427")
    with session_for(app) as session:
        rows = queries.pencil_rows(session)
    assert [(r.number, r.difference) for r in rows] == [(6935, 200_000)]


def test_year_grid(app, add_pistol):
    """Six decades of ten years, zeros included."""
    add_pistol(production_year=1986)
    with session_for(app) as session:
        grid = queries.year_grid(session)
    assert [row[0].year for row in grid] == [1970, 1980, 1990, 2000, 2010, 2020]
    assert all(len(row) == 10 for row in grid)
    assert grid[1][6].count == 1
    assert grid[5][9].year == 2029 and grid[5][9].count == 0


def test_page_arithmetic():
    """Page counts round up and never drop below one."""
    assert Page([], 1, 0, 25).pages == 1
    page = Page([], 2, 51, 25)
    assert page.pages == 3
    assert page.has_previous
    assert page.has_next
    assert not Page([], 3, 51, 25).has_next


def test_page_number_below_one_is_page_one(app, add_pistol):
    """Page zero or negative means the first page."""
    add_pistol(production_year=1981)
    with session_for(app) as session:
        page = queries.pistols_for_year(session, 1981, 0, 10)
    assert page.number == 1
    assert len(page.items) == 1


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
