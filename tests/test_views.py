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

"""Pages, registration and review."""

from __future__ import annotations

import io
import re

import pytest

from m70serialnumbers import __version__, views
from m70serialnumbers.models import Pistol
from tests.conftest import jpeg_bytes, solved_captcha


def registration(app, **overrides):
    """Valid registration form data, including a solved captcha."""
    data = {
        "serial_letter": "d",
        "serial_first3": "240",
        "serial_digit_count": "6",
        "caliber": "7.65mm",
        "date_code": "88",
        "production_year": "1988",
        "notes": "Blued, wood grips",
        "website": "",
        **solved_captcha(app),
    }
    data.update(overrides)
    return data


def all_pistols(app):
    """Every row, approved or not."""
    with app.extensions["m70_sessionmaker"]() as session:
        return session.query(Pistol).all()


@pytest.fixture
def sent(monkeypatch):
    """Capture review emails instead of sending them."""
    calls = []

    def fake_send(_settings, pistol, url):
        calls.append((pistol, url))
        return True

    monkeypatch.setattr(views, "send_review_email", fake_send)
    return calls


def review_token(url: str) -> str:
    """The token at the end of a review link."""
    match = re.search(r"/review/([^/]+)$", url)
    assert match
    return match.group(1)


def test_home_page_explains_and_counts(client, add_pistol):
    """Home page shows the purpose, the approval note, the count and years."""
    add_pistol(production_year=1988)
    add_pistol(production_year=1990)
    add_pistol(approved=False, production_year=1975)
    body = client.get("/").get_data(as_text=True)
    assert "anonymously" in body
    assert "Your IP address is" in body
    assert "never recorded" in body
    assert "reviewed before it appears" in body
    assert "m70-pistol.jpg" in body
    assert "CC BY-SA 4.0" in body
    assert "<span>2</span> pistols on record" in body
    assert "/year/1988" in body
    assert "/year/1990" in body
    assert "/year/1975" not in body


def test_home_page_empty(client):
    """An empty registry says so."""
    body = client.get("/").get_data(as_text=True)
    assert "<span>0</span> pistols on record" in body
    # Every year of the grid is shown, none of them a link yet.
    assert "1970" in body and "2029" in body
    assert "/year/" not in body
    assert "Unknown year <small>(0)</small>" in body


def test_home_page_year_grid(client, add_pistol):
    """Years 1970-2029, ten to a row; only years with examples are links."""
    add_pistol(production_year=1988)
    add_pistol(production_year=None, date_code=None)
    body = client.get("/").get_data(as_text=True)
    grid = body[body.index('class="year-grid"') : body.index("</table>")]
    assert grid.count("<tr>") == 7  # six decades and the unknown row
    assert '<a href="/year/1988">1988</a>' in grid
    assert "<br><small>(1)</small>" in grid
    assert "1989<br><small>(0)</small>" in grid
    assert '<a href="/year/unknown">Unknown year</a> <small>(1)</small>' in grid
    assert 'colspan="10"' in grid


def test_estimated_year_pages(client, add_pistol):
    """Estimates fill in the listings, marked (est.); a range has no year page."""
    add_pistol(serial_letter="C", serial_first3="150", date_code="0685")
    add_pistol(serial_letter="C", serial_first3="170", date_code="0687")
    guessed = add_pistol(serial_letter="C", serial_first3="160")
    add_pistol(serial_letter="A", serial_first3="206", date_code="0674")
    add_pistol(serial_letter="K", serial_first3="318", date_code="4")
    home = client.get("/").get_data(as_text=True)
    assert '<a href="/year/1986">1986</a>' in home
    assert '<a href="/year/unknown">Unknown year</a> <small>(1)</small>' in home
    assert "1 of these pistols is listed under a year" in home

    year_page = client.get("/year/1986").get_data(as_text=True)
    assert "C-160xxx" in year_page
    assert '1986 <small class="est">(est.)</small>' in year_page

    unknown = client.get("/year/unknown").get_data(as_text=True)
    assert "Pistols with an unknown year" in unknown
    assert "K-318xxx" in unknown
    assert '1974–1985 <small class="est">(est.)</small>' in unknown
    assert "C-160xxx" not in unknown

    detail = client.get(f"/pistol/{guessed.id}").get_data(as_text=True)
    assert '1986 <small class="est">(est.)</small>' in detail
    assert "estimated from the serial number" in detail


