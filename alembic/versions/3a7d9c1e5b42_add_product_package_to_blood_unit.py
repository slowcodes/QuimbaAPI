"""add product package to blood units

Revision ID: 3a7d9c1e5b42
Revises: e7c2a9b4d1f6
Create Date: 2026-11-19 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3a7d9c1e5b42"
down_revision: Union[str, None] = "a6c3e9f2b107"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("blood_bank_unit", sa.Column("product_package", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_blood_bank_unit_product_package_product_package",
        "blood_bank_unit",
        "product_package",
        ["product_package"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_blood_bank_unit_product_package_product_package",
        "blood_bank_unit",
        type_="foreignkey",
    )
    op.drop_column("blood_bank_unit", "product_package")
