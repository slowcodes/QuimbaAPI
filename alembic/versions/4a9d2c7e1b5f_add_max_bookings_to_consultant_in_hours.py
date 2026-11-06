"""add max bookings to consultant in hours

Revision ID: 4a9d2c7e1b5f
Revises: 9b7e2c4a1d6f
Create Date: 2026-11-04 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4a9d2c7e1b5f"
down_revision: Union[str, None] = "9b7e2c4a1d6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "consultant_in_hours",
        sa.Column("max_bookings", sa.Integer(), server_default="10", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("consultant_in_hours", "max_bookings")
