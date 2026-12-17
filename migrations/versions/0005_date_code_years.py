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

# pylint: disable=invalid-name
"""Clean up date codes and fill in missing production years from them.

A date code of "None", "n/a" and the like becomes no date code. A pistol
with no production year gets the one its date code stands for, read as a
year from 1970 to the present; a single digit is not read (the same rules as the app at the time of
writing; copied here so this migration does not change if the app does).
Years that were entered are left alone.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17
"""

import re
from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

FIRST_YEAR = 1970
NO_DATE_CODE = ("none", "n/a", "na", "no", "unknown", "-", "--", "—", "?")


def _year(digits: str) -> int | None:
    year = int(digits)
    if year < 100:
        year += 1900 if year >= FIRST_YEAR - 1900 else 2000
    return year if FIRST_YEAR <= year <= date.today().year else None


def date_code_year(code: str | None) -> int | None:
    """The year a date code stands for, or None."""
    code = (code or "").strip()
    if not code.isascii():
        return None
    match = re.fullmatch(r"(\d{1,2})[ ./-]?(\d{2})|(\d{2})", code)
    if not match:
        return None
    if match[3] is not None:
        return _year(match[3])
    if len(match[1]) != 2 and match[0].isdigit():
        return None
    year = _year(match[2])
    if 1 <= int(match[1]) <= 12 and year is not None:
        return year
    whole = int(code) if len(code) == 4 and code.isdigit() else 0
    return whole if FIRST_YEAR <= whole <= date.today().year else None


def upgrade() -> None:
    """Apply this revision."""
    connection = op.get_bind()
    pistols = sa.table(
        "pistols",
        sa.column("id", sa.Integer),
        sa.column("date_code", sa.String),
        sa.column("production_year", sa.Integer),
    )
    connection.execute(
        pistols.update()
        .where(sa.func.lower(sa.func.trim(pistols.c.date_code)).in_(NO_DATE_CODE))
        .values(date_code=None)
    )
    rows = connection.execute(
        sa.select(pistols.c.id, pistols.c.date_code).where(
            pistols.c.production_year.is_(None), pistols.c.date_code.is_not(None)
        )
    ).all()
    for pistol_id, code in rows:
        year = date_code_year(code)
        if year is not None:
            connection.execute(
                pistols.update()
                .where(pistols.c.id == pistol_id)
                .values(production_year=year)
            )


def downgrade() -> None:
    """Nothing to undo: the old values were not kept, and the new ones are valid."""
