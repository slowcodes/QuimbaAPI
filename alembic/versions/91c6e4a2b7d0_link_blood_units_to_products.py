"""link blood units to products

Revision ID: 91c6e4a2b7d0
Revises: 7d9b4e2a6c10
Create Date: 2026-11-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91c6e4a2b7d0"
down_revision: Union[str, None] = "7d9b4e2a6c10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_FOREIGN_KEY = "fk_blood_bank_unit_product_package_product_package"
NEW_FOREIGN_KEY = "fk_blood_bank_unit_product_id_product"


def upgrade() -> None:
    op.add_column(
        "blood_bank_unit",
        sa.Column("product_id", sa.Integer(), nullable=True),
    )
    op.execute(sa.text("""
        UPDATE blood_bank_unit AS unit
        SET product_id = product_package.product_id
        FROM product_package
        WHERE unit.product_package = product_package.id
    """))
    op.drop_constraint(OLD_FOREIGN_KEY, "blood_bank_unit", type_="foreignkey")
    op.drop_column("blood_bank_unit", "product_package")
    op.create_foreign_key(
        NEW_FOREIGN_KEY,
        "blood_bank_unit",
        "product",
        ["product_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.add_column(
        "blood_bank_unit",
        sa.Column("product_package", sa.Integer(), nullable=True),
    )
    op.execute(sa.text("""
        UPDATE blood_bank_unit AS unit
        SET product_package = (
            SELECT MIN(product_package.id)
            FROM product_package
            WHERE product_package.product_id = unit.product_id
        )
    """))
    op.drop_constraint(NEW_FOREIGN_KEY, "blood_bank_unit", type_="foreignkey")
    op.drop_column("blood_bank_unit", "product_id")
    op.create_foreign_key(
        OLD_FOREIGN_KEY,
        "blood_bank_unit",
        "product_package",
        ["product_package"],
        ["id"],
        ondelete="CASCADE",
    )