@pytest.mark.parametrize(
    "query, expected",
    [
        ("letter=c&first3=160", ["C-160xxx", "1986", "between 1985 and 1987"]),
        ("letter=C&first3=549", ["C-549xx", "Read as a 5-digit serial"]),
        ("letter=K&first3=318", ["1974–1985", "tentative"]),
        ("letter=C&first3=118&digit_count=5", ["No estimate", "9mm"]),
        ("first3=26", ["exactly three digits"]),
        ("", ["Estimate the date"]),
    ],
)
def test_date_your_pistol(client, add_pistol, query, expected):
    """A year, a range, or a reason why not."""
    add_pistol(serial_letter="C", serial_first3="150", date_code="0685")
    add_pistol(serial_letter="C", serial_first3="170", date_code="0687")
    add_pistol(serial_letter="A", serial_first3="206", date_code="0674")
    body = client.get(f"/date?{query}").get_data(as_text=True)
    for text in expected:
        assert text in body
    assert ("Read as a" in body) == (
        query.startswith("letter") and "count" not in query
    )


def test_information_page(client, add_pistol):
    """Charts and tables come from the database, and it renders without any."""
    empty = client.get("/information").get_data(as_text=True)
    assert "What the serial numbers tell us" in empty
    assert "civilni" in empty
    assert "crest-stamp.jpg" in empty
    assert "Where the crest is" in empty
    assert "At about 54,000" in empty
    assert "no serial number on the slide" in empty
    with client.get("/static/crest-stamp.jpg") as photo:
        assert photo.status_code == 200
    assert "gridline" not in empty

    for n in range(6):
        add_pistol(serial_letter="C", serial_first3=f"1{n}0", date_code=f"06{80 + n}")
    add_pistol(serial_letter="C", serial_first3="125", date_code="0674")
    add_pistol(serial_letter="C", serial_first3="118", serial_digit_count=5)
    add_pistol(serial_letter="A", serial_first3="206", frame_marking="6935")
    add_pistol(approved=False, serial_letter="Z", serial_first3="300")
    body = client.get("/information").get_data(as_text=True)
    assert "the 9 on record" in body
    assert body.count("<svg") == 4
    assert 'class="odd"' in body
    assert "A hollow dot disagrees" in body
    assert "4 of\n  4 came within a year" in body
    assert "about 200,000" in body
    assert "Z-300xxx" not in body
    assert "style=" not in body


def test_caliber_is_chosen_stored_and_shown(app, client, sent):
    """A dropdown with the two calibers; anything else is refused."""
    form = client.get("/register").get_data(as_text=True)
    assert form.count("<option") == 2
    assert '<option selected value="7.65mm">' in form
    assert "7.65mm (.32 ACP)" in form
    assert "9mm Kratak (.380 ACP)" in form

    refused = client.post("/register", data=registration(app, caliber="9mm Para"))
    assert refused.status_code == 200
    assert not all_pistols(app)

    client.post("/register", data=registration(app, caliber="9mm Kratak"))
    (pistol,) = all_pistols(app)
    assert pistol.caliber == "9mm Kratak"
    page = client.get(f"/review/{review_token(sent[0][1])}").get_data(as_text=True)
    assert "9mm Kratak (.380 ACP)" in page


