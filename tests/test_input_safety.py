"""Hostile input: SQL injection, markup, control characters, odd paths."""

from __future__ import annotations

import pytest

from m70serialnumbers.forms import clean_text
from m70serialnumbers.models import Pistol


def rows(app):
    """Every stored pistol."""
    with app.extensions["m70_sessionmaker"]() as session:
        return session.query(Pistol).all()


@pytest.mark.parametrize(
    "value",
    [
        "a\x00b",
        "a\u200bb",  # zero-width space
        "a\u202eb",  # right-to-left override
        "a\x1b[31mb",  # terminal escape
    ],
)
def test_clean_text_removes_invisible_characters(value):
    """Control and format characters are removed."""
    assert clean_text(value) in {"ab", "a[31mb"}


def test_clean_text_keeps_ordinary_text():
    """Newlines, tabs, accents and Cyrillic survive; ends are trimmed."""
    assert clean_text("  Crvena Zastava\r\nKragujevac\tЗастава ") == (
        "Crvena Zastava\nKragujevac\tЗастава"
    )
    assert clean_text(None) is None


def test_sql_injection_in_search_is_rejected(client, add_pistol):
    """Injection attempts fail validation and the table is untouched."""
    add_pistol()
    for attack in ("1' OR '1'='1", "240; DROP TABLE pistols;--", "2' --"):
        response = client.get("/search", query_string={"first3": attack})
        assert response.status_code == 200
        assert "exactly three digits" in response.get_data(as_text=True)
    response = client.get(
        "/search", query_string={"letter": "D' OR 1=1--", "first3": "240"}
    )
    assert "single letter" in response.get_data(as_text=True)
    assert "<span>1</span> pistol registered" in client.get("/").get_data(as_text=True)


def test_sql_text_in_notes_is_stored_as_plain_text(app, client):
    """Bound parameters store SQL-looking text verbatim, harmlessly."""
    attack = "x'); DROP TABLE pistols; --"
    data = {
        "serial_first3": "240",
        "serial_digit_count": "6",
        "notes": attack,
    }
    assert client.post("/register", data=data).status_code == 302
    (pistol,) = rows(app)
    assert pistol.notes == attack


def test_markup_is_escaped_everywhere(client, add_pistol):
    """Script tags in stored text are shown as text, never as markup."""
    pistol = add_pistol(notes='<script>alert("x")</script><img src=x onerror=1>')
    body = client.get(f"/pistol/{pistol.id}").get_data(as_text=True)
    assert "<script>alert" not in body
    assert "&lt;script&gt;alert" in body
    assert "<img src=x" not in body
    assert "script-src 'none'" in client.get("/").headers["Content-Security-Policy"]


def test_date_code_character_set(app, client):
    """Date codes are limited to a plain character set."""
    data = {
        "serial_first3": "240",
        "serial_digit_count": "6",
        "date_code": "<b>88</b>",
    }
    response = client.post("/register", data=data)
    assert "Use only letters, digits" in response.get_data(as_text=True)
    assert not rows(app)


def test_hidden_characters_are_stripped_on_registration(app, client):
    """What is stored has no invisible characters."""
    data = {
        "serial_first3": "240",
        "serial_digit_count": "6",
        "date_code": " 8\u200b8 ",
        "notes": "ok\x00\u202e",
    }
    assert client.post("/register", data=data).status_code == 302
    (pistol,) = rows(app)
    assert pistol.date_code == "88"
    assert pistol.notes == "ok"


@pytest.mark.parametrize(
    "path",
    [
        "/photo/1/..%2f..%2fetc%2fpasswd",
        "/photo/1/../../config.yaml",
        "/year/1988abc",
        "/pistol/1%20OR%201=1",
        "/review/..%2f..%2fetc%2fpasswd",
    ],
)
def test_hostile_paths_are_not_found(client, add_pistol, path):
    """Path tricks reach nothing."""
    add_pistol(left_photo="0" * 32 + ".jpg")
    assert client.get(path).status_code == 404


def test_bad_page_number_falls_back(client, add_pistol):
    """A non-numeric page parameter means page one."""
    add_pistol(production_year=1988)
    response = client.get("/year/1988?page=1%27%20OR%201=1")
    assert response.status_code == 200
    assert "Page 1 of 1" in response.get_data(as_text=True)
