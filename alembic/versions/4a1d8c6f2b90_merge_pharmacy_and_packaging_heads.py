"""merge pharmacy package and packaging type migration heads

Revision ID: 4a1d8c6f2b90
Revises: 2c7e1a9b4d60, 6d3a9f1c8b42
Create Date: 2026-11-22
"""
from typing import Sequence, Union


revision: str = "4a1d8c6f2b90"
down_revision: Union[str, Sequence[str], None] = (
    "2c7e1a9b4d60",
    "6d3a9f1c8b42",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