def test_nine_mm_pistols_stay_out_of_the_dating(client, add_pistol):
    """They are not estimated, and their dates do not feed the estimates."""
    add_pistol(serial_letter="C", serial_first3="150", date_code="0685")
    add_pistol(serial_letter="C", serial_first3="170", date_code="0687")
    nine = {"serial_letter": "C", "caliber": "9mm Kratak"}
    add_pistol(serial_first3="160", date_code="0691", **nine)
    undated = add_pistol(serial_first3="161", **nine)
    body = client.get("/date?letter=C&first3=160").get_data(as_text=True)
    assert "1986" in body
    detail = client.get(f"/pistol/{undated.id}").get_data(as_text=True)
    assert "(est.)" not in detail


def test_navigation_links(client):
    """The new pages are in the top menu."""
    body = client.get("/").get_data(as_text=True)
    assert '<a href="/date">Date your pistol</a>' in body
    assert '<a href="/information">Information</a>' in body


def test_unknown_year_page_is_404_when_empty(client, add_pistol):
    """Like a year with no examples, an empty unknown list is not found."""
    add_pistol(production_year=1988)
    assert client.get("/year/unknown").status_code == 404


def test_security_headers(client):
    """Every response carries the security headers."""
    response = client.get("/")
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "same-origin"


def test_healthz(client):
    """Health check answers when the database does."""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "ok"


def test_register_form_renders(client):
    """The form asks for partial serials only."""
    body = client.get("/register").get_data(as_text=True)
    assert "not</strong> enter your full serial number" in body
    assert 'name="serial_first3"' in body


def test_register_creates_pending_listing_and_emails(app, client, sent):
    """A registration is stored unapproved and the admin is emailed."""
    data = registration(
        app, left_photo=(jpeg_bytes(), "left.jpg"), right_photo=(jpeg_bytes(), "r.png")
    )
    response = client.post("/register", data=data, content_type="multipart/form-data")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/submitted")

    (pistol,) = all_pistols(app)
    assert pistol.approved is False
    assert pistol.serial_letter == "D"
    assert pistol.masked_serial == "D-240xxx"
    assert pistol.production_year == 1988
    photos = app.config["M70_SETTINGS"].upload_path
    assert (photos / pistol.left_photo).is_file()
    assert (photos / pistol.right_photo).is_file()

    _, url = sent[0]
    assert url.startswith("https://example.test/review/")
    assert views.hash_token(review_token(url)) == pistol.review_token_hash

    body = client.get("/").get_data(as_text=True)
    assert "<span>0</span> pistols on record" in body


@pytest.mark.parametrize(
    "entered, stored",
    [
        (("1286", ""), ("1286", 1986)),  # year left blank: read from the code
        (("86", ""), ("86", 1986)),
        (("1286", "1985"), ("1286", 1985)),  # an entered year wins
        (("8385", ""), ("8385", None)),  # unreadable code: no year
        (("None", ""), (None, None)),
        (("n/a", ""), (None, None)),
    ],
)
def test_year_from_date_code(app, client, entered, stored):
    """The year is filled in from the date code; "None" means no date code."""
    data = registration(app, date_code=entered[0], production_year=entered[1])
    assert client.post("/register", data=data).status_code == 302
    (pistol,) = all_pistols(app)
    assert (pistol.date_code, pistol.production_year) == stored


def test_stylesheet_link_changes_with_the_version(client):
    """A new release gets a new stylesheet URL, so browsers do not keep the old one."""
    body = client.get("/").get_data(as_text=True)
    assert f"style.css?v={__version__}" in body


def test_register_without_optional_fields(app, client, sent):
    """Only the serial pieces are required."""
    data = registration(
        app, serial_letter="", date_code="", production_year="", notes="", website=""
    )
    assert client.post("/register", data=data).status_code == 302
    (pistol,) = all_pistols(app)
    assert pistol.serial_letter is None
    assert pistol.production_year is None
    assert pistol.left_photo is None
    assert len(sent) == 1


