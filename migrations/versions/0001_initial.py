"""Create the pistols table.

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""

# pylint: disable=invalid-name
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "pistols",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("serial_letter", sa.String(length=1), nullable=True),
        sa.Column("serial_first3", sa.String(length=3), nullable=False),
        sa.Column("serial_digit_count", sa.Integer(), nullable=False),
        sa.Column("date_code", sa.String(length=32), nullable=True),
        sa.Column("production_year", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("left_photo", sa.String(length=64), nullable=True),
        sa.Column("right_photo", sa.String(length=64), nullable=True),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("review_token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("review_token_hash"),
    )
    with op.batch_alter_table("pistols") as batch:
        batch.create_index("ix_pistols_serial_letter", ["serial_letter"])
        batch.create_index("ix_pistols_serial_first3", ["serial_first3"])
        batch.create_index("ix_pistols_production_year", ["production_year"])
        batch.create_index("ix_pistols_approved", ["approved"])


def downgrade() -> None:
    """Undo this revision."""
    op.drop_table("pistols")
