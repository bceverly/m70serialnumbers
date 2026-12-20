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

"""Model helpers, and that the migrations build exactly the models' schema."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from m70serialnumbers.models import (
    Base,
    Pistol,
    date_code_year,
    decode_date_code,
    nearest_year,
    single_digit_code,
)
from tests.conftest import alembic_config


def test_masked_serial():
    """Unknown digits are shown as x; a letter gets a dash."""
    assert (
        Pistol(
            serial_letter="D", serial_first3="240", serial_digit_count=6
        ).masked_serial
        == "D-240xxx"
    )
    assert (
        Pistol(
            serial_letter=None, serial_first3="012", serial_digit_count=3
        ).masked_serial
        == "012"
    )


def test_photo_name():
    """Only left and right exist."""
    pistol = Pistol(left_photo="l.jpg", right_photo=None)
    assert pistol.photo_name("left") == "l.jpg"
    assert pistol.photo_name("right") is None
    assert pistol.photo_name("top") is None


def test_migrations_match_models(tmp_path):
    """No difference between the migrated database and the models."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    command.upgrade(alembic_config(url), "head")
    engine = create_engine(url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert not diff


def test_downgrade_and_upgrade_again(tmp_path):
    """The chain can be walked down to nothing and back up."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = alembic_config(url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    engine = create_engine(url)
    assert "pistols" not in inspect(engine).get_table_names()
    command.upgrade(config, "head")
    assert "pistols" in inspect(engine).get_table_names()
    engine.dispose()


def test_migrations_read_the_settings_file(tmp_path, monkeypatch):
    """Without an explicit URL, env.py uses the database in config.yaml."""
    from tests.conftest import write_config  # pylint: disable=import-outside-toplevel

    monkeypatch.setenv("M70_CONFIG", str(write_config(tmp_path)))
    config = alembic_config("")
    config.attributes.pop("database_url")
    command.upgrade(config, "head")
    assert (tmp_path / "m70.db").is_file()


@pytest.mark.parametrize(
    "code, expected",
    [
        ("76", "1976"),
        (" 88 ", "1988"),
        ("1287", "Dec 1987"),
        ("0176", "Jan 1976"),
        ("1376", None),
        ("0076", None),
        ("123", None),
        ("12/87", "Dec 1987"),
        ("12-87", "Dec 1987"),
        ("3", None),  # 1973 or 2003: not guessed
        ("05", "2005"),
        ("69", None),
        ("1986", "1986"),
        ("1969", None),
        ("8385", None),
        ("8a", None),
        ("\u0661\u0662", None),
        ("", None),
        (None, None),
    ],
)
def test_decode_date_code(code, expected):
    """Years run from 1970 to the present; four digits are MMYY or a year."""
    assert decode_date_code(code) == expected
    assert Pistol(date_code=code).manufacture_date == expected
    assert date_code_year(code) == (int(expected[-4:]) if expected else None)


@pytest.mark.parametrize(
    "digit, anchor, expected",
    [
        (3, 1994, 1993),
        (1, 1998, 2001),
        (0, 1995, 2000),
        (6, 1986, 1986),
        (9, 1971, 1969 + 10),
    ],
)
def test_nearest_year(digit, anchor, expected):
    """The year ending in the digit closest to the anchor; ties go later."""
    assert nearest_year(digit, anchor) == expected


def test_single_digit_code():
    """Only a lone ASCII digit counts."""
    assert single_digit_code(" 3 ") == 3
    assert single_digit_code("03") is None
    assert single_digit_code("a") is None
    assert single_digit_code(None) is None


def test_date_code_year_is_never_in_the_future(monkeypatch):
    """A code that would be a future year is not read."""
    import datetime  # pylint: disable=import-outside-toplevel

    from m70serialnumbers import models  # pylint: disable=import-outside-toplevel

    class Today(datetime.date):
        """A fixed today."""

        @classmethod
        def today(cls):
            return cls(2026, 12, 17)

    monkeypatch.setattr(models, "date", Today)
    assert date_code_year("26") == 2026
    assert date_code_year("27") is None
    assert date_code_year("99") == 1999
    assert date_code_year("7") is None


def test_migration_0005_cleans_date_codes_and_fills_years(tmp_path):
    """ "None" codes are cleared; blank years come from readable codes."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = alembic_config(url)
    command.upgrade(config, "0004")
    engine = create_engine(url)
    rows = [
        ("126", "None", None),
        ("162", "1286", 1985),  # an entered year is kept
        ("173", "1287", None),
        ("190", "88", None),
        ("262", "3", None),
        ("135", "8385", None),  # not readable: left alone
        ("246", None, None),
    ]
    with engine.begin() as connection:
        for first3, code, year in rows:
            connection.execute(
                text(
                    "INSERT INTO pistols (serial_first3, serial_digit_count, date_code,"
                    " production_year, approved, review_token_hash, created_at)"
                    " VALUES (:f, 6, :c, :y, 1, :f, '2026-12-17')"
                ),
                {"f": first3, "c": code, "y": year},
            )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        after = dict(
            (first3, (code, year))
            for first3, code, year in connection.execute(
                text("SELECT serial_first3, date_code, production_year FROM pistols")
            )
        )
    engine.dispose()
    assert after == {
        "126": (None, None),
        "162": ("1286", 1985),
        "173": ("1287", 1987),
        "190": ("88", 1988),
        "262": ("3", None),
        "135": ("8385", None),
        "246": (None, None),
    }