@pytest.mark.parametrize(
    "case",
    [
        ("serial_first3", "24", "exactly three digits"),
        ("serial_first3", "abc", "exactly three digits"),
        ("serial_letter", "DD", "single letter"),
        ("serial_digit_count", "2", "between 3 and 10"),
        ("production_year", "1901", "Enter a year between"),
    ],
)
def test_register_validation(app, client, sent, case):
    """Bad input is shown back with a message and nothing is stored."""
    field, value, message = case
    response = client.post("/register", data=registration(app, **{field: value}))
    assert response.status_code == 200
    assert message in response.get_data(as_text=True)
    assert not all_pistols(app)
    assert not sent


def test_register_rejects_a_file_that_is_not_an_image(app, client, sent):
    """A fake photo is refused and nothing is kept."""
    data = registration(
        app,
        right_photo=(jpeg_bytes(), "ok.jpg"),
        left_photo=(io.BytesIO(b"not an image"), "fake.jpg"),
    )
    response = client.post("/register", data=data, content_type="multipart/form-data")
    assert response.status_code == 200
    assert "could not be read as a photo" in response.get_data(as_text=True)
    assert not all_pistols(app)
    assert not list(app.config["M70_SETTINGS"].upload_path.iterdir())
    assert not sent


def test_honeypot_discards_bots(app, client, sent):
    """Filling in the hidden field gets a thank-you and stores nothing."""
    response = client.post("/register", data=registration(app, website="spam"))
    assert response.status_code == 302
    assert not all_pistols(app)
    assert not sent


def test_submitted_page(client):
    """The thank-you page repeats that listings are reviewed."""
    body = client.get("/submitted").get_data(as_text=True)
    assert "once it" in body
    assert "approved" in body


def test_review_approve_then_delete(app, client, sent):
    """The emailed link approves the listing and can later remove it."""
    client.post(
        "/register",
        data=registration(app, left_photo=(jpeg_bytes(), "l.jpg")),
        content_type="multipart/form-data",
    )
    token = review_token(sent[0][1])
    (pistol,) = all_pistols(app)

    page = client.get(f"/review/{token}").get_data(as_text=True)
    assert "waiting for review" in page
    assert f"/review/{token}/photo/left" in page
    with client.get(f"/review/{token}/photo/left") as response:
        assert response.status_code == 200
    assert client.get(f"/photo/{pistol.id}/left").status_code == 404

    response = client.post(f"/review/{token}", data={"approve": "Approve"})
    assert response.status_code == 302
    assert "Approved" in client.get(f"/review/{token}").get_data(as_text=True)
    assert client.get(f"/pistol/{pistol.id}").status_code == 200
    with client.get(f"/photo/{pistol.id}/left") as photo:
        assert photo.status_code == 200
        assert photo.mimetype == "image/jpeg"

    photo_file = app.config["M70_SETTINGS"].upload_path / pistol.left_photo
    response = client.post(f"/review/{token}", data={"delete": "Delete"})
    assert "have been removed" in response.get_data(as_text=True)
    assert not all_pistols(app)
    assert not photo_file.exists()
    assert client.get(f"/review/{token}").status_code == 404


def test_review_post_without_action_redisplays(client, add_pistol):
    """A post naming no action changes nothing."""
    pistol = add_pistol(approved=False, review_token_hash=views.hash_token("abc"))
    response = client.post("/review/abc", data={})
    assert response.status_code == 200
    assert client.get(f"/pistol/{pistol.id}").status_code == 404


@pytest.mark.parametrize("token", ["unknown", "x" * 200])
def test_review_unknown_token(client, token):
    """An unknown or oversized token is a 404."""
    assert client.get(f"/review/{token}").status_code == 404


