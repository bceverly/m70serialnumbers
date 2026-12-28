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
"""Add the caliber: 7.65mm, or 9mm Kratak where the notes say so.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NINE_MM = re.compile(r"\b9\s*mm|\b9\s*x\s*17|\b380\b|\bkratak|\bkurz", re.IGNORECASE)


def upgrade() -> None:
    """Apply this revision."""
    with op.batch_alter_table("pistols") as batch:
        batch.add_column(
            sa.Column(
                "caliber", sa.String(length=16), nullable=False, server_default="7.65mm"
            )
        )
    pistols = sa.table(
        "pistols",
        sa.column("id", sa.Integer),
        sa.column("notes", sa.Text),
        sa.column("caliber", sa.String),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(pistols.c.id, pistols.c.notes).where(pistols.c.notes.is_not(None))
    ).all()
    for pistol_id, notes in rows:
        if NINE_MM.search(notes):
            connection.execute(
                pistols.update()
                .where(pistols.c.id == pistol_id)
                .values(caliber="9mm Kratak")
            )


def downgrade() -> None:
    """Undo this revision."""
    with op.batch_alter_table("pistols") as batch:
        batch.drop_column("caliber")
