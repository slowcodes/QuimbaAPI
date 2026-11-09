"""add blood bank booking type

Revision ID: d8a4c1f703be
Revises: c7d91e5a2b40
Create Date: 2026-11-09 02:08:00.000000
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d8a4c1f703be"
down_revision: Union[str, None] = "c7d91e5a2b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE bookingtype ADD VALUE IF NOT EXISTS 'BloodBank'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely.
    pass