def test_pistol_detail_and_photos(client, add_pistol):
    """Approved pistols are public; missing photos and bad sides are 404."""
    pistol = add_pistol(notes="Import marked", production_year=1984)
    body = client.get(f"/pistol/{pistol.id}").get_data(as_text=True)
    assert "D-240xxx" in body
    assert "Import marked" in body
    assert client.get(f"/photo/{pistol.id}/left").status_code == 404
    assert client.get(f"/photo/{pistol.id}/top").status_code == 404
    assert client.get("/pistol/999").status_code == 404
    assert client.get("/photo/999/left").status_code == 404


def test_unapproved_pistol_is_hidden(client, add_pistol):
    """Nothing about a pending listing is public."""
    pistol = add_pistol(approved=False)
    assert client.get(f"/pistol/{pistol.id}").status_code == 404


def test_year_listing_is_paged(client, add_pistol):
    """Year pages list approved pistols, two per page in the tests."""
    for first3 in ("100", "200", "300"):
        add_pistol(serial_first3=first3, production_year=1985)
    add_pistol(serial_first3="400", production_year=1985, approved=False)

    first = client.get("/year/1985").get_data(as_text=True)
    assert "3 examples on record" in first
    assert "D-100xxx" in first
    assert "D-200xxx" in first
    assert "D-300xxx" not in first
    assert "Page 1 of 2" in first
    assert "page=2" in first

    second = client.get("/year/1985?page=2").get_data(as_text=True)
    assert "D-300xxx" in second
    assert "D-400xxx" not in second
    assert "page=1" in second

    assert client.get("/year/1999").status_code == 404


def test_search(client, add_pistol):
    """The term is a red row in listing order; an empty registry says so."""
    empty = client.get("/search?letter=D&first3=240").get_data(as_text=True)
    assert "No approved registrations yet" in empty
    assert 'class="search-term"' in empty
    assert "D-240xxx" in empty

    add_pistol(serial_letter="G", serial_first3="100")
    add_pistol(serial_letter="C", serial_first3="900")
    body = client.get("/search?letter=d&first3=245").get_data(as_text=True)
    assert "2 examples on record" in body
    assert "Page 1 of 2" in body
    assert body.index("C-900xxx") < body.index("D-245xxx")
    assert "G-100xxx" not in body
    assert body.index('class="search-term"') < body.index("D-245xxx")


def test_search_opens_on_the_terms_page(client, add_pistol):
    """It opens where the term falls, and the pager keeps the query."""
    for first3 in ("001", "002", "003"):
        add_pistol(serial_first3=first3)
    body = client.get("/search?letter=D&first3=003&digit_count=6").get_data(
        as_text=True
    )
    assert "Page 2 of 2" in body
    assert "D-002xxx" not in body
    assert "D-003xxx" in body
    assert body.index('class="search-term"') < body.index("D-003xxx</td>")
    assert "first3=003" in body
    assert "letter=D" in body
    assert "page=1" in body
    assert "digit_count=6" in body

    first = client.get("/search?letter=D&first3=003&digit_count=6&page=1")
    text = first.get_data(as_text=True)
    assert "D-001xxx" in text
    assert "D-002xxx" in text
    assert 'class="search-term"' not in text
    assert "Page 2 of 2" in client.get("/search?letter=D&first3=003&page=99").get_data(
        as_text=True
    )


def test_search_form_errors_and_blank(client):
    """No query shows the form; a bad one shows why."""
    assert "Find closest" in client.get("/search").get_data(as_text=True)
    body = client.get("/search?first3=24x").get_data(as_text=True)
    assert "exactly three digits" in body


def test_search_labels_name_their_inputs(client):
    """Each search label points at its input, for screen readers."""
    body = client.get("/").get_data(as_text=True)
    for name in ("letter", "first3", "digit_count"):
        assert f'<label for="{name}">' in body
        assert f'id="{name}"' in body


def test_not_found_page(client):
    """Errors use the site template."""
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert "404 Not Found" in response.get_data(as_text=True)


