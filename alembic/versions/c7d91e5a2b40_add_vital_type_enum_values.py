"""add vital type enum values

Revision ID: c7d91e5a2b40
Revises: 4a9d2c7e1b5f
Create Date: 2026-11-09 01:40:00.000000
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c7d91e5a2b40"
down_revision: Union[str, None] = "4a9d2c7e1b5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for value in ("Temperature", "Height", "PulseRate", "hemoglobin_g_dl"):
        op.execute(f"ALTER TYPE vitaltype ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely.
    pass