def test_every_page_footer_has_version_copyright_and_license(client, add_pistol):
    """The footer shows the version, the copyright and the license."""
    pistol = add_pistol(production_year=1988)
    for path in (
        "/",
        "/register",
        "/search",
        "/date",
        "/information",
        "/year/1988",
        f"/pistol/{pistol.id}",
    ):
        body = client.get(path).get_data(as_text=True)
        assert f"version {__version__}" in body, path
        assert "Copyright © 2026 Bryan C. Everly" in body, path
        assert "BSD 3-Clause License" in body, path
    missing = client.get("/no-such-page").get_data(as_text=True)
    assert "Copyright © 2026 Bryan C. Everly" in missing


def test_templates_do_not_leak_the_license_comment(client):
    """The header in each template is a template comment, not page text."""
    body = client.get("/").get_data(as_text=True)
    assert body.lstrip().startswith("<!DOCTYPE html>")
    assert "Redistribution and use in source" not in body


MARKINGS = {
    "frame_marking": "D-240xxx",
    "slide_marking": "240xxx",
    "barrel_marking": "4417",
    "fire_control_marking": "#17",
}


def _photo_registration(app, name="left.jpg", **overrides):
    """A registration with a photo; the stream is new for every request."""
    return registration(app, left_photo=(jpeg_bytes(), name), **overrides)


def test_double_click_saves_one_registration(app, client, sent):
    """The same form sent twice is saved and emailed once, and says so twice."""
    data = _photo_registration(app)
    for _ in range(2):
        data["left_photo"] = (jpeg_bytes(), "left.jpg")
        response = client.post("/register", data=data)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/submitted")
    assert len(all_pistols(app)) == 1
    assert len(sent) == 1
    assert len(list(app.config["M70_SETTINGS"].upload_path.iterdir())) == 1


def test_simultaneous_double_click_saves_one_registration(
    app, client, sent, monkeypatch
):
    """Both requests can pass the captcha check; only one may save."""
    data = _photo_registration(app)
    real_save = views.save_photo
    inner = []

    def save_while_the_other_request_finishes(stream, path):
        if not inner:
            inner.append(None)
            again = {**data, "left_photo": (jpeg_bytes(), "left.jpg")}
            inner[0] = app.test_client().post("/register", data=again)
        return real_save(stream, path)

    monkeypatch.setattr(views, "save_photo", save_while_the_other_request_finishes)
    outer = client.post("/register", data=data)
    assert inner[0].status_code == outer.status_code == 302
    assert len(all_pistols(app)) == 1
    assert len(sent) == 1
    assert len(list(app.config["M70_SETTINGS"].upload_path.iterdir())) == 1


def test_used_form_with_other_entries_is_not_taken_for_a_repeat(app, client, sent):
    """Going back and entering another pistol must not be silently dropped."""
    data = registration(app)
    assert client.post("/register", data=data).status_code == 302
    response = client.post("/register", data={**data, "serial_first3": "250"})
    assert "did not match the picture" in response.get_data(as_text=True)
    assert len(all_pistols(app)) == 1
    assert len(sent) == 1


def test_refused_photo_uses_up_the_captcha(app, client):
    """The next attempt needs the new picture that is shown."""
    data = registration(app, left_photo=(io.BytesIO(b"no image"), "fake.jpg"))
    assert "could not be read" in client.post("/register", data=data).get_data(
        as_text=True
    )
    data.pop("left_photo")
    replay = client.post("/register", data=data).get_data(as_text=True)
    assert "did not match the picture" in replay
    assert not all_pistols(app)


def test_registration_stores_and_shows_part_markings(app, client, sent):
    """The four electropencil markings are saved, emailed and displayed."""
    response = client.post("/register", data=registration(app, **MARKINGS))
    assert response.status_code == 302
    (pistol,) = all_pistols(app)
    assert pistol.frame_marking == "D-240xxx"
    assert pistol.slide_marking == "240xxx"
    assert pistol.barrel_marking == "4417"
    assert pistol.fire_control_marking == "#17"
    _, url = sent[0]
    page = client.get(f"/review/{review_token(url)}").get_data(as_text=True)
    assert "Electro-pencil Markings - Slide (underside, barrel channel)" in page
    assert "240xxx" in page


def test_markings_are_optional(app, client, sent):
    """Leaving the markings blank stores nothing for them."""
    client.post("/register", data=registration(app))
    (pistol,) = all_pistols(app)
    assert all(what is None for _, what in pistol.markings)
    assert len(sent) == 1


def test_markings_are_kept_as_written(app, client, sent):
    """Assembly numbers are unrelated to the serial and are kept as written,
    even when their digits happen to start like the serial's."""
    markings = {name: "2409487" for name in MARKINGS}
    response = client.post("/register", data=registration(app, **markings))
    assert response.status_code == 302
    (pistol,) = all_pistols(app)
    assert [what for _, what in pistol.markings] == ["2409487"] * 4
    assert len(sent) == 1


def test_marking_character_set(app, client):
    """Markings take only a small, plain character set."""
    response = client.post(
        "/register", data=registration(app, frame_marking="<b>12</b>")
    )
    assert response.status_code == 200
    assert "Use only letters, digits" in response.get_data(as_text=True)
    assert not all_pistols(app)


def test_trigger_pull_is_stored_and_shown(app, client, sent):
    """The trigger pull is saved in pounds and shown with kilograms."""
    response = client.post("/register", data=registration(app, trigger_pull="5.5"))
    assert response.status_code == 302
    (pistol,) = all_pistols(app)
    assert pistol.trigger_pull_lb == 5.5
    assert pistol.trigger_pull == "5.5 lb (2.49 kg)"
    _, url = sent[0]
    page = client.get(f"/review/{review_token(url)}").get_data(as_text=True)
    assert "5.5 lb (2.49 kg)" in page


def test_trigger_pull_is_optional(app, client, sent):
    """Left blank, nothing is stored."""
    client.post("/register", data=registration(app, trigger_pull=""))
    (pistol,) = all_pistols(app)
    assert pistol.trigger_pull_lb is None
    assert pistol.trigger_pull is None
    assert len(sent) == 1


@pytest.mark.parametrize(
    "value, message",
    [
        ("nan", "Enter the weight in pounds"),
        ("inf", "Enter the weight in pounds"),
        ("-3", "Enter the weight in pounds"),
        ("5.555", "Enter the weight in pounds"),
        ("5 lb", "Enter the weight in pounds"),
        ("0.5", "between 1 and 25"),
        ("40", "between 1 and 25"),
    ],
)
def test_trigger_pull_must_be_a_believable_number(app, client, value, message):
    """Only plain numbers in a sensible range are accepted."""
    response = client.post("/register", data=registration(app, trigger_pull=value))
    assert response.status_code == 200
    assert message in response.get_data(as_text=True)
    assert not all_pistols(app)


def test_grid_shows_manufacture_date(client, add_pistol):
    """The grid decodes the date code, and shows a dash when it cannot."""
    add_pistol(date_code="1287", production_year=1987)
    add_pistol(date_code=None, production_year=1987)
    add_pistol(date_code="76", production_year=1976)
    body = client.get("/year/1987").get_data(as_text=True)
    assert "<th>Manufacture date</th><th>Date code</th>" in body
    assert "<td>Dec 1987</td>" in body
    assert body.count("<td>—</td>") == 2  # no manufacture date, no date code
    assert "<td>1976</td>" in client.get("/year/1976").get_data(as_text=True)


def test_register_page_has_photo_privacy_advice(client):
    """The form advises against photographing the serial, and explains why."""
    body = client.get("/register").get_data(as_text=True)
    assert "Photos and your serial number." in body
    assert "do <strong>not</strong> upload a photo" in body
    assert "IP\n      address or anything else that identifies you" in body
    assert body.index("photo-privacy") < body.index('name="left_photo"')


def test_expired_form_says_so(app, client):
    """A missing or stale CSRF token explains itself instead of failing silently."""
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/register", data={"serial_first3": "240"})
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "open too long and has expired" in body
    assert 'value="240"' in body  # the entries are kept


def test_https_registration_without_referer_says_so(app, client):
    """Over HTTPS a POST with no Referer is refused; the page must say why."""
    app.config["WTF_CSRF_ENABLED"] = True
    form = client.get("/register", base_url="https://localhost")
    token = re.search(
        r'name="csrf_token" type="hidden" value="([^"]+)"', form.get_data(as_text=True)
    ).group(1)
    response = client.post(
        "/register",
        base_url="https://localhost",
        data={"csrf_token": token, "serial_first3": "240"},
    )
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "could not be accepted" in body
    assert 'value="240"' in body


def test_https_registration_with_same_origin_referer_passes_csrf(app, client):
    """What the browser sends under same-origin gets past the CSRF check."""
    app.config["WTF_CSRF_ENABLED"] = True
    form = client.get("/register", base_url="https://localhost")
    token = re.search(
        r'name="csrf_token" type="hidden" value="([^"]+)"', form.get_data(as_text=True)
    ).group(1)
    response = client.post(
        "/register",
        base_url="https://localhost",
        headers={"Referer": "https://localhost/register"},
        data={"csrf_token": token, "serial_first3": "240"},
    )
    body = response.get_data(as_text=True)
    assert "could not be accepted" not in body
    assert "open too long" not in body


def test_csrf_protects_every_post(app, client):
    """Protection is app-wide, so a POST without a token is refused anywhere."""
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/review/not-a-token", data={"action": "approve"})
    assert response.status_code == 400
    assert "CSRF" in response.get_data(as_text=True)
    assert "csrf" in app.extensions


def test_favicon(client):
    """Pages link the icons, and /favicon.ico answers for browsers that ask."""
    body = client.get("/").get_data(as_text=True)
    assert "/static/favicon.svg" in body
    assert "/static/favicon.ico" in body
    assert "/static/apple-touch-icon.png" in body
    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.mimetype == "image/vnd.microsoft.icon"
    assert response.data[:4] == b"\x00\x00\x01\x00"
    response.close()
    svg = client.get("/static/favicon.svg")
    assert svg.status_code == 200
    svg.close()


def test_where_to_look_page(client):
    """The guide labels where each number is, and every page links to it."""
    response = client.get("/where-to-look")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "underside, in the barrel channel" in body
    assert "just ahead of the hood" in body
    assert "below the pins" in body
    assert "inside the magazine well" in body
    assert "right side of the frame" in body
    assert "/static/m70-pistol.jpg" in body
    assert "CC BY-SA 4.0" in body
    home = client.get("/").get_data(as_text=True)
    assert 'href="/where-to-look"' in home
    assert "/static/m70-parts-diagram.jpg" in home
    picture = client.get("/static/m70-parts-diagram.jpg")
    assert picture.status_code == 200
    picture.close()


def test_register_form_shows_where_to_look(client):
    """The markings section carries the parts drawing and a hint for each part."""
    body = client.get("/register").get_data(as_text=True)
    assert body.index('class="diagram parts-diagram"') < body.index(
        'name="frame_marking"'
    )
    assert "Top of the barrel, just ahead of the hood (toward the muzzle)." in body
    assert "Side of the hammer group housing, below the pins." in body


def test_diagrams_use_no_inline_styles(client):
    """The CSP forbids inline styles, so the drawings must style by class."""
    for page in ("/where-to-look", "/register"):
        body = client.get(page).get_data(as_text=True)
        assert "style=" not in body
        assert "<style" not in body
